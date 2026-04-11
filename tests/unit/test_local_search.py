import pytest

from apps.notes.models import ChunkRecord, NoteFile
from apps.retrieval.services.local_search import LocalKeywordRetriever
from apps.retrieval.services.query_service import QueryService
from apps.retrieval.services.semantic import NoteReference, RetrievalContext
from apps.vector.services.search import SearchResult


@pytest.mark.django_db
def test_local_keyword_retriever_returns_matching_chunks():
    note = NoteFile.objects.create(
        note_id="note_demo_1",
        path="workspace/notes/2026/2026-03-24-graphrag-demo.md",
        content_hash="abc123",
        title="GraphRAG Demo",
        status="active",
    )
    ChunkRecord.objects.create(
        chunk_id="note_demo_1_chunk_0",
        note=note,
        chunk_index=0,
        content="GraphRAG combines semantic retrieval with graph expansion.",
        token_count=9,
        content_hash="def456",
    )

    retriever = LocalKeywordRetriever()
    result = retriever.search("What is GraphRAG?", top_k=5)

    assert len(result.chunks) == 1
    assert result.chunks[0].note_id == "note_demo_1"
    assert result.note_refs[0].title == "GraphRAG Demo"


@pytest.mark.django_db
def test_query_service_uses_local_fallback_when_primary_missing():
    note = NoteFile.objects.create(
        note_id="note_demo_2",
        path="workspace/notes/2026/2026-03-24-neo4j-demo.md",
        content_hash="ghi789",
        title="Neo4j Demo",
        status="active",
    )
    ChunkRecord.objects.create(
        chunk_id="note_demo_2_chunk_0",
        note=note,
        chunk_index=0,
        content="Neo4j stores relationships between notes and entities.",
        token_count=9,
        content_hash="jkl012",
    )

    service = QueryService(
        semantic_retriever=None,
        fallback_retriever=LocalKeywordRetriever(),
    )
    response = service.answer_query("What does Neo4j store?", mode="semantic")

    assert response.mode_used == "semantic"
    assert "Neo4j stores relationships" in response.answer
    assert response.supporting_notes[0]["note_id"] == "note_demo_2"


def test_query_service_falls_back_when_primary_errors():
    class BrokenRetriever:
        def search(self, query: str, top_k: int = 8):
            raise RuntimeError("boom")

    class StaticFallback:
        def search(self, query: str, top_k: int = 8):
            return RetrievalContext(
                chunks=[
                    SearchResult(
                        chunk_id="note_demo_3_chunk_0",
                        note_id="note_demo_3",
                        score=1.0,
                        text="Fallback result",
                        payload={"title": "Fallback"},
                    )
                ],
                note_refs=[
                    NoteReference(note_id="note_demo_3", title="Fallback", path="/test", score=1.0),
                ],
                mode="semantic",
            )

    service = QueryService(
        semantic_retriever=BrokenRetriever(),
        fallback_retriever=StaticFallback(),
    )
    response = service.answer_query("fallback please", mode="semantic")

    assert "Fallback result" in response.answer
