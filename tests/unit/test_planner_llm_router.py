from unittest.mock import MagicMock

from apps.retrieval.modes import RetrievalMode
from apps.retrieval.services.planner import RetrievalPlanner


def _make_mock_llm(return_value=None, side_effect=None):
    mock = MagicMock()
    if side_effect:
        mock.complete_json.side_effect = side_effect
    else:
        mock.complete_json.return_value = return_value or {}
    return mock


def test_llm_router_chooses_semantic():
    llm = _make_mock_llm({"mode": "semantic", "reason": "simple lookup"})
    planner = RetrievalPlanner(llm_service=llm, use_llm_router=True)
    result = planner.choose("What is GraphRAG?")
    assert result.mode == RetrievalMode.SEMANTIC
    assert result.method == "llm"
    assert result.reason == "simple lookup"


def test_llm_router_chooses_semantic_plus_graph():
    llm = _make_mock_llm({"mode": "semantic_plus_graph", "reason": "multi-hop"})
    planner = RetrievalPlanner(llm_service=llm, use_llm_router=True)
    result = planner.choose("How do X and Y relate?")
    assert result.mode == RetrievalMode.SEMANTIC_PLUS_GRAPH


def test_llm_router_chooses_cypher():
    llm = _make_mock_llm({"mode": "cypher", "reason": "structural"})
    planner = RetrievalPlanner(llm_service=llm, use_llm_router=True)
    result = planner.choose("Which notes were superseded?")
    assert result.mode == RetrievalMode.CYPHER


def test_llm_router_falls_back_on_invalid_mode():
    llm = _make_mock_llm({"mode": "invalid_mode", "reason": "bad"})
    planner = RetrievalPlanner(llm_service=llm, use_llm_router=True)
    # Should fall back to heuristic — "summarize my notes" → semantic
    result = planner.choose("summarize my notes")
    assert result.mode == RetrievalMode.SEMANTIC


def test_llm_router_falls_back_on_exception():
    llm = _make_mock_llm(side_effect=RuntimeError("LLM down"))
    planner = RetrievalPlanner(llm_service=llm, use_llm_router=True)
    result = planner.choose("What is GraphRAG?")
    assert result.mode == RetrievalMode.SEMANTIC


def test_llm_router_falls_back_on_missing_key():
    llm = _make_mock_llm({"bad_key": "data"})
    planner = RetrievalPlanner(llm_service=llm, use_llm_router=True)
    result = planner.choose("summarize my notes")
    assert result.mode == RetrievalMode.SEMANTIC


def test_llm_router_disabled_by_default():
    llm = _make_mock_llm({"mode": "cypher", "reason": "test"})
    planner = RetrievalPlanner(llm_service=llm, use_llm_router=False)
    result = planner.choose("summarize my notes")
    llm.complete_json.assert_not_called()
    assert result.mode == RetrievalMode.SEMANTIC


def test_llm_router_skipped_when_no_llm():
    planner = RetrievalPlanner(llm_service=None, use_llm_router=True)
    result = planner.choose("summarize my notes")
    assert result.mode == RetrievalMode.SEMANTIC
