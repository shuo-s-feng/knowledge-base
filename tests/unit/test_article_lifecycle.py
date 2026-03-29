"""Tests for article lifecycle operations."""

from unittest.mock import patch

import pytest

from apps.jobs.services.ingest_worker import ingest_raw_text
from apps.notes.models import Article, ChunkRecord, NoteFile
from apps.notes.services.article_lifecycle import delete_article, update_article

_PATCH_VECTORS = "apps.jobs.services.ingest_worker._index_vectors"
_PATCH_GRAPH = "apps.jobs.services.ingest_worker._index_graph"
_PATCH_LLM = "apps.jobs.services.ingest_worker._get_llm_service_optional"

_SAMPLE_TEXT = "Knowledge graphs combine structured and unstructured data for better retrieval."


def _ingest_article(text=_SAMPLE_TEXT, title="Test Article"):
    """Helper to ingest an article with external services mocked."""
    with (
        patch(_PATCH_VECTORS),
        patch(_PATCH_GRAPH),
        patch(_PATCH_LLM, return_value=None),
    ):
        return ingest_raw_text(text=text, title=title)


@pytest.mark.django_db
def test_ingest_creates_article_with_notes(kb_config_override):
    """ingest_raw_text creates an Article linked to child NoteFiles."""
    result = _ingest_article()

    article = Article.objects.get(pk=result["article_id"])
    assert article.raw_text == _SAMPLE_TEXT
    assert article.notes.count() == len(result["note_ids"])

    for note_id in result["note_ids"]:
        note = NoteFile.objects.get(pk=note_id)
        assert note.article_id == article.article_id


@pytest.mark.django_db
def test_delete_article_cascades(kb_config_override):
    """delete_article removes article, child notes, and chunk records."""
    result = _ingest_article()
    article_id = result["article_id"]
    note_ids = result["note_ids"]

    # Verify data exists
    assert NoteFile.objects.filter(article_id=article_id).count() >= 1
    assert ChunkRecord.objects.filter(note_id__in=note_ids).count() >= 1

    with (
        patch("apps.notes.services.lifecycle._qdrant_delete", create=True),
        patch("apps.notes.services.lifecycle._neo4j_delete", create=True),
    ):
        delete_article(article_id)

    assert not Article.objects.filter(pk=article_id).exists()
    assert NoteFile.objects.filter(article_id=article_id).count() == 0
    assert ChunkRecord.objects.filter(note_id__in=note_ids).count() == 0


@pytest.mark.django_db
def test_update_article_metadata_only(kb_config_override):
    """Metadata-only update doesn't re-ingest notes."""
    result = _ingest_article()
    article_id = result["article_id"]
    original_note_count = len(result["note_ids"])

    article, job_id = update_article(article_id, title="New Title", tags=["updated"])

    assert article.title == "New Title"
    assert article.tags == ["updated"]
    assert job_id is None  # No re-ingest needed
    assert article.notes.count() == original_note_count


@pytest.mark.django_db
def test_update_article_with_new_text(kb_config_override):
    """Updating raw_text deletes old notes and triggers re-ingest job."""
    result = _ingest_article()
    article_id = result["article_id"]
    old_note_ids = result["note_ids"]

    with (
        patch("apps.notes.services.lifecycle._qdrant_delete", create=True),
        patch("apps.notes.services.lifecycle._neo4j_delete", create=True),
    ):
        article, job_id = update_article(
            article_id, raw_text="Completely new content about machine learning."
        )

    assert article.raw_text == "Completely new content about machine learning."
    assert job_id is not None  # Re-ingest job was created
    # Old notes should be deleted
    for nid in old_note_ids:
        assert not NoteFile.objects.filter(pk=nid).exists()
