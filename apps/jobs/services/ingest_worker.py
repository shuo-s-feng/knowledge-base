from __future__ import annotations

import logging

from django.utils import timezone

from apps.core.config import get_kb_config
from apps.jobs.models import IngestionJob
from apps.notes.models import Article, ChunkRecord, NoteFile
from apps.notes.services.atomic_splitter import NoteDraft, split_into_atomic_notes
from apps.notes.services.chunking import chunk_note
from apps.notes.services.filesystem import (
    compute_content_hash,
    generate_article_id,
    generate_note_id,
    save_note,
)
from apps.notes.services.normalize import normalize_text

logger = logging.getLogger("apps.jobs")


def run_ingest_job(job_id: str) -> None:
    """Execute an ingestion job synchronously."""
    job = IngestionJob.objects.get(pk=job_id)
    job.status = "running"
    job.started_at = timezone.now()
    job.save()

    try:
        payload = job.payload_json
        text = payload["text"]
        title = payload.get("title", "")
        source_uri = payload.get("source_uri", "")
        source_type = payload.get("source_type", "article")

        article_id = payload.get("article_id")

        ingest_raw_text(
            text=text,
            title=title,
            source_uri=source_uri,
            source_type=source_type,
            article_id=article_id,
        )

        job.status = "completed"
        job.finished_at = timezone.now()
        job.save()
    except Exception as e:
        logger.error("Ingest job %s failed: %s", job_id, e, exc_info=True)
        job.status = "failed"
        job.error = str(e)
        job.finished_at = timezone.now()
        job.save()
        raise


def ingest_raw_text(
    text: str,
    title: str = "",
    source_uri: str = "",
    source_type: str = "article",
    article_id: str | None = None,
) -> dict:
    """Full ingestion pipeline: normalize -> split -> chunk -> embed -> index.

    Returns {"article_id": str, "note_ids": list[str]}.
    """
    config = get_kb_config()

    # Stage B: Normalize
    normalized = normalize_text(
        text, source_uri=source_uri, source_type=source_type, title=title,
    )

    resolved_title = title or normalized["title"]

    # Create or fetch Article record
    if article_id:
        article = Article.objects.get(pk=article_id)
    else:
        article_id = generate_article_id()
        article = Article.objects.create(
            article_id=article_id,
            title=resolved_title,
            raw_text=text,
            content_hash=compute_content_hash(text),
            language=normalized["language"],
            source_type=source_type,
            source_uri=source_uri,
        )

    # Stage C: Atomic note split (falls back to single note without LLM)
    llm_service = _get_llm_service_optional()
    drafts = split_into_atomic_notes(normalized["body"], llm_service=llm_service)

    note_ids = []
    for draft in drafts:
        note_id = _create_note_from_draft(
            draft=draft,
            article=article,
            normalized=normalized,
            source_type=source_type,
            source_uri=source_uri,
            config=config,
        )
        note_ids.append(note_id)

    return {"article_id": article_id, "note_ids": note_ids}


def _create_note_from_draft(
    draft: NoteDraft,
    article: Article,
    normalized: dict,
    source_type: str,
    source_uri: str,
    config=None,
) -> str:
    """Create a single note from a draft: save file, DB record, chunk, index.

    Returns the note_id.
    """
    if config is None:
        config = get_kb_config()

    note_id = generate_note_id()

    # Save canonical Markdown
    filepath = save_note(
        note_id=note_id,
        title=draft.title or normalized["title"],
        body=draft.body,
        source_type=source_type,
        source_uri=source_uri,
        language=normalized["language"],
        tags=draft.tags,
    )

    content_hash = compute_content_hash(draft.body)

    # Register in Django ORM
    note_record = NoteFile.objects.update_or_create(
        note_id=note_id,
        defaults={
            "path": str(filepath),
            "content_hash": content_hash,
            "title": draft.title or normalized["title"],
            "language": normalized["language"],
            "status": "active",
            "source_type": source_type,
            "source_uri": source_uri,
            "tags": draft.tags,
            "article": article,
        },
    )[0]

    # Chunk
    chunks = chunk_note(note_id, draft.body, title=draft.title)

    # Save chunk records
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

    # Embed + write to Qdrant
    _index_vectors(note_id, note_record, chunks, config)

    # Graph extraction + write to Neo4j
    _index_graph(note_id, note_record, chunks, config)

    # Mark indexed
    note_record.indexed_at = timezone.now()
    note_record.save()

    logger.info("Ingested note %s: %s (%d chunks)", note_id, draft.title, len(chunks))
    return note_id


def _index_vectors(note_id, note_record, chunks, config):
    """Embed chunks and upsert to Qdrant."""
    try:
        from apps.vector.services.collections import ensure_note_chunks_collection
        from apps.vector.services.qdrant_client import QdrantAdapter
        from apps.vector.services.writer import upsert_chunks

        adapter = QdrantAdapter(config)
        if not adapter.health():
            logger.info(
                "Skipping vector indexing because Qdrant is unavailable at %s",
                config.qdrant_url,
            )
            return

        from apps.llm.services.gpt_oss import LocalEmbeddingService

        embedder = LocalEmbeddingService(config)
        texts = [c.content for c in chunks]
        embeddings = embedder.embed(texts)
        ensure_note_chunks_collection(adapter, embedder.embedding_dim)

        chunk_dicts = [
            {
                "chunk_id": c.chunk_id,
                "chunk_index": c.chunk_index,
                "content": c.content,
                "token_count": c.token_count,
            }
            for c in chunks
        ]

        upsert_chunks(
            adapter,
            note_id,
            chunk_dicts,
            embeddings,
            note_metadata={
                "title": note_record.title,
                "path": note_record.path,
                "tags": note_record.tags,
                "language": note_record.language,
                "status": note_record.status,
                "source_type": note_record.source_type,
                "updated_at": note_record.updated_at.isoformat() if note_record.updated_at else "",
            },
        )

        # Update chunk records with embedding info
        for c in chunks:
            ChunkRecord.objects.filter(chunk_id=c.chunk_id).update(
                embedding_model=config.embedding_model,
                embedding_dim=embedder.embedding_dim,
            )
    except Exception as e:
        logger.warning("Vector indexing failed (non-fatal): %s", e)


def _index_graph(note_id, note_record, chunks, config):
    """Write note and chunks to Neo4j graph."""
    try:
        from apps.graph.services.neo4j_client import Neo4jAdapter
        from apps.graph.services.schema import ensure_schema
        from apps.graph.services.writer import link_note_source
        from apps.graph.services.writer import upsert_chunks as graph_upsert_chunks
        from apps.graph.services.writer import upsert_note

        adapter = Neo4jAdapter(config)
        if not adapter.health():
            logger.info(
                "Skipping graph indexing because Neo4j is unavailable at %s",
                config.neo4j_uri,
            )
            return

        ensure_schema(adapter)

        upsert_note(adapter, {
            "note_id": note_id,
            "title": note_record.title,
            "path": note_record.path,
            "status": note_record.status,
            "language": note_record.language,
            "created_at": note_record.created_at.isoformat() if note_record.created_at else "",
            "updated_at": note_record.updated_at.isoformat() if note_record.updated_at else "",
            "source_type": note_record.source_type,
            "source_uri": note_record.source_uri,
        })

        chunk_dicts = [
            {
                "chunk_id": c.chunk_id,
                "chunk_index": c.chunk_index,
                "content": c.content,
                "token_count": c.token_count,
            }
            for c in chunks
        ]
        graph_upsert_chunks(adapter, note_id, chunk_dicts)

        # Link note to its source article in the graph
        if note_record.article_id:
            link_note_source(adapter, note_id, {
                "source_id": note_record.article_id,
                "uri": note_record.source_uri,
                "source_type": note_record.source_type,
                "title": note_record.article.title if note_record.article else "",
            })

        _extract_and_index_entities(adapter, note_id, chunks, config)

        adapter.close()
    except Exception as e:
        logger.warning("Graph indexing failed (non-fatal): %s", e)


def _extract_and_index_entities(adapter, note_id, chunks, config):
    """Extract entities from chunks using LLM and index them in Neo4j."""
    llm = _get_llm_service_optional()
    if llm is None:
        return

    try:
        from pathlib import Path

        from apps.graph.services.resolver import canonical_name, resolve_entity_id
        from apps.graph.services.writer import (
            link_chunk_mentions,
            link_entity_relation,
            link_note_topics,
            upsert_entity,
        )

        prompt_path = (
            Path(__file__).resolve().parent.parent.parent
            / "llm" / "prompts" / "extract_entities.md"
        )
        system_prompt = prompt_path.read_text(encoding="utf-8")

        all_topics = set()

        for chunk in chunks:
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": chunk.content},
            ]

            result = llm.complete_json(messages)

            entity_ids = []
            for ent in result.get("entities", []):
                eid = resolve_entity_id(ent["name"], ent.get("entity_type", "concept"))
                upsert_entity(adapter, {
                    "entity_id": eid,
                    "name": ent["name"],
                    "canonical_name": canonical_name(ent["name"]),
                    "entity_type": ent.get("entity_type", "concept"),
                    "description": ent.get("description", ""),
                    "language": "en",
                })
                entity_ids.append(eid)
                all_topics.add(ent["name"])

            if entity_ids:
                link_chunk_mentions(adapter, chunk.chunk_id, entity_ids)

            for rel in result.get("relations", []):
                src_id = resolve_entity_id(rel["source"], "concept")
                tgt_id = resolve_entity_id(rel["target"], "concept")
                link_entity_relation(
                    adapter,
                    src_id,
                    tgt_id,
                    rel.get("relation_type", "RELATED_TO"),
                )

        if all_topics:
            link_note_topics(adapter, note_id, list(all_topics)[:10])

    except Exception as e:
        logger.warning("Entity extraction failed (non-fatal): %s", e)


def _get_llm_service_optional():
    """Try to create an LLM service, return None if unavailable."""
    try:
        from apps.llm.services.gpt_oss import GptOssLLMService

        config = get_kb_config()
        service = GptOssLLMService(config)
        return service if service.health() else None
    except Exception:
        return None


def build_query_service():
    """Build a QueryService with available backends."""
    from apps.core.config import get_kb_config
    from apps.retrieval.services.local_search import LocalKeywordRetriever
    from apps.retrieval.services.planner import RetrievalPlanner
    from apps.retrieval.services.query_service import QueryService

    config = get_kb_config()
    fallback = LocalKeywordRetriever()

    # Semantic retriever
    semantic = None
    try:
        from apps.vector.services.qdrant_client import QdrantAdapter

        qdrant = QdrantAdapter(config)
        if qdrant.health():
            from apps.llm.services.gpt_oss import LocalEmbeddingService
            from apps.retrieval.services.semantic import SemanticRetriever

            embedder = LocalEmbeddingService(config)
            semantic = SemanticRetriever(qdrant, embedder)
        else:
            logger.info(
                "Using local keyword retriever because Qdrant is unavailable at %s",
                config.qdrant_url,
            )
    except Exception as e:
        logger.warning("Could not build semantic retriever: %s", e)

    # Graph expander
    graph_expander = None
    try:
        from apps.graph.services.neo4j_client import Neo4jAdapter
        from apps.retrieval.services.graph_expand import GraphExpander

        neo4j = Neo4jAdapter(config)
        graph_expander = GraphExpander(neo4j)
    except Exception as e:
        logger.warning("Could not build graph expander: %s", e)

    # Composer
    composer = None
    llm = _get_llm_service_optional()
    if llm:
        from apps.retrieval.services.composer import AnswerComposer

        composer = AnswerComposer(llm)

    planner = RetrievalPlanner(llm_service=llm, use_llm_router=config.enable_llm_router)

    return QueryService(
        semantic_retriever=semantic,
        graph_expander=graph_expander,
        planner=planner,
        composer=composer,
        fallback_retriever=fallback,
    )
