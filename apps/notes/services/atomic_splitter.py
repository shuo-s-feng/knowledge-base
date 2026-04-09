from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger("apps.notes")

_PROMPT_PATH = Path(__file__).resolve().parent.parent.parent / "llm" / "prompts" / "split_atomic_notes.md"


@dataclass
class NoteDraft:
    title: str
    body: str
    tags: list[str]
    source_type: str


def split_into_atomic_notes(
    raw_text: str,
    llm_service=None,
) -> list[NoteDraft]:
    """Split raw text into atomic note candidates using the LLM.

    The LLM receives line-numbered text and returns boundary ranges
    (start_line / end_line) rather than full note bodies, keeping the
    output small regardless of article length.

    If no LLM service is available, returns the text as a single note.
    """
    if llm_service is None:
        return [_single_fallback(raw_text)]

    lines = raw_text.split("\n")
    numbered_text = "\n".join(f"[{i + 1}] {line}" for i, line in enumerate(lines))

    prompt_text = _PROMPT_PATH.read_text(encoding="utf-8")

    messages = [
        {"role": "system", "content": prompt_text},
        {"role": "user", "content": numbered_text},
    ]

    try:
        result = llm_service.complete_json(messages)
        raw_notes = result.get("notes", [])
        if not raw_notes:
            return [_single_fallback(raw_text)]

        drafts = _boundaries_to_drafts(raw_notes, lines)
        return drafts if drafts else [_single_fallback(raw_text)]
    except Exception as e:
        logger.warning("LLM splitting failed, using single-note fallback: %s", e)
        return [_single_fallback(raw_text)]


def _boundaries_to_drafts(raw_notes: list[dict], lines: list[str]) -> list[NoteDraft]:
    """Convert LLM boundary responses into NoteDraft objects.

    Clamps line ranges to valid bounds, fills gaps so no lines are lost,
    and extracts bodies from the original lines.
    """
    total = len(lines)
    if total == 0:
        return []

    # Parse and clamp boundaries (convert 1-based inclusive to 0-based inclusive)
    entries = []
    for item in raw_notes:
        start = max(0, int(item.get("start_line", 1)) - 1)
        end = min(total - 1, int(item.get("end_line", total)) - 1)
        if start > end:
            continue
        entries.append({
            "start": start,
            "end": end,
            "title": item.get("title", "Untitled"),
            "tags": item.get("tags", []),
            "source_type": item.get("source_type", "article"),
        })

    if not entries:
        return []

    # Sort by start line
    entries.sort(key=lambda e: e["start"])

    # Fill gaps: extend each note's end to cover lines up to the next note's start
    for i in range(len(entries) - 1):
        next_start = entries[i + 1]["start"]
        if entries[i]["end"] < next_start - 1:
            entries[i]["end"] = next_start - 1

    # Ensure first note starts at 0 and last note ends at total-1
    entries[0]["start"] = 0
    entries[-1]["end"] = total - 1

    drafts = []
    for entry in entries:
        body = "\n".join(lines[entry["start"]:entry["end"] + 1]).strip()
        if not body:
            continue
        drafts.append(NoteDraft(
            title=entry["title"],
            body=body,
            tags=entry["tags"],
            source_type=entry["source_type"],
        ))

    return drafts


def _single_fallback(text: str) -> NoteDraft:
    return NoteDraft(
        title=_extract_first_line(text),
        body=text,
        tags=[],
        source_type="article",
    )


def _extract_first_line(text: str) -> str:
    for line in text.split("\n"):
        stripped = line.strip().lstrip("# ")
        if stripped:
            return stripped[:120]
    return "Untitled"
