"""Article lifecycle operations: update and delete with cascade to child notes."""

from __future__ import annotations

import logging

from apps.core.config import get_kb_config
from apps.core.errors import DuplicateContentError
from apps.notes.models import Article
from apps.notes.services.article_snapshots import (
    delete_article_snapshot_for_article,
    ensure_article_snapshot,
)
from apps.notes.services.dedupe import article_note_ids, find_article_by_hash
from apps.notes.services.lifecycle import delete_note
from apps.notes.services.normalize import normalize_text

logger = logging.getLogger("apps.notes")


def _report(on_progress, pct: int, step: str) -> None:
    if on_progress:
        on_progress(pct, step)


def delete_article(article_id: str, on_progress=None) -> dict:
    """Delete an article and cascade-delete all child notes from every store."""
    _report(on_progress, 10, "Detaching notes")
    article = Article.objects.get(pk=article_id)
    note_ids, deleted_note_ids = _detach_article_notes(article, on_progress=on_progress)

    _report(on_progress, 85, "Deleting article records")
    _delete_source_node(article.article_id)
    delete_article_snapshot_for_article(article)

    article.delete()
    _report(on_progress, 95, "Cleanup complete")
    logger.info("Deleted article %s and all child notes", article_id)
    return {
        "article_id": article_id,
        "deleted": True,
        "note_ids": note_ids,
        "deleted_note_ids": deleted_note_ids,
    }


def update_article(
    article_id: str,
    *,
    title: str | None = None,
    raw_text: str | None = None,
    tags: list[str] | None = None,
    source_type: str | None = None,
    source_uri: str | None = None,
    on_progress=None,
) -> dict:
    """Update an article and return the final state for job consumers."""
    article = Article.objects.get(pk=article_id)

    text_changed = raw_text is not None and raw_text != article.raw_text
    next_title = title if title is not None else article.title
    next_tags = tags if tags is not None else article.tags
    next_source_type = source_type if source_type is not None else article.source_type
    next_source_uri = source_uri if source_uri is not None else article.source_uri
    note_ids: list[str]

    if text_changed:
        _report(on_progress, 5, "Checking for duplicates")
        normalized = normalize_text(
            raw_text,
            source_uri=next_source_uri,
            source_type=next_source_type,
            title=next_title,
        )
        duplicate_article = find_article_by_hash(
            normalized["content_hash"],
            exclude_article_id=article.article_id,
        )
        if duplicate_article is not None:
            raise DuplicateContentError("article", duplicate_article.article_id)

        _report(on_progress, 10, "Detaching old notes")
        _detach_article_notes(article)
        _delete_source_node(article.article_id)

        from apps.notes.services.article_creation import create_article_from_text

        create_article_from_text(
            text=raw_text,
            title=next_title,
            source_uri=next_source_uri,
            source_type=next_source_type,
            article_id=article.article_id,
            on_progress=on_progress,
        )
        article.refresh_from_db()
        if tags is not None:
            article.tags = next_tags
            article.save()
            article.refresh_from_db()
        note_ids = article_note_ids(article)
    else:
        _report(on_progress, 90, "Updating metadata")
        if title is not None:
            article.title = next_title
        if tags is not None:
            article.tags = next_tags
        if source_type is not None:
            article.source_type = next_source_type
        if source_uri is not None:
            article.source_uri = next_source_uri
        article.save()
        ensure_article_snapshot(article)
        note_ids = article_note_ids(article)

    logger.info("Updated article %s (text_changed=%s)", article_id, text_changed)
    return {
        "article_id": article.article_id,
        "text_changed": text_changed,
        "title": article.title,
        "status": article.status,
        "tags": article.tags,
        "source_type": article.source_type,
        "source_uri": article.source_uri,
        "updated_at": article.updated_at.isoformat(),
        "note_ids": note_ids,
    }


def _detach_article_notes(article: Article, on_progress=None) -> tuple[list[str], list[str]]:
    note_ids = article_note_ids(article)
    deleted_note_ids: list[str] = []

    notes = list(article.notes.all())
    total = len(notes)
    for i, note in enumerate(notes):
        if on_progress and total > 0:
            pct = 10 + int((i / total) * 70)
            _report(on_progress, pct, f"Removing note {i + 1}/{total}")
        article.notes.remove(note)
        _unlink_note_source(note.note_id, article.article_id)
        if not note.articles.exists():
            deleted_note_ids.append(note.note_id)
            delete_note(note.note_id)

    return note_ids, deleted_note_ids


def _delete_source_node(article_id: str) -> None:
    """Remove the Source node from Neo4j."""
    try:
        from apps.graph.services.neo4j_client import Neo4jAdapter
        from apps.graph.services.writer import delete_source

        config = get_kb_config()
        adapter = Neo4jAdapter(config)
        if adapter.health():
            delete_source(adapter, article_id)
            adapter.close()
    except Exception as e:
        logger.warning("Failed to delete Source node for %s: %s", article_id, e)


def _unlink_note_source(note_id: str, article_id: str) -> None:
    try:
        from apps.graph.services.neo4j_client import Neo4jAdapter
        from apps.graph.services.writer import unlink_note_source

        config = get_kb_config()
        adapter = Neo4jAdapter(config)
        if adapter.health():
            unlink_note_source(adapter, note_id, article_id)
            adapter.close()
    except Exception as e:
        logger.warning(
            "Failed to unlink note %s from source %s: %s",
            note_id,
            article_id,
            e,
        )
