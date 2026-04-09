"""Knowledge decay service.

Computes time-based decay multipliers and applies them to retrieval scores,
down-ranking stale knowledge while allowing frequently-accessed or
evergreen content to resist decay.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from datetime import datetime, timezone

from apps.core.config import get_kb_config

logger = logging.getLogger("apps.retrieval")

EVERGREEN_TAGS = {"evergreen", "reference"}
FAST_DECAY_TAGS = {"news", "current-events"}
NO_DECAY_TAGS = {"no-decay"}

EVERGREEN_LAMBDA = 0.0005
FAST_LAMBDA = 0.01


@dataclass
class DecayParams:
    lambda_rate: float
    floor: float


def get_decay_params(
    tags: list[str],
    note_decay_rate: float | None = None,
) -> DecayParams:
    """Resolve decay parameters for a note based on its tags and overrides."""
    cfg = get_kb_config()
    floor = cfg.decay_floor

    if note_decay_rate is not None:
        return DecayParams(lambda_rate=note_decay_rate, floor=floor)

    tag_set = {t.lower() for t in tags}

    if tag_set & NO_DECAY_TAGS:
        return DecayParams(lambda_rate=0.0, floor=1.0)

    if tag_set & EVERGREEN_TAGS:
        return DecayParams(lambda_rate=EVERGREEN_LAMBDA, floor=floor)

    if tag_set & FAST_DECAY_TAGS:
        return DecayParams(lambda_rate=FAST_LAMBDA, floor=floor)

    return DecayParams(lambda_rate=cfg.decay_default_lambda, floor=floor)


def compute_decay_multiplier(
    freshness_anchor: datetime,
    now: datetime | None = None,
    params: DecayParams | None = None,
) -> float:
    """Compute the decay multiplier given a freshness anchor timestamp."""
    if now is None:
        now = datetime.now(timezone.utc)
    if params is None:
        cfg = get_kb_config()
        params = DecayParams(lambda_rate=cfg.decay_default_lambda, floor=cfg.decay_floor)

    age_days = max(0.0, (now - freshness_anchor).total_seconds() / 86400.0)

    if params.lambda_rate == 0.0:
        return 1.0

    raw = math.exp(-params.lambda_rate * age_days)
    return max(params.floor, raw)


def apply_decay_to_context(context) -> tuple:
    """Apply decay multipliers to all chunks and note_refs in a RetrievalContext.

    Returns (context, multipliers_dict). No-op when decay_enabled is False.
    """
    cfg = get_kb_config()
    if not cfg.decay_enabled:
        return context, {}

    from apps.notes.models import NoteFile

    note_ids = {c.note_id for c in context.chunks}
    note_ids |= {r.note_id for r in context.note_refs}

    if not note_ids:
        return context, {}

    notes = NoteFile.objects.filter(note_id__in=note_ids).values(
        "note_id", "tags", "created_at", "updated_at", "last_accessed_at", "decay_rate"
    )
    note_map = {n["note_id"]: n for n in notes}

    now = datetime.now(timezone.utc)

    multipliers: dict[str, float] = {}
    for nid, meta in note_map.items():
        params = get_decay_params(
            tags=meta.get("tags") or [],
            note_decay_rate=meta.get("decay_rate"),
        )
        anchor = meta.get("last_accessed_at") or meta.get("updated_at") or meta.get("created_at")
        if anchor is None:
            multipliers[nid] = 1.0
            continue
        if anchor.tzinfo is None:
            anchor = anchor.replace(tzinfo=timezone.utc)
        multipliers[nid] = compute_decay_multiplier(anchor, now, params)

    for chunk in context.chunks:
        m = multipliers.get(chunk.note_id, 1.0)
        chunk.score = chunk.score * m

    for ref in context.note_refs:
        m = multipliers.get(ref.note_id, 1.0)
        ref.score = ref.score * m

    context.note_refs.sort(key=lambda r: r.score, reverse=True)

    return context, multipliers


def refresh_note_access(note_ids: list[str]) -> None:
    """Update last_accessed_at and increment access_count for retrieved notes."""
    from django.db.models import F

    from apps.notes.models import NoteFile

    now = datetime.now(timezone.utc)
    NoteFile.objects.filter(note_id__in=note_ids).update(
        last_accessed_at=now,
        access_count=F("access_count") + 1,
    )
