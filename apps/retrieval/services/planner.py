from __future__ import annotations

import logging
import re

logger = logging.getLogger("apps.retrieval")

# Keywords that suggest structural/graph queries
_STRUCTURAL_WORDS = {
    "supersede", "supersedes", "superseded", "replace", "replaced",
    "contradict", "contradicts", "contradiction",
    "depends", "dependency", "part of", "related to",
    "which notes", "how many notes", "list all", "show all",
}

_RELATION_WORDS = {
    "connect", "connects", "connection", "relationship",
    "relate", "relates", "between", "compare",
    "link", "linked", "links",
}


class RetrievalPlanner:
    """Heuristic query router for retrieval mode selection."""

    def __init__(self, llm_service=None):
        self._llm = llm_service

    def choose(self, query: str, requested_mode: str = "auto") -> str:
        """Choose the retrieval strategy for a query.

        Returns one of: semantic, semantic_plus_graph, cypher, hybrid.
        """
        if requested_mode != "auto":
            return requested_mode

        q_lower = query.lower()

        # Check for structural language -> cypher
        structural_score = sum(1 for w in _STRUCTURAL_WORDS if w in q_lower)
        if structural_score >= 2:
            return "cypher"

        # Check for relation-heavy language -> semantic_plus_graph
        relation_score = sum(1 for w in _RELATION_WORDS if w in q_lower)
        if relation_score >= 1 or structural_score >= 1:
            return "semantic_plus_graph"

        # Check for question complexity (multiple concepts)
        # Simple heuristic: count quoted terms or named entities (capitalized words)
        caps = re.findall(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b", query)
        if len(caps) >= 3:
            return "semantic_plus_graph"

        # Default to semantic
        return "semantic"
