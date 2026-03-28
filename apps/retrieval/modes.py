from __future__ import annotations

from enum import Enum


class RetrievalMode(str, Enum):
    """Retrieval strategies available in the query pipeline."""

    SEMANTIC = "semantic"
    SEMANTIC_PLUS_GRAPH = "semantic_plus_graph"
    CYPHER = "cypher"
    HYBRID = "hybrid"
