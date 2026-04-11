"""Tests for API views (query, article creation, and article mutations)."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from rest_framework.test import APIClient

from apps.core.errors import DuplicateContentError
from apps.jobs.services.job_runner import run_job
from apps.notes.models import Article, NoteFile
from apps.notes.services.article_creation import create_article_from_text
from apps.notes.services.atomic_splitter import NoteDraft
from apps.retrieval.services.query_service import QueryResponse

_PATCH_VECTORS = "apps.notes.services.article_creation.index_note_vectors"
_PATCH_GRAPH = "apps.notes.services.article_creation.index_note_graph"
_PATCH_LLM = "apps.notes.services.article_creation.get_optional_llm_service"
_PATCH_ARTICLE_UNLINK = "apps.notes.services.article_lifecycle._unlink_note_source"
_PATCH_ARTICLE_SOURCE_DELETE = "apps.notes.services.article_lifecycle._delete_source_node"


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def mock_query_service():
    service = MagicMock()
    service.answer_query.return_value = QueryResponse(
        query_id="test-qid",
        mode_used="semantic",
        summary="Test summary",
        answer="Test answer",
        supporting_notes=[],
        provenance=[],
        conflicts=[],
        latency_ms=42,
    )
    return service


@pytest.mark.django_db
def test_query_view_202(api_client, mock_query_service):
    with (
        patch("apps.api.views.query.start_job_in_background"),
    ):
        resp = api_client.post("/api/query", {"query": "test"}, format="json")

    assert resp.status_code == 202
    data = resp.json()
    assert "job_id" in data
    assert data["status"] == "queued"

    with patch(
        "apps.retrieval.services.factory.build_query_service",
        return_value=mock_query_service,
    ):
        run_job(data["job_id"])

    job_resp = api_client.get(f"/api/jobs/{data['job_id']}")
    assert job_resp.status_code == 200
    job_data = job_resp.json()
    assert job_data["status"] == "completed"
    assert job_data["result"]["mode_used"] == "semantic"
    assert "answer" in job_data["result"]


def test_query_view_missing_query_400(api_client):
    with patch(
        "apps.retrieval.services.factory.build_query_service",
        return_value=MagicMock(),
    ):
        resp = api_client.post("/api/query", {}, format="json")

    assert resp.status_code == 400


@pytest.mark.django_db
def test_article_creation_view_202(api_client):
    with patch("apps.api.views.articles.start_job_in_background"):
        resp = api_client.post(
            "/api/articles",
            {"text": "hello", "title": "Test"},
            format="json",
        )

    assert resp.status_code == 202
    data = resp.json()
    assert "job_id" in data
    assert "article_id" in data
    assert data["status"] == "queued"
    assert data["deduplicated"] is False

    job_resp = api_client.get(f"/api/jobs/{data['job_id']}")
    assert job_resp.status_code == 200
    assert job_resp.json()["job_type"] == "create_article"


def test_article_creation_view_missing_text_400(api_client):
    resp = api_client.post("/api/articles", {}, format="json")
    assert resp.status_code == 400


def test_ingest_routes_are_removed(api_client):
    assert api_client.post("/api/ingest/raw", {"text": "hello"}, format="json").status_code == 404
    assert api_client.post("/api/ingest/file", {}, format="multipart").status_code == 404


@pytest.mark.django_db
def test_duplicate_article_creation_returns_existing_ids_and_job_result(api_client, kb_config_override):
    with (
        patch(_PATCH_VECTORS),
        patch(_PATCH_GRAPH),
        patch(_PATCH_LLM, return_value=None),
    ):
        result = create_article_from_text(text="Duplicate body", title="Duplicate")
        article = Article.objects.get(pk=result["article_id"])

    snapshot_path = Path(article.article_path)
    snapshot_path.unlink()
    article.article_path = None
    article.save(update_fields=["article_path"])

    resp = api_client.post(
        "/api/articles",
        {"text": "Duplicate body", "title": "Duplicate"},
        format="json",
    )

    assert resp.status_code == 202
    data = resp.json()
    assert data["status"] == "completed"
    assert data["deduplicated"] is True
    assert data["article_id"] == result["article_id"]
    assert data["note_ids"] == result["note_ids"]

    job_resp = api_client.get(f"/api/jobs/{data['job_id']}")
    assert job_resp.status_code == 200
    job_data = job_resp.json()
    assert job_data["job_type"] == "create_article"
    assert job_data["result"]["deduplicated"] is True
    assert job_data["result"]["note_ids"] == result["note_ids"]

    article.refresh_from_db()
    assert article.article_path
    restored_path = Path(article.article_path)
    assert restored_path.exists()
    assert "Duplicate body" in restored_path.read_text(encoding="utf-8")


@pytest.mark.django_db
def test_note_responses_include_linked_article_metadata(api_client, kb_config_override):
    shared_draft = [
        NoteDraft(
            title="Shared API Note",
            body="Shared API note body.",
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
        first = create_article_from_text(text="API article one", title="One")
        second = create_article_from_text(text="API article two", title="Two")

    note_id = first["note_ids"][0]

    detail = api_client.get(f"/api/notes/{note_id}")
    assert detail.status_code == 200
    detail_data = detail.json()
    assert detail_data["article_count"] == 2
    assert sorted(detail_data["article_ids"]) == sorted(
        [first["article_id"], second["article_id"]]
    )

    listing = api_client.get("/api/notes")
    assert listing.status_code == 200
    listing_item = next(item for item in listing.json() if item["note_id"] == note_id)
    assert listing_item["article_count"] == 2


@pytest.mark.django_db
def test_article_update_queues_metadata_only_job(api_client, kb_config_override):
    with (
        patch(_PATCH_VECTORS),
        patch(_PATCH_GRAPH),
        patch(_PATCH_LLM, return_value=None),
    ):
        article = create_article_from_text(text="Metadata only body", title="Original")

    with patch("apps.api.views.articles.start_job_in_background"):
        article_resp = api_client.put(
            f"/api/articles/{article['article_id']}",
            {"title": "Renamed", "tags": ["updated"]},
            format="json",
        )

    assert article_resp.status_code == 202
    article_data = article_resp.json()
    assert article_data["status"] == "queued"

    detail_before = api_client.get(f"/api/articles/{article['article_id']}")
    assert detail_before.status_code == 200
    assert detail_before.json()["title"] == "Original"

    run_job(article_data["job_id"])

    job_resp = api_client.get(f"/api/jobs/{article_data['job_id']}")
    assert job_resp.status_code == 200
    job_data = job_resp.json()
    assert job_data["job_type"] == "update_article"
    assert job_data["status"] == "completed"
    assert job_data["result"]["text_changed"] is False
    assert job_data["result"]["note_ids"] == article["note_ids"]

    detail_after = api_client.get(f"/api/articles/{article['article_id']}")
    assert detail_after.status_code == 200
    assert detail_after.json()["title"] == "Renamed"
    assert detail_after.json()["tags"] == ["updated"]


@pytest.mark.django_db
def test_article_update_with_new_text_rebuilds_notes(api_client, kb_config_override):
    with (
        patch(_PATCH_VECTORS),
        patch(_PATCH_GRAPH),
        patch(_PATCH_LLM, return_value=None),
    ):
        article = create_article_from_text(text="Original article body", title="Original")

    with patch("apps.api.views.articles.start_job_in_background"):
        article_resp = api_client.put(
            f"/api/articles/{article['article_id']}",
            {"raw_text": "Completely new content about machine learning."},
            format="json",
        )

    assert article_resp.status_code == 202
    job_id = article_resp.json()["job_id"]

    detail_before = api_client.get(f"/api/articles/{article['article_id']}")
    assert detail_before.status_code == 200
    assert detail_before.json()["raw_text"] == "Original article body"

    with (
        patch(_PATCH_VECTORS),
        patch(_PATCH_GRAPH),
        patch(_PATCH_LLM, return_value=None),
        patch(_PATCH_ARTICLE_UNLINK),
        patch(_PATCH_ARTICLE_SOURCE_DELETE),
    ):
        run_job(job_id)

    job_resp = api_client.get(f"/api/jobs/{job_id}")
    assert job_resp.status_code == 200
    job_data = job_resp.json()
    assert job_data["status"] == "completed"
    assert job_data["result"]["text_changed"] is True
    assert job_data["result"]["note_ids"]

    detail_after = api_client.get(f"/api/articles/{article['article_id']}")
    assert detail_after.status_code == 200
    assert detail_after.json()["raw_text"] == "Completely new content about machine learning."
    assert job_data["result"]["note_ids"] == [
        note["note_id"] for note in detail_after.json()["notes"]
    ]
    for old_note_id in article["note_ids"]:
        assert not NoteFile.objects.filter(pk=old_note_id).exists()


@pytest.mark.django_db
def test_duplicate_article_updates_fail_via_job_status(api_client, kb_config_override):
    with (
        patch(_PATCH_VECTORS),
        patch(_PATCH_GRAPH),
        patch(_PATCH_LLM, return_value=None),
    ):
        first = create_article_from_text(text="First api note body", title="First")
        second = create_article_from_text(text="Second api note body", title="Second")

    with patch("apps.api.views.articles.start_job_in_background"):
        article_resp = api_client.put(
            f"/api/articles/{first['article_id']}",
            {"raw_text": "Second api note body"},
            format="json",
        )

    assert article_resp.status_code == 202
    job_id = article_resp.json()["job_id"]

    with pytest.raises(DuplicateContentError):
        run_job(job_id)

    job_resp = api_client.get(f"/api/jobs/{job_id}")
    assert job_resp.status_code == 200
    job_data = job_resp.json()
    assert job_data["status"] == "failed"
    assert job_data["result"]["conflict"]["existing_id"] == second["article_id"]

    detail_after = api_client.get(f"/api/articles/{first['article_id']}")
    assert detail_after.status_code == 200
    assert detail_after.json()["raw_text"] == "First api note body"

    note_resp = api_client.put(
        f"/api/notes/{first['note_ids'][0]}",
        {"body": "Second api note body"},
        format="json",
    )
    assert note_resp.status_code == 409
    assert note_resp.json()["conflict"]["existing_id"] == second["note_ids"][0]


@pytest.mark.django_db
def test_article_mutation_conflicts_while_job_is_in_flight(api_client, kb_config_override):
    with (
        patch(_PATCH_VECTORS),
        patch(_PATCH_GRAPH),
        patch(_PATCH_LLM, return_value=None),
    ):
        article = create_article_from_text(text="Inflight body", title="Inflight")

    with patch("apps.api.views.articles.start_job_in_background"):
        first_resp = api_client.put(
            f"/api/articles/{article['article_id']}",
            {"title": "Queued update"},
            format="json",
        )
        delete_resp = api_client.delete(f"/api/articles/{article['article_id']}")
        second_update = api_client.put(
            f"/api/articles/{article['article_id']}",
            {"title": "Another update"},
            format="json",
        )

    assert first_resp.status_code == 202
    first_job_id = first_resp.json()["job_id"]
    assert delete_resp.status_code == 409
    assert delete_resp.json()["conflict"]["job_id"] == first_job_id
    assert second_update.status_code == 409
    assert second_update.json()["conflict"]["job_id"] == first_job_id


@pytest.mark.django_db
def test_article_delete_queues_job_and_remains_visible_until_completion(api_client, kb_config_override):
    with (
        patch(_PATCH_VECTORS),
        patch(_PATCH_GRAPH),
        patch(_PATCH_LLM, return_value=None),
    ):
        article = create_article_from_text(text="Delete me body", title="Delete Me")

    with patch("apps.api.views.articles.start_job_in_background"):
        delete_resp = api_client.delete(f"/api/articles/{article['article_id']}")

    assert delete_resp.status_code == 202
    delete_data = delete_resp.json()
    assert delete_data["status"] == "queued"

    detail_before = api_client.get(f"/api/articles/{article['article_id']}")
    assert detail_before.status_code == 200

    with (
        patch(_PATCH_ARTICLE_UNLINK),
        patch(_PATCH_ARTICLE_SOURCE_DELETE),
    ):
        run_job(delete_data["job_id"])

    detail_after = api_client.get(f"/api/articles/{article['article_id']}")
    assert detail_after.status_code == 404

    job_resp = api_client.get(f"/api/jobs/{delete_data['job_id']}")
    assert job_resp.status_code == 200
    job_data = job_resp.json()
    assert job_data["status"] == "completed"
    assert job_data["job_type"] == "delete_article"
    assert job_data["result"]["deleted"] is True
    assert sorted(job_data["result"]["note_ids"]) == sorted(article["note_ids"])
    assert sorted(job_data["result"]["deleted_note_ids"]) == sorted(article["note_ids"])


@pytest.mark.django_db
def test_missing_article_mutations_return_404(api_client):
    update_resp = api_client.put(
        "/api/articles/article_missing",
        {"title": "Missing"},
        format="json",
    )
    assert update_resp.status_code == 404

    delete_resp = api_client.delete("/api/articles/article_missing")
    assert delete_resp.status_code == 404
