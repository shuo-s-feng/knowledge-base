from __future__ import annotations

import logging

from apps.core.config import get_kb_config
from apps.llm.services.factory import get_optional_llm_service
from apps.notes.models import ChunkRecord
from apps.retrieval.services.trace import QueryTrace

logger = logging.getLogger("apps.notes")


def index_note_vectors(note_id, note_record, chunks, config=None):
    """Embed chunks and upsert them to Qdrant."""
    if config is None:
        config = get_kb_config()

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

        for chunk in chunks:
            ChunkRecord.objects.filter(chunk_id=chunk.chunk_id).update(
                embedding_model=config.embedding_model,
                embedding_dim=embedder.embedding_dim,
            )
    except Exception as exc:
        logger.warning("Vector indexing failed (non-fatal): %s", exc)


def index_note_graph(note_id, note_record, chunks, config=None, trace=None):
    """Write note, chunks, and entity links to Neo4j.

    Args:
        trace: Optional ``QueryTrace`` instance for capturing graph-build
            step timing and metadata.  When provided, each sub-operation is
            recorded so callers can inspect what was written.

    Returns:
        A list of trace step dicts (via ``trace.to_list()``) when *trace* is
        supplied, otherwise an empty list.
    """
    if config is None:
        config = get_kb_config()
    if trace is None:
        trace = QueryTrace()

    try:
        from apps.graph.services.neo4j_client import Neo4jAdapter
        from apps.graph.services.schema import ensure_schema
        from apps.graph.services.writer import link_note_source, upsert_note
        from apps.graph.services.writer import upsert_chunks as graph_upsert_chunks

        adapter = Neo4jAdapter(config)
        if not adapter.health():
            logger.info(
                "Skipping graph indexing because Neo4j is unavailable at %s",
                config.neo4j_uri,
            )
            with trace.step("graph_skipped") as data:
                data["reason"] = "neo4j_unavailable"
                data["neo4j_uri"] = config.neo4j_uri
            return trace.to_list()

        ensure_schema(adapter)

        with trace.step("graph_upsert_note") as data:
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
            data["note_id"] = note_id
            data["title"] = note_record.title

        chunk_dicts = [
            {
                "chunk_id": c.chunk_id,
                "chunk_index": c.chunk_index,
                "content": c.content,
                "token_count": c.token_count,
            }
            for c in chunks
        ]
        with trace.step("graph_upsert_chunks") as data:
            graph_upsert_chunks(adapter, note_id, chunk_dicts)
            data["chunk_count"] = len(chunk_dicts)
            data["chunk_ids"] = [c["chunk_id"] for c in chunk_dicts]

        with trace.step("graph_link_sources") as data:
            source_ids = []
            for article in note_record.articles.order_by("article_notes__created_at", "article_id"):
                link_note_source(adapter, note_id, {
                    "source_id": article.article_id,
                    "uri": article.source_uri,
                    "source_type": article.source_type,
                    "title": article.title,
                })
                source_ids.append(article.article_id)
            data["source_count"] = len(source_ids)
            data["source_ids"] = source_ids

        _extract_and_index_entities(adapter, note_id, chunks, trace=trace)

        adapter.close()
    except Exception as exc:
        logger.warning("Graph indexing failed (non-fatal): %s", exc)

    return trace.to_list()


def link_note_to_article_source(note_record, article, config=None) -> None:
    if config is None:
        config = get_kb_config()

    try:
        from apps.graph.services.neo4j_client import Neo4jAdapter
        from apps.graph.services.writer import link_note_source

        adapter = Neo4jAdapter(config)
        if not adapter.health():
            return

        link_note_source(adapter, note_record.note_id, {
            "source_id": article.article_id,
            "uri": article.source_uri,
            "source_type": article.source_type,
            "title": article.title,
        })
        adapter.close()
    except Exception as exc:
        logger.warning(
            "Failed to link note %s to source article %s: %s",
            note_record.note_id,
            article.article_id,
            exc,
        )


def _extract_and_index_entities(adapter, note_id, chunks, *, trace=None):
    """Extract entities from chunks using an optional LLM."""
    llm = get_optional_llm_service()
    if llm is None:
        if trace is not None:
            with trace.step("graph_entity_extraction") as data:
                data["skipped"] = True
                data["reason"] = "llm_unavailable"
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

        all_topics: set[str] = set()
        all_entities: list[dict] = []
        all_relations: list[dict] = []
        total_entity_count = 0
        total_relation_count = 0

        with (trace.step("graph_entity_extraction") if trace else _noop_step()) as data:
            for chunk in chunks:
                messages = [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": chunk.content},
                ]

                result = llm.complete_json(messages)

                entity_ids = []
                for ent in result.get("entities", []):
                    entity_id = resolve_entity_id(ent["name"], ent.get("entity_type", "concept"))
                    upsert_entity(adapter, {
                        "entity_id": entity_id,
                        "name": ent["name"],
                        "canonical_name": canonical_name(ent["name"]),
                        "entity_type": ent.get("entity_type", "concept"),
                        "description": ent.get("description", ""),
                        "language": "en",
                    })
                    entity_ids.append(entity_id)
                    all_topics.add(ent["name"])
                    all_entities.append({
                        "name": ent["name"],
                        "type": ent.get("entity_type", "concept"),
                    })
                    total_entity_count += 1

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
                    all_relations.append({
                        "source": rel["source"],
                        "target": rel["target"],
                        "type": rel.get("relation_type", "RELATED_TO"),
                    })
                    total_relation_count += 1

            topic_list = list(all_topics)[:10]
            if all_topics:
                link_note_topics(adapter, note_id, topic_list)

            data["entity_count"] = total_entity_count
            data["relation_count"] = total_relation_count
            data["topic_count"] = len(topic_list)
            data["chunks_processed"] = len(chunks)
            data["entities"] = all_entities
            data["relations"] = all_relations
            data["topics"] = topic_list
    except Exception as exc:
        logger.warning("Entity extraction failed (non-fatal): %s", exc)


def _noop_step():
    """Return a no-op context manager matching the ``trace.step()`` interface."""
    from contextlib import contextmanager

    @contextmanager
    def _ctx():
        data: dict = {}
        yield data

    return _ctx()
