from __future__ import annotations

from pathlib import Path

from apps.notes.models import Article
from apps.notes.services.filesystem import delete_article_snapshot, save_article_snapshot


def ensure_article_snapshot(article: Article) -> Path:
    """Persist a filesystem snapshot for an article and keep article_path in sync."""
    path = save_article_snapshot(
        article_id=article.article_id,
        title=article.title,
        body=article.raw_text,
        created_at=article.created_at,
        updated_at=article.updated_at,
        source_type=article.source_type,
        source_uri=article.source_uri,
        language=article.language,
        tags=article.tags,
        status=article.status,
        article_path=article.article_path,
    )

    path_str = str(path)
    if article.article_path != path_str:
        Article.objects.filter(pk=article.pk).update(article_path=path_str)
        article.article_path = path_str

    return path


def delete_article_snapshot_for_article(article: Article) -> None:
    """Remove the filesystem snapshot for an article if present."""
    delete_article_snapshot(article.article_path)
