from datetime import datetime, timezone

import pytest

from apps.notes.services.filesystem import (
    compute_content_hash,
    delete_article_snapshot,
    generate_note_id,
    list_notes,
    load_article_snapshot,
    load_note,
    save_article_snapshot,
    save_note,
)


def test_generate_note_id():
    nid = generate_note_id()
    assert nid.startswith("note_")
    assert len(nid) > 10


def test_generate_note_id_unique():
    ids = {generate_note_id() for _ in range(100)}
    assert len(ids) == 100


def test_compute_content_hash():
    h1 = compute_content_hash("hello")
    h2 = compute_content_hash("hello")
    h3 = compute_content_hash("world")
    assert h1 == h2
    assert h1 != h3
    assert len(h1) == 64  # SHA-256 hex


def test_save_and_load_note(tmp_workspace):
    note_id = generate_note_id()
    path = save_note(
        note_id=note_id,
        title="Test Note",
        body="# Summary\n\nThis is a test.",
        source_type="article",
        language="en",
        tags=["test"],
        workspace_path=tmp_workspace,
    )

    assert path.exists()
    assert path.suffix == ".md"

    meta, body = load_note(path)
    assert meta["note_id"] == note_id
    assert meta["title"] == "Test Note"
    assert meta["source_type"] == "article"
    assert meta["tags"] == ["test"]
    assert "This is a test." in body


def test_save_note_unique_filenames(tmp_workspace):
    paths = []
    for i in range(3):
        path = save_note(
            note_id=generate_note_id(),
            title="Same Title",
            body=f"Content {i}",
            workspace_path=tmp_workspace,
        )
        paths.append(path)

    # All paths should be unique
    assert len(set(paths)) == 3


def test_list_notes(tmp_workspace):
    for i in range(3):
        save_note(
            note_id=generate_note_id(),
            title=f"Note {i}",
            body=f"Body {i}",
            workspace_path=tmp_workspace,
        )

    notes = list_notes(tmp_workspace)
    assert len(notes) == 3


def test_list_notes_empty(tmp_workspace):
    notes = list_notes(tmp_workspace)
    assert notes == []


def test_save_article_snapshot_roundtrip(tmp_workspace):
    created_at = datetime(2025, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
    updated_at = datetime(2025, 1, 2, 6, 7, 8, tzinfo=timezone.utc)

    path = save_article_snapshot(
        article_id="article_123",
        title="Snapshot Title",
        body="# Article\n\nSnapshot body",
        created_at=created_at,
        updated_at=updated_at,
        source_type="article",
        source_uri="https://example.com/article",
        language="en",
        tags=["snapshot"],
        status="active",
        workspace_path=tmp_workspace,
    )

    assert path.exists()
    assert path == tmp_workspace / "articles" / "2025" / "article_123.md"

    meta, body = load_article_snapshot(path)
    assert meta["article_id"] == "article_123"
    assert meta["title"] == "Snapshot Title"
    assert meta["source_uri"] == "https://example.com/article"
    assert meta["tags"] == ["snapshot"]
    assert meta["created_at"] == created_at.isoformat()
    assert meta["updated_at"] == updated_at.isoformat()
    assert "Snapshot body" in body


def test_save_article_snapshot_rewrites_existing_path(tmp_workspace):
    original_path = save_article_snapshot(
        article_id="article_123",
        title="Original",
        body="First body",
        created_at=datetime(2025, 1, 2, tzinfo=timezone.utc),
        updated_at=datetime(2025, 1, 2, 1, tzinfo=timezone.utc),
        workspace_path=tmp_workspace,
    )

    rewritten_path = save_article_snapshot(
        article_id="article_123",
        title="Updated",
        body="Second body",
        created_at=datetime(2025, 1, 2, tzinfo=timezone.utc),
        updated_at=datetime(2025, 1, 3, tzinfo=timezone.utc),
        article_path=original_path,
        workspace_path=tmp_workspace,
    )

    assert rewritten_path == original_path

    meta, body = load_article_snapshot(rewritten_path)
    assert meta["title"] == "Updated"
    assert meta["updated_at"] == datetime(2025, 1, 3, tzinfo=timezone.utc).isoformat()
    assert body == "Second body"


def test_delete_article_snapshot_ignores_missing_file(tmp_workspace):
    path = save_article_snapshot(
        article_id="article_123",
        title="Delete Me",
        body="body",
        created_at=datetime(2025, 1, 2, tzinfo=timezone.utc),
        workspace_path=tmp_workspace,
    )

    assert path.exists()

    delete_article_snapshot(path)
    assert not path.exists()

    delete_article_snapshot(path)
