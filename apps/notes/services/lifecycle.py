"""Note lifecycle operations: update and delete with cascade to all stores."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path

from django.utils import timezone as dj_timezone

from apps.core.config import get_kb_config
from apps.core.errors import DuplicateContentError
from apps.notes.models import ChunkRecord, NoteFile
from apps.notes.services.chunking import chunk_note
from apps.notes.services.dedupe import find_note_by_hash
from apps.notes.services.filesystem import load_note
from apps.notes.services.frontmatter import render_frontmatter
from apps.notes.services.normalize import normalize_text

logger = logging.getLogger("apps.notes")


def delete_note(note_id: str) -> None:
    """Delete a note and all associated data from every store.

    Removes: filesystem file, Django ORM records (NoteFile + ChunkRecords),
    Qdrant vectors, and Neo4j graph nodes.
    """
    config = get_kb_config()
    note = NoteFile.objects.get(pk=note_id)

    # 1. Delete from Qdrant
    try:
        from apps.vector.services.qdrant_client import QdrantAdapter
        from apps.vector.services.writer import delete_note_chunks

        adapter = QdrantAdapter(config)
        if adapter.health():
            delete_note_chunks(adapter, note_id)
    except Exception as e:
        logger.warning("Failed to delete Qdrant chunks for %s: %s", note_id, e)

    # 2. Delete from Neo4j
    try:
        from apps.graph.services.neo4j_client import Neo4jAdapter
        from apps.graph.services.writer import delete_note_graph

        adapter = Neo4jAdapter(config)
        if adapter.health():
            delete_note_graph(adapter, note_id)
            adapter.close()
    except Exception as e:
        logger.warning("Failed to delete graph data for %s: %s", note_id, e)

    # 3. Delete filesystem file
    path = Path(note.path)
    if path.exists():
        path.unlink()

    # 4. Delete from Django ORM (cascades to ChunkRecord)
    note.delete()

    logger.info("Deleted note %s and all associated data", note_id)


def update_note(
    note_id: str,
    *,
    title: str | None = None,
    body: str | None = None,
    tags: list[str] | None = None,
    status: str | None = None,
    source_type: str | None = None,
    source_uri: str | None = None,
) -> NoteFile:
    """Update a note's content/metadata and re-index associated stores.

    Only provided (non-None) fields are updated. If body changes, chunks and
    indexes are rebuilt.
    """
    config = get_kb_config()
    note = NoteFile.objects.get(pk=note_id)
    path = Path(note.path)

    if not path.exists():
        raise FileNotFoundError(f"Note file not found: {path}")

    # Load current file
    meta, current_body = load_note(path)

    body_input = body if body is not None else current_body
    normalized_note = normalize_text(
        body_input,
        source_uri=source_uri if source_uri is not None else note.source_uri,
        source_type=source_type if source_type is not None else note.source_type,
        title=title if title is not None else note.title,
    )

    new_body = normalized_note["body"] if body is not None else current_body
    new_title = title if title is not None else note.title
    new_tags = tags if tags is not None else note.tags
    new_status = status if status is not None else note.status
    new_source_type = source_type if source_type is not None else note.source_type
    new_source_uri = source_uri if source_uri is not None else note.source_uri

    body_changed = new_body != current_body
    duplicate_note = find_note_by_hash(
        normalized_note["content_hash"],
        exclude_note_id=note.note_id,
    )
    if duplicate_note is not None:
        raise DuplicateContentError("note", duplicate_note.note_id)

    # Update frontmatter and write file
    now = datetime.now(timezone.utc)
    meta.update({
        "title": new_title,
        "updated_at": now.isoformat(),
        "tags": new_tags,
        "status": new_status,
        "source_type": new_source_type,
        "source_uri": new_source_uri,
    })
    path.write_text(render_frontmatter(meta, new_body), encoding="utf-8")

    # Update Django ORM
    note.title = new_title
    note.tags = new_tags
    note.status = new_status
    note.source_type = new_source_type
    note.source_uri = new_source_uri
    note.content_hash = normalized_note["content_hash"]

    if body_changed:
        # Re-chunk and re-index (same pattern as reindex_worker)
        ChunkRecord.objects.filter(note=note).delete()

        # Delete stale vectors
        try:
            from apps.vector.services.qdrant_client import QdrantAdapter
            from apps.vector.services.writer import delete_note_chunks

            adapter = QdrantAdapter(config)
            if adapter.health():
                delete_note_chunks(adapter, note_id)
        except Exception as e:
            logger.warning("Failed to delete Qdrant chunks: %s", e)

        # Delete stale graph
        try:
            from apps.graph.services.neo4j_client import Neo4jAdapter
            from apps.graph.services.writer import delete_note_graph

            adapter = Neo4jAdapter(config)
            if adapter.health():
                delete_note_graph(adapter, note_id)
                adapter.close()
        except Exception as e:
            logger.warning("Failed to delete graph data: %s", e)

        # Re-chunk
        chunks = chunk_note(note_id, new_body, title=new_title)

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

        # Re-index vectors and graph
        from apps.notes.services.indexing import index_note_graph, index_note_vectors

        index_note_vectors(note_id, note, chunks, config)
        index_note_graph(note_id, note, chunks, config)

        note.indexed_at = dj_timezone.now()

    note.save()
    logger.info("Updated note %s (body_changed=%s)", note_id, body_changed)
    return note
