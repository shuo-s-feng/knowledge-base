from django.core.management.base import BaseCommand

from apps.jobs.services.ingest_worker import build_query_service


class Command(BaseCommand):
    help = "Query the knowledge base"

    def add_arguments(self, parser):
        parser.add_argument("query", help="The question to ask")
        parser.add_argument("--mode", default="auto", help="Retrieval mode")
        parser.add_argument("--top-k", type=int, default=8, help="Number of results")
        parser.add_argument("--debug", action="store_true", help="Show debug information")

    def handle(self, *args, **options):
        query = options["query"]
        mode = options["mode"]
        top_k = options["top_k"]
        debug = options["debug"]

        self.stdout.write(f"Query: {query}")
        self.stdout.write(f"Mode: {mode}\n")

        try:
            service = build_query_service()
            response = service.answer_query(query=query, mode=mode, top_k=top_k)

            self.stdout.write(self.style.SUCCESS(f"Mode used: {response.mode_used}"))
            self.stdout.write(f"Latency: {response.latency_ms}ms\n")

            if response.summary:
                self.stdout.write(self.style.MIGRATE_HEADING("Summary"))
                self.stdout.write(f"{response.summary}\n")

            if response.answer:
                self.stdout.write(self.style.MIGRATE_HEADING("Answer"))
                self.stdout.write(f"{response.answer}\n")

            if response.supporting_notes:
                self.stdout.write(self.style.MIGRATE_HEADING("Supporting Notes"))
                for note in response.supporting_notes:
                    self.stdout.write(f"  - {note['note_id']}: {note['title']}")

            if debug:
                self.stdout.write(self.style.MIGRATE_HEADING("\nDebug: Provenance"))
                for p in response.provenance:
                    self.stdout.write(f"  - {p['note_id']}:{p['chunk_id']}")

                if response.conflicts:
                    self.stdout.write(self.style.MIGRATE_HEADING("Debug: Conflicts"))
                    for c in response.conflicts:
                        self.stdout.write(f"  - {c}")

        except Exception as e:
            self.stderr.write(self.style.ERROR(f"Query failed: {e}"))
