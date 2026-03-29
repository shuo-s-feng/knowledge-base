"""Tests for article lifecycle operations."""

from unittest.mock import patch

import pytest

from apps.core.errors import DuplicateContentError
from apps.jobs.services.ingest_worker import ingest_raw_text
from apps.notes.models import Article, ChunkRecord, NoteFile
from apps.notes.services.article_lifecycle import delete_article, update_article
from apps.notes.services.atomic_splitter import NoteDraft
from apps.notes.services.lifecycle import update_note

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
        assert article.notes.filter(note_id=note.note_id).exists()


@pytest.mark.django_db
def test_delete_article_cascades(kb_config_override):
    """delete_article removes article, child notes, and chunk records."""
    result = _ingest_article()
    article_id = result["article_id"]
    note_ids = result["note_ids"]

    # Verify data exists
    article = Article.objects.get(pk=article_id)
    assert article.notes.count() >= 1
    assert ChunkRecord.objects.filter(note_id__in=note_ids).count() >= 1

    with (
        patch("apps.notes.services.article_lifecycle._unlink_note_source"),
        patch("apps.notes.services.article_lifecycle._delete_source_node"),
    ):
        delete_article(article_id)

    assert not Article.objects.filter(pk=article_id).exists()
    assert NoteFile.objects.filter(note_id__in=note_ids).count() == 0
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
        patch("apps.notes.services.article_lifecycle._unlink_note_source"),
        patch("apps.notes.services.article_lifecycle._delete_source_node"),
    ):
        article, job_id = update_article(
            article_id, raw_text="Completely new content about machine learning."
        )

    assert article.raw_text == "Completely new content about machine learning."
    assert job_id is not None  # Re-ingest job was created
    # Old notes should be deleted
    for nid in old_note_ids:
        assert not NoteFile.objects.filter(pk=nid).exists()


@pytest.mark.django_db
def test_delete_article_preserves_shared_note_until_last_link(kb_config_override):
    shared_draft = [
        NoteDraft(
            title="Shared Lifecycle Note",
            body="Shared lifecycle body.",
            tags=[],
            source_type="article",
        )
    ]
    with (
        patch(_PATCH_VECTORS),
        patch(_PATCH_GRAPH),
        patch(_PATCH_LLM, return_value=None),
        patch(
            "apps.jobs.services.ingest_worker.split_into_atomic_notes",
            return_value=shared_draft,
        ),
    ):
        first = ingest_raw_text(text="First article", title="First")
        second = ingest_raw_text(text="Second article", title="Second")

    note_id = first["note_ids"][0]

    with (
        patch("apps.notes.services.article_lifecycle._unlink_note_source"),
        patch("apps.notes.services.article_lifecycle._delete_source_node"),
    ):
        delete_article(first["article_id"])

    note = NoteFile.objects.get(pk=note_id)
    assert note.articles.count() == 1
    assert note.articles.first().article_id == second["article_id"]

    with (
        patch("apps.notes.services.article_lifecycle._unlink_note_source"),
        patch("apps.notes.services.article_lifecycle._delete_source_node"),
    ):
        delete_article(second["article_id"])

    assert not NoteFile.objects.filter(pk=note_id).exists()


@pytest.mark.django_db
def test_update_collisions_raise_duplicate_errors(kb_config_override):
    first = _ingest_article(text="First unique article", title="First")
    _ingest_article(text="Second unique article", title="Second")

    with pytest.raises(DuplicateContentError):
        update_article(first["article_id"], raw_text="Second unique article")

    first_note_id = first["note_ids"][0]
    with pytest.raises(DuplicateContentError):
        update_note(first_note_id, body="Second unique article")
