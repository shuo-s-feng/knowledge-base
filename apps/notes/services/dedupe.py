from __future__ import annotations

from dataclasses import dataclass

from apps.notes.models import Article, ArticleNote, NoteFile
from apps.notes.services.normalize import normalize_text


@dataclass(frozen=True)
class PreparedNoteDraft:
    title: str
    body: str
    content_hash: str
    tags: list[str]


def find_article_by_hash(
    content_hash: str,
    *,
    exclude_article_id: str | None = None,
) -> Article | None:
    queryset = Article.objects.filter(content_hash=content_hash).order_by(
        "created_at",
        "article_id",
    )
    if exclude_article_id:
        queryset = queryset.exclude(article_id=exclude_article_id)
    return queryset.first()


def find_note_by_hash(content_hash: str, *, exclude_note_id: str | None = None) -> NoteFile | None:
    queryset = NoteFile.objects.filter(content_hash=content_hash).order_by("created_at", "note_id")
    if exclude_note_id:
        queryset = queryset.exclude(note_id=exclude_note_id)
    return queryset.first()


def link_article_note(article: Article, note: NoteFile) -> tuple[ArticleNote, bool]:
    return ArticleNote.objects.get_or_create(article=article, note=note)


def linked_note_by_hash(article: Article, content_hash: str) -> NoteFile | None:
    return (
        article.notes.filter(content_hash=content_hash)
        .order_by("article_notes__created_at", "note_id")
        .first()
    )


def article_note_ids(article: Article) -> list[str]:
    return list(
        article.notes.order_by("article_notes__created_at", "note_id").values_list(
            "note_id",
            flat=True,
        )
    )


def article_has_all_note_hashes(article: Article, note_hashes: list[str]) -> bool:
    if not note_hashes:
        return False

    linked_hashes = set(article.notes.values_list("content_hash", flat=True))
    return all(content_hash in linked_hashes for content_hash in note_hashes)


def build_ingest_result(
    *,
    article_id: str,
    note_ids: list[str],
    created_note_ids: list[str] | None = None,
    reused_note_ids: list[str] | None = None,
    deduplicated: bool = False,
    conflict: dict | None = None,
    graph_trace: dict | None = None,
) -> dict:
    result = {
        "article_id": article_id,
        "note_ids": note_ids,
        "created_note_ids": created_note_ids or [],
        "reused_note_ids": reused_note_ids or [],
        "deduplicated": deduplicated,
        "conflict": conflict,
    }
    if graph_trace is not None:
        result["graph_trace"] = graph_trace
    return result


def normalized_article_lookup(
    text: str,
    *,
    title: str = "",
    source_uri: str = "",
    source_type: str = "article",
) -> tuple[dict, Article | None]:
    normalized = normalize_text(
        text,
        source_uri=source_uri,
        source_type=source_type,
        title=title,
    )
    return normalized, find_article_by_hash(normalized["content_hash"])
