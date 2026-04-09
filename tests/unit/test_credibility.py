from unittest.mock import patch

import pytest

from apps.core.config import reset_kb_config
from apps.retrieval.services.credibility import (
    apply_credibility_to_context,
    resolve_credibility,
    _extract_domain,
)
from apps.retrieval.services.semantic import NoteReference, RetrievalContext
from apps.vector.services.search import SearchResult


@pytest.fixture(autouse=True)
def _reset_config():
    reset_kb_config()
    yield
    reset_kb_config()


# ---------- _extract_domain ----------


def test_extract_domain_https():
    assert _extract_domain("https://docs.python.org/3/library/") == "docs.python.org"


def test_extract_domain_empty():
    assert _extract_domain("") == ""


def test_extract_domain_no_scheme():
    assert _extract_domain("not-a-url") == ""


# ---------- resolve_credibility ----------


@pytest.mark.django_db
def test_per_note_override_takes_precedence(settings):
    settings.KB_CONFIG = {**settings.KB_CONFIG, "credibility_default": 0.8}
    reset_kb_config()
    score = resolve_credibility("article", "https://example.com", note_credibility=0.95)
    assert score == 0.95


@pytest.mark.django_db
def test_per_note_override_clamped(settings):
    settings.KB_CONFIG = {**settings.KB_CONFIG, "credibility_default": 0.8}
    reset_kb_config()
    assert resolve_credibility("", "", note_credibility=1.5) == 1.0
    assert resolve_credibility("", "", note_credibility=-0.3) == 0.0


@pytest.mark.django_db
def test_registry_exact_match(settings, kb_config_override):
    from apps.notes.models import SourceCredibility

    settings.KB_CONFIG = {**settings.KB_CONFIG, "credibility_default": 0.8}
    reset_kb_config()

    SourceCredibility.objects.create(
        source_type="article",
        domain_pattern="docs.python.org",
        score=1.0,
        label="Python official docs",
    )

    score = resolve_credibility("article", "https://docs.python.org/3/library/os.html")
    assert score == 1.0


@pytest.mark.django_db
def test_registry_domain_glob(settings, kb_config_override):
    from apps.notes.models import SourceCredibility

    settings.KB_CONFIG = {**settings.KB_CONFIG, "credibility_default": 0.8}
    reset_kb_config()

    SourceCredibility.objects.create(
        source_type="",
        domain_pattern="*.medium.com",
        score=0.5,
        label="Medium blogs",
    )

    score = resolve_credibility("blog", "https://someone.medium.com/my-post")
    assert score == 0.5


@pytest.mark.django_db
def test_registry_source_type_only(settings, kb_config_override):
    from apps.notes.models import SourceCredibility

    settings.KB_CONFIG = {**settings.KB_CONFIG, "credibility_default": 0.8}
    reset_kb_config()

    SourceCredibility.objects.create(
        source_type="official-docs",
        domain_pattern="",
        score=0.95,
    )

    score = resolve_credibility("official-docs", "https://anything.example.com")
    assert score == 0.95


@pytest.mark.django_db
def test_registry_specificity_precedence(settings, kb_config_override):
    """More specific match (type+domain) wins over less specific (domain-only)."""
    from apps.notes.models import SourceCredibility

    settings.KB_CONFIG = {**settings.KB_CONFIG, "credibility_default": 0.8}
    reset_kb_config()

    SourceCredibility.objects.create(
        source_type="",
        domain_pattern="example.com",
        score=0.6,
        label="generic example.com",
    )
    SourceCredibility.objects.create(
        source_type="reference",
        domain_pattern="example.com",
        score=0.9,
        label="reference from example.com",
    )

    score = resolve_credibility("reference", "https://example.com/page")
    assert score == 0.9


@pytest.mark.django_db
def test_no_registry_returns_default(settings, kb_config_override):
    settings.KB_CONFIG = {**settings.KB_CONFIG, "credibility_default": 0.75}
    reset_kb_config()

    score = resolve_credibility("blog", "https://unknown.example.com")
    assert score == 0.75


# ---------- apply_credibility_to_context ----------


def _make_context(note_ids_scores):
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
    settings.KB_CONFIG = {**settings.KB_CONFIG, "credibility_enabled": False}
    reset_kb_config()
    ctx = _make_context([("n1", 0.9)])
    result, mults = apply_credibility_to_context(ctx)
    assert result.chunks[0].score == 0.9
    assert mults == {}


@pytest.mark.django_db
def test_apply_modifies_scores(settings, kb_config_override):
    from apps.notes.models import NoteFile, SourceCredibility

    settings.KB_CONFIG = {**settings.KB_CONFIG, "credibility_enabled": True, "credibility_default": 0.8}
    reset_kb_config()

    SourceCredibility.objects.create(source_type="blog", domain_pattern="", score=0.5)

    NoteFile.objects.create(
        note_id="blog-note",
        path="/notes/blog-note.md",
        content_hash="abc",
        title="Blog Note",
        source_type="blog",
        source_uri="https://example.com/post",
    )

    ctx = _make_context([("blog-note", 0.9)])
    result, mults = apply_credibility_to_context(ctx)

    assert result.chunks[0].score == pytest.approx(0.45)  # 0.9 * 0.5
    assert mults["blog-note"] == pytest.approx(0.5)


@pytest.mark.django_db
def test_apply_missing_note_uses_default(settings):
    settings.KB_CONFIG = {**settings.KB_CONFIG, "credibility_enabled": True, "credibility_default": 0.8}
    reset_kb_config()

    ctx = _make_context([("nonexistent", 1.0)])
    result, mults = apply_credibility_to_context(ctx)
    assert result.chunks[0].score == pytest.approx(0.8)  # default


@pytest.mark.django_db
def test_apply_resorts_note_refs(settings, kb_config_override):
    """High-raw-score note from untrusted source should rank below trusted source."""
    from apps.notes.models import NoteFile, SourceCredibility

    settings.KB_CONFIG = {**settings.KB_CONFIG, "credibility_enabled": True, "credibility_default": 0.8}
    reset_kb_config()

    SourceCredibility.objects.create(source_type="official-docs", domain_pattern="", score=1.0)
    SourceCredibility.objects.create(source_type="unverified", domain_pattern="", score=0.3)

    NoteFile.objects.create(
        note_id="untrusted",
        path="/notes/untrusted.md",
        content_hash="h1",
        title="Untrusted",
        source_type="unverified",
    )
    NoteFile.objects.create(
        note_id="trusted",
        path="/notes/trusted.md",
        content_hash="h2",
        title="Trusted",
        source_type="official-docs",
    )

    # Untrusted has higher raw score
    ctx = _make_context([("untrusted", 0.95), ("trusted", 0.70)])
    result, mults = apply_credibility_to_context(ctx)

    # After credibility: untrusted=0.95*0.3=0.285, trusted=0.70*1.0=0.70
    assert result.note_refs[0].note_id == "trusted"
    assert result.note_refs[1].note_id == "untrusted"


@pytest.mark.django_db
def test_per_note_credibility_override_in_context(settings, kb_config_override):
    from apps.notes.models import NoteFile

    settings.KB_CONFIG = {**settings.KB_CONFIG, "credibility_enabled": True, "credibility_default": 0.8}
    reset_kb_config()

    NoteFile.objects.create(
        note_id="manual-trust",
        path="/notes/manual-trust.md",
        content_hash="mt",
        title="Manually Trusted",
        credibility=1.0,
    )

    ctx = _make_context([("manual-trust", 0.6)])
    result, mults = apply_credibility_to_context(ctx)
    assert result.chunks[0].score == pytest.approx(0.6)  # 0.6 * 1.0


# ---------- credibility_report command ----------


@pytest.mark.django_db
def test_credibility_report_registry(kb_config_override):
    from io import StringIO

    from django.core.management import call_command

    from apps.notes.models import SourceCredibility

    SourceCredibility.objects.create(
        source_type="article",
        domain_pattern="docs.python.org",
        score=1.0,
        label="Python docs",
    )

    out = StringIO()
    call_command("credibility_report", "--registry", stdout=out)
    output = out.getvalue()
    assert "docs.python.org" in output
    assert "Python docs" in output


@pytest.mark.django_db
def test_credibility_report_empty_registry(kb_config_override):
    from io import StringIO

    from django.core.management import call_command

    out = StringIO()
    call_command("credibility_report", "--registry", stdout=out)
    assert "empty" in out.getvalue()
