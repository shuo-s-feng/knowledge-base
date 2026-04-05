from io import StringIO
from pathlib import Path
from unittest.mock import patch

import pytest
from django.core.management import CommandError, call_command
from django.utils import timezone

from apps.notes.models import Article, NoteFile
from apps.notes.services.filesystem import save_note
from apps.notes.services.normalize import normalize_text

_PATCH_VECTORS = "apps.notes.services.article_creation.index_note_vectors"
_PATCH_GRAPH = "apps.notes.services.article_creation.index_note_graph"
_PATCH_LLM = "apps.notes.services.article_creation.get_optional_llm_service"


@pytest.mark.django_db
def test_create_article_command_reports_deduplication(tmp_workspace, kb_config_override):
    source_file = Path(tmp_workspace) / "article.txt"
    source_file.write_text("Command dedupe body", encoding="utf-8")

    first_stdout = StringIO()
    second_stdout = StringIO()

    with (
        patch(_PATCH_VECTORS),
        patch(_PATCH_GRAPH),
        patch(_PATCH_LLM, return_value=None),
    ):
        call_command("create_article", "--file", str(source_file), stdout=first_stdout)
        call_command("create_article", "--file", str(source_file), stdout=second_stdout)

    assert "deduplicated=False" in first_stdout.getvalue()
    assert "deduplicated=True" in second_stdout.getvalue()
    assert Article.objects.count() == 1


@pytest.mark.django_db
def test_ingest_note_command_reuses_existing_canonical_note(tmp_workspace, kb_config_override):
    normalized = normalize_text("Same canonical note body", title="Existing Note")
    existing = NoteFile.objects.create(
        note_id="note_existing",
        path=str(Path(tmp_workspace) / "notes" / "2026" / "existing.md"),
        content_hash=normalized["content_hash"],
        title="Existing Note",
        indexed_at=timezone.now(),
    )
    duplicate_path = save_note(
        note_id="note_duplicate",
        title="Duplicate Note",
        body="Same canonical note body",
        workspace_path=tmp_workspace,
    )

    stdout = StringIO()
    call_command("ingest_note", str(duplicate_path), stdout=stdout)

    assert f"Reused canonical note {existing.note_id}" in stdout.getvalue()
    assert NoteFile.objects.count() == 1


@pytest.mark.django_db
def test_reset_kb_data_command_clears_workspace(tmp_workspace, kb_config_override):
    (Path(tmp_workspace) / "articles" / "2026").mkdir(parents=True)
    (Path(tmp_workspace) / "notes" / "2026").mkdir(parents=True)
    (Path(tmp_workspace) / "articles" / "2026" / "article.md").write_text(
        "article snapshot",
        encoding="utf-8",
    )
    (Path(tmp_workspace) / "notes" / "2026" / "note.md").write_text(
        "canonical note",
        encoding="utf-8",
    )
    (Path(tmp_workspace) / "cache" / "tmp.bin").write_text("cache", encoding="utf-8")

    stdout = StringIO()
    with (
        patch(
            "apps.core.management.commands.reset_kb_data.Command._clear_qdrant",
            return_value="cleared 0 collection(s)",
        ),
        patch(
            "apps.core.management.commands.reset_kb_data.Command._clear_neo4j",
            return_value="cleared graph data",
        ),
        patch("apps.core.management.commands.reset_kb_data.Command._prepare_sqlite_reset"),
        patch("apps.core.management.commands.reset_kb_data.call_command") as mock_internal_command,
    ):
        call_command("reset_kb_data", "--force", stdout=stdout)

    for dirname in ("cache", "notes", "articles", "inbox", "exports"):
        assert (Path(tmp_workspace) / dirname).is_dir()

    assert not list((Path(tmp_workspace) / "notes").rglob("*.md"))
    assert not list((Path(tmp_workspace) / "articles").rglob("*.md"))
    mock_internal_command.assert_called_once_with("migrate", interactive=False, verbosity=0)
    assert "Reset complete." in stdout.getvalue()


@pytest.mark.django_db
def test_reset_kb_data_command_requires_explicit_confirmation(tmp_workspace, kb_config_override):
    with patch("builtins.input", return_value="no"):
        with pytest.raises(CommandError, match="Reset aborted."):
            call_command("reset_kb_data")
