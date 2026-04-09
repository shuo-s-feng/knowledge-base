"""Source credibility service.

Resolves credibility multipliers for notes based on their source_type and
source_uri, using the SourceCredibility registry with per-note overrides.
"""

from __future__ import annotations

import logging
from fnmatch import fnmatch
from functools import lru_cache
from urllib.parse import urlparse

from apps.core.config import get_kb_config

logger = logging.getLogger("apps.retrieval")


def _extract_domain(uri: str) -> str:
    """Extract the hostname from a URI, or return empty string."""
    if not uri:
        return ""
    try:
        parsed = urlparse(uri)
        return parsed.hostname or ""
    except Exception:
        return ""


def _load_registry() -> list[tuple[str, str, float]]:
    """Load all SourceCredibility entries as (source_type, domain_pattern, score) tuples."""
    from apps.notes.models import SourceCredibility

    return list(
        SourceCredibility.objects.values_list("source_type", "domain_pattern", "score")
    )


def resolve_credibility(
    source_type: str,
    source_uri: str,
    note_credibility: float | None = None,
) -> float:
    """Resolve the credibility multiplier for a note.

    Resolution order:
    1. Per-note override (note_credibility field) — if set, use it directly.
    2. Registry match on (source_type + domain) — most specific.
    3. Registry match on domain only (source_type="").
    4. Registry match on source_type only (domain_pattern="").
    5. Global default from config (credibility_default, typically 0.8).
    """
    if note_credibility is not None:
        return max(0.0, min(1.0, note_credibility))

    cfg = get_kb_config()
    domain = _extract_domain(source_uri)
    registry = _load_registry()

    best_score: float | None = None
    best_specificity = -1  # higher = more specific match

    for reg_type, reg_domain, reg_score in registry:
        type_match = (not reg_type) or (reg_type == source_type)
        domain_match = (not reg_domain) or fnmatch(domain, reg_domain)

        if not (type_match and domain_match):
            continue

        # Specificity: both fields set > one field > neither
        specificity = (1 if reg_type else 0) + (1 if reg_domain else 0)
        if specificity > best_specificity:
            best_specificity = specificity
            best_score = reg_score

    if best_score is not None:
        return max(0.0, min(1.0, best_score))

    return cfg.credibility_default


def apply_credibility_to_context(context) -> tuple:
    """Apply credibility multipliers to all chunks and note_refs in a RetrievalContext.

    Returns (context, multipliers_dict). No-op when credibility_enabled is False.
    """
    cfg = get_kb_config()
    if not cfg.credibility_enabled:
        return context, {}

    from apps.notes.models import NoteFile

    note_ids = {c.note_id for c in context.chunks}
    note_ids |= {r.note_id for r in context.note_refs}

    if not note_ids:
        return context, {}

    notes = NoteFile.objects.filter(note_id__in=note_ids).values(
        "note_id", "source_type", "source_uri", "credibility"
    )
    note_map = {n["note_id"]: n for n in notes}

    multipliers: dict[str, float] = {}
    for nid, meta in note_map.items():
        multipliers[nid] = resolve_credibility(
            source_type=meta.get("source_type") or "",
            source_uri=meta.get("source_uri") or "",
            note_credibility=meta.get("credibility"),
        )

    for chunk in context.chunks:
        m = multipliers.get(chunk.note_id, cfg.credibility_default)
        chunk.score = chunk.score * m

    for ref in context.note_refs:
        m = multipliers.get(ref.note_id, cfg.credibility_default)
        ref.score = ref.score * m

    context.note_refs.sort(key=lambda r: r.score, reverse=True)

    return context, multipliers
