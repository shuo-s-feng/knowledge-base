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

    If no LLM service is available, returns the text as a single note.
    """
    if llm_service is None:
        # Fallback: return as single note
        return [
            NoteDraft(
                title=_extract_first_line(raw_text),
                body=raw_text,
                tags=[],
                source_type="article",
            )
        ]

    prompt_text = _PROMPT_PATH.read_text(encoding="utf-8")

    messages = [
        {"role": "system", "content": prompt_text},
        {"role": "user", "content": raw_text},
    ]

    try:
        result = llm_service.complete_json(messages)
        notes = []
        for item in result.get("notes", []):
            notes.append(
                NoteDraft(
                    title=item.get("title", "Untitled"),
                    body=item.get("body", ""),
                    tags=item.get("tags", []),
                    source_type=item.get("source_type", "article"),
                )
            )
        return notes if notes else [_single_fallback(raw_text)]
    except Exception as e:
        logger.warning("LLM splitting failed, using single-note fallback: %s", e)
        return [_single_fallback(raw_text)]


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
