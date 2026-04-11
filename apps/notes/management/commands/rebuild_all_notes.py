from django.core.management.base import BaseCommand

from apps.notes.models import Article
from apps.notes.services.article_creation import create_article_from_text
from apps.notes.services.article_lifecycle import _detach_article_notes, _delete_source_node


class Command(BaseCommand):
    help = "Re-split and distill notes for all articles using the current pipeline"

    def handle(self, *args, **options):
        articles = list(Article.objects.all())
        total = len(articles)
        self.stdout.write(f"Rebuilding notes for {total} article(s)...")

        success = 0
        failed = 0
        for article in articles:
            try:
                _detach_article_notes(article)
                _delete_source_node(article.article_id)

                result = create_article_from_text(
                    text=article.raw_text,
                    title=article.title,
                    source_uri=article.source_uri,
                    source_type=article.source_type,
                    article_id=article.article_id,
                )
                note_count = len(result.get("note_ids", []))
                success += 1
                self.stdout.write(
                    f"  [{success}/{total}] {article.article_id}: "
                    f"{article.title[:60]} -> {note_count} notes"
                )
            except Exception as e:
                failed += 1
                self.stderr.write(
                    self.style.ERROR(
                        f"  FAILED {article.article_id}: {e}"
                    )
                )

        self.stdout.write(
            self.style.SUCCESS(f"\nDone. {success} succeeded, {failed} failed.")
        )
