from __future__ import annotations

from apps.retrieval.modes import RetrievalMode
from apps.retrieval.services.semantic import RetrievalContext


class HybridRetriever:
    """Combines semantic and graph-expanded retrieval results."""

    def __init__(self, semantic_retriever, graph_expander):
        self._semantic = semantic_retriever
        self._graph_expander = graph_expander

    def search(self, query: str, top_k: int = 8) -> RetrievalContext:
        """Run semantic search then expand with graph."""
        seed = self._semantic.search(query, top_k=top_k)
        result = self._graph_expander.expand(query, seed)
        result.context.mode = RetrievalMode.HYBRID
        return result.context
