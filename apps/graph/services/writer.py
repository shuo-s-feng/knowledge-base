from __future__ import annotations

import logging

from apps.graph.services.neo4j_client import Neo4jAdapter

logger = logging.getLogger("apps.graph")


def upsert_note(adapter: Neo4jAdapter, note: dict) -> None:
    """MERGE a Note node in Neo4j."""
    adapter.run_cypher_write(
        """
        MERGE (n:Note {note_id: $note_id})
        SET n.title = $title,
            n.path = $path,
            n.status = $status,
            n.language = $language,
            n.created_at = $created_at,
            n.updated_at = $updated_at,
            n.source_type = $source_type,
            n.source_uri = $source_uri
        """,
        note,
    )


def upsert_chunks(adapter: Neo4jAdapter, note_id: str, chunks: list[dict]) -> None:
    """MERGE Chunk nodes and HAS_CHUNK + NEXT relationships."""
    for chunk in chunks:
        adapter.run_cypher_write(
            """
            MERGE (c:Chunk {chunk_id: $chunk_id})
            SET c.note_id = $note_id,
                c.chunk_index = $chunk_index,
                c.text = $text,
                c.token_count = $token_count
            WITH c
            MATCH (n:Note {note_id: $note_id})
            MERGE (n)-[:HAS_CHUNK]->(c)
            """,
            {
                "chunk_id": chunk["chunk_id"],
                "note_id": note_id,
                "chunk_index": chunk["chunk_index"],
                "text": chunk.get("content", chunk.get("text", "")),
                "token_count": chunk.get("token_count", 0),
            },
        )

    # Create NEXT relationships between sequential chunks
    for i in range(len(chunks) - 1):
        adapter.run_cypher_write(
            """
            MATCH (c1:Chunk {chunk_id: $id1})
            MATCH (c2:Chunk {chunk_id: $id2})
            MERGE (c1)-[:NEXT]->(c2)
            """,
            {"id1": chunks[i]["chunk_id"], "id2": chunks[i + 1]["chunk_id"]},
        )


def upsert_entity(adapter: Neo4jAdapter, entity: dict) -> None:
    """MERGE an Entity node."""
    adapter.run_cypher_write(
        """
        MERGE (e:Entity {entity_id: $entity_id})
        SET e.name = $name,
            e.canonical_name = $canonical_name,
            e.entity_type = $entity_type,
            e.description = $description,
            e.language = $language
        """,
        entity,
    )


def upsert_claim(adapter: Neo4jAdapter, claim: dict) -> None:
    """MERGE a Claim node."""
    adapter.run_cypher_write(
        """
        MERGE (c:Claim {claim_id: $claim_id})
        SET c.text = $text,
            c.polarity = $polarity,
            c.confidence = $confidence,
            c.time_scope = $time_scope
        """,
        claim,
    )


def link_chunk_mentions(adapter: Neo4jAdapter, chunk_id: str, entity_ids: list[str]) -> None:
    """Create MENTIONS relationships from a Chunk to Entities."""
    for eid in entity_ids:
        adapter.run_cypher_write(
            """
            MATCH (c:Chunk {chunk_id: $chunk_id})
            MATCH (e:Entity {entity_id: $entity_id})
            MERGE (c)-[:MENTIONS]->(e)
            """,
            {"chunk_id": chunk_id, "entity_id": eid},
        )


def link_note_topics(adapter: Neo4jAdapter, note_id: str, topic_names: list[str]) -> None:
    """Create ABOUT relationships from a Note to Topics."""
    for name in topic_names:
        adapter.run_cypher_write(
            """
            MERGE (t:Topic {name: $name})
            WITH t
            MATCH (n:Note {note_id: $note_id})
            MERGE (n)-[:ABOUT]->(t)
            """,
            {"note_id": note_id, "name": name},
        )


def link_entity_relation(
    adapter: Neo4jAdapter, source_id: str, target_id: str, relation_type: str
) -> None:
    """Create a typed relationship between two Entities."""
    allowed = {"RELATED_TO", "PART_OF", "DEPENDS_ON"}
    if relation_type not in allowed:
        logger.warning("Skipping unknown relation type: %s", relation_type)
        return

    adapter.run_cypher_write(
        f"""
        MATCH (s:Entity {{entity_id: $source_id}})
        MATCH (t:Entity {{entity_id: $target_id}})
        MERGE (s)-[:{relation_type}]->(t)
        """,
        {"source_id": source_id, "target_id": target_id},
    )


def link_note_supersedes(adapter: Neo4jAdapter, new_note_id: str, old_note_id: str) -> None:
    """Create a SUPERSEDES relationship between notes."""
    adapter.run_cypher_write(
        """
        MATCH (n1:Note {note_id: $new_id})
        MATCH (n2:Note {note_id: $old_id})
        MERGE (n1)-[:SUPERSEDES]->(n2)
        """,
        {"new_id": new_note_id, "old_id": old_note_id},
    )


def link_note_source(adapter: Neo4jAdapter, note_id: str, source: dict) -> None:
    """Create a FROM_SOURCE relationship."""
    adapter.run_cypher_write(
        """
        MERGE (s:Source {source_id: $source_id})
        SET s.uri = $uri, s.source_type = $source_type, s.title = $title
        WITH s
        MATCH (n:Note {note_id: $note_id})
        MERGE (n)-[:FROM_SOURCE]->(s)
        """,
        {"note_id": note_id, **source},
    )


def unlink_note_source(adapter: Neo4jAdapter, note_id: str, source_id: str) -> None:
    """Remove a FROM_SOURCE relationship for a specific note/source pair."""
    adapter.run_cypher_write(
        """
        MATCH (n:Note {note_id: $note_id})-[r:FROM_SOURCE]->(s:Source {source_id: $source_id})
        DELETE r
        """,
        {"note_id": note_id, "source_id": source_id},
    )


def delete_source(adapter: Neo4jAdapter, source_id: str) -> None:
    """Delete a Source node after its note links have been removed."""
    adapter.run_cypher_write(
        """
        MATCH (s:Source {source_id: $source_id})
        DETACH DELETE s
        """,
        {"source_id": source_id},
    )


def delete_note_graph(adapter: Neo4jAdapter, note_id: str) -> None:
    """Delete a note and its chunks from the graph."""
    adapter.run_cypher_write(
        """
        MATCH (n:Note {note_id: $note_id})-[:HAS_CHUNK]->(c:Chunk)
        DETACH DELETE c
        """,
        {"note_id": note_id},
    )
    adapter.run_cypher_write(
        """
        MATCH (n:Note {note_id: $note_id})
        DETACH DELETE n
        """,
        {"note_id": note_id},
    )
