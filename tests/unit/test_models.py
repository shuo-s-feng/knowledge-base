import pytest

from apps.jobs.models import IngestionJob, QueryLog
from apps.notes.models import ChunkRecord, NoteFile


@pytest.mark.django_db
def test_create_note_file():
    note = NoteFile.objects.create(
        note_id="note_test001",
        path="workspace/notes/2026/2026-03-24-test.md",
        content_hash="abc123",
        title="Test Note",
        language="en",
        status="active",
    )
    assert NoteFile.objects.get(pk="note_test001") == note
    assert str(note) == "note_test001: Test Note"


@pytest.mark.django_db
def test_create_chunk_record():
    note = NoteFile.objects.create(
        note_id="note_test002",
        path="workspace/notes/2026/2026-03-24-test2.md",
        content_hash="def456",
        title="Test Note 2",
    )
    chunk = ChunkRecord.objects.create(
        chunk_id="note_test002_chunk_0",
        note=note,
        chunk_index=0,
        content="This is chunk content.",
        token_count=5,
        content_hash="ghi789",
    )
    assert chunk.note == note
    assert note.chunks.count() == 1


@pytest.mark.django_db
def test_create_ingestion_job():
    job = IngestionJob.objects.create(
        job_type="ingest_raw",
        payload_json={"text": "hello"},
    )
    assert job.status == "queued"
    assert job.job_id is not None


@pytest.mark.django_db
def test_create_query_log():
    log = QueryLog.objects.create(
        query_text="What is GraphRAG?",
        retrieval_mode="semantic",
        latency_ms=150,
        result_count=5,
    )
    assert log.query_id is not None
    assert log.retrieval_mode == "semantic"
