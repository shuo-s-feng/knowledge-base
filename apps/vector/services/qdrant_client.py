from __future__ import annotations

import logging

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

from apps.core.config import KBConfig, get_kb_config

logger = logging.getLogger("apps.vector")


class QdrantAdapter:
    """Thin wrapper around QdrantClient for the knowledge base."""

    def __init__(self, config: KBConfig | None = None):
        self._config = config or get_kb_config()
        self._client = QdrantClient(
            url=self._config.qdrant_url,
            timeout=30,
            check_compatibility=False,
        )

    @property
    def client(self) -> QdrantClient:
        return self._client

    def health(self) -> bool:
        try:
            self._client.get_collections()
            return True
        except Exception:
            return False

    def ensure_collection(self, name: str, vector_size: int) -> None:
        """Create a collection if it doesn't already exist."""
        collections = self._client.get_collections().collections
        existing_names = {c.name for c in collections}

        if name in existing_names:
            logger.debug("Collection '%s' already exists", name)
            return

        logger.info("Creating collection '%s' with vector_size=%d", name, vector_size)
        self._client.create_collection(
            collection_name=name,
            vectors_config=VectorParams(
                size=vector_size,
                distance=Distance.COSINE,
            ),
        )

    def delete_collection(self, name: str) -> None:
        """Delete a collection if it exists."""
        try:
            self._client.delete_collection(name)
        except Exception:
            pass
