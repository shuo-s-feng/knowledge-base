from __future__ import annotations

import logging

from django.utils import timezone

from apps.core.config import get_kb_config
from apps.llm.services.factory import get_optional_llm_service
from apps.notes.models import Article, ChunkRecord, NoteFile
from apps.notes.services.atomic_splitter import distill_drafts, split_into_atomic_notes
from apps.notes.services.chunking import chunk_note
from apps.notes.services.dedupe import (
    PreparedNoteDraft,
    article_has_all_note_hashes,
    article_note_ids,
    build_ingest_result,
    find_article_by_hash,
    find_note_by_hash,
    link_article_note,
    linked_note_by_hash,
)
from apps.notes.services.article_snapshots import ensure_article_snapshot
from apps.notes.services.filesystem import generate_article_id, generate_note_id, save_note
from apps.notes.services.indexing import (
    index_note_graph,
    index_note_vectors,
    link_note_to_article_source,
)
from apps.retrieval.services.trace import QueryTrace
from apps.notes.services.content_extractor import extract_web_content
from apps.notes.services.image_extraction import extract_and_localize_images
from apps.notes.services.normalize import normalize_text

logger = logging.getLogger("apps.notes")


def _report(on_progress, pct: int, step: str) -> None:
    if on_progress:
        on_progress(pct, step)


def create_article_from_text(
    text: str,
    title: str = "",
    source_uri: str = "",
    source_type: str = "article",
    article_id: str | None = None,
    on_progress=None,
) -> dict:
    """Create or refresh an article and its canonical child notes."""
    config = get_kb_config()

    # --- Web content extraction -----------------------------------
    if source_type == "web" and source_uri:
        _report(on_progress, 1, "Extracting web content")
        text = extract_web_content(source_uri, raw_fallback=text)

    _report(on_progress, 3, "Extracting images")
    text = extract_and_localize_images(text, article_id=article_id)

    _report(on_progress, 5, "Normalizing text")
    normalized = normalize_text(
        text,
        source_uri=source_uri,
        source_type=source_type,
        title=title,
    )
    _report(on_progress, 10, "Splitting into notes...")
    llm_service = get_optional_llm_service()
    drafts = split_into_atomic_notes(
        normalized["body"],
        llm_service=llm_service,
    )
    _report(on_progress, 25, f"Split into {len(drafts)} notes")

    if llm_service is not None:
        def _distill_progress(current, total):
            pct = 25 + int((current / max(total, 1)) * 8)
            _report(on_progress, pct, f"Distilling note {current + 1}/{total}")

        drafts = distill_drafts(drafts, llm_service, on_progress=_distill_progress)
        _report(on_progress, 33, f"Distilled {len(drafts)} notes")

    prepared_drafts = _prepare_note_drafts(
        drafts,
        fallback_title=title or normalized["title"],
        source_type=source_type,
        source_uri=source_uri,
    )
    _report(on_progress, 35, "Checking for duplicates")
    note_hashes = [draft.content_hash for draft in prepared_drafts]

    article_reused = False
    if article_id:
        article = Article.objects.get(pk=article_id)
        article.title = title or normalized["title"]
        article.raw_text = text
        article.content_hash = normalized["content_hash"]
        article.language = normalized["language"]
        article.source_type = source_type
        article.source_uri = source_uri
        article.save()
    else:
        article = find_article_by_hash(normalized["content_hash"])
        if article is None:
            article = Article.objects.create(
                article_id=generate_article_id(),
                title=title or normalized["title"],
                raw_text=text,
                content_hash=normalized["content_hash"],
                language=normalized["language"],
                source_type=source_type,
                source_uri=source_uri,
            )
        else:
            article_reused = True
            if article_has_all_note_hashes(article, note_hashes):
                ensure_article_snapshot(article)
                existing_note_ids = _resolve_note_ids(article, prepared_drafts)
                return build_ingest_result(
                    article_id=article.article_id,
                    note_ids=existing_note_ids,
                    reused_note_ids=existing_note_ids,
                    deduplicated=True,
                )

    ensure_article_snapshot(article)

    if config.enable_image_understanding:
        from apps.notes.services.image_indexing import index_article_images

        _report(on_progress, 33, "Analyzing images")
        index_article_images(article.article_id, config)

    note_ids: list[str] = []
    created_note_ids: list[str] = []
    reused_note_ids: list[str] = []
    per_note_traces: list[dict] = []

    total_notes = len(prepared_drafts)
    for i, draft in enumerate(prepared_drafts):
        note_pct = 35 + int((i / max(total_notes, 1)) * 60)
        _report(on_progress, note_pct, f"Processing note {i + 1}/{total_notes}")
        note_record = linked_note_by_hash(article, draft.content_hash)
        if note_record is None:
            note_record = find_note_by_hash(draft.content_hash)
            if note_record is not None:
                link_article_note(article, note_record)
            else:
                note_record, graph_steps = _create_note_from_draft(
                    draft=draft,
                    article=article,
                    normalized=normalized,
                    source_type=source_type,
                    source_uri=source_uri,
                    config=config,
                )
                _append_unique(created_note_ids, note_record.note_id)
                if graph_steps:
                    per_note_traces.append({
                        "note_id": note_record.note_id,
                        "steps": graph_steps,
                    })

        if note_record.note_id not in created_note_ids:
            _append_unique(reused_note_ids, note_record.note_id)
            _ensure_existing_note_ready(note_record, article, config)

        _append_unique(note_ids, note_record.note_id)

    _report(on_progress, 95, "Finalizing")
    graph_trace = _aggregate_graph_trace(per_note_traces) if per_note_traces else None
    return build_ingest_result(
        article_id=article.article_id,
        note_ids=note_ids,
        created_note_ids=created_note_ids,
        reused_note_ids=reused_note_ids,
        deduplicated=article_reused or bool(reused_note_ids),
        graph_trace=graph_trace,
    )


def _create_note_from_draft(
    draft: PreparedNoteDraft,
    article: Article,
    normalized: dict,
    source_type: str,
    source_uri: str,
    config=None,
) -> tuple[NoteFile, list[dict]]:
    """Create a note, index it, and return ``(note_record, graph_trace_steps)``."""
    if config is None:
        config = get_kb_config()

    note_id = generate_note_id()

    filepath = save_note(
        note_id=note_id,
        title=draft.title or normalized["title"],
        body=draft.body,
        source_type=source_type,
        source_uri=source_uri,
        language=normalized["language"],
        tags=draft.tags,
    )

    note_record = NoteFile.objects.create(
        note_id=note_id,
        path=str(filepath),
        content_hash=draft.content_hash,
        title=draft.title or normalized["title"],
        language=normalized["language"],
        status="active",
        source_type=source_type,
        source_uri=source_uri,
        tags=draft.tags,
    )
    link_article_note(article, note_record)

    chunks = chunk_note(note_id, draft.body, title=draft.title)

    for chunk in chunks:
        ChunkRecord.objects.update_or_create(
            chunk_id=chunk.chunk_id,
            defaults={
                "note": note_record,
                "chunk_index": chunk.chunk_index,
                "content": chunk.content,
                "token_count": chunk.token_count,
                "content_hash": chunk.content_hash,
            },
        )

    index_note_vectors(note_id, note_record, chunks, config)

    trace = QueryTrace()
    graph_steps = index_note_graph(note_id, note_record, chunks, config, trace=trace)

    note_record.indexed_at = timezone.now()
    note_record.save()

    logger.info("Created note %s: %s (%d chunks)", note_id, draft.title, len(chunks))
    return note_record, graph_steps


def _prepare_note_drafts(
    drafts,
    *,
    fallback_title: str,
    source_type: str,
    source_uri: str,
) -> list[PreparedNoteDraft]:
    prepared: list[PreparedNoteDraft] = []
    for draft in drafts:
        normalized_note = normalize_text(
            draft.body,
            source_uri=source_uri,
            source_type=source_type,
            title=draft.title or fallback_title,
        )
        prepared.append(
            PreparedNoteDraft(
                title=normalized_note["title"] or fallback_title,
                body=normalized_note["body"],
                content_hash=normalized_note["content_hash"],
                tags=draft.tags,
            )
        )
    return prepared


def _resolve_note_ids(article: Article, prepared_drafts: list[PreparedNoteDraft]) -> list[str]:
    note_ids: list[str] = []
    for draft in prepared_drafts:
        note_record = linked_note_by_hash(article, draft.content_hash)
        if note_record is not None:
            _append_unique(note_ids, note_record.note_id)

    if note_ids:
        return note_ids

    return article_note_ids(article)


def _ensure_existing_note_ready(note_record: NoteFile, article: Article, config) -> None:
    if note_record.indexed_at is None:
        from apps.jobs.services.reindex_worker import run_reindex

        run_reindex(note_record.note_id)
        return

    link_note_to_article_source(note_record, article, config)


def _append_unique(values: list[str], value: str) -> None:
    if value not in values:
        values.append(value)


def _aggregate_graph_trace(per_note_traces: list[dict]) -> dict:
    """Aggregate per-note graph trace steps into an article-level summary."""
    all_entities: list[dict] = []
    all_topics: set[str] = set()
    seen_entity_keys: set[str] = set()
    total_chunks = 0
    total_entities = 0
    total_relations = 0
    total_topics = 0
    total_sources = 0
    total_graph_ms = 0

    for note_trace in per_note_traces:
        for step in note_trace.get("steps", []):
            total_graph_ms += step.get("duration_ms", 0)
            step_name = step.get("step", "")
            data = step.get("data", {})

            if step_name == "graph_upsert_chunks":
                total_chunks += data.get("chunk_count", 0)
            elif step_name == "graph_link_sources":
                total_sources += data.get("source_count", 0)
            elif step_name == "graph_entity_extraction":
                total_entities += data.get("entity_count", 0)
                total_relations += data.get("relation_count", 0)
                total_topics += data.get("topic_count", 0)
                for ent in data.get("entities", []):
                    key = f"{ent.get('name', '')}::{ent.get('type', '')}"
                    if key not in seen_entity_keys:
                        seen_entity_keys.add(key)
                        all_entities.append(ent)
                for topic in data.get("topics", []):
                    all_topics.add(topic)

    return {
        "summary": {
            "notes_indexed": len(per_note_traces),
            "chunks_indexed": total_chunks,
            "entities_extracted": total_entities,
            "relations_created": total_relations,
            "topics_linked": total_topics,
            "sources_linked": total_sources,
            "total_graph_ms": total_graph_ms,
        },
        "entities": all_entities,
        "topics": sorted(all_topics),
        "per_note": per_note_traces,
    }
