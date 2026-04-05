from __future__ import annotations

import logging

from apps.core.config import get_kb_config
from apps.llm.services.factory import get_optional_llm_service

logger = logging.getLogger("apps.retrieval")


def build_query_service():
    """Build a QueryService with available backends."""
    from apps.retrieval.services.local_search import LocalKeywordRetriever
    from apps.retrieval.services.planner import RetrievalPlanner
    from apps.retrieval.services.query_service import QueryService

    config = get_kb_config()
    fallback = LocalKeywordRetriever()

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
    except Exception as exc:
        logger.warning("Could not build semantic retriever: %s", exc)

    if config.enable_image_understanding and semantic is not None:
        try:
            from apps.llm.services.image_embedding import ImageEmbeddingService
            from apps.retrieval.services.semantic import ImageAwareRetriever

            image_embedder = ImageEmbeddingService(config)
            semantic = ImageAwareRetriever(semantic, qdrant, image_embedder)
        except Exception as exc:
            logger.warning("Could not build image-aware retriever: %s", exc)

    graph_expander = None
    try:
        from apps.graph.services.neo4j_client import Neo4jAdapter
        from apps.retrieval.services.graph_expand import GraphExpander

        neo4j = Neo4jAdapter(config)
        graph_expander = GraphExpander(neo4j)
    except Exception as exc:
        logger.warning("Could not build graph expander: %s", exc)

    composer = None
    llm = get_optional_llm_service()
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
