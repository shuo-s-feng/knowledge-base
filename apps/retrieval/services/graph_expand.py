from __future__ import annotations

import logging
from dataclasses import dataclass, field

from apps.graph.services.neo4j_client import Neo4jAdapter
from apps.retrieval.modes import RetrievalMode
from apps.retrieval.services.semantic import RetrievalContext, SearchResult

logger = logging.getLogger("apps.retrieval")


@dataclass
class ExpansionResult:
    context: RetrievalContext
    entities_found: list[dict] = field(default_factory=list)
    related_chunk_count: int = 0
    related_note_ids: list[str] = field(default_factory=list)


class GraphExpander:
    """Expand semantic retrieval results using graph traversal."""

    def __init__(self, neo4j_adapter: Neo4jAdapter):
        self._neo4j = neo4j_adapter

    def expand(self, query: str, seed_context: RetrievalContext) -> ExpansionResult:
        """Expand seed context by traversing entity/topic relationships in Neo4j.

        Uses 1-2 hop traversal from seed entities and notes.
        """
        seed_note_ids = [ref.note_id for ref in seed_context.note_refs]
        if not seed_note_ids:
            return ExpansionResult(context=seed_context)

        # Find entities mentioned in seed chunks
        entity_hits = self._find_related_entities(seed_note_ids)

        # Find related notes via shared entities (1-2 hops)
        related_chunks = self._find_related_chunks(seed_note_ids)

        # Merge graph-expanded chunks with seed chunks
        existing_chunk_ids = {c.chunk_id for c in seed_context.chunks}
        added_note_ids: list[str] = []
        for chunk in related_chunks:
            if chunk.chunk_id not in existing_chunk_ids:
                seed_context.chunks.append(chunk)
                existing_chunk_ids.add(chunk.chunk_id)
                if chunk.note_id not in added_note_ids:
                    added_note_ids.append(chunk.note_id)

        # Add entity info to context
        seed_context.entities.extend(entity_hits)
        seed_context.mode = RetrievalMode.SEMANTIC_PLUS_GRAPH

        return ExpansionResult(
            context=seed_context,
            entities_found=[
                {"name": e.get("name", ""), "entity_type": e.get("entity_type", "")}
                for e in entity_hits
            ],
            related_chunk_count=len(related_chunks),
            related_note_ids=added_note_ids,
        )

    def _find_related_entities(self, note_ids: list[str]) -> list[dict]:
        """Find entities mentioned in the given notes."""
        try:
            records = self._neo4j.run_cypher(
                """
                MATCH (n:Note)-[:HAS_CHUNK]->(c:Chunk)-[:MENTIONS]->(e:Entity)
                WHERE n.note_id IN $note_ids
                RETURN DISTINCT e.entity_id AS entity_id,
                       e.name AS name,
                       e.entity_type AS entity_type,
                       e.description AS description
                LIMIT 20
                """,
                {"note_ids": note_ids},
            )
            return records
        except Exception as e:
            logger.warning("Entity lookup failed: %s", e)
            return []

    def _find_related_chunks(self, note_ids: list[str]) -> list[SearchResult]:
        """Find chunks from related notes (via shared entities, 1-2 hops)."""
        try:
            records = self._neo4j.run_cypher(
                """
                MATCH (n:Note)-[:HAS_CHUNK]->(c:Chunk)-[:MENTIONS]->(e:Entity)
                      <-[:MENTIONS]-(c2:Chunk)<-[:HAS_CHUNK]-(n2:Note)
                WHERE n.note_id IN $note_ids
                  AND NOT n2.note_id IN $note_ids
                  AND n2.status = 'active'
                RETURN DISTINCT c2.chunk_id AS chunk_id,
                       n2.note_id AS note_id,
                       c2.text AS text,
                       n2.title AS title,
                       n2.path AS path
                LIMIT 10
                """,
                {"note_ids": note_ids},
            )
            return [
                SearchResult(
                    chunk_id=r["chunk_id"],
                    note_id=r["note_id"],
                    score=0.5,  # Lower score for graph-expanded results
                    text=r.get("text", ""),
                    payload={
                        "title": r.get("title", ""),
                        "path": r.get("path", ""),
                    },
                )
                for r in records
            ]
        except Exception as e:
            logger.warning("Graph expansion failed: %s", e)
            return []
