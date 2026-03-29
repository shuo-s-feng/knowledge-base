"""Shared fixtures for integration tests."""

from unittest.mock import MagicMock

import pytest

from apps.notes.models import ChunkRecord, NoteFile


@pytest.fixture
def mock_llm_service():
    """MagicMock LLM service with default complete_json response and healthy status."""
    service = MagicMock()
    service.complete_json.return_value = {
        "summary": "Mock LLM summary",
        "answer": "Mock LLM answer",
        "conflicts": [],
    }
    service.health.return_value = True
    return service


@pytest.fixture
def seeded_notes(db):
    """Create 3 NoteFile + ChunkRecord entries for integration tests."""
    entries = [
        {
            "note_id": "note-graphrag-demo",
            "title": "GraphRAG Demo",
            "content": (
                "GraphRAG combines graph-based retrieval with semantic search. "
                "It uses Qdrant for vector storage and Neo4j for relationship graphs."
            ),
        },
        {
            "note_id": "note-api-demo",
            "title": "API Demo",
            "content": (
                "The API allows you to create articles and query the knowledge base. "
                "Endpoints include /api/articles and /api/query."
            ),
        },
        {
            "note_id": "note-test-article",
            "title": "Test Article",
            "content": (
                "This is a test article for integration testing. "
                "It covers basic functionality of the system."
            ),
        },
    ]

    notes = []
    for entry in entries:
        note = NoteFile.objects.create(
            note_id=entry["note_id"],
            path=f"/tmp/notes/{entry['note_id']}.md",
            content_hash="abc123",
            title=entry["title"],
            language="en",
            status="active",
            source_type="article",
        )
        ChunkRecord.objects.create(
            chunk_id=f"{entry['note_id']}::chunk-0",
            note=note,
            chunk_index=0,
            content=entry["content"],
            token_count=len(entry["content"].split()),
            content_hash="abc123",
        )
        notes.append(note)

    return notes
