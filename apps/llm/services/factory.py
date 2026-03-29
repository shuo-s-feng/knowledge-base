from __future__ import annotations


def get_optional_llm_service():
    """Try to create an LLM service, return None if unavailable."""
    try:
        from apps.core.config import get_kb_config
        from apps.llm.services.gpt_oss import GptOssLLMService

        config = get_kb_config()
        service = GptOssLLMService(config)
        return service if service.health() else None
    except Exception:
        return None
