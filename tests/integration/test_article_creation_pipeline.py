"""Integration test for the article creation pipeline."""

from pathlib import Path
from unittest.mock import patch

import pytest

from apps.notes.models import Article, ChunkRecord, NoteFile
from apps.notes.services.article_creation import create_article_from_text

_PATCH_VECTORS = "apps.notes.services.article_creation.index_note_vectors"
_PATCH_GRAPH = "apps.notes.services.article_creation.index_note_graph"
_PATCH_LLM = "apps.notes.services.article_creation.get_optional_llm_service"

_SAMPLE_TEXT = (
    "Integration test content about knowledge graphs. "
    "This note covers vector databases and graph stores."
)


@pytest.mark.django_db
def test_create_article_creates_note_and_chunks(kb_config_override):
    """Full article creation creates NoteFile, ChunkRecords, and writes file to disk."""
    with (
        patch(_PATCH_VECTORS),
        patch(_PATCH_GRAPH),
        patch(_PATCH_LLM, return_value=None),
    ):
        result = create_article_from_text(
            text=_SAMPLE_TEXT,
            title="Integration Article Test",
            source_type="article",
        )

    note_ids = result["note_ids"]
    assert len(note_ids) >= 1

    article = Article.objects.get(pk=result["article_id"])
    assert article.title != ""
    assert article.raw_text == _SAMPLE_TEXT
    assert article.article_path
    assert article.notes.count() == len(note_ids)

    note = NoteFile.objects.get(note_id=note_ids[0])
    assert note.title != ""
    assert note.status == "active"
    assert note.indexed_at is not None

    chunks = ChunkRecord.objects.filter(note=note)
    assert chunks.count() >= 1
    for chunk in chunks:
        assert chunk.content != ""
        assert chunk.token_count > 0

    filepath = Path(note.path)
    assert filepath.exists(), f"Note file not found at {filepath}"
    content = filepath.read_text(encoding="utf-8")
    assert "knowledge graphs" in content.lower()

    article_path = Path(article.article_path)
    assert article_path.exists(), f"Article snapshot not found at {article_path}"
    assert _SAMPLE_TEXT in article_path.read_text(encoding="utf-8")
