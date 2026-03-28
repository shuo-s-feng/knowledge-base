import json
from unittest.mock import MagicMock, patch

import pytest

from apps.core.config import KBConfig


def _make_service():
    """Create GptOssLLMService with a mocked httpx client."""
    from apps.llm.services.gpt_oss import GptOssLLMService

    config = KBConfig(llm_base_url="http://fake:8000/v1", llm_model="test-model")
    with patch("apps.llm.services.gpt_oss.httpx.Client") as MockClient:
        mock_client = MagicMock()
        MockClient.return_value = mock_client
        svc = GptOssLLMService(config)
        svc._client = mock_client
    return svc, mock_client


def test_complete_sends_correct_payload():
    svc, client = _make_service()
    client.post.return_value = MagicMock(
        json=lambda: {"choices": [{"message": {"content": "answer"}}]},
        raise_for_status=lambda: None,
    )

    svc.complete([{"role": "user", "content": "hello"}])

    call_kwargs = client.post.call_args
    payload = call_kwargs.kwargs["json"] if "json" in call_kwargs.kwargs else call_kwargs[1]["json"]
    assert payload["model"] == "test-model"
    assert payload["messages"][0]["content"] == "hello"


def test_complete_returns_content():
    svc, client = _make_service()
    client.post.return_value = MagicMock(
        json=lambda: {"choices": [{"message": {"content": "the answer"}}]},
        raise_for_status=lambda: None,
    )

    result = svc.complete([{"role": "user", "content": "q"}])
    assert result == "the answer"


def test_health_true_on_success():
    svc, client = _make_service()
    client.get.return_value = MagicMock(raise_for_status=lambda: None)

    assert svc.health() is True


def test_health_false_on_failure():
    svc, client = _make_service()
    client.get.side_effect = Exception("connection refused")

    assert svc.health() is False


def test_complete_json_parses():
    svc, client = _make_service()
    client.post.return_value = MagicMock(
        json=lambda: {"choices": [{"message": {"content": '{"key": "val"}'}}]},
        raise_for_status=lambda: None,
    )

    result = svc.complete_json([{"role": "user", "content": "q"}])
    assert result == {"key": "val"}


def test_complete_json_strips_fences():
    svc, client = _make_service()
    client.post.return_value = MagicMock(
        json=lambda: {"choices": [{"message": {"content": '```json\n{"k": "v"}\n```'}}]},
        raise_for_status=lambda: None,
    )

    result = svc.complete_json([{"role": "user", "content": "q"}])
    assert result == {"k": "v"}


def test_complete_json_invalid_raises():
    svc, client = _make_service()
    client.post.return_value = MagicMock(
        json=lambda: {"choices": [{"message": {"content": "not json at all"}}]},
        raise_for_status=lambda: None,
    )

    with pytest.raises(json.JSONDecodeError):
        svc.complete_json([{"role": "user", "content": "q"}])
