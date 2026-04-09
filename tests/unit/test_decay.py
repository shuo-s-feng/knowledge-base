import math
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest

from apps.core.config import reset_kb_config
from apps.retrieval.services.decay import (
    EVERGREEN_LAMBDA,
    FAST_LAMBDA,
    DecayParams,
    apply_decay_to_context,
    compute_decay_multiplier,
    get_decay_params,
    refresh_note_access,
)
from apps.retrieval.services.semantic import NoteReference, RetrievalContext
from apps.vector.services.search import SearchResult


@pytest.fixture(autouse=True)
def _reset_config():
    reset_kb_config()
    yield
    reset_kb_config()


NOW = datetime(2026, 4, 5, 12, 0, 0, tzinfo=timezone.utc)
DEFAULT_PARAMS = DecayParams(lambda_rate=0.002, floor=0.1)


# ---------- compute_decay_multiplier ----------


def test_zero_age_returns_one():
    assert compute_decay_multiplier(NOW, now=NOW, params=DEFAULT_PARAMS) == 1.0


def test_one_day_age():
    anchor = NOW - timedelta(days=1)
    result = compute_decay_multiplier(anchor, now=NOW, params=DEFAULT_PARAMS)
    expected = math.exp(-0.002 * 1)
    assert abs(result - expected) < 1e-9


def test_large_age_approaches_floor():
    anchor = NOW - timedelta(days=3650)  # 10 years
    result = compute_decay_multiplier(anchor, now=NOW, params=DEFAULT_PARAMS)
    assert result == DEFAULT_PARAMS.floor


def test_floor_respected():
    params = DecayParams(lambda_rate=1.0, floor=0.05)
    anchor = NOW - timedelta(days=100)
    result = compute_decay_multiplier(anchor, now=NOW, params=params)
    assert result == 0.05


def test_zero_lambda_returns_one():
    params = DecayParams(lambda_rate=0.0, floor=0.1)
    anchor = NOW - timedelta(days=9999)
    assert compute_decay_multiplier(anchor, now=NOW, params=params) == 1.0


def test_negative_age_clamps_to_zero():
    """Anchor in the future should not boost score."""
    anchor = NOW + timedelta(days=10)
    result = compute_decay_multiplier(anchor, now=NOW, params=DEFAULT_PARAMS)
    assert result == 1.0


# ---------- get_decay_params ----------


@pytest.mark.django_db
def test_no_decay_tag(settings):
    settings.KB_CONFIG = {**settings.KB_CONFIG, "decay_floor": 0.1}
    reset_kb_config()
    params = get_decay_params(["no-decay", "other"])
    assert params.lambda_rate == 0.0
    assert params.floor == 1.0


@pytest.mark.django_db
def test_evergreen_slow_decay(settings):
    settings.KB_CONFIG = {**settings.KB_CONFIG, "decay_floor": 0.1}
    reset_kb_config()
    params = get_decay_params(["evergreen"])
    assert params.lambda_rate == EVERGREEN_LAMBDA


@pytest.mark.django_db
def test_fast_decay_tag(settings):
    settings.KB_CONFIG = {**settings.KB_CONFIG, "decay_floor": 0.1}
    reset_kb_config()
    params = get_decay_params(["news"])
    assert params.lambda_rate == FAST_LAMBDA


@pytest.mark.django_db
def test_per_note_override(settings):
    settings.KB_CONFIG = {**settings.KB_CONFIG, "decay_floor": 0.1}
    reset_kb_config()
    params = get_decay_params(["evergreen"], note_decay_rate=0.05)
    assert params.lambda_rate == 0.05


@pytest.mark.django_db
def test_default_lambda(settings):
    settings.KB_CONFIG = {**settings.KB_CONFIG, "decay_default_lambda": 0.002, "decay_floor": 0.1}
    reset_kb_config()
    params = get_decay_params(["random-tag"])
    assert params.lambda_rate == 0.002


# ---------- apply_decay_to_context ----------


def _make_context(note_ids_scores):
    """Build a RetrievalContext from list of (note_id, score)."""
    chunks = []
    refs = []
    for nid, score in note_ids_scores:
        chunks.append(SearchResult(
            chunk_id=f"chunk-{nid}",
            note_id=nid,
            score=score,
            text="test",
            payload={"title": nid, "path": f"/notes/{nid}.md"},
        ))
        refs.append(NoteReference(
            note_id=nid,
            title=nid,
            path=f"/notes/{nid}.md",
            score=score,
        ))
    return RetrievalContext(chunks=chunks, note_refs=refs)


@pytest.mark.django_db
def test_apply_disabled(settings):
    settings.KB_CONFIG = {**settings.KB_CONFIG, "decay_enabled": False}
    reset_kb_config()
    ctx = _make_context([("n1", 0.9)])
    result, mults = apply_decay_to_context(ctx)
    assert result.chunks[0].score == 0.9
    assert mults == {}


@pytest.mark.django_db
def test_apply_modifies_scores(settings, kb_config_override):
    """Old notes get their scores reduced when decay is enabled."""
    from apps.notes.models import NoteFile

    settings.KB_CONFIG = {**settings.KB_CONFIG, "decay_enabled": True}
    reset_kb_config()

    old_date = NOW - timedelta(days=365)
    NoteFile.objects.create(
        note_id="old-note",
        path="/notes/old-note.md",
        content_hash="abc123",
        title="Old Note",
        tags=[],
    )
    # auto_now fields ignore explicit values, so use update()
    NoteFile.objects.filter(note_id="old-note").update(
        created_at=old_date, updated_at=old_date,
    )

    ctx = _make_context([("old-note", 0.9)])
    result, mults = apply_decay_to_context(ctx)

    assert result.chunks[0].score < 0.9
    assert result.chunks[0].score > 0.0
    assert "old-note" in mults
    assert mults["old-note"] < 1.0


@pytest.mark.django_db
def test_missing_metadata_fallback(settings):
    """Unknown note_id should default to multiplier 1.0 (no decay)."""
    settings.KB_CONFIG = {**settings.KB_CONFIG, "decay_enabled": True}
    reset_kb_config()

    ctx = _make_context([("nonexistent-note", 0.8)])
    result, mults = apply_decay_to_context(ctx)
    assert result.chunks[0].score == 0.8


@pytest.mark.django_db
def test_note_refs_resorted(settings, kb_config_override):
    """After decay, note_refs should be re-sorted by decayed score."""
    from apps.notes.models import NoteFile

    settings.KB_CONFIG = {**settings.KB_CONFIG, "decay_enabled": True}
    reset_kb_config()

    old_date = NOW - timedelta(days=1000)
    recent_date = NOW - timedelta(days=1)

    NoteFile.objects.create(
        note_id="old",
        path="/notes/old.md",
        content_hash="h1",
        title="Old",
        tags=[],
    )
    NoteFile.objects.filter(note_id="old").update(
        created_at=old_date, updated_at=old_date,
    )
    NoteFile.objects.create(
        note_id="new",
        path="/notes/new.md",
        content_hash="h2",
        title="New",
        tags=[],
    )
    NoteFile.objects.filter(note_id="new").update(
        created_at=recent_date, updated_at=recent_date,
    )

    # Old note has higher raw score
    ctx = _make_context([("old", 0.95), ("new", 0.80)])
    result, mults = apply_decay_to_context(ctx)

    # After decay, new note should rank first
    assert result.note_refs[0].note_id == "new"


# ---------- refresh_note_access ----------


@pytest.mark.django_db
def test_refresh_updates_timestamp(kb_config_override):
    from apps.notes.models import NoteFile

    note = NoteFile.objects.create(
        note_id="access-test",
        path="/notes/access-test.md",
        content_hash="x",
        title="Access Test",
    )
    assert note.last_accessed_at is None
    assert note.access_count == 0

    refresh_note_access(["access-test"])

    note.refresh_from_db()
    assert note.last_accessed_at is not None
    assert note.access_count == 1

    refresh_note_access(["access-test"])
    note.refresh_from_db()
    assert note.access_count == 2


# ---------- decay_audit command ----------


@pytest.mark.django_db
def test_decay_audit_command(kb_config_override):
    from io import StringIO

    from django.core.management import call_command

    from apps.notes.models import NoteFile

    old_date = NOW - timedelta(days=2000)
    NoteFile.objects.create(
        note_id="stale-note",
        path="/notes/stale.md",
        content_hash="s1",
        title="Stale Note",
        tags=[],
        status="active",
    )
    NoteFile.objects.filter(note_id="stale-note").update(
        created_at=old_date, updated_at=old_date,
    )

    out = StringIO()
    call_command("decay_audit", "--dry-run", stdout=out)
    output = out.getvalue()
    assert "stale-note" in output
    assert "dry-run" in output

    # Verify not actually flagged in dry-run
    note = NoteFile.objects.get(note_id="stale-note")
    assert note.needs_review is False
