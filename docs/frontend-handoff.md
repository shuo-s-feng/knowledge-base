# Knowledge Base — Frontend Developer Handoff

**Date:** March 29, 2026
**Status:** API-only backend, no UI yet

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [API Endpoints](#2-api-endpoints)
3. [Key Data Models](#3-key-data-models)
4. [Frontend Integration Notes](#4-frontend-integration-notes)
5. [Suggested UI Screens](#5-suggested-ui-screens)
6. [Running the Backend Locally](#6-running-the-backend-locally)
7. [MCP Server (Claude Code Integration)](#7-mcp-server-claude-code-integration)
8. [Open Questions / Decisions Needed](#8-open-questions--decisions-needed)

---

## 1. Project Overview

A local-first knowledge base system built on Django that stores canonical content as Markdown files and provides intelligent retrieval using GraphRAG (Graph + Vector Retrieval-Augmented Generation). The frontend will be the primary interface for ingesting content, querying the knowledge base, and exploring results with full provenance.

| Component | Technology |
|-----------|-----------|
| Framework | Django 5.x + Django REST Framework |
| Graph DB | Neo4j 5.x |
| Vector DB | Qdrant |
| Metadata DB | SQLite |
| Embeddings | sentence-transformers (BAAI/bge-m3) |
| LLM | OpenAI-compatible local endpoint (vLLM) |

**Base URL:** `http://localhost:8000/api/`

**Authentication:** None (MVP). Single local user assumed.

---

## 2. API Endpoints

All ingestion endpoints are **truly asynchronous** — they return `202 Accepted` immediately with a `job_id`. Ingestion runs in a background thread; poll `GET /api/jobs/{job_id}` to track progress.

### POST /api/ingest/raw

Ingest raw text content.

**Request (JSON):**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `text` | string | Yes | Raw text/article content |
| `title` | string | No | Override auto-detected title |
| `source_uri` | string | No | Source URL for provenance |
| `source_type` | string | No | Default: `"article"` |

**Response (202):**

```json
{
  "job_id": "uuid-string",
  "status": "queued"
}
```

> **Note:** The response returns immediately. The `status` will always be `"queued"` at this point. Poll `GET /api/jobs/{job_id}` to wait for `"completed"` or `"failed"`.

### POST /api/ingest/file

Upload and ingest a file via `multipart/form-data`.

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `file` | binary | Yes | The file to ingest |
| `source_uri` | string | No | Source URL |
| `source_type` | string | No | Default: `"article"` |

**Response (202):** Same as `/api/ingest/raw`.

### GET /api/jobs/{job_id}

Poll job status.

**Response (200):**

```json
{
  "job_id": "uuid",
  "job_type": "ingest_raw | update_article | delete_article | reindex_note | rebuild_graph | rebuild_vectors",
  "status": "queued | running | completed | failed",
  "error": "error message or null",
  "result": {},
  "created_at": "ISO datetime",
  "started_at": "ISO datetime or null",
  "finished_at": "ISO datetime or null"
}
```

### POST /api/query

Main search/retrieval endpoint. Accepts a natural language question, returns a synthesized answer with provenance.

**Request (JSON):**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `query` | string | Yes | Natural language question |
| `mode` | string | No | Default: `"auto"`. One of: `auto`, `semantic`, `semantic_plus_graph`, `cypher`, `hybrid` |
| `top_k` | integer | No | Default: `8`. Number of results to retrieve |

**Response (200):**

```json
{
  "query_id": "uuid",
  "mode_used": "semantic",
  "summary": "Brief abstract of the answer",
  "answer": "Full synthesized answer (may contain Markdown)",
  "supporting_notes": [
    { "note_id": "note_01HQY...", "title": "GraphRAG Overview" }
  ],
  "provenance": [
    { "note_id": "note_01HQY...", "chunk_id": "note_01HQY...::0" }
  ],
  "conflicts": [
    { "description": "Two sources disagree on...", "note_ids": ["note_1", "note_2"] }
  ],
  "latency_ms": 3500
}
```

### GET /api/notes

List all notes (ordered by most recently updated).

**Response (200):**

```json
[
  {
    "note_id": "note_01HQY8J0P8K2QGJY8B4E2W7R4A",
    "title": "GraphRAG Overview",
    "path": "./workspace/notes/2026/2026-03-24-graphrag-demo.md",
    "language": "en",
    "status": "active",
    "source_type": "article",
    "source_uri": "https://...",
    "tags": ["knowledge-base", "graph-rag"],
    "created_at": "ISO datetime",
    "updated_at": "ISO datetime",
    "indexed_at": "ISO datetime or null"
  }
]
```

### GET /api/notes/{note_id}

Fetch a single note with full content.

**Response (200):**

```json
{
  "note_id": "note_01HQY8J0P8K2QGJY8B4E2W7R4A",
  "title": "GraphRAG Overview",
  "path": "./workspace/notes/2026/2026-03-24-graphrag-demo.md",
  "language": "en",
  "status": "active | superseded | draft | archived",
  "source_type": "article",
  "source_uri": "https://...",
  "tags": ["knowledge-base", "graph-rag"],
  "created_at": "ISO datetime",
  "updated_at": "ISO datetime",
  "indexed_at": "ISO datetime or null",
  "body": "# Full markdown content here..."
}
```

### GET /api/articles

List all articles (metadata only, no raw_text).

**Response (200):**

```json
[
  {
    "article_id": "article_01HQY...",
    "title": "GraphRAG Overview",
    "language": "en",
    "status": "active",
    "source_type": "article",
    "source_uri": "https://...",
    "tags": [],
    "note_count": 3,
    "created_at": "ISO datetime",
    "updated_at": "ISO datetime"
  }
]
```

### POST /api/articles

Create an article and trigger async ingestion (split into notes).

**Request (JSON):**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `text` | string | Yes | Raw article content |
| `title` | string | No | Override auto-detected title |
| `source_uri` | string | No | Source URL for provenance |
| `source_type` | string | No | Default: `"article"` |

**Response (202):**

```json
{
  "article_id": "article_01HQY...",
  "job_id": "uuid-string",
  "status": "queued"
}
```

### GET /api/articles/{article_id}

Fetch article detail with child notes list.

**Response (200):**

```json
{
  "article_id": "article_01HQY...",
  "title": "GraphRAG Overview",
  "raw_text": "Full original article text...",
  "language": "en",
  "status": "active",
  "source_type": "article",
  "source_uri": "https://...",
  "tags": [],
  "note_count": 3,
  "notes": [
    { "note_id": "note_01HQY...", "title": "...", "status": "active" }
  ],
  "created_at": "ISO datetime",
  "updated_at": "ISO datetime"
}
```

### PUT /api/articles/{article_id}

Queue an async article update. All valid article updates return `202 Accepted`; poll `GET /api/jobs/{job_id}` for completion.

**Request (JSON):**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `title` | string | No | New title |
| `raw_text` | string | No | New article content (triggers note rebuild) |
| `tags` | array | No | New tags list |
| `source_type` | string | No | New source type |
| `source_uri` | string | No | New source URI |

**Response (202):**

```json
{
  "article_id": "article_01HQY...",
  "job_id": "uuid-string",
  "status": "queued"
}
```

Duplicate-content conflicts now surface through the job status endpoint as `status: "failed"` with `result.conflict`.

### DELETE /api/articles/{article_id}

Queue an async article delete. The article can remain visible in list/detail responses until the delete job completes.

**Response (202):**

```json
{
  "article_id": "article_01HQY...",
  "job_id": "uuid-string",
  "status": "queued"
}
```

### PUT /api/notes/{note_id}

Update a note's content and/or metadata. Only provided fields are updated. If `body` changes, the note is re-chunked and re-indexed in Qdrant and Neo4j.

**Request (JSON):**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `title` | string | No | New title |
| `body` | string | No | New Markdown body content |
| `tags` | array | No | New tags list |
| `status` | string | No | `active`, `archived`, `superseded`, `draft` |
| `source_type` | string | No | New source type |
| `source_uri` | string | No | New source URI |

**Response (200):**

```json
{
  "note_id": "note_01HQY8J0P8K2QGJY8B4E2W7R4A",
  "title": "Updated Title",
  "status": "active",
  "tags": ["updated-tag"],
  "updated_at": "ISO datetime"
}
```

### DELETE /api/notes/{note_id}

Delete a note and all associated data (filesystem file, DB records, Qdrant vectors, Neo4j graph nodes).

**Response:** `204 No Content`

### POST /api/reindex/{note_id}

Trigger reindexing for a specific note.

**Response (202):** `{ "job_id": "uuid", "status": "queued" }`

### GET /api/query-results

List all saved query results (ordered by most recent).

**Response (200):**

```json
[
  {
    "query_id": "uuid",
    "query_text": "What is GraphRAG?",
    "retrieval_mode": "semantic",
    "answer": "Full synthesized answer...",
    "summary": "Brief abstract...",
    "supporting_notes": [{ "note_id": "...", "title": "..." }],
    "provenance": [{ "note_id": "...", "chunk_id": "..." }],
    "conflicts": [],
    "latency_ms": 3500,
    "result_count": 4,
    "top_k": 8,
    "created_at": "ISO datetime"
  }
]
```

### GET /api/query-results/{query_id}

Fetch a single query result.

**Response (200):** Same shape as a single item in the list above.

### PUT /api/query-results/{query_id}

Update a saved query result. Only the following fields can be updated: `answer`, `summary`, `supporting_notes`, `provenance`, `conflicts`.

**Request (JSON):** Partial — include only the fields you want to update.

**Response (200):** The updated query result.

### DELETE /api/query-results/{query_id}

Delete a saved query result.

**Response:** `204 No Content`

### GET /health

**Response (200):** `{ "status": "ok" }`

---

## 3. Key Data Models

### NoteFile

| Field | Type | Description |
|-------|------|-------------|
| `note_id` | string (ULID) | Primary key |
| `path` | string | Filesystem path to `.md` file |
| `title` | string | Note title |
| `language` | string | e.g. `"en"` |
| `status` | string | `"active"` \| `"superseded"` \| `"draft"` \| `"archived"` |
| `source_type` | string | e.g. `"article"`, `"blog"`, `"paper"` |
| `source_uri` | string? | Source URL for provenance |
| `tags` | string[] | JSON array of tags |
| `created_at` | datetime | Creation timestamp |
| `updated_at` | datetime | Last update timestamp |
| `indexed_at` | datetime? | When last indexed to vector/graph stores |

### IngestionJob

| Field | Type | Description |
|-------|------|-------------|
| `job_id` | UUID | Primary key |
| `job_type` | string | `"ingest_raw"` \| `"update_article"` \| `"delete_article"` \| `"reindex_note"` \| `"rebuild_graph"` \| `"rebuild_vectors"` |
| `status` | string | `"queued"` \| `"running"` \| `"completed"` \| `"failed"` |
| `error` | string? | Error message if failed |
| `result` | object | Job-specific result payload or conflict metadata |
| `created_at` | datetime | When the job was created |
| `started_at` | datetime? | When processing began |
| `finished_at` | datetime? | When processing ended |

### QueryLog (Query Result)

Each query is automatically saved. Results are available via the `/api/query-results` CRUD endpoints.

| Field | Type | Description |
|-------|------|-------------|
| `query_id` | UUID | Primary key |
| `query_text` | string | The original question |
| `retrieval_mode` | string | `"semantic"` \| `"semantic_plus_graph"` \| `"cypher"` \| `"hybrid"` |
| `answer` | string | Full synthesized answer |
| `summary` | string | Brief abstract |
| `supporting_notes` | object[] | `[{ note_id, title }]` |
| `provenance` | object[] | `[{ note_id, chunk_id }]` |
| `conflicts` | object[] | Detected contradictions |
| `latency_ms` | integer | Query execution time |
| `result_count` | integer | Number of provenance entries |
| `top_k` | integer | Number of results requested |
| `created_at` | datetime | When the query was executed |

---

## 4. Frontend Integration Notes

### Async Ingestion Pattern

All ingestion endpoints return **202** with a `job_id`. The frontend must poll `GET /api/jobs/{job_id}` to track progress.

- Use TanStack Query / React Query with a polling interval of 2-3 seconds
- Stop polling when status is `"completed"` or `"failed"`
- Show a progress indicator during `"queued"` and `"running"` states
- Display the `error` field on failure

### Query Response Handling

- **`answer`** — May contain Markdown. Render with `react-markdown` or similar
- **`supporting_notes`** — Make clickable; fetch full note via `GET /api/notes/{note_id}`
- **`provenance`** — Chunk-level tracing for "show me the source" UX
- **`conflicts`** — Surface contradictions as warnings or callouts
- **`latency_ms`** — Can be shown as a performance indicator

### Retrieval Modes

Default to `"auto"`. Consider exposing mode selection as an "Advanced" option.

| Mode | Description |
|------|-------------|
| `auto` | System picks the best mode automatically |
| `semantic` | Pure vector similarity search |
| `semantic_plus_graph` | Vector search + graph expansion (richer context) |
| `cypher` | Structured graph query (power users) |
| `hybrid` | Combined retrieval strategies |

### Error Handling

- **4xx** — Returns `{ "detail": "error message" }` or `{ "field_name": ["error details"] }`
- **5xx** — Server-side issues
- **Job failures** — Tracked via job status endpoint (`status: "failed"`, `error` field populated)

---

## 5. Suggested UI Screens

In priority order:

1. **Query Interface** — Search bar + answer display with provenance links and conflict callouts. Primary screen.
2. **Ingest Panel** — Text paste area or file upload with real-time job progress tracking.
3. **Note Browser** — List/search notes by title, tags, and status. Click to view full Markdown body.
4. **Note Detail** — Full note view with metadata sidebar (source, tags, status, timestamps).
5. **Job Monitor** — List of recent ingestion jobs with status indicators. Could be inline within the Ingest Panel.

---

## 6. Running the Backend Locally

**Prerequisites:** Python 3.11+, Docker & Docker Compose (for Neo4j + Qdrant)

### Quick Start (API only, no graph/vector)

```bash
source .venv/bin/activate
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

### Full Stack (with graph + vector)

```bash
docker compose up -d neo4j qdrant
python manage.py runserver 127.0.0.1:8000
```

### Useful URLs

| Service | URL |
|---------|-----|
| API | http://localhost:8000/api/ |
| Django Admin | http://localhost:8000/admin/ |
| Neo4j Browser | http://localhost:7474 |
| Qdrant Dashboard | http://localhost:6333/dashboard |

> **Note:** CORS is enabled for all origins (`CORS_ALLOW_ALL_ORIGINS = True`). No extra configuration needed for the frontend dev server.

---

## 7. MCP Server (Claude Code Integration)

An MCP (Model Context Protocol) stdio server is available at `mcp_kb_server.py` in the project root. It exposes the knowledge base as tools for Claude Code.

### Available Tools

| MCP Tool | Maps to | Description |
|----------|---------|-------------|
| `kb_query` | `POST /api/query` | Search with a natural-language question |
| `kb_ingest` | `POST /api/ingest/raw` | Ingest text (returns job ID) |
| `kb_job_status` | `GET /api/jobs/{job_id}` | Poll async job status |
| `kb_list_notes` | `GET /api/notes` | List all notes |
| `kb_get_note` | `GET /api/notes/{note_id}` | Get full note content |
| `kb_update_note` | `PUT /api/notes/{note_id}` | Update note content/metadata |
| `kb_delete_note` | `DELETE /api/notes/{note_id}` | Delete note and associated data |
| `kb_list_articles` | `GET /api/articles` | List all articles |
| `kb_get_article` | `GET /api/articles/{article_id}` | Get article with child notes |
| `kb_update_article` | `PUT /api/articles/{article_id}` | Queue article update and return job payload |
| `kb_delete_article` | `DELETE /api/articles/{article_id}` | Queue article delete and return job payload |

### Setup

The project includes `.mcp.json` which Claude Code auto-discovers. The Django server must be running on port 8000.

```bash
# Start Django, then launch Claude Code in the project directory
python manage.py runserver 127.0.0.1:8000
claude   # tools are auto-available
```

---

## 8. Open Questions / Decisions Needed

- [x] ~~CORS configuration for frontend dev server origin~~ — Enabled for all origins
- [ ] Authentication strategy for multi-user (JWT, session-based, or API key?)
- [ ] Whether to add WebSocket / SSE for streaming query answers
- [x] ~~Pagination strategy for note listing~~ — Using DRF's PageNumberPagination (page_size=20)
- [x] ~~Query history~~ — Full query results are now persisted and available via CRUD APIs
- [ ] Whether to expose graph visualization (Neo4j entity/relationship explorer)
- [ ] Dark mode / theme preferences
- [ ] Mobile responsiveness requirements
