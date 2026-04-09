from unittest.mock import MagicMock

from apps.retrieval.modes import RetrievalMode
from apps.retrieval.services.graph_expand import GraphExpander
from apps.retrieval.services.semantic import NoteReference, RetrievalContext
from apps.vector.services.search import SearchResult


def _make_seed(note_ids=None, chunk_ids=None):
    note_ids = note_ids or ["n1"]
    chunk_ids = chunk_ids or ["c1"]
    chunks = [
        SearchResult(chunk_id=cid, note_id=nid, score=0.9, text="seed",
                     payload={"title": "Seed", "path": "/test"})
        for cid, nid in zip(chunk_ids, note_ids)
    ]
    refs = [NoteReference(note_id=nid, title="Seed", path="/test", score=0.9)
            for nid in note_ids]
    return RetrievalContext(chunks=chunks, note_refs=refs)


def test_finds_related_entities():
    neo4j = MagicMock()
    neo4j.run_cypher.side_effect = [
        [{"entity_id": "e1", "name": "Neo4j", "entity_type": "tech", "description": "Graph DB"}],
        [],  # related chunks query
    ]

    expander = GraphExpander(neo4j)
    result = expander.expand("test", _make_seed())

    assert len(result.context.entities) == 1
    assert result.context.entities[0]["name"] == "Neo4j"
    assert len(result.entities_found) == 1
    assert result.entities_found[0]["name"] == "Neo4j"


def test_finds_related_chunks():
    neo4j = MagicMock()
    neo4j.run_cypher.side_effect = [
        [],  # entity query
        [{"chunk_id": "c2", "note_id": "n2", "text": "related", "title": "Related", "path": "/r"}],
    ]

    expander = GraphExpander(neo4j)
    result = expander.expand("test", _make_seed())

    assert len(result.context.chunks) == 2  # seed c1 + expanded c2
    assert result.context.mode == RetrievalMode.SEMANTIC_PLUS_GRAPH
    assert result.related_chunk_count == 1
    assert "n2" in result.related_note_ids


def test_skips_duplicate_chunks():
    neo4j = MagicMock()
    neo4j.run_cypher.side_effect = [
        [],  # entity query
        [{"chunk_id": "c1", "note_id": "n1", "text": "dup", "title": "Dup", "path": "/d"}],
    ]

    expander = GraphExpander(neo4j)
    result = expander.expand("test", _make_seed())

    assert len(result.context.chunks) == 1  # c1 not duplicated


def test_empty_seed_returns_unchanged():
    neo4j = MagicMock()
    seed = RetrievalContext()

    expander = GraphExpander(neo4j)
    result = expander.expand("test", seed)

    neo4j.run_cypher.assert_not_called()
    assert result.context is seed


def test_handles_entity_query_failure():
    neo4j = MagicMock()
    neo4j.run_cypher.side_effect = [
        RuntimeError("entity query failed"),
        [],  # chunk query succeeds
    ]

    expander = GraphExpander(neo4j)
    result = expander.expand("test", _make_seed())

    assert result.context.entities == []


def test_handles_chunk_query_failure():
    neo4j = MagicMock()
    neo4j.run_cypher.side_effect = [
        [],  # entity query succeeds
        RuntimeError("chunk query failed"),
    ]

    expander = GraphExpander(neo4j)
    result = expander.expand("test", _make_seed())

    assert len(result.context.chunks) == 1  # only seed chunk
