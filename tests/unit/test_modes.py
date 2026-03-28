import pytest

from apps.retrieval.modes import RetrievalMode


def test_mode_values():
    assert RetrievalMode.SEMANTIC.value == "semantic"
    assert RetrievalMode.SEMANTIC_PLUS_GRAPH.value == "semantic_plus_graph"
    assert RetrievalMode.CYPHER.value == "cypher"
    assert RetrievalMode.HYBRID.value == "hybrid"


def test_mode_from_string():
    assert RetrievalMode("semantic") == RetrievalMode.SEMANTIC
    assert RetrievalMode("semantic_plus_graph") == RetrievalMode.SEMANTIC_PLUS_GRAPH
    assert RetrievalMode("cypher") == RetrievalMode.CYPHER
    assert RetrievalMode("hybrid") == RetrievalMode.HYBRID


def test_mode_invalid_raises():
    with pytest.raises(ValueError):
        RetrievalMode("bogus")


def test_mode_is_str():
    assert isinstance(RetrievalMode.SEMANTIC, str)
    assert isinstance(RetrievalMode.CYPHER, str)
