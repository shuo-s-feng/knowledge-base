from __future__ import annotations

import json
import logging

import httpx

from apps.core.config import KBConfig, get_kb_config

logger = logging.getLogger("apps.llm")


class GptOssLLMService:
    """LLM service backed by a vLLM-compatible OpenAI endpoint."""

    def __init__(self, config: KBConfig | None = None):
        self._config = config or get_kb_config()
        self._client = httpx.Client(
            base_url=self._config.llm_base_url,
            timeout=120.0,
        )

    def complete(self, messages: list[dict], **kwargs) -> str:
        """Call the chat completions endpoint."""
        payload = {
            "model": self._config.llm_model,
            "messages": messages,
            **kwargs,
        }
        resp = self._client.post("/chat/completions", json=payload)
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]

    def health(self) -> bool:
        try:
            resp = self._client.get("/models")
            resp.raise_for_status()
            return True
        except Exception:
            return False

    def complete_json(self, messages: list[dict], **kwargs) -> dict:
        """Call completions and parse the result as JSON."""
        raw = self.complete(messages, **kwargs)
        # Try to extract JSON from the response
        raw = raw.strip()
        if raw.startswith("```json"):
            raw = raw[7:]
        if raw.startswith("```"):
            raw = raw[3:]
        if raw.endswith("```"):
            raw = raw[:-3]
        return json.loads(raw.strip(), strict=False)


class LocalEmbeddingService:
    """Embedding service using SentenceTransformers locally."""

    def __init__(self, config: KBConfig | None = None):
        self._config = config or get_kb_config()
        self._model = None

    def _load_model(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            logger.info("Loading embedding model: %s", self._config.embedding_model)
            self._model = SentenceTransformer(
                self._config.embedding_model,
                device=self._config.embedding_device,
            )
        return self._model

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of texts using the local model."""
        model = self._load_model()
        embeddings = model.encode(texts, normalize_embeddings=True)
        return embeddings.tolist()

    @property
    def embedding_dim(self) -> int:
        model = self._load_model()
        return model.get_sentence_embedding_dimension()
