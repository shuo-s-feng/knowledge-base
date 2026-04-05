"""Seed the SourceCredibility registry with default entries."""

from __future__ import annotations

from django.core.management.base import BaseCommand

from apps.notes.models import SourceCredibility

SEED_DATA = [
    # Your own content — maximum trust
    ("", "shuo.one", 1.0, "Your own writing"),
    # Official vendor / project documentation
    ("", "*.anthropic.com", 0.95, "Anthropic official"),
    ("", "docs.python.org", 0.95, "Python official docs"),
    ("", "*.microsoft.github.io", 0.90, "Microsoft official docs"),
    ("", "arxiv.org", 0.90, "Academic papers"),
    ("", "*.github.io", 0.85, "GitHub Pages docs"),
    ("", "*.readthedocs.io", 0.85, "ReadTheDocs projects"),
    ("", "github.com", 0.80, "GitHub repos"),
    ("", "en.wikipedia.org", 0.75, "Wikipedia"),
    ("", "*.larksuite.com", 0.75, "Lark company wiki"),
    ("", "stackoverflow.com", 0.65, "Stack Overflow"),
    ("", "*.substack.com", 0.60, "Substack newsletters"),
    ("", "*.medium.com", 0.55, "Medium blogs"),
    # Source-type level defaults
    ("reference", "", 0.90, "Reference material"),
    ("decision", "", 0.85, "Decision records"),
    ("event", "", 0.70, "Event notes"),
    # Catch-all
    ("", "", 0.70, "Catch-all default"),
]


class Command(BaseCommand):
    help = "Seed the SourceCredibility registry with default entries (skips existing)"

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            help="Update scores for existing entries instead of skipping",
        )

    def handle(self, *args, **options):
        force = options["force"]
        created = 0
        updated = 0
        skipped = 0

        for source_type, domain_pattern, score, label in SEED_DATA:
            obj, was_created = SourceCredibility.objects.get_or_create(
                source_type=source_type,
                domain_pattern=domain_pattern,
                defaults={"score": score, "label": label},
            )
            if was_created:
                created += 1
                self.stdout.write(f"  + {label:<30} ({source_type or '*':>12}, {domain_pattern or '*':<28}) = {score}")
            elif force:
                obj.score = score
                obj.label = label
                obj.save(update_fields=["score", "label"])
                updated += 1
                self.stdout.write(f"  ~ {label:<30} ({source_type or '*':>12}, {domain_pattern or '*':<28}) = {score}")
            else:
                skipped += 1

        self.stdout.write(f"\nDone: {created} created, {updated} updated, {skipped} skipped")
