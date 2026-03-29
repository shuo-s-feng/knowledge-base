import pytest

from apps.jobs.models import IngestionJob, QueryLog
from apps.notes.models import Article, ArticleNote, ChunkRecord, NoteFile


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
def test_create_article_job():
    job = IngestionJob.objects.create(
        job_type="create_article",
        payload_json={"text": "hello"},
    )
    assert job.status == "queued"
    assert job.job_id is not None
    assert job.result_json == {}


def test_ingestion_job_choices_include_article_mutations():
    assert ("create_article", "Create Article") in IngestionJob.JOB_TYPE_CHOICES
    assert ("update_article", "Update Article") in IngestionJob.JOB_TYPE_CHOICES
    assert ("delete_article", "Delete Article") in IngestionJob.JOB_TYPE_CHOICES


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


@pytest.mark.django_db
def test_article_note_link():
    article = Article.objects.create(
        article_id="article_test001",
        title="Article",
        raw_text="text",
        content_hash="hash1",
    )
    note = NoteFile.objects.create(
        note_id="note_test003",
        path="workspace/notes/2026/2026-03-24-test3.md",
        content_hash="hash2",
        title="Linked Note",
    )
    link = ArticleNote.objects.create(article=article, note=note)

    assert link.article == article
    assert article.notes.get(pk=note.note_id) == note
    assert note.articles.get(pk=article.article_id) == article
