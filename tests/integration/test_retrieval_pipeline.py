"""Integration tests for the retrieval pipeline with real components."""

import pytest

from apps.retrieval.modes import RetrievalMode
from apps.retrieval.services.local_search import LocalKeywordRetriever
from apps.retrieval.services.planner import RetrievalPlanner
from apps.retrieval.services.query_service import QueryService


@pytest.mark.django_db
def test_semantic_fallback_to_local_keyword(seeded_notes):
    """QueryService with no semantic retriever falls back to LocalKeywordRetriever."""
    fallback = LocalKeywordRetriever()
    service = QueryService(
        semantic_retriever=None,
        graph_expander=None,
        planner=RetrievalPlanner(),
        composer=None,
        fallback_retriever=fallback,
    )

    response = service.answer_query(query="GraphRAG", mode="semantic")

    assert response.mode_used == "semantic"
    assert len(response.supporting_notes) >= 1
    note_ids = [n["note_id"] for n in response.supporting_notes]
    assert "note-graphrag-demo" in note_ids


@pytest.mark.django_db
def test_planner_routes_relation_query(seeded_notes):
    """Heuristic planner routes a query with 'connection' to semantic_plus_graph."""
    planner = RetrievalPlanner()
    fallback = LocalKeywordRetriever()
    service = QueryService(
        semantic_retriever=None,
        graph_expander=None,
        planner=planner,
        composer=None,
        fallback_retriever=fallback,
    )

    response = service.answer_query(
        query="What is the connection between Qdrant and Neo4j?",
        mode="auto",
    )

    assert response.mode_used == RetrievalMode.SEMANTIC_PLUS_GRAPH.value
