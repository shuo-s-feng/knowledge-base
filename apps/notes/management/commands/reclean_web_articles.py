"""Re-fetch web articles with content extraction and rebuild their notes."""

from django.core.management.base import BaseCommand, CommandParser

from apps.notes.models import Article
from apps.notes.services.article_creation import create_article_from_text
from apps.notes.services.article_lifecycle import _detach_article_notes, _delete_source_node
from apps.notes.services.content_extractor import extract_web_content


class Command(BaseCommand):
    help = (
        "Re-fetch web articles from their source_uri, extract clean content "
        "with trafilatura, and rebuild their notes."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--article-id",
            help="Process a single article by ID (otherwise all web articles).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Show what would change without actually modifying anything.",
        )

    def handle(self, *args, **options):
        if options["article_id"]:
            articles = list(Article.objects.filter(article_id=options["article_id"]))
        else:
            articles = list(Article.objects.filter(source_type="web"))

        total = len(articles)
        self.stdout.write(f"Found {total} web article(s) to re-process.\n")

        success = 0
        skipped = 0
        failed = 0

        for i, article in enumerate(articles, 1):
            uri = article.source_uri
            if not uri:
                self.stdout.write(
                    f"  [{i}/{total}] SKIP {article.article_id}: no source_uri"
                )
                skipped += 1
                continue

            self.stdout.write(
                f"  [{i}/{total}] Fetching {article.title[:60]}..."
            )

            cleaned = extract_web_content(uri, raw_fallback="")
            if not cleaned:
                self.stderr.write(
                    self.style.WARNING(
                        f"           Could not extract content from {uri}, skipping."
                    )
                )
                skipped += 1
                continue

            old_len = len(article.raw_text)
            new_len = len(cleaned)
            ratio = new_len / max(old_len, 1) * 100

            self.stdout.write(
                f"           Extracted {new_len:,} chars "
                f"(was {old_len:,}, {ratio:.0f}% of original)"
            )

            if options["dry_run"]:
                self.stdout.write("           [dry-run] Would rebuild notes.")
                success += 1
                continue

            try:
                _detach_article_notes(article)
                _delete_source_node(article.article_id)

                result = create_article_from_text(
                    text=cleaned,
                    title=article.title,
                    source_uri=article.source_uri,
                    source_type=article.source_type,
                    article_id=article.article_id,
                )
                note_count = len(result.get("note_ids", []))
                success += 1
                self.stdout.write(
                    self.style.SUCCESS(
                        f"           -> {note_count} notes"
                    )
                )
            except Exception as e:
                failed += 1
                self.stderr.write(
                    self.style.ERROR(
                        f"           FAILED: {e}"
                    )
                )

        self.stdout.write(
            self.style.SUCCESS(
                f"\nDone. {success} succeeded, {skipped} skipped, {failed} failed."
            )
        )
