from __future__ import annotations

import logging
from pathlib import Path

from django.utils import timezone

from apps.core.config import get_kb_config
from apps.notes.models import ChunkRecord, NoteFile
from apps.notes.services.chunking import chunk_note
from apps.notes.services.filesystem import load_note
from apps.notes.services.normalize import normalize_text

logger = logging.getLogger("apps.jobs")


def run_reindex(note_id: str) -> None:
    """Re-index a single note: re-chunk, re-embed, re-graph."""
    config = get_kb_config()
    note = NoteFile.objects.get(pk=note_id)

    # Load current note content
    path = Path(note.path)
    if not path.exists():
        raise FileNotFoundError(f"Note file not found: {path}")

    meta, body = load_note(path)
    normalized = normalize_text(
        body,
        source_uri=note.source_uri,
        source_type=note.source_type,
        title=note.title,
    )
    new_hash = normalized["content_hash"]

    # Delete stale chunks from DB
    ChunkRecord.objects.filter(note=note).delete()

    # Delete stale vectors from Qdrant
    try:
        from apps.vector.services.qdrant_client import QdrantAdapter
        from apps.vector.services.writer import delete_note_chunks

        adapter = QdrantAdapter(config)
        delete_note_chunks(adapter, note_id)
    except Exception as e:
        logger.warning("Failed to delete Qdrant chunks: %s", e)

    # Delete stale graph data
    try:
        from apps.graph.services.neo4j_client import Neo4jAdapter
        from apps.graph.services.writer import delete_note_graph

        adapter = Neo4jAdapter(config)
        delete_note_graph(adapter, note_id)
        adapter.close()
    except Exception as e:
        logger.warning("Failed to delete graph data: %s", e)

    # Re-chunk
    chunks = chunk_note(note_id, body, title=note.title)

    # Save new chunk records
    for chunk in chunks:
        ChunkRecord.objects.update_or_create(
            chunk_id=chunk.chunk_id,
            defaults={
                "note": note,
                "chunk_index": chunk.chunk_index,
                "content": chunk.content,
                "token_count": chunk.token_count,
                "content_hash": chunk.content_hash,
            },
        )

    # Re-index vectors
    from apps.notes.services.indexing import index_note_vectors

    index_note_vectors(note_id, note, chunks, config)

    # Re-index graph
    from apps.notes.services.indexing import index_note_graph

    index_note_graph(note_id, note, chunks, config)

    # Update note record
    note.content_hash = new_hash
    note.indexed_at = timezone.now()
    note.save()

    logger.info("Reindexed note %s (%d chunks)", note_id, len(chunks))
