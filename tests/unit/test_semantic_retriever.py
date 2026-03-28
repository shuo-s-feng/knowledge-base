from unittest.mock import MagicMock, patch

from apps.retrieval.modes import RetrievalMode
from apps.retrieval.services.semantic import SemanticRetriever
from apps.vector.services.search import SearchResult


def _make_hit(chunk_id, note_id, score=0.9, title="Note"):
    return SearchResult(
        chunk_id=chunk_id, note_id=note_id, score=score, text="content",
        payload={"title": title, "path": "/test"},
    )


@patch("apps.retrieval.services.semantic.semantic_search")
def test_embeds_query_and_searches(mock_search):
    mock_search.return_value = [_make_hit("c1", "n1")]
    embedder = MagicMock()
    embedder.embed.return_value = [[0.1, 0.2, 0.3]]
    qdrant = MagicMock()

    retriever = SemanticRetriever(qdrant, embedder)
    result = retriever.search("What is GraphRAG?", top_k=5)

    embedder.embed.assert_called_once_with(["What is GraphRAG?"])
    mock_search.assert_called_once()
    assert len(result.chunks) == 1
    assert result.mode == RetrievalMode.SEMANTIC


@patch("apps.retrieval.services.semantic.semantic_search")
def test_deduplicates_chunks(mock_search):
    mock_search.return_value = [
        _make_hit("c1", "n1", score=0.9),
        _make_hit("c1", "n1", score=0.8),  # duplicate chunk_id
    ]
    embedder = MagicMock()
    embedder.embed.return_value = [[0.1]]

    retriever = SemanticRetriever(MagicMock(), embedder)
    result = retriever.search("test")

    assert len(result.chunks) == 1


@patch("apps.retrieval.services.semantic.semantic_search")
def test_builds_note_refs(mock_search):
    mock_search.return_value = [
        _make_hit("c1", "n1", score=0.9, title="Note A"),
        _make_hit("c2", "n1", score=0.7, title="Note A"),
        _make_hit("c3", "n2", score=0.8, title="Note B"),
    ]
    embedder = MagicMock()
    embedder.embed.return_value = [[0.1]]

    retriever = SemanticRetriever(MagicMock(), embedder)
    result = retriever.search("test")

    assert len(result.note_refs) == 2
    # Best score per note, ordered by score desc
    assert result.note_refs[0].note_id == "n1"
    assert result.note_refs[0].score == 0.9
    assert result.note_refs[1].note_id == "n2"


@patch("apps.retrieval.services.semantic.semantic_search")
def test_empty_results(mock_search):
    mock_search.return_value = []
    embedder = MagicMock()
    embedder.embed.return_value = [[0.1]]

    retriever = SemanticRetriever(MagicMock(), embedder)
    result = retriever.search("test")

    assert len(result.chunks) == 0
    assert len(result.note_refs) == 0
