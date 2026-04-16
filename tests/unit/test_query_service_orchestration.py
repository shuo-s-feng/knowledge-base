from unittest.mock import MagicMock, patch

import pytest

from apps.retrieval.modes import RetrievalMode
from apps.retrieval.services.graph_expand import ExpansionResult
from apps.retrieval.services.planner import RoutingResult
from apps.retrieval.services.query_service import QueryService, _fallback_compose
from apps.retrieval.services.semantic import NoteReference, RetrievalContext
from apps.vector.services.search import SearchResult


def _make_chunk(note_id="n1", chunk_id="n1_c0", text="chunk text"):
    return SearchResult(
        chunk_id=chunk_id, note_id=note_id, score=0.9, text=text,
        payload={"title": "Test Note", "path": "/test"},
    )


def _make_context(chunks=None, note_refs=None):
    chunks = chunks or [_make_chunk()]
    note_refs = note_refs or [
        NoteReference(note_id="n1", title="Test Note", path="/test", score=0.9)
    ]
    return RetrievalContext(chunks=chunks, note_refs=note_refs)


def test_auto_mode_uses_planner():
    planner = MagicMock()
    planner.choose.return_value = RoutingResult(mode=RetrievalMode.SEMANTIC)
    retriever = MagicMock()
    retriever.search.return_value = _make_context()

    svc = QueryService(planner=planner, fallback_retriever=retriever)
    svc.answer_query("test query", mode="auto")

    planner.choose.assert_called_once_with("test query", requested_mode="auto")


def test_explicit_mode_bypasses_planner():
    planner = MagicMock()
    retriever = MagicMock()
    retriever.search.return_value = _make_context()

    svc = QueryService(planner=planner, fallback_retriever=retriever)
    svc.answer_query("test query", mode="semantic")

    planner.choose.assert_not_called()


def test_semantic_plus_graph_calls_expander():
    planner = MagicMock()
    planner.choose.return_value = RoutingResult(mode=RetrievalMode.SEMANTIC_PLUS_GRAPH)
    retriever = MagicMock()
    seed = _make_context()
    retriever.search.return_value = seed
    expander = MagicMock()
    expander.expand.return_value = ExpansionResult(context=seed)

    svc = QueryService(
        planner=planner, fallback_retriever=retriever, graph_expander=expander,
    )
    svc.answer_query("test query")

    expander.expand.assert_called_once()


def test_graph_expand_failure_returns_seed():
    planner = MagicMock()
    planner.choose.return_value = RoutingResult(mode=RetrievalMode.SEMANTIC_PLUS_GRAPH)
    retriever = MagicMock()
    retriever.search.return_value = _make_context()
    expander = MagicMock()
    expander.expand.side_effect = RuntimeError("Neo4j down")

    svc = QueryService(
        planner=planner, fallback_retriever=retriever, graph_expander=expander,
    )
    response = svc.answer_query("test query")

    assert response.answer  # Got a result despite expansion failure


def test_with_composer():
    retriever = MagicMock()
    retriever.search.return_value = _make_context()
    composer = MagicMock()
    composer.compose.return_value = {
        "summary": "LLM summary", "answer": "LLM answer", "conflicts": [],
    }

    svc = QueryService(fallback_retriever=retriever, composer=composer)
    response = svc.answer_query("test", mode="semantic")

    assert response.summary == "LLM summary"
    assert response.answer == "LLM answer"


def test_without_composer_uses_fallback():
    retriever = MagicMock()
    retriever.search.return_value = _make_context()

    svc = QueryService(fallback_retriever=retriever, composer=None)
    response = svc.answer_query("test", mode="semantic")

    assert "chunk text" in response.answer
    assert "[n1]" in response.answer


@pytest.mark.django_db
def test_logs_query():
    from apps.jobs.models import QueryLog

    retriever = MagicMock()
    retriever.search.return_value = _make_context()

    svc = QueryService(fallback_retriever=retriever)
    response = svc.answer_query("test", mode="semantic")

    assert QueryLog.objects.filter(query_text="test").exists()
    assert response.query_id


def test_fallback_compose_no_chunks():
    ctx = RetrievalContext()
    result = _fallback_compose("q", ctx)
    assert result["summary"] == "No relevant information found."


def test_fallback_compose_formats_notes():
    ctx = _make_context()
    result = _fallback_compose("q", ctx)
    assert "[n1]" in result["answer"]
    assert "1 relevant notes" in result["summary"]


# --- Diagnostics tests ---


def _get_trace_step(response, step_name):
    for step in response.trace_steps:
        if step["step"] == step_name:
            return step["data"]
    return None


def test_search_meta_semantic_success():
    """When semantic retriever works, trace records retriever_used='semantic'."""
    retriever = MagicMock()
    retriever.search.return_value = _make_context()

    svc = QueryService(semantic_retriever=retriever)
    response = svc.answer_query("test", mode="semantic")

    data = _get_trace_step(response, "semantic_search")
    assert data["retriever_used"] == "semantic"
    assert data["semantic_available"] is True
    assert "fallback_reason" not in data


def test_search_meta_fallback_on_error():
    """When semantic raises, trace records keyword_fallback with reason."""
    semantic = MagicMock()
    semantic.search.side_effect = RuntimeError("connection refused")
    fallback = MagicMock()
    fallback.search.return_value = _make_context()

    svc = QueryService(semantic_retriever=semantic, fallback_retriever=fallback)
    response = svc.answer_query("test", mode="semantic")

    data = _get_trace_step(response, "semantic_search")
    assert data["retriever_used"] == "keyword_fallback"
    assert data["semantic_available"] is True
    assert "connection refused" in data["fallback_reason"]


def test_search_meta_no_semantic():
    """When semantic_retriever is None, trace records fallback with semantic_available=False."""
    fallback = MagicMock()
    fallback.search.return_value = _make_context()

    svc = QueryService(semantic_retriever=None, fallback_retriever=fallback)
    response = svc.answer_query("test", mode="semantic")

    data = _get_trace_step(response, "semantic_search")
    assert data["retriever_used"] == "keyword_fallback"
    assert data["semantic_available"] is False


def test_empty_result_message_keyword_fallback():
    """When keyword fallback returns 0 results, answer explains why."""
    fallback = MagicMock()
    fallback.search.return_value = RetrievalContext(mode=RetrievalMode.SEMANTIC)

    svc = QueryService(semantic_retriever=None, fallback_retriever=fallback)
    response = svc.answer_query("test", mode="semantic")

    assert "keyword search" in response.answer.lower()
    assert "semantic search was unavailable" in response.answer.lower()


def test_empty_result_message_semantic_empty():
    """When semantic returns 0 results, answer suggests re-indexing."""
    semantic = MagicMock()
    semantic.search.return_value = RetrievalContext(mode=RetrievalMode.SEMANTIC)

    svc = QueryService(semantic_retriever=semantic)
    response = svc.answer_query("test", mode="semantic")

    assert "re-indexing" in response.answer.lower()
