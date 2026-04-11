from unittest.mock import MagicMock

from apps.retrieval.services.composer import AnswerComposer
from apps.retrieval.services.semantic import NoteReference, RetrievalContext
from apps.vector.services.search import SearchResult


def _make_context(chunks=None, entities=None, note_bodies=None):
    chunks = chunks or [
        SearchResult(
            chunk_id="n1_c0", note_id="n1", score=0.9,
            text="GraphRAG combines semantic retrieval with graph expansion.",
            payload={"title": "GraphRAG Demo"},
        ),
    ]
    # Build note_refs from chunks
    note_refs_map = {}
    for c in chunks:
        if c.note_id not in note_refs_map:
            note_refs_map[c.note_id] = NoteReference(
                note_id=c.note_id,
                title=c.payload.get("title", ""),
                path="",
                score=c.score,
            )
        elif c.score > note_refs_map[c.note_id].score:
            note_refs_map[c.note_id].score = c.score
    note_refs = sorted(note_refs_map.values(), key=lambda n: n.score, reverse=True)

    return RetrievalContext(
        chunks=chunks,
        note_refs=note_refs,
        entities=entities or [],
        note_bodies=note_bodies or {},
    )


def test_empty_context_skips_llm():
    llm = MagicMock()
    composer = AnswerComposer(llm)
    result = composer.compose(query="test", context=RetrievalContext())

    llm.complete_json.assert_not_called()
    assert result["summary"] == "No relevant information found."


def test_returns_llm_response():
    llm = MagicMock()
    llm.complete_json.return_value = {
        "summary": "LLM summary",
        "answer": "LLM answer",
        "conflicts": [],
    }
    composer = AnswerComposer(llm)
    result = composer.compose(query="What is GraphRAG?", context=_make_context())

    assert result["summary"] == "LLM summary"
    assert result["answer"] == "LLM answer"
    assert result["conflicts"] == []


def test_includes_entities_in_context():
    llm = MagicMock()
    llm.complete_json.return_value = {"summary": "s", "answer": "a", "conflicts": []}
    entities = [{"name": "Neo4j", "entity_type": "technology", "description": "Graph DB"}]
    composer = AnswerComposer(llm)
    composer.compose(query="test", context=_make_context(entities=entities))

    # Verify the user message sent to LLM includes entity info
    call_args = llm.complete_json.call_args[0][0]
    user_msg = call_args[1]["content"]
    assert "Neo4j" in user_msg
    assert "technology" in user_msg


def test_falls_back_on_llm_error():
    llm = MagicMock()
    llm.complete_json.side_effect = RuntimeError("LLM down")
    composer = AnswerComposer(llm)
    result = composer.compose(query="test", context=_make_context())

    # Fallback should still produce a result from chunks
    assert "GraphRAG combines" in result["answer"]
    assert "1 relevant notes" in result["summary"]


def test_format_context_uses_note_level_refs():
    llm = MagicMock()
    llm.complete_json.return_value = {"summary": "s", "answer": "a", "conflicts": []}
    composer = AnswerComposer(llm)
    composer.compose(query="test", context=_make_context())

    call_args = llm.complete_json.call_args[0][0]
    user_msg = call_args[1]["content"]
    assert "[n1]" in user_msg
    assert "GraphRAG Demo" in user_msg
    # Should NOT contain chunk-level refs
    assert "[n1:n1_c0]" not in user_msg


def test_injects_full_note_body_when_available():
    llm = MagicMock()
    llm.complete_json.return_value = {"summary": "s", "answer": "a", "conflicts": []}
    note_bodies = {"n1": "Full note body with complete context about GraphRAG."}
    composer = AnswerComposer(llm)
    composer.compose(query="test", context=_make_context(note_bodies=note_bodies))

    call_args = llm.complete_json.call_args[0][0]
    user_msg = call_args[1]["content"]
    assert "Full note body with complete context" in user_msg
    # Chunk text should NOT appear when full body is available
    assert "GraphRAG combines semantic retrieval" not in user_msg


def test_falls_back_to_chunks_when_note_body_missing():
    llm = MagicMock()
    llm.complete_json.return_value = {"summary": "s", "answer": "a", "conflicts": []}
    # note_bodies empty — should fall back to chunk text
    composer = AnswerComposer(llm)
    composer.compose(query="test", context=_make_context(note_bodies={}))

    call_args = llm.complete_json.call_args[0][0]
    user_msg = call_args[1]["content"]
    assert "GraphRAG combines semantic retrieval" in user_msg
