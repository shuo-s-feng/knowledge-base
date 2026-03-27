from __future__ import annotations

import logging

from qdrant_client.models import PointStruct

from apps.vector.services.collections import COLLECTION_NOTE_CHUNKS
from apps.vector.services.qdrant_client import QdrantAdapter

logger = logging.getLogger("apps.vector")


def upsert_chunks(
    adapter: QdrantAdapter,
    note_id: str,
    chunks: list[dict],
    embeddings: list[list[float]],
    note_metadata: dict | None = None,
) -> None:
    """Upsert chunk vectors into Qdrant. Idempotent by chunk_id.

    Args:
        adapter: QdrantAdapter instance.
        note_id: The note these chunks belong to.
        chunks: List of dicts with chunk_id, chunk_index, content, token_count.
        embeddings: List of embedding vectors, one per chunk.
        note_metadata: Optional dict with title, path, tags, language, status, etc.
    """
    if len(chunks) != len(embeddings):
        raise ValueError(
            f"chunks ({len(chunks)}) and embeddings ({len(embeddings)}) must have same length"
        )

    meta = note_metadata or {}
    points = []
    for chunk, vector in zip(chunks, embeddings):
        point = PointStruct(
            id=_chunk_id_to_int(chunk["chunk_id"]),
            vector=vector,
            payload={
                "chunk_id": chunk["chunk_id"],
                "note_id": note_id,
                "chunk_index": chunk.get("chunk_index", 0),
                "text": chunk.get("content", ""),
                "token_count": chunk.get("token_count", 0),
                "title": meta.get("title", ""),
                "path": meta.get("path", ""),
                "tags": meta.get("tags", []),
                "language": meta.get("language", "en"),
                "status": meta.get("status", "active"),
                "source_type": meta.get("source_type", ""),
                "updated_at": meta.get("updated_at", ""),
            },
        )
        points.append(point)

    adapter.client.upsert(
        collection_name=COLLECTION_NOTE_CHUNKS,
        points=points,
    )
    logger.info("Upserted %d chunks for note %s", len(points), note_id)


def delete_note_chunks(adapter: QdrantAdapter, note_id: str) -> None:
    """Delete all chunks belonging to a note from Qdrant."""
    from qdrant_client.models import FieldCondition, Filter, MatchValue

    adapter.client.delete(
        collection_name=COLLECTION_NOTE_CHUNKS,
        points_selector=Filter(
            must=[FieldCondition(key="note_id", match=MatchValue(value=note_id))]
        ),
    )
    logger.info("Deleted chunks for note %s", note_id)


def _chunk_id_to_int(chunk_id: str) -> int:
    """Convert a chunk_id string to a deterministic integer for Qdrant point ID."""
    import hashlib

    h = hashlib.md5(chunk_id.encode()).hexdigest()
    return int(h[:16], 16)
