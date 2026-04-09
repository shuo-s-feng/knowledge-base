import logging

from rest_framework.response import Response
from rest_framework.views import APIView

from apps.graph.services.neo4j_client import Neo4jAdapter
from apps.notes.models import Article, ArticleNote

logger = logging.getLogger("apps.api")

NODES_QUERY = """
MATCH (n:Note)
RETURN n.note_id AS id, n.title AS label, 'note' AS type
UNION ALL
MATCH (e:Entity)
RETURN e.entity_id AS id, e.name AS label, 'entity' AS type
UNION ALL
MATCH (t:Topic)
RETURN t.name AS id, t.name AS label, 'topic' AS type
"""

LINKS_QUERY = """
MATCH (n:Note)-[:HAS_CHUNK]->(:Chunk)-[:MENTIONS]->(e:Entity)
RETURN DISTINCT n.note_id AS source, e.entity_id AS target, 'MENTIONS' AS type
UNION ALL
MATCH (n:Note)-[:ABOUT]->(t:Topic)
RETURN n.note_id AS source, t.name AS target, 'ABOUT' AS type
UNION ALL
MATCH (n1:Note)-[:SUPERSEDES]->(n2:Note)
RETURN n1.note_id AS source, n2.note_id AS target, 'SUPERSEDES' AS type
UNION ALL
MATCH (e1:Entity)-[:RELATED_TO]->(e2:Entity)
RETURN e1.entity_id AS source, e2.entity_id AS target, 'RELATED_TO' AS type
UNION ALL
MATCH (e1:Entity)-[:PART_OF]->(e2:Entity)
RETURN e1.entity_id AS source, e2.entity_id AS target, 'PART_OF' AS type
"""


class GraphDataView(APIView):
    """GET /api/graph — Return nodes and links for knowledge graph visualization."""

    def get(self, request):
        adapter = Neo4jAdapter()
        try:
            nodes = adapter.run_cypher(NODES_QUERY)
            links = adapter.run_cypher(LINKS_QUERY)

            # Add article nodes from Django ORM
            for article in Article.objects.values_list("article_id", "title"):
                nodes.append({"id": article[0], "label": article[1] or "Untitled", "type": "article"})

            # Add article-note links from the M2M table
            for an in ArticleNote.objects.values_list("article_id", "note_id"):
                links.append({"source": an[0], "target": an[1], "type": "HAS_NOTE"})

            node_ids = {n["id"] for n in nodes}
            valid_links = [
                link for link in links
                if link["source"] in node_ids and link["target"] in node_ids
            ]

            return Response({"nodes": nodes, "links": valid_links})
        except Exception as e:
            logger.error("Failed to fetch graph data: %s", e, exc_info=True)
            return Response({"error": str(e)}, status=500)
        finally:
            adapter.close()
