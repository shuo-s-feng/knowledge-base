from __future__ import annotations

import logging
from pathlib import Path

from apps.graph.services.neo4j_client import Neo4jAdapter

logger = logging.getLogger("apps.graph")

_CYPHER_DIR = Path(__file__).resolve().parent.parent / "cypher"


def ensure_schema(adapter: Neo4jAdapter) -> None:
    """Create all Neo4j constraints and indexes idempotently."""
    constraints_file = _CYPHER_DIR / "constraints.cypher"
    indexes_file = _CYPHER_DIR / "indexes.cypher"

    if constraints_file.exists():
        logger.info("Applying constraints from %s", constraints_file)
        adapter.run_cypher_file(constraints_file)

    if indexes_file.exists():
        logger.info("Applying indexes from %s", indexes_file)
        adapter.run_cypher_file(indexes_file)

    logger.info("Neo4j schema ensured.")
