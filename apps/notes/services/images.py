from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path

from ulid import ULID

from apps.core.config import get_kb_config
from apps.notes.models import Image


def generate_image_id() -> str:
    return f"img_{ULID()}"


def compute_image_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sanitize_filename(name: str) -> str:
    name = re.sub(r"[^\w.\-]", "_", name)
    return name[:80] or "image"


def save_image(
    image_bytes: bytes,
    filename: str,
    content_type: str,
    *,
    original_url: str = "",
    article_id: str | None = None,
    workspace_path: Path | None = None,
) -> tuple[str, Path]:
    """Save image to workspace/images/<YYYY>/<image_id>-<slug>.<ext>.

    Deduplicates by content hash — returns existing image_id if already stored.
    Returns (image_id, filepath).
    """
    if workspace_path is None:
        workspace_path = get_kb_config().workspace_path

    content_hash = compute_image_hash(image_bytes)

    existing = Image.objects.filter(content_hash=content_hash).first()
    if existing:
        return existing.image_id, Path(existing.filename)

    image_id = generate_image_id()
    year_str = datetime.now(timezone.utc).strftime("%Y")
    safe_name = _sanitize_filename(filename)

    images_dir = Path(workspace_path) / "images" / year_str
    images_dir.mkdir(parents=True, exist_ok=True)

    filepath = images_dir / f"{image_id}-{safe_name}"
    filepath.write_bytes(image_bytes)

    Image.objects.create(
        image_id=image_id,
        original_url=original_url,
        filename=str(filepath),
        content_hash=content_hash,
        content_type=content_type,
        size_bytes=len(image_bytes),
        article_id=article_id,
    )

    return image_id, filepath


def get_image_path(image_id: str) -> Path | None:
    image = Image.objects.filter(pk=image_id).first()
    if image is None:
        return None
    path = Path(image.filename)
    return path if path.exists() else None


def delete_image(image_id: str) -> None:
    image = Image.objects.filter(pk=image_id).first()
    if image is None:
        return
    path = Path(image.filename)
    if path.exists():
        path.unlink()
    image.delete()
