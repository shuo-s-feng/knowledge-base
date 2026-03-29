"""Integration test for the ingestion pipeline."""

from pathlib import Path
from unittest.mock import patch

import pytest

from apps.jobs.services.ingest_worker import ingest_raw_text
from apps.notes.models import Article, ChunkRecord, NoteFile


_PATCH_VECTORS = "apps.jobs.services.ingest_worker._index_vectors"
_PATCH_GRAPH = "apps.jobs.services.ingest_worker._index_graph"
_PATCH_LLM = "apps.jobs.services.ingest_worker._get_llm_service_optional"

_SAMPLE_TEXT = (
    "Integration test content about knowledge graphs. "
    "This note covers vector databases and graph stores."
)


@pytest.mark.django_db
def test_ingest_creates_note_and_chunks(kb_config_override):
    """Full ingest pipeline creates NoteFile, ChunkRecords, and writes file to disk."""
    with (
        patch(_PATCH_VECTORS),
        patch(_PATCH_GRAPH),
        patch(_PATCH_LLM, return_value=None),
    ):
        result = ingest_raw_text(
            text=_SAMPLE_TEXT,
            title="Integration Ingest Test",
            source_type="article",
        )

    note_ids = result["note_ids"]
    assert len(note_ids) >= 1

    # Verify Article exists and links to notes
    article = Article.objects.get(pk=result["article_id"])
    assert article.title != ""
    assert article.raw_text == _SAMPLE_TEXT
    assert article.notes.count() == len(note_ids)

    # Verify NoteFile exists
    note = NoteFile.objects.get(note_id=note_ids[0])
    # When LLM is None, atomic_splitter extracts title from text body
    assert note.title != ""
    assert note.status == "active"
    assert note.indexed_at is not None

    # Verify ChunkRecords exist
    chunks = ChunkRecord.objects.filter(note=note)
    assert chunks.count() >= 1
    for chunk in chunks:
        assert chunk.content != ""
        assert chunk.token_count > 0

    # Verify file was written to disk
    filepath = Path(note.path)
    assert filepath.exists(), f"Note file not found at {filepath}"
    content = filepath.read_text(encoding="utf-8")
    assert "knowledge graphs" in content.lower()
