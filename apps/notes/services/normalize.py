import hashlib
import re

from apps.notes.services.language import detect_language


def normalize_text(
    text: str,
    source_uri: str | None = None,
    source_type: str = "article",
    title: str | None = None,
) -> dict:
    """Normalize raw input text into a structured document dict.

    Strips common boilerplate, detects language, computes content hash.
    """
    cleaned = _strip_boilerplate(text)
    language = detect_language(cleaned)
    content_hash = hashlib.sha256(cleaned.encode("utf-8")).hexdigest()

    if not title:
        title = _extract_title(cleaned)

    return {
        "title": title,
        "body": cleaned,
        "language": language,
        "source_type": source_type,
        "source_uri": source_uri or "",
        "content_hash": content_hash,
    }


def _strip_boilerplate(text: str) -> str:
    """Remove common boilerplate patterns from raw text."""
    # Normalize line endings
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # Collapse 3+ blank lines to 2
    text = re.sub(r"\n{3,}", "\n\n", text)

    # Strip leading/trailing whitespace
    text = text.strip()

    return text


def _extract_title(text: str) -> str:
    """Extract a title from the first heading or first line of text."""
    # Try markdown heading
    match = re.match(r"^#\s+(.+)$", text, re.MULTILINE)
    if match:
        return match.group(1).strip()

    # Fall back to first non-empty line
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped:
            # Truncate long first lines
            return stripped[:120]

    return "Untitled"
