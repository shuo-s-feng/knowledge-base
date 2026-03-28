"""Tests for API views (query + ingest)."""

from unittest.mock import MagicMock, patch

import pytest
from rest_framework.test import APIClient

from apps.retrieval.services.query_service import QueryResponse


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
    with (
        patch("apps.jobs.services.ingest_worker.run_ingest_job"),
    ):
        resp = api_client.post(
            "/api/ingest/raw",
            {"text": "hello", "title": "Test"},
            format="json",
        )

    assert resp.status_code == 202
    data = resp.json()
    assert "job_id" in data
    assert "status" in data


def test_ingest_raw_view_missing_text_400(api_client):
    """POST /api/ingest/raw with empty body returns 400."""
    resp = api_client.post("/api/ingest/raw", {}, format="json")
    assert resp.status_code == 400
