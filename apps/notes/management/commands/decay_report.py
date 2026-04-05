"""Report decay status for notes."""

from __future__ import annotations

from datetime import datetime, timezone

from django.core.management.base import BaseCommand

from apps.core.config import get_kb_config
from apps.notes.models import NoteFile
from apps.retrieval.services.decay import compute_decay_multiplier, get_decay_params


class Command(BaseCommand):
    help = "Show decay status for notes"

    def add_arguments(self, parser):
        parser.add_argument("--note-id", type=str, help="Show detail for one note")
        parser.add_argument("--stale-only", action="store_true", help="Only show stale notes")

    def handle(self, *args, **options):
        cfg = get_kb_config()
        threshold = cfg.decay_review_threshold
        now = datetime.now(timezone.utc)

        if options["note_id"]:
            self._detail(options["note_id"], now)
            return

        notes = NoteFile.objects.filter(status="active").order_by("-updated_at")
        rows = []

        for note in notes.iterator():
            params = get_decay_params(
                tags=note.tags or [],
                note_decay_rate=note.decay_rate,
            )
            anchor = note.last_accessed_at or note.updated_at or note.created_at
            if anchor is not None and anchor.tzinfo is None:
                anchor = anchor.replace(tzinfo=timezone.utc)
            multiplier = compute_decay_multiplier(anchor, now, params) if anchor else 1.0

            if options["stale_only"] and multiplier >= threshold:
                continue

            age_days = (now - anchor).total_seconds() / 86400.0 if anchor else 0
            rows.append((
                note.note_id[:16],
                note.title[:40],
                f"{age_days:.0f}d",
                "yes" if note.last_accessed_at else "no",
                f"{multiplier:.4f}",
                "*" if note.needs_review else "",
            ))

        self.stdout.write(f"\n{'ID':<18} {'Title':<42} {'Age':<6} {'Acc':<5} {'Decay':<8} {'Rev'}")
        self.stdout.write("-" * 88)
        for row in rows:
            self.stdout.write(f"{row[0]:<18} {row[1]:<42} {row[2]:<6} {row[3]:<5} {row[4]:<8} {row[5]}")

        self.stdout.write(f"\nTotal: {len(rows)} notes")

    def _detail(self, note_id: str, now: datetime):
        try:
            note = NoteFile.objects.get(note_id=note_id)
        except NoteFile.DoesNotExist:
            self.stderr.write(f"Note {note_id} not found")
            return

        params = get_decay_params(
            tags=note.tags or [],
            note_decay_rate=note.decay_rate,
        )
        anchor = note.last_accessed_at or note.updated_at or note.created_at
        if anchor is not None and anchor.tzinfo is None:
            anchor = anchor.replace(tzinfo=timezone.utc)
        multiplier = compute_decay_multiplier(anchor, now, params) if anchor else 1.0
        age_days = (now - anchor).total_seconds() / 86400.0 if anchor else 0

        self.stdout.write(f"\nNote:            {note.note_id}")
        self.stdout.write(f"Title:           {note.title}")
        self.stdout.write(f"Status:          {note.status}")
        self.stdout.write(f"Tags:            {note.tags}")
        self.stdout.write(f"Created:         {note.created_at}")
        self.stdout.write(f"Updated:         {note.updated_at}")
        self.stdout.write(f"Last accessed:   {note.last_accessed_at or 'never'}")
        self.stdout.write(f"Access count:    {note.access_count}")
        self.stdout.write(f"Freshness anchor:{anchor}")
        self.stdout.write(f"Age:             {age_days:.1f} days")
        self.stdout.write(f"Decay rate:      {params.lambda_rate} (floor={params.floor})")
        self.stdout.write(f"Multiplier:      {multiplier:.6f}")
        self.stdout.write(f"Needs review:    {note.needs_review}")
