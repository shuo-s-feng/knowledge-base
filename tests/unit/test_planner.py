from apps.retrieval.services.planner import RetrievalPlanner


def test_planner_default_semantic():
    planner = RetrievalPlanner()
    assert planner.choose("What is GraphRAG?") == "semantic"


def test_planner_explicit_mode():
    planner = RetrievalPlanner()
    assert planner.choose("anything", requested_mode="cypher") == "cypher"


def test_planner_structural_query():
    planner = RetrievalPlanner()
    result = planner.choose("Which notes supersede and replace older notes about embeddings?")
    assert result in ("cypher", "semantic_plus_graph")


def test_planner_relation_query():
    planner = RetrievalPlanner()
    result = planner.choose("How does layer 3 connect to layer 2?")
    assert result == "semantic_plus_graph"


def test_planner_comparison_query():
    planner = RetrievalPlanner()
    result = planner.choose("Compare the relationship between GraphRAG and Neo4j")
    assert result == "semantic_plus_graph"


def test_planner_broad_question():
    planner = RetrievalPlanner()
    result = planner.choose("summarize my notes")
    assert result == "semantic"
