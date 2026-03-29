# Knowledge Base Demo

Local-first knowledge base built on Django. Canonical retrieval content lives as atomic Markdown notes in `workspace/notes/`, while full-article snapshots are mirrored to `workspace/articles/`. SQLite stores app metadata and the authoritative `Article.raw_text`, with optional Neo4j/Qdrant indexes.

## Quick Start

This repo already has a local virtualenv at `.venv/`.

```bash
./.venv/bin/python manage.py check
./.venv/bin/pytest -q
```

## Offline Demo

The demo flow works without Neo4j, Qdrant, or an LLM server. In that mode:

- notes are still written to `workspace/notes/`
- article snapshots are mirrored to `workspace/articles/`
- chunk metadata is still stored in SQLite
- vector indexing is skipped if Qdrant is unavailable
- query falls back to a local SQLite-backed keyword retriever

Start the API server:

```bash
./.venv/bin/python manage.py runserver 127.0.0.1:8000
```

Create a sample note:

```bash
cat >/tmp/kb-demo.md <<'EOF'
# GraphRAG demo

GraphRAG combines semantic retrieval with graph expansion.

Neo4j stores relationships. Qdrant stores vectors.
EOF

./.venv/bin/python manage.py create_article --file /tmp/kb-demo.md --source-type article
```

Query it from the CLI:

```bash
./.venv/bin/python manage.py kb_query "What is GraphRAG?" --mode auto --debug
```

Query it over HTTP:

```bash
curl -sS -X POST http://127.0.0.1:8000/api/query \
  -H 'Content-Type: application/json' \
  -d '{"query":"What is GraphRAG?","mode":"auto","top_k":5}'
```

Fetch the stored note:

```bash
curl -sS http://127.0.0.1:8000/api/notes/<note_id>
```

## Full Stack Mode

If you want vector and graph indexes too, start the backing services:

```bash
docker compose up -d neo4j qdrant
./.venv/bin/python manage.py health_check
```

Optional environment overrides live in `.env.example`.
