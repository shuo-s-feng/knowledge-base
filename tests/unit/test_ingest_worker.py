"""Tests for apps.jobs.services.ingest_worker."""

from unittest.mock import patch

import pytest

from apps.jobs.models import IngestionJob
from apps.jobs.services.ingest_worker import ingest_raw_text, run_ingest_job
from apps.notes.models import Article, ChunkRecord, NoteFile
from apps.notes.services.atomic_splitter import NoteDraft

_PATCH_VECTORS = "apps.jobs.services.ingest_worker._index_vectors"
_PATCH_GRAPH = "apps.jobs.services.ingest_worker._index_graph"
_PATCH_LLM = "apps.jobs.services.ingest_worker._get_llm_service_optional"

_SAMPLE_TEXT = "GraphRAG combines graph-based retrieval with semantic search for better results."


@pytest.mark.django_db
def test_ingest_creates_note_record(kb_config_override):
    """ingest_raw_text creates a NoteFile record in the database."""
    with (
        patch(_PATCH_VECTORS),
        patch(_PATCH_GRAPH),
        patch(_PATCH_LLM, return_value=None),
    ):
        result = ingest_raw_text(text=_SAMPLE_TEXT, title="Test Note")

    note_ids = result["note_ids"]
    assert len(note_ids) >= 1
    note = NoteFile.objects.get(note_id=note_ids[0])
    # When LLM is None, atomic_splitter extracts title from first line of text
    assert note.title != ""
    assert note.status == "active"


@pytest.mark.django_db
def test_ingest_creates_chunk_records(kb_config_override):
    """ingest_raw_text creates ChunkRecords linked to the correct NoteFile."""
    with (
        patch(_PATCH_VECTORS),
        patch(_PATCH_GRAPH),
        patch(_PATCH_LLM, return_value=None),
    ):
        result = ingest_raw_text(text=_SAMPLE_TEXT, title="Chunk Test")

    note = NoteFile.objects.get(note_id=result["note_ids"][0])
    chunks = ChunkRecord.objects.filter(note=note)
    assert chunks.count() >= 1
    for chunk in chunks:
        assert chunk.note_id == note.note_id
        assert chunk.content != ""


@pytest.mark.django_db
def test_ingest_returns_note_ids(kb_config_override):
    """ingest_raw_text returns a list of string note IDs."""
    with (
        patch(_PATCH_VECTORS),
        patch(_PATCH_GRAPH),
        patch(_PATCH_LLM, return_value=None),
    ):
        result = ingest_raw_text(text=_SAMPLE_TEXT, title="ID Test")

    assert isinstance(result, dict)
    assert "article_id" in result
    assert result["article_id"].startswith("article_")
    note_ids = result["note_ids"]
    assert isinstance(note_ids, list)
    assert len(note_ids) >= 1
    for nid in note_ids:
        assert isinstance(nid, str)
        assert nid.startswith("note_")


@pytest.mark.django_db
def test_job_lifecycle(kb_config_override):
    """run_ingest_job transitions status: queued -> running -> completed."""
    job = IngestionJob.objects.create(
        job_type="ingest_raw",
        payload_json={"text": _SAMPLE_TEXT, "title": "Lifecycle Test"},
    )
    assert job.status == "queued"

    with (
        patch(_PATCH_VECTORS),
        patch(_PATCH_GRAPH),
        patch(_PATCH_LLM, return_value=None),
    ):
        run_ingest_job(str(job.job_id))

    job.refresh_from_db()
    assert job.status == "completed"
    assert job.result_json["article_id"].startswith("article_")
    assert job.result_json["note_ids"]
    assert job.started_at is not None
    assert job.finished_at is not None
    assert job.finished_at >= job.started_at


@pytest.mark.django_db
def test_job_marks_failed(kb_config_override):
    """run_ingest_job sets status='failed' when an exception occurs."""
    job = IngestionJob.objects.create(
        job_type="ingest_raw",
        payload_json={"text": _SAMPLE_TEXT, "title": "Fail Test"},
    )

    with (
        patch(_PATCH_VECTORS),
        patch(_PATCH_GRAPH),
        patch(_PATCH_LLM, return_value=None),
        patch(
            "apps.jobs.services.ingest_worker.ingest_raw_text",
            side_effect=RuntimeError("boom"),
        ),
    ):
        with pytest.raises(RuntimeError, match="boom"):
            run_ingest_job(str(job.job_id))

    job.refresh_from_db()
    assert job.status == "failed"
    assert "boom" in job.error
    assert job.finished_at is not None


@pytest.mark.django_db
def test_duplicate_article_ingest_returns_existing_and_skips_new_writes(kb_config_override):
    with (
        patch(_PATCH_VECTORS) as mock_vectors,
        patch(_PATCH_GRAPH) as mock_graph,
        patch(_PATCH_LLM, return_value=None),
    ):
        first = ingest_raw_text(text=_SAMPLE_TEXT, title="Deduped Article")
        second = ingest_raw_text(text=f"\n{_SAMPLE_TEXT}\n\n", title="Deduped Article")

    assert second["article_id"] == first["article_id"]
    assert second["note_ids"] == first["note_ids"]
    assert second["created_note_ids"] == []
    assert second["reused_note_ids"] == first["note_ids"]
    assert second["deduplicated"] is True
    assert Article.objects.count() == 1
    assert NoteFile.objects.count() == 1
    assert mock_vectors.call_count == 1
    assert mock_graph.call_count == 1


@pytest.mark.django_db
def test_reuses_canonical_note_across_different_articles(kb_config_override):
    shared_draft = [
        NoteDraft(
            title="Shared Note",
            body="Shared canonical note body.",
            tags=["shared"],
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
        first = ingest_raw_text(text="Article one", title="Article One")
        second = ingest_raw_text(text="Article two", title="Article Two")

    assert first["article_id"] != second["article_id"]
    assert first["note_ids"] == second["note_ids"]
    assert second["created_note_ids"] == []
    assert second["reused_note_ids"] == first["note_ids"]
    note = NoteFile.objects.get(pk=first["note_ids"][0])
    assert note.articles.count() == 2
