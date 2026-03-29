# Knowledge Base — User Manual

## Overview

A local-first knowledge base that stores atomic notes as Markdown files, mirrors full-article snapshots to the local workspace, indexes note content into vector (Qdrant) and graph (Neo4j) databases, and answers questions by composing synthesized articles with provenance.

**Key principle:** Atomic note Markdown is the retrieval source of truth. Full article bodies remain authoritative in SQLite and are mirrored to `workspace/articles/` as system-managed snapshots. Neo4j and Qdrant are derived indexes that can be rebuilt at any time.

---

## Prerequisites

- Python 3.11+
- Docker (for Neo4j and Qdrant)
- A local LLM server (vLLM or Ollama) serving `gpt-oss-20b` with an OpenAI-compatible API
- An embedding model (`BAAI/bge-m3`) available locally

> The system works in **offline mode** without Neo4j, Qdrant, or an LLM server — see [Offline Mode](#offline-mode) below.

---

## Setup

### 1. Install dependencies

```bash
uv sync          # or: pip install -e .
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env with your settings
```

Key variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `KB_WORKSPACE` | `./workspace` | Root directory for notes |
| `KB_NEO4J_URI` | `bolt://localhost:7687` | Neo4j connection |
| `KB_NEO4J_USERNAME` | `neo4j` | Neo4j username |
| `KB_NEO4J_PASSWORD` | `please-change-me` | Neo4j password |
| `KB_QDRANT_URL` | `http://localhost:6333` | Qdrant connection |
| `KB_LLM_BASE_URL` | `http://localhost:8000/v1` | OpenAI-compatible LLM endpoint |
| `KB_LLM_MODEL` | `gpt-oss-20b` | LLM model name |
| `KB_EMBEDDING_MODEL` | `BAAI/bge-m3` | Embedding model |
| `KB_EMBEDDING_DEVICE` | `cpu` | Device for embeddings (`cpu` or `cuda`) |
| `KB_DEFAULT_TOP_K` | `8` | Default number of results |
| `KB_ENABLE_TEXT2CYPHER` | `false` | Enable Text2Cypher routing |

### 3. Start backing services

```bash
docker compose up -d neo4j qdrant
```

### 4. Run migrations

```bash
./.venv/bin/python manage.py migrate
```

### 5. Verify

```bash
./.venv/bin/python manage.py health_check
```

---

## CLI Usage (Management Commands)

All commands are run via Django's `manage.py`.

### Create an article

Import an article or text file. The system normalizes it, assigns frontmatter, chunks it, and indexes it.

```bash
python manage.py create_article --file ./article.txt \
  --source-uri "https://example.com/article" \
  --source-type article \
  --title "Optional title override"
```

**Flags:**
- `--file` (required): Path to the text file
- `--source-uri`: Original URL for provenance
- `--source-type`: One of `article`, `note`, `paste`, etc. (default: `article`)
- `--title`: Override the auto-detected title

### Index an existing Markdown note

If you already have a canonical Markdown note with frontmatter, index it directly:

```bash
python manage.py ingest_note ./workspace/notes/2026/2026-03-24-my-note.md
```

This reads the frontmatter, chunks the body, and writes to SQLite, Qdrant, and Neo4j.

### Query the knowledge base

```bash
python manage.py kb_query "What is GraphRAG and when should I use it?"
```

**Flags:**
- `--mode`: Retrieval mode — `auto`, `semantic`, `semantic_plus_graph`, `cypher`, or `hybrid` (default: `auto`)
- `--top-k`: Number of results to retrieve (default: `8`)
- `--debug`: Show provenance details and conflict information

Example with debug output:

```bash
python manage.py kb_query "How does layer 3 connect to layer 2?" --mode auto --debug
```

### Rebuild all indexes

Re-chunk and re-index every note in the database:

```bash
python manage.py reindex_all
```

### View graph statistics

```bash
python manage.py graph_stats
```

Shows counts for each node label (Note, Chunk, Entity, Claim, Topic, Source) and relationship types in Neo4j.

### View vector statistics

```bash
python manage.py vector_stats
```

Shows Qdrant collection names, point counts, and status.

---

## REST API

Start the server:

```bash
python manage.py runserver 127.0.0.1:8000
```

### Endpoints

#### `POST /api/articles` — Create an article

```bash
curl -X POST http://127.0.0.1:8000/api/articles \
  -H 'Content-Type: application/json' \
  -d '{
    "text": "Your article content here...",
    "title": "Optional title",
    "source_uri": "https://example.com",
    "source_type": "article"
  }'
```

Response:

```json
{"article_id": "article_abc", "job_id": "abc-123", "status": "queued"}
```

#### `POST /api/query` — Ask a question

```bash
curl -X POST http://127.0.0.1:8000/api/query \
  -H 'Content-Type: application/json' \
  -d '{"query": "What is GraphRAG?", "mode": "auto", "top_k": 5}'
```

Response:

```json
{
  "query_id": "qry_123",
  "mode_used": "semantic",
  "summary": "Short summary...",
  "answer": "Full synthesized answer...",
  "supporting_notes": [
    {"note_id": "note_abc", "title": "GraphRAG Overview"}
  ],
  "provenance": [
    {"note_id": "note_abc", "chunk_id": "chunk_001"}
  ],
  "conflicts": [],
  "latency_ms": 420
}
```

#### `GET /api/notes/{note_id}` — Get a note

```bash
curl http://127.0.0.1:8000/api/notes/note_abc
```

Returns note metadata, tags, and full body content.

#### `GET /api/jobs/{job_id}` — Check job status

```bash
curl http://127.0.0.1:8000/api/jobs/abc-123
```

Jobs include article creation, update, and delete operations.

#### `PUT /api/articles/{article_id}` — Queue an article update

```bash
curl -X PUT http://127.0.0.1:8000/api/articles/article_abc \
  -H 'Content-Type: application/json' \
  -d '{"title": "Renamed article", "tags": ["updated"]}'
```

Response:

```json
{"article_id": "article_abc", "job_id": "abc-123", "status": "queued"}
```

Metadata-only updates are also asynchronous. Duplicate-content conflicts surface through `GET /api/jobs/{job_id}` as failed jobs with `result.conflict`.

#### `DELETE /api/articles/{article_id}` — Queue an article delete

```bash
curl -X DELETE http://127.0.0.1:8000/api/articles/article_abc
```

Response:

```json
{"article_id": "article_abc", "job_id": "abc-124", "status": "queued"}
```

#### `POST /api/reindex/{note_id}` — Reindex a single note

```bash
curl -X POST http://127.0.0.1:8000/api/reindex/note_abc
```

---

## Django Admin

Access the admin interface at `http://127.0.0.1:8000/admin/` to browse and inspect:

- **NoteFile** — all stored notes with metadata
- **ChunkRecord** — individual chunks with token counts
- **IngestionJob** — job history and status
- **QueryLog** — past queries, modes used, and latencies

Create a superuser first:

```bash
python manage.py createsuperuser
```

---

## Note Format

Canonical notes live in `workspace/notes/` as Markdown files with YAML frontmatter:

```markdown
---
note_id: note_01HQY8J0P8K2QGJY8B4E2W7R4A
title: GraphRAG Python Package Overview
created_at: 2026-03-24T10:31:22Z
updated_at: 2026-03-24T10:31:22Z
source_type: article
source_uri: https://example.com/article
language: en
tags:
  - knowledge-base
  - graph-rag
status: active
supersedes: []
aliases: []
entity_refs: []
---

# Summary

Your content here...

# Key Claims

...
```

**Status values:** `active`, `superseded`, `draft`, `archived`

---

## Retrieval Modes

The retrieval planner (`--mode auto`) automatically selects the best strategy:

| Mode | When used | What it does |
|------|-----------|-------------|
| `semantic` | Broad questions ("summarize my notes on X") | Embeds query, searches Qdrant top-k, groups by note |
| `semantic_plus_graph` | Relationship questions ("how does X connect to Y") | Semantic search + Neo4j graph expansion from seed entities |
| `cypher` | Structural questions ("which notes supersede X") | Direct Cypher query against Neo4j |
| `hybrid` | Mixed exploratory questions | Combines all strategies |
| `auto` | Default | Analyzes query and picks the best mode |

---

## Offline Mode

The system degrades gracefully when external services are unavailable:

- **No Qdrant:** Vector indexing is skipped; queries fall back to a SQLite-backed keyword search
- **No Neo4j:** Graph indexing and expansion are skipped; queries use semantic-only retrieval
- **No LLM server:** Entity extraction and answer composition are skipped; raw chunk text is returned directly

Notes are always saved to Markdown files and SQLite regardless of service availability.

---

## Workspace Layout

```
workspace/
  notes/          # Canonical Markdown notes (source of truth)
    2026/
      2026-03-24-graphrag-intro.md
  inbox/          # Incoming raw files before processing
  cache/          # SQLite database, temporary files
  exports/        # Exported data
```

---

## Common Workflows

### Add knowledge from an article

```bash
# Save article text to a file, then create the article
python manage.py create_article --file ./article.txt \
  --source-uri "https://example.com/article" \
  --source-type article
```

### Ask a question about your knowledge

```bash
python manage.py kb_query "What are the tradeoffs of GraphRAG vs pure vector search?"
```

### Update a note and re-index

1. Edit the Markdown file directly in `workspace/notes/`
2. Re-index it:

```bash
python manage.py ingest_note ./workspace/notes/2026/2026-03-24-my-note.md
```

Or re-index everything:

```bash
python manage.py reindex_all
```

### Debug a query

```bash
python manage.py kb_query "your question" --debug
```

This shows which notes and chunks contributed to the answer, plus any detected conflicts.
