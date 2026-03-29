from pathlib import Path

from django.core.management.base import BaseCommand

from apps.notes.services.article_creation import create_article_from_text


class Command(BaseCommand):
    help = "Create an article from a file and index its canonical notes"

    def add_arguments(self, parser):
        parser.add_argument("--file", required=True, help="Path to the text file to import")
        parser.add_argument("--source-uri", default="", help="Source URI for provenance")
        parser.add_argument("--source-type", default="article", help="Source type")
        parser.add_argument("--title", default="", help="Override title")

    def handle(self, *args, **options):
        filepath = Path(options["file"])
        if not filepath.exists():
            self.stderr.write(self.style.ERROR(f"File not found: {filepath}"))
            return

        text = filepath.read_text(encoding="utf-8")

        self.stdout.write(f"Creating article from {filepath.name} ({len(text)} chars)...")

        result = create_article_from_text(
            text=text,
            title=options["title"],
            source_uri=options["source_uri"],
            source_type=options["source_type"],
        )

        self.stdout.write(
            self.style.SUCCESS(
                "Article {article_id}: {note_count} note(s), created={created}, reused={reused}, "
                "deduplicated={deduped}".format(
                    article_id=result["article_id"],
                    note_count=len(result["note_ids"]),
                    created=result["created_note_ids"],
                    reused=result["reused_note_ids"],
                    deduped=result["deduplicated"],
                )
            )
        )
