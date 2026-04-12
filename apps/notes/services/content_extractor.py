"""Extract main content from web pages, stripping navigation and boilerplate."""

from __future__ import annotations

import logging

import trafilatura

logger = logging.getLogger("apps.notes")


def extract_web_content(url: str, *, raw_fallback: str = "") -> str:
    """Fetch *url* and return only the main article body as clean text.

    Uses trafilatura to strip navigation, sidebars, footers, and other
    boilerplate.  Falls back to *raw_fallback* (the original scraped text)
    when extraction fails or returns nothing useful.

    Returns:
        Cleaned main-content text (markdown-flavoured where possible).
    """
    try:
        downloaded = trafilatura.fetch_url(url)
        if not downloaded:
            logger.warning("content_extractor: failed to download %s", url)
            return raw_fallback

        extracted = trafilatura.extract(
            downloaded,
            include_links=True,
            include_images=True,
            include_tables=True,
            output_format="txt",
            favor_precision=True,
        )

        if not extracted or len(extracted.strip()) < 100 or _is_junk(extracted):
            logger.warning(
                "content_extractor: extraction unusable for %s (%d chars), using fallback",
                url,
                len(extracted or ""),
            )
            return raw_fallback

        logger.info(
            "content_extractor: extracted %d chars from %s (raw was %d chars)",
            len(extracted),
            url,
            len(raw_fallback),
        )
        return extracted

    except Exception:
        logger.exception("content_extractor: error extracting %s", url)
        return raw_fallback


# Phrases that indicate the extractor grabbed session/login noise, not content.
_JUNK_PHRASES = [
    "you signed in with another tab",
    "you signed out in another tab",
    "you switched accounts on another tab",
    "reload to refresh your session",
]


def _is_junk(text: str) -> bool:
    """Return True if *text* looks like session/login boilerplate, not content."""
    lower = text.lower()
    matches = sum(1 for p in _JUNK_PHRASES if p in lower)
    # If the majority of the text is junk phrases, reject it.
    return matches >= 2
