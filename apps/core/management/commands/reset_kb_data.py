from __future__ import annotations

import shutil
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connections

from apps.core.config import get_kb_config

MANAGED_WORKSPACE_DIRS = ("cache", "notes", "articles", "inbox", "exports")
SQLITE_SIDE_SUFFIXES = ("", "-wal", "-shm", "-journal")


class Command(BaseCommand):
    help = "Reset backend runtime data for a clean local start"

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            help="Skip the confirmation prompt",
        )

    def handle(self, *args, **options):
        config = get_kb_config()
        workspace_path = Path(config.workspace_path)

        engine = settings.DATABASES["default"]["ENGINE"]
        db_name = settings.DATABASES["default"]["NAME"]
        sqlite_path = Path(db_name) if "sqlite3" in engine and db_name != ":memory:" else None

        self._validate_targets(workspace_path, sqlite_path)
        self._confirm_if_needed(force=options["force"], workspace_path=workspace_path)

        self.stdout.write("Resetting backend data...")

        qdrant_status = self._clear_qdrant(config)
        neo4j_status = self._clear_neo4j(config)
        primary_store = self._reset_primary_store(
            workspace_path=workspace_path,
            sqlite_path=sqlite_path,
        )

        self.stdout.write(f"  SQLite: {primary_store['database']}")
        self.stdout.write(
            f"  Workspace: removed {primary_store['removed_paths']} item(s) under {workspace_path}"
        )
        self.stdout.write(f"  Neo4j: {neo4j_status}")
        self.stdout.write(f"  Qdrant: {qdrant_status}")
        self.stdout.write(self.style.SUCCESS("Reset complete."))

    def _confirm_if_needed(self, *, force: bool, workspace_path: Path) -> None:
        if force:
            return

        prompt = (
            "This will delete workspace files, reset the primary database, and clear any "
            "reachable Neo4j/Qdrant data for "
            f"{workspace_path}. Type 'reset' to continue: "
        )
        if input(prompt).strip().lower() != "reset":
            raise CommandError("Reset aborted.")

    def _validate_targets(self, workspace_path: Path, sqlite_path: Path | None) -> None:
        workspace_resolved = workspace_path.expanduser().resolve()
        project_root = Path(settings.BASE_DIR).resolve()
        unsafe_dirs = {
            Path("/").resolve(),
            Path.home().resolve(),
            project_root,
        }
        if workspace_resolved in unsafe_dirs:
            raise CommandError(f"Refusing to reset unsafe workspace path: {workspace_resolved}")

        if sqlite_path is None:
            return

        sqlite_resolved = sqlite_path.expanduser().resolve()
        if sqlite_resolved in unsafe_dirs:
            raise CommandError(f"Refusing to delete unsafe database path: {sqlite_resolved}")
        if sqlite_resolved.is_dir():
            raise CommandError(f"Database path is a directory, not a file: {sqlite_resolved}")

    def _reset_primary_store(
        self,
        *,
        workspace_path: Path,
        sqlite_path: Path | None,
    ) -> dict[str, str | int]:
        if sqlite_path is not None:
            self._prepare_sqlite_reset(sqlite_path)

        removed_paths = self._clear_workspace(workspace_path)

        if sqlite_path is not None:
            sqlite_path.parent.mkdir(parents=True, exist_ok=True)
            call_command("migrate", interactive=False, verbosity=0)
            database_status = f"recreated schema at {sqlite_path}"
        else:
            call_command("flush", interactive=False, verbosity=0)
            database_status = "flushed all tables"

        return {
            "database": database_status,
            "removed_paths": removed_paths,
        }

    def _prepare_sqlite_reset(self, sqlite_path: Path) -> None:
        connections.close_all()
        for suffix in SQLITE_SIDE_SUFFIXES:
            candidate = sqlite_path if not suffix else Path(f"{sqlite_path}{suffix}")
            if candidate.exists():
                candidate.unlink()

    def _clear_workspace(self, workspace_path: Path) -> int:
        removed_paths = 0

        if workspace_path.exists():
            for child in workspace_path.iterdir():
                if child.is_dir():
                    shutil.rmtree(child)
                else:
                    child.unlink()
                removed_paths += 1
        else:
            workspace_path.mkdir(parents=True, exist_ok=True)

        for dirname in MANAGED_WORKSPACE_DIRS:
            (workspace_path / dirname).mkdir(parents=True, exist_ok=True)

        return removed_paths

    def _clear_qdrant(self, config) -> str:
        try:
            from apps.vector.services.qdrant_client import QdrantAdapter

            adapter = QdrantAdapter(config)
            if not adapter.health():
                return f"skipped (unreachable at {config.qdrant_url})"

            collections = [c.name for c in adapter.client.get_collections().collections]
            for collection_name in collections:
                adapter.delete_collection(collection_name)
            return f"cleared {len(collections)} collection(s)"
        except Exception as exc:
            return f"skipped ({exc})"

    def _clear_neo4j(self, config) -> str:
        try:
            from apps.graph.services.neo4j_client import Neo4jAdapter

            adapter = Neo4jAdapter(config)
            try:
                if not adapter.health():
                    return f"skipped (unreachable at {config.neo4j_uri})"

                adapter.run_cypher_write("MATCH (n) DETACH DELETE n")
                return "cleared graph data"
            finally:
                adapter.close()
        except Exception as exc:
            return f"skipped ({exc})"
