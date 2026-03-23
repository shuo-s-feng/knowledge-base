from pathlib import Path

from django.core.management.base import BaseCommand

from apps.core.config import get_kb_config


class Command(BaseCommand):
    help = "Check connectivity to all knowledge base services"

    def handle(self, *args, **options):
        config = get_kb_config()
        results = {}

        # Django DB
        results["django_db"] = self._check_django_db()

        # Workspace directory
        results["workspace"] = self._check_workspace(config.workspace_path)

        # Neo4j
        results["neo4j"] = self._check_neo4j(config)

        # Qdrant
        results["qdrant"] = self._check_qdrant(config)

        # LLM endpoint
        results["llm"] = self._check_llm(config)

        # Summary
        self.stdout.write("\n--- Health Check Summary ---")
        all_ok = True
        for name, (ok, msg) in results.items():
            status = self.style.SUCCESS("PASS") if ok else self.style.ERROR("FAIL")
            self.stdout.write(f"  {name}: {status} — {msg}")
            if not ok:
                all_ok = False

        if all_ok:
            self.stdout.write(self.style.SUCCESS("\nAll checks passed."))
        else:
            self.stdout.write(self.style.WARNING("\nSome checks failed."))

    def _check_django_db(self):
        try:
            from django.db import connection

            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
            return True, "connected"
        except Exception as e:
            return False, str(e)

    def _check_workspace(self, workspace_path: Path):
        try:
            path = Path(workspace_path)
            if not path.exists():
                return False, f"directory does not exist: {path}"
            if not path.is_dir():
                return False, f"not a directory: {path}"
            # Check writable by attempting to create a temp file
            test_file = path / ".health_check_test"
            test_file.touch()
            test_file.unlink()
            return True, f"writable at {path}"
        except Exception as e:
            return False, str(e)

    def _check_neo4j(self, config):
        try:
            from neo4j import GraphDatabase

            driver = GraphDatabase.driver(
                config.neo4j_uri,
                auth=(config.neo4j_username, config.neo4j_password),
            )
            driver.verify_connectivity()
            driver.close()
            return True, f"connected to {config.neo4j_uri}"
        except Exception as e:
            return False, str(e)

    def _check_qdrant(self, config):
        try:
            from qdrant_client import QdrantClient

            client = QdrantClient(url=config.qdrant_url, timeout=5)
            client.get_collections()
            return True, f"connected to {config.qdrant_url}"
        except Exception as e:
            return False, str(e)

    def _check_llm(self, config):
        try:
            import httpx

            resp = httpx.get(f"{config.llm_base_url}/models", timeout=5)
            resp.raise_for_status()
            return True, f"reachable at {config.llm_base_url}"
        except Exception as e:
            return False, str(e)
