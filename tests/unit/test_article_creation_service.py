"""Tests for article creation services and job execution."""

from pathlib import Path
from unittest.mock import patch

import pytest

from apps.jobs.models import IngestionJob
from apps.jobs.services.job_runner import run_job
from apps.notes.models import Article, ChunkRecord, NoteFile
from apps.notes.services.article_creation import create_article_from_text
from apps.notes.services.atomic_splitter import NoteDraft

_PATCH_VECTORS = "apps.notes.services.article_creation.index_note_vectors"
_PATCH_GRAPH = "apps.notes.services.article_creation.index_note_graph"
_PATCH_LLM = "apps.notes.services.article_creation.get_optional_llm_service"

_SAMPLE_TEXT = "GraphRAG combines graph-based retrieval with semantic search for better results."


@pytest.mark.django_db
def test_create_article_creates_note_record(kb_config_override):
    with (
        patch(_PATCH_VECTORS),
        patch(_PATCH_GRAPH, return_value=[]),
        patch(_PATCH_LLM, return_value=None),
    ):
        result = create_article_from_text(text=_SAMPLE_TEXT, title="Test Article")

    note_ids = result["note_ids"]
    assert len(note_ids) >= 1
    article = Article.objects.get(pk=result["article_id"])
    assert article.article_path
    article_path = Path(article.article_path)
    assert article_path.exists()
    assert article_path.name == f"{article.article_id}.md"
    assert article.raw_text in article_path.read_text(encoding="utf-8")

    note = NoteFile.objects.get(note_id=note_ids[0])
    assert note.title != ""
    assert note.status == "active"


@pytest.mark.django_db
def test_create_article_creates_chunk_records(kb_config_override):
    with (
        patch(_PATCH_VECTORS),
        patch(_PATCH_GRAPH, return_value=[]),
        patch(_PATCH_LLM, return_value=None),
    ):
        result = create_article_from_text(text=_SAMPLE_TEXT, title="Chunk Test")

    note = NoteFile.objects.get(note_id=result["note_ids"][0])
    chunks = ChunkRecord.objects.filter(note=note)
    assert chunks.count() >= 1
    for chunk in chunks:
        assert chunk.note_id == note.note_id
        assert chunk.content != ""


@pytest.mark.django_db
def test_create_article_returns_note_ids(kb_config_override):
    with (
        patch(_PATCH_VECTORS),
        patch(_PATCH_GRAPH, return_value=[]),
        patch(_PATCH_LLM, return_value=None),
    ):
        result = create_article_from_text(text=_SAMPLE_TEXT, title="ID Test")

    assert isinstance(result, dict)
    assert "article_id" in result
    assert result["article_id"].startswith("article_")
    assert isinstance(result["note_ids"], list)
    assert result["note_ids"]
    for note_id in result["note_ids"]:
        assert isinstance(note_id, str)
        assert note_id.startswith("note_")


@pytest.mark.django_db
def test_create_article_job_lifecycle(kb_config_override):
    job = IngestionJob.objects.create(
        job_type="create_article",
        payload_json={"text": _SAMPLE_TEXT, "title": "Lifecycle Test"},
    )
    assert job.status == "queued"

    with (
        patch(_PATCH_VECTORS),
        patch(_PATCH_GRAPH, return_value=[]),
        patch(_PATCH_LLM, return_value=None),
    ):
        run_job(str(job.job_id))

    job.refresh_from_db()
    assert job.status == "completed"
    assert job.result_json["article_id"].startswith("article_")
    assert job.result_json["note_ids"]
    assert job.started_at is not None
    assert job.finished_at is not None
    assert job.finished_at >= job.started_at


@pytest.mark.django_db
def test_legacy_ingest_raw_job_type_still_dispatches(kb_config_override):
    job = IngestionJob.objects.create(
        job_type="ingest_raw",
        payload_json={"text": _SAMPLE_TEXT, "title": "Legacy Lifecycle Test"},
    )

    with (
        patch(_PATCH_VECTORS),
        patch(_PATCH_GRAPH, return_value=[]),
        patch(_PATCH_LLM, return_value=None),
    ):
        run_job(str(job.job_id))

    job.refresh_from_db()
    assert job.status == "completed"
    assert job.result_json["article_id"].startswith("article_")


@pytest.mark.django_db
def test_job_marks_failed(kb_config_override):
    job = IngestionJob.objects.create(
        job_type="create_article",
        payload_json={"text": _SAMPLE_TEXT, "title": "Fail Test"},
    )

    with patch(
        "apps.jobs.services.article_worker.execute_create_article_job",
        side_effect=RuntimeError("boom"),
    ):
        with pytest.raises(RuntimeError, match="boom"):
            run_job(str(job.job_id))

    job.refresh_from_db()
    assert job.status == "failed"
    assert "boom" in job.error
    assert job.finished_at is not None


@pytest.mark.django_db
def test_duplicate_article_creation_returns_existing_and_skips_new_writes(kb_config_override):
    with (
        patch(_PATCH_VECTORS) as mock_vectors,
        patch(_PATCH_GRAPH, return_value=[]) as mock_graph,
        patch(_PATCH_LLM, return_value=None),
    ):
        first = create_article_from_text(text=_SAMPLE_TEXT, title="Deduped Article")
        article = Article.objects.get(pk=first["article_id"])
        snapshot_path = Path(article.article_path)
        snapshot_path.unlink()
        Article.objects.filter(pk=article.pk).update(article_path=None)
        second = create_article_from_text(text=f"\n{_SAMPLE_TEXT}\n\n", title="Deduped Article")

    assert second["article_id"] == first["article_id"]
    assert second["note_ids"] == first["note_ids"]
    assert second["created_note_ids"] == []
    assert second["reused_note_ids"] == first["note_ids"]
    assert second["deduplicated"] is True
    assert Article.objects.count() == 1
    assert NoteFile.objects.count() == 1
    assert mock_vectors.call_count == 1
    assert mock_graph.call_count == 1

    article.refresh_from_db()
    assert article.article_path
    restored_path = Path(article.article_path)
    assert restored_path.exists()
    assert article.raw_text in restored_path.read_text(encoding="utf-8")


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
        patch(_PATCH_GRAPH, return_value=[]),
        patch(_PATCH_LLM, return_value=None),
        patch(
            "apps.notes.services.article_creation.split_into_atomic_notes",
            return_value=shared_draft,
        ),
    ):
        first = create_article_from_text(text="Article one", title="Article One")
        second = create_article_from_text(text="Article two", title="Article Two")

    assert first["article_id"] != second["article_id"]
    assert first["note_ids"] == second["note_ids"]
    assert second["created_note_ids"] == []
    assert second["reused_note_ids"] == first["note_ids"]
    note = NoteFile.objects.get(pk=first["note_ids"][0])
    assert note.articles.count() == 2
