"""Article lifecycle operations: update and delete with cascade to child notes."""

from __future__ import annotations

import logging

from django.utils import timezone as dj_timezone

from apps.core.config import get_kb_config
from apps.notes.models import Article, NoteFile
from apps.notes.services.filesystem import compute_content_hash
from apps.notes.services.lifecycle import delete_note
from apps.notes.services.normalize import normalize_text

logger = logging.getLogger("apps.notes")


def delete_article(article_id: str) -> None:
    """Delete an article and cascade-delete all child notes from every store."""
    article = Article.objects.get(pk=article_id)

    # Delete each child note (cascades to filesystem, Qdrant, Neo4j, Django ORM)
    for note in NoteFile.objects.filter(article=article):
        delete_note(note.note_id)

    # Delete Source node from Neo4j
    _delete_source_node(article_id)

    # Delete Article from Django ORM
    article.delete()
    logger.info("Deleted article %s and all child notes", article_id)


def update_article(
    article_id: str,
    *,
    title: str | None = None,
    raw_text: str | None = None,
    tags: list[str] | None = None,
    source_type: str | None = None,
    source_uri: str | None = None,
) -> tuple[Article, str | None]:
    """Update an article. If raw_text changes, re-split and re-ingest all notes.

    Returns (article, job_id) where job_id is set if re-ingest was triggered.
    """
    article = Article.objects.get(pk=article_id)

    text_changed = raw_text is not None and raw_text != article.raw_text

    if title is not None:
        article.title = title
    if tags is not None:
        article.tags = tags
    if source_type is not None:
        article.source_type = source_type
    if source_uri is not None:
        article.source_uri = source_uri

    job_id = None

    if text_changed:
        article.raw_text = raw_text
        article.content_hash = compute_content_hash(raw_text)

        # Delete all existing child notes (full cascade)
        for note in NoteFile.objects.filter(article=article):
            delete_note(note.note_id)

        # Delete stale Source node (will be re-created during re-ingest)
        _delete_source_node(article_id)

        article.save()

        # Re-ingest as background job
        job_id = _trigger_reingest_job(article, raw_text)
    else:
        article.save()

    logger.info("Updated article %s (text_changed=%s)", article_id, text_changed)
    return article, job_id


def _trigger_reingest_job(article: Article, raw_text: str) -> str:
    """Create an IngestionJob to re-ingest article notes in the background."""
    from apps.jobs.models import IngestionJob

    job = IngestionJob.objects.create(
        job_type="ingest_raw",
        payload_json={
            "text": raw_text,
            "title": article.title,
            "source_uri": article.source_uri,
            "source_type": article.source_type,
            "article_id": article.article_id,
        },
    )
    return str(job.job_id)


def _delete_source_node(article_id: str) -> None:
    """Remove the Source node from Neo4j."""
    try:
        from apps.graph.services.neo4j_client import Neo4jAdapter

        config = get_kb_config()
        adapter = Neo4jAdapter(config)
        if adapter.health():
            adapter.run_cypher_write(
                "MATCH (s:Source {source_id: $source_id}) DETACH DELETE s",
                {"source_id": article_id},
            )
            adapter.close()
    except Exception as e:
        logger.warning("Failed to delete Source node for %s: %s", article_id, e)
