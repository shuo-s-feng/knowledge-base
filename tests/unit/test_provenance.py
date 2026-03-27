from apps.retrieval.services.provenance import ProvenanceEntry, build_provenance
from apps.retrieval.services.semantic import RetrievalContext
from apps.vector.services.search import SearchResult


def test_build_provenance_empty():
    ctx = RetrievalContext()
    entries = build_provenance(ctx)
    assert entries == []


def test_build_provenance_with_chunks():
    ctx = RetrievalContext(
        chunks=[
            SearchResult(
                chunk_id="c1",
                note_id="n1",
                score=0.9,
                text="chunk text",
                payload={"title": "Note 1"},
            ),
            SearchResult(
                chunk_id="c2",
                note_id="n1",
                score=0.8,
                text="more text",
                payload={"title": "Note 1"},
            ),
        ]
    )
    entries = build_provenance(ctx)
    assert len(entries) == 2
    assert isinstance(entries[0], ProvenanceEntry)
    assert entries[0].note_id == "n1"
    assert entries[0].chunk_id == "c1"
    assert entries[0].relevance_score == 0.9
