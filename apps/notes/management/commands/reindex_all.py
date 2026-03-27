from django.core.management.base import BaseCommand

from apps.jobs.services.reindex_worker import run_reindex
from apps.notes.models import NoteFile


class Command(BaseCommand):
    help = "Rebuild all indexes from canonical Markdown notes"

    def handle(self, *args, **options):
        notes = NoteFile.objects.all()
        total = notes.count()
        self.stdout.write(f"Reindexing {total} note(s)...")

        success = 0
        failed = 0
        for note in notes:
            try:
                run_reindex(note.note_id)
                success += 1
                self.stdout.write(f"  [{success}/{total}] {note.note_id}: {note.title}")
            except Exception as e:
                failed += 1
                self.stderr.write(
                    self.style.ERROR(f"  FAILED {note.note_id}: {e}")
                )

        self.stdout.write(
            self.style.SUCCESS(f"\nDone. {success} succeeded, {failed} failed.")
        )
