from __future__ import annotations

import logging
from pathlib import Path

from apps.retrieval.services.semantic import RetrievalContext

logger = logging.getLogger("apps.retrieval")

_PROMPT_PATH = (
    Path(__file__).resolve().parent.parent.parent / "llm" / "prompts" / "synthesize_answer.md"
)


class AnswerComposer:
    """Compose a synthesized answer from retrieval context using an LLM."""

    def __init__(self, llm_service):
        self._llm = llm_service

    def compose(self, query: str, context: RetrievalContext, *, search_meta: dict | None = None) -> dict:
        """Compose an answer from retrieved chunks.

        Returns dict with keys: summary, answer, conflicts.
        """
        if not context.chunks:
            from apps.retrieval.services.query_service import _empty_result_message

            return {
                "summary": "No relevant information found.",
                "answer": _empty_result_message(search_meta),
                "conflicts": [],
            }

        # Build context string from chunks
        context_str = self._format_context(context)

        # Load system prompt
        system_prompt = _PROMPT_PATH.read_text(encoding="utf-8")

        user_message = (
            f"## User Query\n{query}\n\n"
            f"## Retrieved Context\n{context_str}"
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ]

        try:
            result = self._llm.complete_json(messages)
            return {
                "summary": result.get("summary", ""),
                "answer": result.get("answer", ""),
                "conflicts": result.get("conflicts", []),
            }
        except Exception as e:
            logger.warning("LLM composition failed: %s", e)
            return self._fallback_compose(context)

    def _format_context(self, context: RetrievalContext) -> str:
        parts = []
        seen_notes = set()
        for ref in context.note_refs:
            if ref.note_id in seen_notes:
                continue
            seen_notes.add(ref.note_id)

            header = f"### Source: {ref.title} [{ref.note_id}]" if ref.title else f"### Source: [{ref.note_id}]"

            if ref.note_id in context.note_bodies:
                body = context.note_bodies[ref.note_id]
            else:
                # Fallback: concatenate chunk texts for this note
                note_chunks = [c for c in context.chunks if c.note_id == ref.note_id]
                body = "\n\n".join(c.text for c in note_chunks)

            parts.append(f"{header}\n{body}")

        if context.entities:
            parts.append("\n### Related Entities")
            for ent in context.entities:
                parts.append(
                    f"- **{ent.get('name', '')}** ({ent.get('entity_type', '')}): "
                    f"{ent.get('description', '')}"
                )

        if context.images:
            parts.append("\n### Relevant Images")
            for img in context.images:
                parts.append(
                    f"- **Image** [{img['image_id']}]({img['url']}): {img['description']}"
                )

        return "\n\n".join(parts)

    def _fallback_compose(self, context: RetrievalContext) -> dict:
        parts = []
        seen_notes = set()
        for ref in context.note_refs:
            if ref.note_id in seen_notes:
                continue
            seen_notes.add(ref.note_id)

            if ref.note_id in context.note_bodies:
                body = context.note_bodies[ref.note_id]
            else:
                note_chunks = [c for c in context.chunks if c.note_id == ref.note_id]
                body = "\n\n".join(c.text for c in note_chunks)

            parts.append(f"{body}\n— [{ref.note_id}]")

        return {
            "summary": f"Found {len(context.note_refs)} relevant notes.",
            "answer": "\n\n---\n\n".join(parts),
            "conflicts": [],
        }
