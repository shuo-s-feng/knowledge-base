import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path

from ulid import ULID

from apps.core.config import get_kb_config
from apps.notes.services.frontmatter import parse_frontmatter, render_frontmatter


def generate_note_id() -> str:
    """Generate a new note_id using ULID."""
    return f"note_{ULID()}"


def generate_article_id() -> str:
    """Generate a new article_id using ULID."""
    return f"article_{ULID()}"


def compute_content_hash(content: str) -> str:
    """Compute SHA-256 hash of content."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def save_note(
    note_id: str,
    title: str,
    body: str,
    *,
    source_type: str = "",
    source_uri: str = "",
    language: str = "en",
    tags: list[str] | None = None,
    status: str = "active",
    workspace_path: Path | None = None,
) -> Path:
    """Write a canonical Markdown note to the workspace.

    Returns the path to the saved file.
    """
    if workspace_path is None:
        workspace_path = get_kb_config().workspace_path

    now = datetime.now(timezone.utc)
    date_str = now.strftime("%Y-%m-%d")
    year_str = now.strftime("%Y")
    slug = _slugify(title)

    notes_dir = Path(workspace_path) / "notes" / year_str
    notes_dir.mkdir(parents=True, exist_ok=True)

    filename = f"{date_str}-{slug}.md"
    filepath = notes_dir / filename

    # Ensure unique filename
    counter = 1
    while filepath.exists():
        filename = f"{date_str}-{slug}-{counter}.md"
        filepath = notes_dir / filename
        counter += 1

    metadata = {
        "note_id": note_id,
        "title": title,
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
        "source_type": source_type,
        "source_uri": source_uri,
        "language": language,
        "tags": tags or [],
        "status": status,
        "supersedes": [],
        "aliases": [],
        "entity_refs": [],
    }

    content = render_frontmatter(metadata, body)
    filepath.write_text(content, encoding="utf-8")

    return filepath


def save_article_snapshot(
    article_id: str,
    title: str,
    body: str,
    *,
    created_at: datetime | None = None,
    updated_at: datetime | None = None,
    source_type: str = "",
    source_uri: str = "",
    language: str = "en",
    tags: list[str] | None = None,
    status: str = "active",
    article_path: str | Path | None = None,
    workspace_path: Path | None = None,
) -> Path:
    """Write or rewrite a full-article Markdown snapshot under workspace/articles/."""
    if workspace_path is None:
        workspace_path = get_kb_config().workspace_path

    created_at = created_at or datetime.now(timezone.utc)
    updated_at = updated_at or created_at

    if article_path is None:
        year_str = created_at.strftime("%Y")
        filepath = Path(workspace_path) / "articles" / year_str / f"{article_id}.md"
    else:
        filepath = Path(article_path)

    filepath.parent.mkdir(parents=True, exist_ok=True)

    metadata = {
        "article_id": article_id,
        "title": title,
        "created_at": created_at.isoformat(),
        "updated_at": updated_at.isoformat(),
        "source_type": source_type,
        "source_uri": source_uri,
        "language": language,
        "tags": tags or [],
        "status": status,
    }

    content = render_frontmatter(metadata, body)
    filepath.write_text(content, encoding="utf-8")
    return filepath


def load_note(path: Path) -> tuple[dict, str]:
    """Read and parse a canonical Markdown note file.

    Returns (metadata_dict, body_text).
    """
    text = path.read_text(encoding="utf-8")
    return parse_frontmatter(text)


def load_article_snapshot(path: Path) -> tuple[dict, str]:
    """Read and parse a full-article Markdown snapshot."""
    text = path.read_text(encoding="utf-8")
    return parse_frontmatter(text)


def list_notes(workspace_path: Path | None = None) -> list[Path]:
    """Enumerate all .md files under workspace/notes/."""
    if workspace_path is None:
        workspace_path = get_kb_config().workspace_path

    notes_dir = Path(workspace_path) / "notes"
    if not notes_dir.exists():
        return []

    return sorted(notes_dir.rglob("*.md"))


def delete_article_snapshot(article_path: str | Path | None) -> None:
    """Delete a full-article Markdown snapshot if it exists."""
    if not article_path:
        return

    path = Path(article_path)
    if path.exists():
        path.unlink()


def _slugify(text: str) -> str:
    """Convert title text to a URL/filename-friendly slug."""
    text = text.lower()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_]+", "-", text)
    text = re.sub(r"-+", "-", text)
    text = text.strip("-")
    return text[:60] or "untitled"
