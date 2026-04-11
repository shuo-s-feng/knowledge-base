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
    images: list[dict] = field(default_factory=list)
    note_bodies: dict[str, str] = field(default_factory=dict)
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


class ImageAwareRetriever:
    """Wraps SemanticRetriever and adds image search results."""

    def __init__(self, semantic_retriever, qdrant_adapter, image_embedder):
        self._semantic = semantic_retriever
        self._qdrant = qdrant_adapter
        self._image_embedder = image_embedder

    def search(self, query: str, top_k: int = 8) -> RetrievalContext:
        from apps.vector.services.search import image_search

        # Run normal text search
        context = self._semantic.search(query, top_k=top_k)

        # Run image search
        image_top_k = min(top_k // 2, 4)
        try:
            query_embedding = self._image_embedder.embed_texts([query])[0]
            image_hits = image_search(self._qdrant, query_embedding, top_k=image_top_k)

            context.images = [
                {
                    "image_id": hit.image_id,
                    "score": hit.score,
                    "caption": hit.caption,
                    "description": hit.description,
                    "url": f"/api/images/{hit.image_id}",
                }
                for hit in image_hits
                if hit.score > 0.25
            ]
        except Exception as exc:
            logger.warning("Image search failed: %s", exc)

        return context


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
