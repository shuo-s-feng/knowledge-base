from django.core.management.base import BaseCommand

from apps.core.config import get_kb_config


class Command(BaseCommand):
    help = "Show Neo4j graph statistics"

    def handle(self, *args, **options):
        try:
            from apps.graph.services.neo4j_client import Neo4jAdapter

            config = get_kb_config()
            adapter = Neo4jAdapter(config)

            labels = [
                ("Note", "MATCH (n:Note) RETURN count(n) AS count"),
                ("Chunk", "MATCH (n:Chunk) RETURN count(n) AS count"),
                ("Entity", "MATCH (n:Entity) RETURN count(n) AS count"),
                ("Claim", "MATCH (n:Claim) RETURN count(n) AS count"),
                ("Topic", "MATCH (n:Topic) RETURN count(n) AS count"),
                ("Source", "MATCH (n:Source) RETURN count(n) AS count"),
            ]

            self.stdout.write("--- Neo4j Graph Stats ---")
            for label, query in labels:
                result = adapter.run_cypher(query)
                count = result[0]["count"] if result else 0
                self.stdout.write(f"  {label}: {count}")

            # Relationship counts
            rel_result = adapter.run_cypher(
                "MATCH ()-[r]->() RETURN type(r) AS type, count(r) AS count "
                "ORDER BY count DESC"
            )
            self.stdout.write("\n--- Relationships ---")
            for row in rel_result:
                self.stdout.write(f"  {row['type']}: {row['count']}")

            adapter.close()
        except Exception as e:
            self.stderr.write(self.style.ERROR(f"Failed: {e}"))
