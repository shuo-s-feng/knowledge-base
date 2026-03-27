import pytest

from apps.notes.services.filesystem import (
    compute_content_hash,
    generate_note_id,
    list_notes,
    load_note,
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
