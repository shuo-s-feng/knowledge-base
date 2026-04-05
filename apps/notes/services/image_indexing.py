from __future__ import annotations

import logging

from django.utils import timezone

from apps.core.config import get_kb_config
from apps.notes.models import Image

logger = logging.getLogger("apps.notes")


def index_image(image_id: str, config=None) -> None:
    """Analyze (caption + OCR) and embed a single image."""
    config = config or get_kb_config()
    if not config.enable_image_understanding:
        return

    image = Image.objects.get(pk=image_id)
    if image.analyzed_at is not None:
        return

    # 1. Analyze: caption + OCR
    from apps.llm.services.image_analysis import ImageAnalysisService

    analyzer = ImageAnalysisService(config)
    result = analyzer.analyze(image.filename)

    image.caption = result["caption"]
    image.ocr_text = result["ocr_text"]
    image.description = result["description"]
    image.caption_model = config.image_caption_model
    image.analyzed_at = timezone.now()
    image.save()

    logger.info("Analyzed image %s: caption=%d chars, ocr=%d chars",
                image_id, len(image.caption), len(image.ocr_text))

    # 2. Embed and upsert to Qdrant
    from apps.llm.services.image_embedding import ImageEmbeddingService
    from apps.vector.services.collections import ensure_image_vectors_collection
    from apps.vector.services.qdrant_client import QdrantAdapter
    from apps.vector.services.writer import upsert_image_vectors

    embedder = ImageEmbeddingService(config)
    embeddings = embedder.embed_images([image.filename])

    adapter = QdrantAdapter(config)
    ensure_image_vectors_collection(adapter, embedder.embedding_dim)
    upsert_image_vectors(
        adapter,
        [_image_to_dict(image)],
        embeddings,
    )

    logger.info("Indexed image %s into vector store", image_id)


def index_article_images(article_id: str, config=None) -> None:
    """Index all images belonging to an article."""
    config = config or get_kb_config()
    if not config.enable_image_understanding:
        return

    for image in Image.objects.filter(article_id=article_id):
        try:
            index_image(image.image_id, config)
        except Exception as exc:
            logger.warning("Image indexing failed for %s: %s", image.image_id, exc)


def _image_to_dict(image: Image) -> dict:
    return {
        "image_id": image.image_id,
        "article_id": image.article_id or "",
        "caption": image.caption,
        "description": image.description,
        "content_type": image.content_type,
    }
