from __future__ import annotations

from apps.jobs.services.progress import ProgressCallback
from apps.notes.services.article_creation import create_article_from_text
from apps.notes.services.article_lifecycle import delete_article, update_article


def execute_create_article_job(payload: dict, on_progress: ProgressCallback = None) -> dict:
    return create_article_from_text(
        text=payload["text"],
        title=payload.get("title", ""),
        source_uri=payload.get("source_uri", ""),
        source_type=payload.get("source_type", "article"),
        article_id=payload.get("article_id"),
        on_progress=on_progress,
    )


def execute_update_article_job(payload: dict, on_progress: ProgressCallback = None) -> dict:
    return update_article(
        payload["article_id"],
        title=payload.get("title"),
        raw_text=payload.get("raw_text"),
        tags=payload.get("tags"),
        source_type=payload.get("source_type"),
        source_uri=payload.get("source_uri"),
        on_progress=on_progress,
    )


def execute_delete_article_job(payload: dict, on_progress: ProgressCallback = None) -> dict:
    return delete_article(payload["article_id"], on_progress=on_progress)
