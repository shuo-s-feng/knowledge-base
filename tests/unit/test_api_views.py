"""Tests for API views (query + ingest)."""

from unittest.mock import MagicMock, patch

import pytest
from rest_framework.test import APIClient

from apps.jobs.services.ingest_worker import ingest_raw_text
from apps.notes.services.atomic_splitter import NoteDraft
from apps.retrieval.services.query_service import QueryResponse

_PATCH_VECTORS = "apps.jobs.services.ingest_worker._index_vectors"
_PATCH_GRAPH = "apps.jobs.services.ingest_worker._index_graph"
_PATCH_LLM = "apps.jobs.services.ingest_worker._get_llm_service_optional"


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def mock_query_service():
    """Return a MagicMock QueryService whose answer_query returns a valid response."""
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
def test_query_view_200(api_client, mock_query_service):
    """POST /api/query with a valid query returns 200."""
    with patch(
        "apps.jobs.services.ingest_worker.build_query_service",
        return_value=mock_query_service,
    ):
        resp = api_client.post(
            "/api/query",
            {"query": "test"},
            format="json",
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["mode_used"] == "semantic"
    assert "answer" in data


def test_query_view_missing_query_400(api_client):
    """POST /api/query with empty body returns 400."""
    with patch(
        "apps.jobs.services.ingest_worker.build_query_service",
        return_value=MagicMock(),
    ):
        resp = api_client.post("/api/query", {}, format="json")

    assert resp.status_code == 400


@pytest.mark.django_db
def test_ingest_raw_view_202(api_client):
    """POST /api/ingest/raw with valid payload returns 202."""
    with patch("apps.api.views.ingest._run_ingest_in_background"):
        resp = api_client.post(
            "/api/ingest/raw",
            {"text": "hello", "title": "Test"},
            format="json",
        )

    assert resp.status_code == 202
    data = resp.json()
    assert "job_id" in data
    assert data["status"] == "queued"
    assert data["deduplicated"] is False


def test_ingest_raw_view_missing_text_400(api_client):
    """POST /api/ingest/raw with empty body returns 400."""
    resp = api_client.post("/api/ingest/raw", {}, format="json")
    assert resp.status_code == 400


@pytest.mark.django_db
def test_duplicate_ingest_returns_existing_ids_and_job_result(api_client, kb_config_override):
    with (
        patch(_PATCH_VECTORS),
        patch(_PATCH_GRAPH),
        patch(_PATCH_LLM, return_value=None),
    ):
        result = ingest_raw_text(text="Duplicate body", title="Duplicate")

    resp = api_client.post(
        "/api/ingest/raw",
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
    assert job_data["result"]["deduplicated"] is True
    assert job_data["result"]["note_ids"] == result["note_ids"]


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
            "apps.jobs.services.ingest_worker.split_into_atomic_notes",
            return_value=shared_draft,
        ),
    ):
        first = ingest_raw_text(text="API article one", title="One")
        second = ingest_raw_text(text="API article two", title="Two")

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
def test_duplicate_updates_return_409(api_client, kb_config_override):
    with (
        patch(_PATCH_VECTORS),
        patch(_PATCH_GRAPH),
        patch(_PATCH_LLM, return_value=None),
    ):
        first = ingest_raw_text(text="First api note body", title="First")
        second = ingest_raw_text(text="Second api note body", title="Second")

    article_resp = api_client.put(
        f"/api/articles/{first['article_id']}",
        {"raw_text": "Second api note body"},
        format="json",
    )
    assert article_resp.status_code == 409
    assert article_resp.json()["conflict"]["existing_id"] == second["article_id"]

    note_resp = api_client.put(
        f"/api/notes/{first['note_ids'][0]}",
        {"body": "Second api note body"},
        format="json",
    )
    assert note_resp.status_code == 409
    assert note_resp.json()["conflict"]["existing_id"] == second["note_ids"][0]
