from __future__ import annotations

from dataclasses import dataclass

from apps.retrieval.services.semantic import RetrievalContext


@dataclass
class ProvenanceEntry:
    note_id: str
    chunk_id: str
    title: str
    relevance_score: float


def build_provenance(context: RetrievalContext) -> list[ProvenanceEntry]:
    """Build provenance entries from retrieval context."""
    entries = []
    for chunk in context.chunks:
        entries.append(
            ProvenanceEntry(
                note_id=chunk.note_id,
                chunk_id=chunk.chunk_id,
                title=chunk.payload.get("title", ""),
                relevance_score=chunk.score,
            )
        )
    return entries
