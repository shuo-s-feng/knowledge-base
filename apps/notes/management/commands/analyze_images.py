from django.core.management.base import BaseCommand

from apps.notes.models import Image
from apps.notes.services.image_indexing import index_image


class Command(BaseCommand):
    help = "Analyze and embed all un-processed images"

    def handle(self, *args, **options):
        images = Image.objects.filter(analyzed_at__isnull=True)
        total = images.count()

        if total == 0:
            self.stdout.write("No un-analyzed images found.")
            return

        self.stdout.write(f"Found {total} un-analyzed image(s). Processing...")

        success = 0
        failed = 0
        for image in images:
            try:
                index_image(image.image_id)
                success += 1
                self.stdout.write(f"  [{success + failed}/{total}] {image.image_id}: OK")
            except Exception as exc:
                failed += 1
                self.stderr.write(f"  [{success + failed}/{total}] {image.image_id}: FAILED — {exc}")

        self.stdout.write(f"\nDone. {success} succeeded, {failed} failed out of {total}.")
