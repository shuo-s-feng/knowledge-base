from __future__ import annotations

import logging
from dataclasses import dataclass, field

from apps.retrieval.modes import RetrievalMode
from apps.vector.services.search import SearchResult, semantic_search

logger = logging.getLogger("apps.retrieval")


@dataclass
class NoteReference:
    note_id: str
    title: str
    path: str
    score: float


@dataclass
class RetrievalContext:
    """Context assembled from retrieval, used as input to the composer."""

    chunks: list[SearchResult] = field(default_factory=list)
    note_refs: list[NoteReference] = field(default_factory=list)
    entities: list[dict] = field(default_factory=list)
    mode: str = RetrievalMode.SEMANTIC


class SemanticRetriever:
    """Retrieves relevant chunks via dense vector search."""

    def __init__(self, qdrant_adapter, embedding_service):
        self._qdrant = qdrant_adapter
        self._embedder = embedding_service

    def search(self, query: str, top_k: int = 8) -> RetrievalContext:
        """Embed query, search Qdrant, group by note, deduplicate."""
        # Embed the query
        query_vectors = self._embedder.embed([query])
        query_embedding = query_vectors[0]

        # Search Qdrant
        hits = semantic_search(
            self._qdrant,
            query_embedding=query_embedding,
            top_k=top_k,
        )

        # Deduplicate near-identical chunks (same content hash or very high overlap)
        deduped = _deduplicate_chunks(hits)

        # Group by note to build note references
        note_refs = _build_note_refs(deduped)

        return RetrievalContext(
            chunks=deduped,
            note_refs=note_refs,
            mode=RetrievalMode.SEMANTIC,
        )


def _deduplicate_chunks(hits: list[SearchResult]) -> list[SearchResult]:
    """Remove near-duplicate chunks based on chunk_id."""
    seen = set()
    result = []
    for hit in hits:
        if hit.chunk_id not in seen:
            seen.add(hit.chunk_id)
            result.append(hit)
    return result


def _build_note_refs(chunks: list[SearchResult]) -> list[NoteReference]:
    """Build unique note references from search results, ordered by best score."""
    notes: dict[str, NoteReference] = {}
    for chunk in chunks:
        nid = chunk.note_id
        if nid not in notes:
            notes[nid] = NoteReference(
                note_id=nid,
                title=chunk.payload.get("title", ""),
                path=chunk.payload.get("path", ""),
                score=chunk.score,
            )
        else:
            # Keep the highest score
            if chunk.score > notes[nid].score:
                notes[nid].score = chunk.score

    return sorted(notes.values(), key=lambda n: n.score, reverse=True)
