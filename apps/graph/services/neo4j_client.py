from __future__ import annotations

import logging
from pathlib import Path

from apps.core.config import KBConfig, get_kb_config

logger = logging.getLogger("apps.graph")


class Neo4jAdapter:
    """Thin wrapper around the Neo4j Python driver."""

    def __init__(self, config: KBConfig | None = None):
        self._config = config or get_kb_config()
        self._driver = None

    def _get_driver(self):
        if self._driver is None:
            from neo4j import GraphDatabase

            self._driver = GraphDatabase.driver(
                self._config.neo4j_uri,
                auth=(self._config.neo4j_username, self._config.neo4j_password),
            )
        return self._driver

    def close(self):
        if self._driver:
            self._driver.close()
            self._driver = None

    def health(self) -> bool:
        try:
            self._get_driver().verify_connectivity()
            return True
        except Exception:
            return False

    def run_cypher(self, query: str, params: dict | None = None) -> list[dict]:
        """Execute a Cypher query and return records as dicts."""
        driver = self._get_driver()
        with driver.session() as session:
            result = session.run(query, params or {})
            return [record.data() for record in result]

    def run_cypher_write(self, query: str, params: dict | None = None) -> None:
        """Execute a Cypher write query."""
        driver = self._get_driver()
        with driver.session() as session:
            session.run(query, params or {})

    def run_cypher_file(self, filepath: Path) -> None:
        """Execute all Cypher statements from a file."""
        text = filepath.read_text(encoding="utf-8")
        statements = [s.strip() for s in text.split(";") if s.strip()]
        for stmt in statements:
            self.run_cypher_write(stmt)
