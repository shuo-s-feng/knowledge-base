from __future__ import annotations

import logging
import mimetypes
import re
import urllib.request
from pathlib import PurePosixPath
from urllib.parse import urlparse

from apps.notes.services.images import save_image

logger = logging.getLogger("apps.notes")

_MD_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")
_HTML_IMG_RE = re.compile(r'<img\s[^>]*src=["\']([^"\']+)["\']', re.IGNORECASE)

_MAX_IMAGE_SIZE = 10 * 1024 * 1024  # 10 MB
_DOWNLOAD_TIMEOUT = 15  # seconds


def _is_external_url(url: str) -> bool:
    if url.startswith("/api/images/"):
        return False
    if url.startswith("data:"):
        return False
    return url.startswith("http://") or url.startswith("https://")


def _filename_from_url(url: str) -> str:
    parsed = urlparse(url)
    name = PurePosixPath(parsed.path).name
    return name or "image"


def _guess_content_type(url: str, headers: dict | None = None) -> str:
    if headers:
        ct = headers.get("Content-Type", "")
        if ct and ct.startswith("image/"):
            return ct.split(";")[0].strip()
    guessed, _ = mimetypes.guess_type(url)
    return guessed or "image/png"


def _download_image(url: str) -> tuple[bytes, str] | None:
    """Download an image, returning (bytes, content_type) or None on failure."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "KnowledgeBase/1.0"})
        with urllib.request.urlopen(req, timeout=_DOWNLOAD_TIMEOUT) as resp:
            content_type = _guess_content_type(url, dict(resp.headers))
            data = resp.read(_MAX_IMAGE_SIZE + 1)
            if len(data) > _MAX_IMAGE_SIZE:
                logger.warning("Image too large (>%d bytes), skipping: %s", _MAX_IMAGE_SIZE, url)
                return None
            return data, content_type
    except Exception:
        logger.warning("Failed to download image: %s", url, exc_info=True)
        return None


def extract_and_localize_images(
    text: str,
    article_id: str | None = None,
) -> str:
    """Find image references in text, download external images,
    store locally, and rewrite URLs to local serving endpoints.

    Handles markdown ![alt](url) and HTML <img src="url">.
    On download failure, the original URL is left intact.
    """
    url_map: dict[str, str] = {}

    def _localize(url: str) -> str:
        if url in url_map:
            return url_map[url]
        if not _is_external_url(url):
            return url

        result = _download_image(url)
        if result is None:
            url_map[url] = url
            return url

        data, content_type = result
        filename = _filename_from_url(url)
        image_id, _ = save_image(
            data,
            filename,
            content_type,
            original_url=url,
            article_id=article_id,
        )
        local_url = f"/api/images/{image_id}"
        url_map[url] = local_url
        return local_url

    def _replace_md(match: re.Match) -> str:
        alt = match.group(1)
        url = match.group(2)
        new_url = _localize(url)
        return f"![{alt}]({new_url})"

    text = _MD_IMAGE_RE.sub(_replace_md, text)

    def _replace_html(match: re.Match) -> str:
        url = match.group(1)
        new_url = _localize(url)
        return match.group(0).replace(url, new_url)

    text = _HTML_IMG_RE.sub(_replace_html, text)

    return text
