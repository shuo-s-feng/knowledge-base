from __future__ import annotations

import json
import logging
import re

from apps.retrieval.modes import RetrievalMode

logger = logging.getLogger("apps.retrieval")

# Keywords that suggest structural/graph queries
_STRUCTURAL_PHRASES = [
    "supersede", "supersedes", "superseded", "replace", "replaced",
    "contradict", "contradicts", "contradiction",
    "depends", "dependency", "part of", "related to",
    "which notes", "how many notes", "list all", "show all",
]

_RELATION_PHRASES = [
    "connect", "connects", "connection", "relationship",
    "relate", "relates", "between", "compare",
    "link", "linked", "links",
]

# Pre-compiled word-boundary patterns for each phrase
_STRUCTURAL_PATTERNS = [re.compile(r"\b" + re.escape(w) + r"\b") for w in _STRUCTURAL_PHRASES]
_RELATION_PATTERNS = [re.compile(r"\b" + re.escape(w) + r"\b") for w in _RELATION_PHRASES]

_LLM_ROUTER_PROMPT = """\
You are a retrieval-mode router for a knowledge base. Given a user query, choose \
the best retrieval strategy.

Modes:
- semantic: simple factual lookup, single-concept questions
- semantic_plus_graph: multi-hop reasoning, questions spanning multiple entities or relationships
- cypher: structural queries about notes themselves (counts, supersession, dependencies)

Respond with JSON: {{"mode": "<mode>", "reason": "<one sentence>"}}

Query: {query}"""


class RetrievalPlanner:
    """Heuristic query router for retrieval mode selection.

    When ``use_llm_router`` is True and an LLM service is available, the
    planner will ask the LLM to classify the query.  Otherwise it falls
    back to keyword heuristics.
    """

    def __init__(self, llm_service=None, *, use_llm_router: bool = False):
        self._llm = llm_service
        self._use_llm_router = use_llm_router

    def choose(self, query: str, requested_mode: str = "auto") -> RetrievalMode:
        """Choose the retrieval strategy for a query."""
        if requested_mode != "auto":
            return RetrievalMode(requested_mode)

        if self._use_llm_router and self._llm is not None:
            result = self._llm_choose(query)
            if result is not None:
                return result
            logger.info("LLM router failed, falling back to heuristics")

        return self._heuristic_choose(query)

    # ------------------------------------------------------------------
    # LLM-based routing
    # ------------------------------------------------------------------

    def _llm_choose(self, query: str) -> RetrievalMode | None:
        """Ask the LLM to pick a retrieval mode. Returns None on failure."""
        try:
            messages = [
                {"role": "user", "content": _LLM_ROUTER_PROMPT.format(query=query)},
            ]
            raw = self._llm.complete_json(messages)
            mode_str = raw.get("mode", "").strip()
            mode = RetrievalMode(mode_str)
            logger.info("LLM router chose %s — %s", mode.value, raw.get("reason", ""))
            return mode
        except (ValueError, KeyError, json.JSONDecodeError) as e:
            logger.warning("LLM router returned invalid mode: %s", e)
            return None
        except Exception as e:
            logger.warning("LLM router call failed: %s", e)
            return None

    # ------------------------------------------------------------------
    # Heuristic routing (original logic)
    # ------------------------------------------------------------------

    def _heuristic_choose(self, query: str) -> RetrievalMode:
        q_lower = query.lower()

        # Check for structural language -> cypher
        structural_score = sum(1 for p in _STRUCTURAL_PATTERNS if p.search(q_lower))
        if structural_score >= 2:
            return RetrievalMode.CYPHER

        # Check for relation-heavy language -> semantic_plus_graph
        relation_score = sum(1 for p in _RELATION_PATTERNS if p.search(q_lower))
        if relation_score >= 1 or structural_score >= 1:
            return RetrievalMode.SEMANTIC_PLUS_GRAPH

        # Check for question complexity (multiple concepts)
        caps = re.findall(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b", query)
        if len(caps) >= 3:
            return RetrievalMode.SEMANTIC_PLUS_GRAPH

        return RetrievalMode.SEMANTIC
