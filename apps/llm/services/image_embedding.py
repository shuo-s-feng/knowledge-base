from __future__ import annotations

import logging

from apps.core.config import KBConfig, get_kb_config

logger = logging.getLogger("apps.llm")


class ImageEmbeddingService:
    """Multimodal embeddings using jina-clip-v2 via SentenceTransformers."""

    def __init__(self, config: KBConfig | None = None):
        self._config = config or get_kb_config()
        self._model = None

    def _load_model(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            model_id = self._config.image_embedding_model
            device = self._config.image_embedding_device
            logger.info("Loading image embedding model: %s on %s", model_id, device)
            self._model = SentenceTransformer(
                model_id,
                device=device,
                trust_remote_code=True,
            )
        return self._model

    def embed_images(self, image_paths: list[str]) -> list[list[float]]:
        """Embed images into the shared CLIP vector space."""
        from PIL import Image as PILImage

        model = self._load_model()
        images = [PILImage.open(p).convert("RGB") for p in image_paths]
        embeddings = model.encode(images, normalize_embeddings=True)
        return embeddings.tolist()

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embed text queries into the shared CLIP vector space."""
        model = self._load_model()
        embeddings = model.encode(texts, normalize_embeddings=True)
        return embeddings.tolist()

    @property
    def embedding_dim(self) -> int:
        model = self._load_model()
        dim = model.get_sentence_embedding_dimension()
        if dim is None:
            # Fallback: encode a dummy text to determine dimension
            emb = model.encode(["test"], normalize_embeddings=True)
            dim = emb.shape[1]
        return dim
