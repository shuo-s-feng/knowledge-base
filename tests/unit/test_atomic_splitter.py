"""Tests for atomic note splitting and distillation."""

from unittest.mock import MagicMock

from apps.notes.services.atomic_splitter import (
    NoteDraft,
    distill_drafts,
    distill_note_draft,
)


def _make_draft(title="Test Note", body="Original body text."):
    return NoteDraft(title=title, body=body, tags=["test"], source_type="article")


class TestDistillNoteDraft:
    def test_successful_distillation(self):
        draft = _make_draft()
        llm = MagicMock()
        llm.complete_json.return_value = {
            "title": "Better Title",
            "body": "Rewritten self-contained body.",
        }

        result = distill_note_draft(draft, llm)

        assert result.title == "Better Title"
        assert result.body == "Rewritten self-contained body."
        assert result.tags == ["test"]
        assert result.source_type == "article"

    def test_empty_body_falls_back_to_original(self):
        draft = _make_draft()
        llm = MagicMock()
        llm.complete_json.return_value = {"title": "X", "body": ""}

        result = distill_note_draft(draft, llm)

        assert result is draft

    def test_llm_exception_falls_back_to_original(self):
        draft = _make_draft()
        llm = MagicMock()
        llm.complete_json.side_effect = RuntimeError("connection refused")

        result = distill_note_draft(draft, llm)

        assert result is draft

    def test_title_truncated_to_120_chars(self):
        draft = _make_draft()
        llm = MagicMock()
        long_title = "A" * 200
        llm.complete_json.return_value = {"title": long_title, "body": "Some body."}

        result = distill_note_draft(draft, llm)

        assert len(result.title) == 120

    def test_missing_title_keeps_original(self):
        draft = _make_draft(title="Original Title")
        llm = MagicMock()
        llm.complete_json.return_value = {"body": "Rewritten body."}

        result = distill_note_draft(draft, llm)

        assert result.title == "Original Title"
        assert result.body == "Rewritten body."


class TestDistillDrafts:
    def test_progress_callback_called(self):
        drafts = [_make_draft(title=f"Note {i}") for i in range(3)]
        llm = MagicMock()
        llm.complete_json.return_value = {"title": "T", "body": "B"}
        progress_calls = []

        distill_drafts(drafts, llm, on_progress=lambda cur, tot: progress_calls.append((cur, tot)))

        assert progress_calls == [(0, 3), (1, 3), (2, 3)]

    def test_mixed_success_and_failure(self):
        draft_ok = _make_draft(title="Good")
        draft_fail = _make_draft(title="Bad")
        llm = MagicMock()
        llm.complete_json.side_effect = [
            {"title": "Rewritten", "body": "New body."},
            RuntimeError("fail"),
        ]

        results = distill_drafts([draft_ok, draft_fail], llm)

        assert results[0].title == "Rewritten"
        assert results[0].body == "New body."
        assert results[1] is draft_fail
