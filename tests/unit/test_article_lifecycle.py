"""Tests for article lifecycle operations."""

from pathlib import Path
from unittest.mock import patch

import pytest

from apps.core.errors import DuplicateContentError
from apps.notes.models import Article, ChunkRecord, NoteFile
from apps.notes.services.article_creation import create_article_from_text
from apps.notes.services.article_lifecycle import delete_article, update_article
from apps.notes.services.atomic_splitter import NoteDraft
from apps.notes.services.lifecycle import update_note

_PATCH_VECTORS = "apps.notes.services.article_creation.index_note_vectors"
_PATCH_GRAPH = "apps.notes.services.article_creation.index_note_graph"
_PATCH_LLM = "apps.notes.services.article_creation.get_optional_llm_service"

_SAMPLE_TEXT = "Knowledge graphs combine structured and unstructured data for better retrieval."


def _ingest_article(text=_SAMPLE_TEXT, title="Test Article"):
    """Helper to create an article with external services mocked."""
    with (
        patch(_PATCH_VECTORS),
        patch(_PATCH_GRAPH),
        patch(_PATCH_LLM, return_value=None),
    ):
        return create_article_from_text(text=text, title=title)


@pytest.mark.django_db
def test_ingest_creates_article_with_notes(kb_config_override):
    """create_article_from_text creates an Article linked to child NoteFiles."""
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
    article_path = Path(article.article_path)
    assert article_path.exists()
    assert article.notes.count() >= 1
    assert ChunkRecord.objects.filter(note_id__in=note_ids).count() >= 1

    with (
        patch("apps.notes.services.article_lifecycle._unlink_note_source"),
        patch("apps.notes.services.article_lifecycle._delete_source_node"),
    ):
        delete_result = delete_article(article_id)

    assert not Article.objects.filter(pk=article_id).exists()
    assert NoteFile.objects.filter(note_id__in=note_ids).count() == 0
    assert ChunkRecord.objects.filter(note_id__in=note_ids).count() == 0
    assert delete_result["deleted"] is True
    assert delete_result["note_ids"] == note_ids
    assert sorted(delete_result["deleted_note_ids"]) == sorted(note_ids)
    assert not article_path.exists()


@pytest.mark.django_db
def test_update_article_metadata_only(kb_config_override):
    """Metadata-only update doesn't recreate notes."""
    result = _ingest_article()
    article_id = result["article_id"]
    original_note_ids = result["note_ids"]
    article_before = Article.objects.get(pk=article_id)
    original_path = article_before.article_path

    update_result = update_article(article_id, title="New Title", tags=["updated"])
    article = Article.objects.get(pk=article_id)

    assert article.title == "New Title"
    assert article.tags == ["updated"]
    assert article.article_path == original_path
    assert update_result["text_changed"] is False
    assert update_result["note_ids"] == original_note_ids
    assert article.notes.count() == len(original_note_ids)

    snapshot = Path(article.article_path)
    assert snapshot.exists()
    snapshot_text = snapshot.read_text(encoding="utf-8")
    assert "title: New Title" in snapshot_text
    assert "tags:" in snapshot_text
    assert "- updated" in snapshot_text


@pytest.mark.django_db
def test_update_article_with_new_text(kb_config_override):
    """Updating raw_text deletes old notes and rebuilds article notes."""
    result = _ingest_article()
    article_id = result["article_id"]
    old_note_ids = result["note_ids"]
    original_path = Article.objects.get(pk=article_id).article_path

    with (
        patch(_PATCH_VECTORS),
        patch(_PATCH_GRAPH),
        patch(_PATCH_LLM, return_value=None),
        patch("apps.notes.services.article_lifecycle._unlink_note_source"),
        patch("apps.notes.services.article_lifecycle._delete_source_node"),
    ):
        update_result = update_article(
            article_id, raw_text="Completely new content about machine learning."
        )
    article = Article.objects.get(pk=article_id)

    assert article.raw_text == "Completely new content about machine learning."
    assert article.article_path == original_path
    assert update_result["text_changed"] is True
    assert update_result["note_ids"] == [note.note_id for note in article.notes.all()]
    snapshot = Path(article.article_path)
    assert snapshot.exists()
    assert "Completely new content about machine learning." in snapshot.read_text(encoding="utf-8")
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
            "apps.notes.services.article_creation.split_into_atomic_notes",
            return_value=shared_draft,
        ),
    ):
        first = create_article_from_text(text="First article", title="First")
        second = create_article_from_text(text="Second article", title="Second")

    note_id = first["note_ids"][0]

    with (
        patch("apps.notes.services.article_lifecycle._unlink_note_source"),
        patch("apps.notes.services.article_lifecycle._delete_source_node"),
    ):
        first_delete = delete_article(first["article_id"])

    note = NoteFile.objects.get(pk=note_id)
    assert note.articles.count() == 1
    assert note.articles.first().article_id == second["article_id"]
    assert first_delete["note_ids"] == [note_id]
    assert first_delete["deleted_note_ids"] == []

    with (
        patch("apps.notes.services.article_lifecycle._unlink_note_source"),
        patch("apps.notes.services.article_lifecycle._delete_source_node"),
    ):
        second_delete = delete_article(second["article_id"])

    assert not NoteFile.objects.filter(pk=note_id).exists()
    assert second_delete["note_ids"] == [note_id]
    assert second_delete["deleted_note_ids"] == [note_id]


@pytest.mark.django_db
def test_update_collisions_raise_duplicate_errors(kb_config_override):
    first = _ingest_article(text="First unique article", title="First")
    _ingest_article(text="Second unique article", title="Second")

    with pytest.raises(DuplicateContentError):
        update_article(first["article_id"], raw_text="Second unique article")

    first_note_id = first["note_ids"][0]
    with pytest.raises(DuplicateContentError):
        update_note(first_note_id, body="Second unique article")


@pytest.mark.django_db
def test_update_article_backfills_missing_snapshot(kb_config_override):
    result = _ingest_article()
    article = Article.objects.get(pk=result["article_id"])
    missing_path = Path(article.article_path)
    missing_path.unlink()
    Article.objects.filter(pk=article.pk).update(article_path=None)
    article.refresh_from_db()

    update_article(article.article_id, title="Backfilled Title")

    article.refresh_from_db()
    assert article.article_path
    restored_path = Path(article.article_path)
    assert restored_path.exists()
    restored_text = restored_path.read_text(encoding="utf-8")
    assert "title: Backfilled Title" in restored_text
    assert _SAMPLE_TEXT in restored_text
