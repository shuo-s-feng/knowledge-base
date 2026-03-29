from __future__ import annotations

import asyncio

import pytest

pytest.importorskip("mcp.server.fastmcp")

import mcp_kb_server


class _FakeResponse:
    def __init__(self, text: str):
        self.text = text

    def raise_for_status(self) -> None:
        return None


def test_kb_create_article_returns_raw_job_payload(monkeypatch):
    calls: dict = {}

    class _FakeClient:
        def __init__(self, *args, **kwargs):
            calls["base_url"] = kwargs["base_url"]
            calls["timeout"] = kwargs["timeout"]

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, path, json):
            calls["path"] = path
            calls["json"] = json
            return _FakeResponse('{"article_id":"article_1","job_id":"job_1","status":"queued"}')

    monkeypatch.setattr(mcp_kb_server.httpx, "AsyncClient", _FakeClient)

    result = asyncio.run(
        mcp_kb_server.kb_create_article(
            "Article body",
            title="Article title",
            source_type="article",
            source_uri="https://example.com/article",
        )
    )

    assert result == '{"article_id":"article_1","job_id":"job_1","status":"queued"}'
    assert calls["base_url"] == mcp_kb_server.DJANGO_BASE
    assert calls["timeout"] == 30
    assert calls["path"] == "/articles"
    assert calls["json"] == {
        "text": "Article body",
        "title": "Article title",
        "source_type": "article",
        "source_uri": "https://example.com/article",
    }


def test_kb_update_article_returns_raw_job_payload(monkeypatch):
    calls: dict = {}

    class _FakeClient:
        def __init__(self, *args, **kwargs):
            calls["base_url"] = kwargs["base_url"]
            calls["timeout"] = kwargs["timeout"]

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def put(self, path, json):
            calls["path"] = path
            calls["json"] = json
            return _FakeResponse('{"article_id":"article_1","job_id":"job_1","status":"queued"}')

    monkeypatch.setattr(mcp_kb_server.httpx, "AsyncClient", _FakeClient)

    result = asyncio.run(mcp_kb_server.kb_update_article("article_1", title="Renamed"))

    assert result == '{"article_id":"article_1","job_id":"job_1","status":"queued"}'
    assert calls["base_url"] == mcp_kb_server.DJANGO_BASE
    assert calls["timeout"] == 60
    assert calls["path"] == "/articles/article_1"
    assert calls["json"] == {"title": "Renamed"}


def test_kb_delete_article_returns_raw_job_payload(monkeypatch):
    calls: dict = {}

    class _FakeClient:
        def __init__(self, *args, **kwargs):
            calls["base_url"] = kwargs["base_url"]
            calls["timeout"] = kwargs["timeout"]

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def delete(self, path):
            calls["path"] = path
            return _FakeResponse('{"article_id":"article_1","job_id":"job_2","status":"queued"}')

    monkeypatch.setattr(mcp_kb_server.httpx, "AsyncClient", _FakeClient)

    result = asyncio.run(mcp_kb_server.kb_delete_article("article_1"))

    assert result == '{"article_id":"article_1","job_id":"job_2","status":"queued"}'
    assert calls["base_url"] == mcp_kb_server.DJANGO_BASE
    assert calls["timeout"] == 30
    assert calls["path"] == "/articles/article_1"
