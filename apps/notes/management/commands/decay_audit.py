"""Audit notes for staleness and flag those needing review."""

from __future__ import annotations

from datetime import datetime, timezone

from django.core.management.base import BaseCommand

from apps.core.config import get_kb_config
from apps.notes.models import NoteFile
from apps.retrieval.services.decay import compute_decay_multiplier, get_decay_params


class Command(BaseCommand):
    help = "Audit active notes for staleness; flag needs_review when decayed below threshold"

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Preview without updating")

    def handle(self, *args, **options):
        cfg = get_kb_config()
        threshold = cfg.decay_review_threshold
        dry_run = options["dry_run"]
        now = datetime.now(timezone.utc)

        notes = NoteFile.objects.filter(status="active")
        total = notes.count()
        flagged = 0
        results = []

        for note in notes.iterator():
            params = get_decay_params(
                tags=note.tags or [],
                note_decay_rate=note.decay_rate,
            )
            anchor = note.last_accessed_at or note.updated_at or note.created_at
            if anchor is not None and anchor.tzinfo is None:
                anchor = anchor.replace(tzinfo=timezone.utc)
            multiplier = compute_decay_multiplier(anchor, now, params) if anchor else 1.0

            results.append((note.note_id, note.title[:60], multiplier))

            if multiplier < threshold and not note.needs_review:
                flagged += 1
                if not dry_run:
                    NoteFile.objects.filter(note_id=note.note_id).update(needs_review=True)

        results.sort(key=lambda r: r[2])

        self.stdout.write(f"\nDecay Audit — {total} active notes, threshold={threshold}")
        self.stdout.write("-" * 72)

        for nid, title, mult in results[:20]:
            marker = " [STALE]" if mult < threshold else ""
            self.stdout.write(f"  {mult:.4f}  {nid[:16]}  {title}{marker}")

        if len(results) > 20:
            self.stdout.write(f"  ... and {len(results) - 20} more")

        self.stdout.write("-" * 72)
        self.stdout.write(f"Flagged for review: {flagged}")
        if dry_run:
            self.stdout.write("(dry-run — no changes written)")
