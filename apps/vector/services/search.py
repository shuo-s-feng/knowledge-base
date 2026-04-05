from __future__ import annotations

import logging
from dataclasses import dataclass, field

from apps.vector.services.collections import COLLECTION_NOTE_CHUNKS
from apps.vector.services.qdrant_client import QdrantAdapter

logger = logging.getLogger("apps.vector")


@dataclass
class SearchResult:
    chunk_id: str
    note_id: str
    score: float
    text: str
    payload: dict = field(default_factory=dict)


@dataclass
class ImageSearchResult:
    image_id: str
    score: float
    caption: str
    description: str
    payload: dict = field(default_factory=dict)


def semantic_search(
    adapter: QdrantAdapter,
    query_embedding: list[float],
    top_k: int = 8,
    status_filter: str | None = "active",
) -> list[SearchResult]:
    """Search for similar chunks in Qdrant.

    Args:
        adapter: QdrantAdapter instance.
        query_embedding: The query vector.
        top_k: Number of results to return.
        status_filter: Filter by note status. None to skip filtering.

    Returns:
        List of SearchResult sorted by score descending.
    """
    query_filter = None
    if status_filter:
        from qdrant_client.models import FieldCondition, Filter, MatchValue

        query_filter = Filter(
            must=[FieldCondition(key="status", match=MatchValue(value=status_filter))]
        )

    hits = adapter.client.query_points(
        collection_name=COLLECTION_NOTE_CHUNKS,
        query=query_embedding,
        limit=top_k,
        query_filter=query_filter,
    )

    results = []
    for hit in hits.points:
        payload = hit.payload or {}
        results.append(
            SearchResult(
                chunk_id=payload.get("chunk_id", ""),
                note_id=payload.get("note_id", ""),
                score=hit.score,
                text=payload.get("text", ""),
                payload=payload,
            )
        )

    return results


def image_search(
    adapter: QdrantAdapter,
    query_embedding: list[float],
    top_k: int = 4,
) -> list[ImageSearchResult]:
    """Search the image_vectors collection for similar images."""
    from apps.vector.services.collections import COLLECTION_IMAGE_VECTORS

    try:
        hits = adapter.client.query_points(
            collection_name=COLLECTION_IMAGE_VECTORS,
            query=query_embedding,
            limit=top_k,
        )
    except Exception:
        logger.warning("Image search failed (collection may not exist yet)")
        return []

    results = []
    for hit in hits.points:
        payload = hit.payload or {}
        results.append(
            ImageSearchResult(
                image_id=payload.get("image_id", ""),
                score=hit.score,
                caption=payload.get("caption", ""),
                description=payload.get("description", ""),
                payload=payload,
            )
        )

    return results
