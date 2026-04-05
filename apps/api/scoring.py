"""Shared scoring helpers for API views."""

from __future__ import annotations

from datetime import datetime, timezone

from apps.core.config import get_kb_config
from apps.retrieval.services.credibility import resolve_credibility
from apps.retrieval.services.decay import compute_decay_multiplier, get_decay_params


def note_scoring_fields(note) -> dict:
    """Compute decay_multiplier and credibility_score for a note model instance.

    Returns None for each when the respective feature is disabled.
    Accepts either a NoteFile model instance or a dict with the same keys.
    """
    cfg = get_kb_config()

    if isinstance(note, dict):
        tags = note.get("tags") or []
        decay_rate = note.get("decay_rate")
        last_accessed_at = note.get("last_accessed_at")
        updated_at = note.get("updated_at")
        created_at = note.get("created_at")
        source_type = note.get("source_type") or ""
        source_uri = note.get("source_uri") or ""
        credibility_val = note.get("credibility")
    else:
        tags = note.tags or []
        decay_rate = note.decay_rate
        last_accessed_at = note.last_accessed_at
        updated_at = note.updated_at
        created_at = note.created_at
        source_type = note.source_type or ""
        source_uri = note.source_uri or ""
        credibility_val = note.credibility

    # Decay
    decay_multiplier = None
    if cfg.decay_enabled:
        params = get_decay_params(tags, decay_rate)
        anchor = last_accessed_at or updated_at or created_at
        if anchor is not None:
            if anchor.tzinfo is None:
                anchor = anchor.replace(tzinfo=timezone.utc)
            decay_multiplier = compute_decay_multiplier(anchor, datetime.now(timezone.utc), params)
        else:
            decay_multiplier = 1.0

    # Credibility
    credibility_score = None
    if cfg.credibility_enabled:
        credibility_score = resolve_credibility(
            source_type=source_type,
            source_uri=source_uri,
            note_credibility=credibility_val,
        )

    return {
        "decay_multiplier": decay_multiplier,
        "credibility_score": credibility_score,
    }
