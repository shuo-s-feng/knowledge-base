from apps.retrieval.modes import RetrievalMode
from apps.retrieval.services.planner import RetrievalPlanner


def test_planner_default_semantic():
    planner = RetrievalPlanner()
    result = planner.choose("What is GraphRAG?")
    assert result.mode == RetrievalMode.SEMANTIC


def test_planner_explicit_mode():
    planner = RetrievalPlanner()
    result = planner.choose("anything", requested_mode="cypher")
    assert result.mode == RetrievalMode.CYPHER
    assert result.method == "explicit"


def test_planner_structural_query():
    planner = RetrievalPlanner()
    result = planner.choose("Which notes supersede and replace older notes about embeddings?")
    assert result.mode in (RetrievalMode.CYPHER, RetrievalMode.SEMANTIC_PLUS_GRAPH)


def test_planner_relation_query():
    planner = RetrievalPlanner()
    result = planner.choose("How does layer 3 connect to layer 2?")
    assert result.mode == RetrievalMode.SEMANTIC_PLUS_GRAPH
    assert result.method == "heuristic"
    assert len(result.matched_keywords) > 0


def test_planner_comparison_query():
    planner = RetrievalPlanner()
    result = planner.choose("Compare the relationship between GraphRAG and Neo4j")
    assert result.mode == RetrievalMode.SEMANTIC_PLUS_GRAPH


def test_planner_broad_question():
    planner = RetrievalPlanner()
    result = planner.choose("summarize my notes")
    assert result.mode == RetrievalMode.SEMANTIC


def test_planner_like_does_not_match_link():
    """Regression: 'like' should not trigger the 'link' relation keyword."""
    planner = RetrievalPlanner()
    result = planner.choose("something completely unrelated like cooking pasta")
    assert result.mode == RetrievalMode.SEMANTIC
