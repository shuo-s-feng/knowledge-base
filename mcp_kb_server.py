"""MCP stdio server that bridges Claude Code to the knowledge-base Django API."""

from __future__ import annotations

import httpx
from mcp.server.fastmcp import FastMCP

DJANGO_BASE = "http://localhost:8000/api"

mcp = FastMCP("knowledge-base")


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------


@mcp.tool()
async def kb_query(query: str, mode: str = "auto", top_k: int = 8) -> str:
    """Search the knowledge base with a natural-language question.

    Args:
        query: The question to ask.
        mode: Retrieval mode — auto, semantic, semantic_plus_graph, cypher, or hybrid.
        top_k: Maximum number of results to return (default 8).
    """
    async with httpx.AsyncClient(base_url=DJANGO_BASE, timeout=60) as c:
        r = await c.post("/query", json={"query": query, "mode": mode, "top_k": top_k})
        r.raise_for_status()
        return r.text


@mcp.tool()
async def kb_create_article(
    text: str,
    title: str = "",
    source_type: str = "article",
    source_uri: str = "",
) -> str:
    """Create an article in the knowledge base (async — returns a job ID).

    Args:
        text: The article content to store.
        title: Optional title for the content.
        source_type: Content type — article, note, conversation, etc.
        source_uri: Optional source URL.
    """
    async with httpx.AsyncClient(base_url=DJANGO_BASE, timeout=30) as c:
        r = await c.post("/articles", json={
            "text": text,
            "title": title,
            "source_type": source_type,
            "source_uri": source_uri,
        })
        r.raise_for_status()
        return r.text


@mcp.tool()
async def kb_job_status(job_id: str) -> str:
    """Check the status of an asynchronous job.

    Args:
        job_id: The UUID returned by kb_create_article.
    """
    async with httpx.AsyncClient(base_url=DJANGO_BASE, timeout=10) as c:
        r = await c.get(f"/jobs/{job_id}")
        r.raise_for_status()
        return r.text


@mcp.tool()
async def kb_list_notes() -> str:
    """List all notes in the knowledge base (sorted by most recently updated)."""
    async with httpx.AsyncClient(base_url=DJANGO_BASE, timeout=30) as c:
        r = await c.get("/notes")
        r.raise_for_status()
        return r.text


@mcp.tool()
async def kb_get_note(note_id: str) -> str:
    """Get full content and metadata for a specific note.

    Args:
        note_id: The note identifier (e.g. note_01KM...).
    """
    async with httpx.AsyncClient(base_url=DJANGO_BASE, timeout=10) as c:
        r = await c.get(f"/notes/{note_id}")
        r.raise_for_status()
        return r.text


@mcp.tool()
async def kb_update_note(
    note_id: str,
    title: str = "",
    body: str = "",
    tags: list[str] | None = None,
    status: str = "",
    source_type: str = "",
    source_uri: str = "",
) -> str:
    """Update an existing note's content and/or metadata.

    Only provided (non-empty) fields are updated. If body changes,
    the note is re-chunked and re-indexed in Qdrant and Neo4j.

    Args:
        note_id: The note identifier (e.g. note_01KM...).
        title: New title (leave empty to keep current).
        body: New body content (leave empty to keep current).
        tags: New tags list (omit to keep current).
        status: New status — active, archived, superseded, draft (leave empty to keep current).
        source_type: New source type (leave empty to keep current).
        source_uri: New source URI (leave empty to keep current).
    """
    payload = {}
    if title:
        payload["title"] = title
    if body:
        payload["body"] = body
    if tags is not None:
        payload["tags"] = tags
    if status:
        payload["status"] = status
    if source_type:
        payload["source_type"] = source_type
    if source_uri:
        payload["source_uri"] = source_uri

    async with httpx.AsyncClient(base_url=DJANGO_BASE, timeout=60) as c:
        r = await c.put(f"/notes/{note_id}", json=payload)
        r.raise_for_status()
        return r.text


@mcp.tool()
async def kb_delete_note(note_id: str) -> str:
    """Delete a note and all associated data (chunks, vectors, graph nodes).

    Args:
        note_id: The note identifier (e.g. note_01KM...).
    """
    async with httpx.AsyncClient(base_url=DJANGO_BASE, timeout=30) as c:
        r = await c.delete(f"/notes/{note_id}")
        r.raise_for_status()
        return f"Note {note_id} deleted successfully."


# ---------------------------------------------------------------------------
# Article Tools
# ---------------------------------------------------------------------------


@mcp.tool()
async def kb_list_articles() -> str:
    """List all articles in the knowledge base (sorted by most recently updated)."""
    async with httpx.AsyncClient(base_url=DJANGO_BASE, timeout=30) as c:
        r = await c.get("/articles")
        r.raise_for_status()
        return r.text


@mcp.tool()
async def kb_get_article(article_id: str) -> str:
    """Get article detail with full text and child notes list.

    Args:
        article_id: The article identifier (e.g. article_01KM...).
    """
    async with httpx.AsyncClient(base_url=DJANGO_BASE, timeout=10) as c:
        r = await c.get(f"/articles/{article_id}")
        r.raise_for_status()
        return r.text


@mcp.tool()
async def kb_update_article(
    article_id: str,
    title: str = "",
    raw_text: str = "",
    tags: list[str] | None = None,
    source_type: str = "",
    source_uri: str = "",
) -> str:
    """Queue an async article update and return the job payload.

    Args:
        article_id: The article identifier (e.g. article_01KM...).
        title: New title (leave empty to keep current).
        raw_text: New article content (leave empty to keep current).
        tags: New tags list (omit to keep current).
        source_type: New source type (leave empty to keep current).
        source_uri: New source URI (leave empty to keep current).
    """
    payload = {}
    if title:
        payload["title"] = title
    if raw_text:
        payload["raw_text"] = raw_text
    if tags is not None:
        payload["tags"] = tags
    if source_type:
        payload["source_type"] = source_type
    if source_uri:
        payload["source_uri"] = source_uri

    async with httpx.AsyncClient(base_url=DJANGO_BASE, timeout=60) as c:
        r = await c.put(f"/articles/{article_id}", json=payload)
        r.raise_for_status()
        return r.text


@mcp.tool()
async def kb_delete_article(article_id: str) -> str:
    """Queue an async article delete and return the job payload.

    Args:
        article_id: The article identifier (e.g. article_01KM...).
    """
    async with httpx.AsyncClient(base_url=DJANGO_BASE, timeout=30) as c:
        r = await c.delete(f"/articles/{article_id}")
        r.raise_for_status()
        return r.text


@mcp.tool()
async def kb_article_graph(article_id: str) -> str:
    """Get the knowledge-graph subgraph for a specific article.

    Returns nodes (notes, entities, topics) and their relationships
    that were built during article ingestion.

    Args:
        article_id: The article identifier (e.g. article_01KM...).
    """
    async with httpx.AsyncClient(base_url=DJANGO_BASE, timeout=30) as c:
        r = await c.get(f"/articles/{article_id}/graph")
        r.raise_for_status()
        return r.text


if __name__ == "__main__":
    mcp.run()
