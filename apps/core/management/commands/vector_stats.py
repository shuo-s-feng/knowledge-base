from django.core.management.base import BaseCommand

from apps.core.config import get_kb_config


class Command(BaseCommand):
    help = "Show Qdrant vector store statistics"

    def handle(self, *args, **options):
        try:
            from apps.vector.services.qdrant_client import QdrantAdapter

            config = get_kb_config()
            adapter = QdrantAdapter(config)

            collections = adapter.client.get_collections().collections

            self.stdout.write("--- Qdrant Stats ---")
            for col in collections:
                info = adapter.client.get_collection(col.name)
                self.stdout.write(f"\n  Collection: {col.name}")
                self.stdout.write(f"    Points: {info.points_count}")
                self.stdout.write(f"    Vectors: {info.vectors_count}")
                self.stdout.write(f"    Status: {info.status}")

            if not collections:
                self.stdout.write("  No collections found.")
        except Exception as e:
            self.stderr.write(self.style.ERROR(f"Failed: {e}"))
