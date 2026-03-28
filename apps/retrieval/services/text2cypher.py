from __future__ import annotations

import logging

from apps.retrieval.modes import RetrievalMode
from apps.retrieval.services.semantic import RetrievalContext

logger = logging.getLogger("apps.retrieval")


class Text2CypherRetriever:
    """Stub for Text2Cypher retrieval — disabled by default in MVP."""

    def __init__(self, neo4j_adapter=None, llm_service=None):
        self._neo4j = neo4j_adapter
        self._llm = llm_service

    def search(self, query: str, top_k: int = 8) -> RetrievalContext:
        logger.warning("Text2Cypher is not yet implemented. Returning empty context.")
        return RetrievalContext(mode=RetrievalMode.CYPHER)
