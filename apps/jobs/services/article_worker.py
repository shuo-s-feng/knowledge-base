from __future__ import annotations

from apps.notes.services.article_lifecycle import delete_article, update_article


def execute_update_article_job(payload: dict) -> dict:
    return update_article(
        payload["article_id"],
        title=payload.get("title"),
        raw_text=payload.get("raw_text"),
        tags=payload.get("tags"),
        source_type=payload.get("source_type"),
        source_uri=payload.get("source_uri"),
    )


def execute_delete_article_job(payload: dict) -> dict:
    return delete_article(payload["article_id"])
