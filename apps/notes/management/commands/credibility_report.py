"""Report credibility status for notes and the source registry."""

from __future__ import annotations

from django.core.management.base import BaseCommand

from apps.core.config import get_kb_config
from apps.notes.models import NoteFile, SourceCredibility
from apps.retrieval.services.credibility import resolve_credibility


class Command(BaseCommand):
    help = "Show credibility scores for notes and the source registry"

    def add_arguments(self, parser):
        parser.add_argument("--note-id", type=str, help="Show detail for one note")
        parser.add_argument("--registry", action="store_true", help="Show source registry only")

    def handle(self, *args, **options):
        if options["registry"]:
            self._show_registry()
            return

        if options["note_id"]:
            self._detail(options["note_id"])
            return

        self._show_notes()

    def _show_registry(self):
        entries = SourceCredibility.objects.all()
        if not entries.exists():
            self.stdout.write("\nSource registry is empty. Add entries via Django admin or shell.")
            self.stdout.write(f"Default credibility: {get_kb_config().credibility_default}")
            return

        self.stdout.write(f"\n{'Source Type':<20} {'Domain Pattern':<30} {'Score':<8} {'Label'}")
        self.stdout.write("-" * 85)
        for e in entries:
            self.stdout.write(
                f"{e.source_type or '(any)':<20} "
                f"{e.domain_pattern or '(any)':<30} "
                f"{e.score:<8.2f} "
                f"{e.label}"
            )
        self.stdout.write(f"\nDefault (no match): {get_kb_config().credibility_default}")

    def _show_notes(self):
        cfg = get_kb_config()
        notes = NoteFile.objects.filter(status="active").order_by("-updated_at")
        rows = []

        for note in notes.iterator():
            score = resolve_credibility(
                source_type=note.source_type or "",
                source_uri=note.source_uri or "",
                note_credibility=note.credibility,
            )
            rows.append((
                note.note_id[:16],
                note.title[:35],
                note.source_type[:12] or "-",
                note.source_uri[:25] or "-",
                f"{score:.2f}",
                "override" if note.credibility is not None else "registry",
            ))

        self.stdout.write(
            f"\n{'ID':<18} {'Title':<37} {'Type':<14} {'URI':<27} {'Cred':<6} {'Source'}"
        )
        self.stdout.write("-" * 110)
        for row in rows:
            self.stdout.write(
                f"{row[0]:<18} {row[1]:<37} {row[2]:<14} {row[3]:<27} {row[4]:<6} {row[5]}"
            )
        self.stdout.write(f"\nTotal: {len(rows)} notes (default={cfg.credibility_default})")

    def _detail(self, note_id: str):
        try:
            note = NoteFile.objects.get(note_id=note_id)
        except NoteFile.DoesNotExist:
            self.stderr.write(f"Note {note_id} not found")
            return

        score = resolve_credibility(
            source_type=note.source_type or "",
            source_uri=note.source_uri or "",
            note_credibility=note.credibility,
        )

        self.stdout.write(f"\nNote:            {note.note_id}")
        self.stdout.write(f"Title:           {note.title}")
        self.stdout.write(f"Source type:     {note.source_type or '(empty)'}")
        self.stdout.write(f"Source URI:      {note.source_uri or '(empty)'}")
        self.stdout.write(f"Note override:   {note.credibility if note.credibility is not None else '(none)'}")
        self.stdout.write(f"Resolved score:  {score:.4f}")
        self.stdout.write(f"Resolution:      {'per-note override' if note.credibility is not None else 'registry lookup'}")
