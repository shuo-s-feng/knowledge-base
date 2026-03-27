from __future__ import annotations

from typing import Protocol


class LLMService(Protocol):
    """Protocol for LLM backends."""

    def complete(self, messages: list[dict], **kwargs) -> str:
        """Generate a completion from chat messages.

        Args:
            messages: List of {"role": str, "content": str} dicts.

        Returns:
            The assistant's response text.
        """
        ...

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of texts.

        Returns:
            List of embedding vectors.
        """
        ...

    @property
    def embedding_dim(self) -> int:
        """Return the dimensionality of embedding vectors."""
        ...


class EmbeddingService(Protocol):
    """Protocol for standalone embedding backends."""

    def embed(self, texts: list[str]) -> list[list[float]]:
        ...

    @property
    def embedding_dim(self) -> int:
        ...
