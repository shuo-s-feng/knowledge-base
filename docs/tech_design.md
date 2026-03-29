# Local-First Knowledge Base with GraphRAG — Technical Design

## 1. Purpose

Build a local-first knowledge base system that:

* stores canonical knowledge as atomic Markdown files
* derives graph and vector indexes from those notes
* answers questions by composing a synthesized article instead of returning raw file hits
* supports graph-aware retrieval when relationships matter
* runs fully on local open-source models

This document is intended as a handoff spec for Claude Code to implement an MVP and then iterate toward a production-quality local system.

---

## 2. Product Thesis

The primary value is not file storage efficiency. The value is:

1. **frictionless capture**: user can paste an article or note directly
2. **clean canonical storage**: Markdown remains human-readable and Git-friendly
3. **knowledge composition**: retrieval returns a coherent synthesized view
4. **structured reasoning**: the system can use entities and relations when semantic chunk retrieval is insufficient
5. **provenance and conflict handling**: the answer can point back to notes, claims, and superseded information

Therefore:

* **Markdown is the source of truth**
* **Neo4j graph and vector indexes are derived caches / indexes**
* **LLM orchestration chooses the cheapest retrieval strategy that can answer correctly**

---

## 3. Goals

### 3.1 MVP goals

* Ingest Markdown notes and pasted articles
* Normalize them into atomic Markdown notes
* Chunk and embed note content
* Build a lexical graph and a concept graph
* Answer user questions with:

  * semantic retrieval
  * graph-expanded retrieval
  * synthesized final answer
* Show provenance for every answer
* Run fully locally with open-weight models

### 3.2 Phase-2 goals

* contradiction / supersession handling
* better ontology governance
* reranking
* Text2Cypher routing for structured questions
* background incremental re-indexing
* entity resolution beyond exact-name merge

### 3.3 Non-goals for MVP

* collaborative multi-user editing
* cloud sync
* advanced GUI knowledge graph editor
* automatic perfect ontology induction
* full autonomous note rewriting without review

---

## 4. Core Design Decisions

### 4.1 Canonical storage

Use filesystem Markdown notes under a repo-like workspace directory for canonical retrieval units, plus system-managed full-article snapshots for local backup and auditability.

Example:

```text
workspace/
  notes/
    2026/
      2026-03-24-graph-rag-intro.md
      2026-03-24-world-model-layer-3.md
  articles/
    2026/
      article_01HQY8....md
  inbox/
    raw-paste-001.md
  cache/
  exports/
```

Each canonical note must have:

* stable `note_id`
* title
* created_at
* updated_at
* source_type
* source_uri or source_ref if available
* tags
* language
* status (`active`, `superseded`, `draft`, `archived`)
* optional `supersedes` references

Raw article bodies are also stored on the `Article` record in SQLite and mirrored to `workspace/articles/` as system-managed snapshots. Those snapshots are not an editable source of truth for ingestion.

### 4.2 Derived indexes

Derived indexes are rebuildable:

* **Neo4j**: concept graph, lexical graph, note graph
* **Qdrant**: dense vector index for note chunks
* **SQLite**: local operational metadata, background jobs, file state, chunk registry, retrieval logs

### 4.3 LLM and embedding stack

* **Generator / planner / extractor LLM**: `gpt-oss-20b`
* **Embedding model**: `BAAI/bge-m3`
* Optional fallback embedding model for constrained machines: `sentence-transformers/all-MiniLM-L6-v2`

### 4.4 Execution model

* Python monorepo centered on a Django project
* Django provides the API layer, ORM, admin, settings, and management-command entrypoints
* background workers for article creation and re-indexing
* synchronous query path for first release; asynchronous indexing pipeline
* local development uses SQLite by default; PostgreSQL remains an easy upgrade path later

---

## 5. Chosen Stack

### 5.1 Required libraries and services

* **Python 3.11+**
* **Django 5.x** as the primary application framework
* **Django REST Framework** for local API endpoints
* **neo4j-graphrag** for KG construction and GraphRAG retrieval orchestration
* **neo4j** Python driver
* **Neo4j 5.x** local database
* **Qdrant** for vector storage
* **qdrant-client**
* **SQLite** as the default Django database for local metadata and operational state
* **SentenceTransformers** or FlagEmbedding runtime for embeddings
* **vLLM** as primary local LLM serving layer for `gpt-oss-20b`
* **uv** or Poetry for dependency management
* **pytest** and **pytest-django** for tests

### 5.2 Why this stack

* Django gives one consistent backbone for settings, ORM models, admin screens, migrations, API routing, and management commands.
* Neo4j handles graph structure and multi-hop retrieval well.
* Qdrant keeps vector search decoupled from the graph store.
* Markdown keeps authoring simple and durable.
* SQLite is sufficient for local operational state and job tracking in a local-first MVP.
* Separate vector and graph indexes keep replacement cost low and allow independent tuning.

---

## 6. High-Level Architecture

```text
                 +----------------------+
                 |   Markdown Notes     |
                 |  (source of truth)   |
                 +----------+-----------+
                            |
                            v
                 +----------------------+
                 |  Ingestion Pipeline   |
                 | normalize / split /   |
                 | metadata / chunking   |
                 +----+-------------+----+
                      |             |
                      |             |
                      v             v
            +----------------+   +----------------+
            |   Qdrant       |   |    Neo4j       |
            | chunk vectors  |   | notes/entities |
            | semantic idx   |   | relations      |
            +--------+-------+   +--------+-------+
                     \                 /
                      \               /
                       v             v
                    +-------------------+
                    | Retrieval Planner |
                    | choose strategy   |
                    +---------+---------+
                              |
                              v
                    +-------------------+
                    |  Answer Composer  |
                    | synthesize article|
                    | with provenance   |
                    +-------------------+
```

---

## 7. Repository Layout

```text
kb/
  pyproject.toml
  README.md
  .env.example
  docker-compose.yml
  manage.py

  kb_project/
    __init__.py
    settings.py
    urls.py
    wsgi.py
    asgi.py

  apps/
    core/
      apps.py
      config.py
      logging.py
      errors.py

    notes/
      apps.py
      models.py
      services/
        filesystem.py
        normalize.py
        atomic_splitter.py
        frontmatter.py
        language.py
        chunking.py
      management/
        commands/
          create_article.py
          ingest_note.py
          reindex_all.py

    retrieval/
      apps.py
      services/
        semantic.py
        graph_expand.py
        hybrid.py
        text2cypher.py
        planner.py
        provenance.py
        composer.py
        query_service.py

    graph/
      apps.py
      services/
        neo4j_client.py
        schema.py
        writer.py
        resolver.py
      cypher/
        constraints.cypher
        indexes.cypher

    vector/
      apps.py
      services/
        qdrant_client.py
        collections.py
        writer.py
        search.py

    llm/
      apps.py
      services/
        llm_service.py
        gpt_oss.py
      prompts/
        extract_entities.md
        extract_claims.md
        synthesize_answer.md
        route_retrieval.md
        split_atomic_notes.md

    api/
      apps.py
      serializers.py
      urls.py
      views/
        notes.py
        articles.py
        query.py
        admin_views.py

    jobs/
      apps.py
      models.py
      services/
        article_worker.py
        reindex_worker.py

  tests/
    unit/
    integration/
    e2e/

  workspace/
    notes/
    inbox/
    cache/
    exports/
```

---

## 8. Data Model

## 8.1 Canonical Markdown note format

```markdown
---
note_id: note_01HQY8J0P8K2QGJY8B4E2W7R4A
title: GraphRAG Python Package Overview
created_at: 2026-03-24T10:31:22Z
updated_at: 2026-03-24T10:31:22Z
source_type: article
source_uri: https://neo4j.com/blog/news/graphrag-python-package/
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

...

# Key Claims

...

# Notes

...
```

## 8.2 Django operational models (stored in SQLite by default)

### `NoteFile` (Django model)

* `note_id` PK
* `path`
* `content_hash`
* `title`
* `language`
* `status`
* `created_at`
* `updated_at`
* `indexed_at`

### `ChunkRecord` (Django model)

* `chunk_id` PK
* `note_id`
* `chunk_index`
* `content`
* `token_count`
* `embedding_model`
* `embedding_dim`
* `content_hash`

### `IngestionJob` (Django model)

* `job_id` PK
* `job_type` (`create_article`, `update_article`, `delete_article`, `reindex_note`, `rebuild_graph`, `rebuild_vectors`)
* `status`
* `payload_json`
* `error`
* `created_at`
* `started_at`
* `finished_at`

### `QueryLog` (Django model)

* `query_id` PK
* `query_text`
* `retrieval_mode`
* `latency_ms`
* `result_count`
* `created_at`

## 8.3 Neo4j graph schema

### Node labels

#### `Note`

Properties:

* `note_id`
* `title`
* `path`
* `status`
* `language`
* `created_at`
* `updated_at`
* `source_type`
* `source_uri`

#### `Chunk`

Properties:

* `chunk_id`
* `note_id`
* `chunk_index`
* `text`
* `token_count`

#### `Entity`

Properties:

* `entity_id`
* `name`
* `canonical_name`
* `entity_type`
* `description`
* `language`

#### `Claim`

Properties:

* `claim_id`
* `text`
* `polarity`
* `confidence`
* `time_scope`

#### `Topic`

Properties:

* `topic_id`
* `name`

#### `Source`

Properties:

* `source_id`
* `uri`
* `source_type`
* `title`

### Relationship types

#### Lexical structure

* `(Note)-[:HAS_CHUNK]->(Chunk)`
* `(Chunk)-[:NEXT]->(Chunk)`
* `(Note)-[:FROM_SOURCE]->(Source)`

#### Mention / semantic grounding

* `(Chunk)-[:MENTIONS]->(Entity)`
* `(Note)-[:ABOUT]->(Topic)`
* `(Note)-[:HAS_CLAIM]->(Claim)`
* `(Claim)-[:MENTIONS]->(Entity)`

#### Knowledge relationships

* `(Entity)-[:RELATED_TO]->(Entity)`
* `(Entity)-[:PART_OF]->(Entity)`
* `(Entity)-[:DEPENDS_ON]->(Entity)`
* `(Claim)-[:SUPPORTS]->(Claim)`
* `(Claim)-[:CONTRADICTS]->(Claim)`
* `(Note)-[:SUPERCEDES]->(Note)`
* `(Note)-[:DERIVED_FROM]->(Note)`
* `(Note)-[:LINKS_TO]->(Note)`

Note: standardize spelling to `SUPERSEDES` in implementation even if legacy notes use another string.

## 8.4 Qdrant collection schema

### Collection: `note_chunks`

Payload fields:

* `chunk_id`
* `note_id`
* `title`
* `path`
* `tags`
* `language`
* `status`
* `source_type`
* `updated_at`

Vector:

* `dense`: embedding vector from `bge-m3`

Optional future vectors:

* `title_dense`
* `summary_dense`

---

## 9. Ingestion Pipeline

## 9.1 Input modes

1. import raw pasted article/text
2. import existing Markdown files
3. re-index changed note files
4. rebuild graph or vector indexes from canonical notes

## 9.2 Pipeline stages

### Stage A — capture

Input enters `workspace/inbox/` or API endpoint.

### Stage B — normalize

* strip boilerplate where possible
* preserve original source text in raw section or separate archive
* detect language
* assign `source_type`
* compute content hash

### Stage C — atomic note split

Use `gpt-oss-20b` with a constrained prompt to split large text into atomic note candidates.

Rules:

* each note should represent one coherent concept / topic / event / decision
* avoid overlapping canonical summaries
* maintain backlinks for origin
* prefer smaller notes over overly broad notes

Output:

* 1..N canonical Markdown note drafts

### Stage D — chunking

For each note:

* split by section first
* then token-aware chunking
* target 300–700 tokens per chunk
* 10–15% overlap where needed

### Stage E — embeddings

Embed chunks with `bge-m3`.

### Stage F — graph extraction

Extract:

* entities
* relationships
* claims
* note-topic links
* note-note derived links

Prefer a bounded schema instead of unconstrained extraction.

### Stage G — write indexes

* upsert chunks into Qdrant
* upsert lexical + concept graph into Neo4j
* update Django-managed indexing timestamps

### Stage H — validation

* confirm every note has chunks
* confirm every chunk has vector
* confirm graph write succeeded
* mark note indexed

---

## 10. Retrieval Architecture

## 10.1 Query categories

### Type A — broad semantic question

Example:

* "What is this article about?"
* "Summarize my notes on world models"

Use:

* dense retrieval from Qdrant
* optional note grouping by note_id

### Type B — relation-heavy question

Example:

* "How does layer 3 connect to layer 2?"
* "Which notes relate graph retrieval to ontology governance?"

Use:

* dense retrieval to seed relevant notes/chunks
* graph expansion in Neo4j across entities/topics/claims

### Type C — precise structural question

Example:

* "Which active notes supersede older notes about embeddings?"
* "Show all claims contradicting claim X"

Use:

* direct Cypher or Text2Cypher

### Type D — mixed exploratory question

Example:

* "Help me write a design that combines graph retrieval and local models"

Use:

* planner chooses semantic + graph expansion + answer composition

## 10.2 Retrieval planner

Implement a light retrieval router:

Input:

* user query
* query intent heuristics
* optional LLM router result

Output:

* `semantic`
* `semantic_plus_graph`
* `cypher`
* `hybrid`

Routing logic for MVP:

1. detect entity density / structural language / time words / contradiction words
2. if structural -> `cypher` or `semantic_plus_graph`
3. else if broad -> `semantic`
4. if semantic results are sparse or low-confidence -> retry with graph expansion

## 10.3 Retrieval steps

### Semantic retrieval

* embed query
* top-k in Qdrant
* group chunks by note
* deduplicate near-identical chunks

### Graph-expanded retrieval

* use top semantic entities/topics as seeds
* fetch neighboring `Entity`, `Claim`, `Note` nodes with bounded hop count
* score neighbors based on relationship weights and provenance recency

### Optional Text2Cypher

Only use when:

* the query is clearly structural
* schema is stable enough
* failure can safely fall back to semantic mode

---

## 11. Answer Composition

## 11.1 Desired output shape

Every answer should return:

* `answer`: synthesized article-style response
* `summary`: short abstract
* `supporting_notes`: note references
* `supporting_claims`: optional claim references
* `provenance`: citations to note_id + chunk_id
* `conflicts`: contradictory or superseded evidence if present

## 11.2 Composer prompt contract

The composer must:

* prefer direct evidence from retrieved chunks
* merge overlapping notes
* explicitly mention uncertainty where evidence conflicts
* prefer newer `active` notes over `superseded` notes
* never invent sources

## 11.3 Provenance policy

Every paragraph in the final answer should have at least one supporting chunk reference internally. External UI can render note titles instead of raw chunk ids.

---

## 12. Neo4j GraphRAG Usage Plan

## 12.1 Where to use the library directly

Use `neo4j-graphrag` for:

* KG building primitives
* retriever interfaces
* GraphRAG pipeline scaffolding
* graph-aware retrieval experiments

## 12.2 Where to wrap the library instead of exposing it directly

Wrap all library calls behind internal adapters:

* `GraphBuilderService`
* `GraphRetrieverService`
* `Text2CypherService`

Reason:

* experimental APIs may change
* easier future migration
* easier testing

## 12.3 Recommended usage boundaries

### MVP

* use library for retrieval and basic KG construction support
* maintain your own note normalization, chunking control, metadata model, and routing

### Later

* experiment with deeper use of native retrievers and generation helpers once schema stabilizes

---

## 13. Local Model Serving

## 13.1 LLM service

Run `gpt-oss-20b` behind a local OpenAI-compatible endpoint.

Recommended interface:

* `POST /v1/chat/completions`
* `POST /v1/embeddings` not used for primary embeddings in this design

Suggested deployment options:

* primary: `vLLM`
* optional development fallback: Ollama if model support is adequate on the target machine

### `gpt-oss-20b` responsibilities

* note splitting
* title generation
* entity and claim extraction
* retrieval routing
* final answer composition

## 13.2 Embedding service

Serve `bge-m3` as a separate embedding process or service.

Recommended interface:

* internal Python service wrapper
* batch embedding support
* deterministic model name and version in metadata

## 13.3 Resource assumptions

MVP should assume a developer workstation with enough VRAM / RAM to run:

* one generator model service
* one embedding service
* Neo4j
* Qdrant

The code should make model backends pluggable so the system can degrade gracefully.

---

## 14. API Design

Use Django REST Framework views and serializers for the MVP API. Django admin should expose operational models (`NoteFile`, `ChunkRecord`, `IngestionJob`, `QueryLog`) for debugging and local inspection.

## 14.1 REST endpoints

### `POST /api/articles`

Input:

```json
{
  "text": "...",
  "title": "optional",
  "source_uri": "optional",
  "source_type": "article"
}
```

Output:

```json
{
  "article_id": "article_123",
  "job_id": "job_123",
  "status": "queued"
}
```

### `GET /api/jobs/{job_id}`

Returns background job status.

### `POST /api/query`

Input:

```json
{
  "query": "How does GraphRAG fit my KB architecture?",
  "mode": "auto",
  "top_k": 8
}
```

Output:

```json
{
  "query_id": "qry_123",
  "mode_used": "semantic_plus_graph",
  "summary": "...",
  "answer": "...",
  "supporting_notes": [
    {"note_id": "note_1", "title": "..."}
  ],
  "provenance": [
    {"note_id": "note_1", "chunk_id": "chunk_1"}
  ],
  "conflicts": []
}
```

### `GET /api/notes/{note_id}`

Returns canonical note content and metadata.

### `POST /api/reindex/{note_id}`

Rebuild indexes for a note.

---

## 15. CLI Design

Prefer Django management commands over a separate CLI framework.

```bash
python manage.py create_article --file ./article.txt --source-uri "https://..."
python manage.py ingest_note ./workspace/notes/2026/example.md
python manage.py kb_query "what is graphrag and when should i use it"
python manage.py reindex_all
python manage.py graph_stats
python manage.py vector_stats
```

Management commands are mandatory for MVP even if the API exists.

---

## 16. Prompting Strategy

## 16.1 Prompt classes

* `split_atomic_notes`
* `extract_entities_relations`
* `extract_claims`
* `route_retrieval`
* `compose_answer`

## 16.2 Prompt requirements

All extraction prompts must:

* use explicit JSON schema outputs
* forbid unsupported relation types
* include language preservation requirements
* include provenance anchoring where possible

All answer prompts must:

* distinguish fact vs inference
* prefer retrieved evidence only
* output structured JSON plus final markdown answer

## 16.3 Prompt versioning

Store prompts in files and version them.
Each index/write should store:

* `extractor_prompt_version`
* `llm_model`
* `embedding_model`

This makes re-indexing reproducible.

---

## 17. Conflict and Supersession Handling

## 17.1 Canonical policy

The system should not force all notes into one flattened truth immediately.
Instead it should represent:

* current active note
* older superseded note
* claim-level contradiction when detected

## 17.2 Rules

* if a newer note explicitly replaces an older note, create `(:Note)-[:SUPERSEDES]->(:Note)`
* if two claims disagree materially, create `(:Claim)-[:CONTRADICTS]->(:Claim)`
* answer composer should surface conflicts when relevant

## 17.3 MVP simplification

Only implement manual or heuristic supersession in MVP.
Leave automatic contradiction detection as optional Phase 2.

---

## 18. Observability and Debuggability

For every query, log:

* route selected
* retrieved chunk ids
* retrieved entity ids
* latency by stage
* model calls
* final provenance set

Provide debug endpoints / management commands:

* `python manage.py kb_query --debug "..."`
* `python manage.py inspect_note <note_id>`
* `python manage.py inspect_chunk <chunk_id>`
* `python manage.py inspect_entity <entity_id>`

Also register the core operational models in Django admin for local inspection.

---

## 19. Security and Privacy

* local-only by default
* no outbound model calls in default configuration
* explicit opt-in for any remote provider
* secrets only in `.env`
* note workspace path configurable

---

## 20. Performance Targets

### MVP targets on a developer machine

* article creation under 10 seconds for short articles
* query response under 8 seconds for semantic mode
* query response under 15 seconds for graph-expanded mode

These are soft goals, not hard guarantees.

---

## 21. Testing Plan

## 21.1 Unit tests

* frontmatter parser
* note splitter output validation
* chunking rules
* embedding wrapper
* retrieval router heuristics
* provenance assembler

## 21.2 Integration tests

* create one article -> note files + Qdrant + Neo4j state
* query one topic -> answer with supporting chunks
* reindex modified note -> stale data replaced

## 21.3 E2E tests

Scenario A:

* create Neo4j GraphRAG article
* ask for summary
* ask how it fits KB design
* verify graph expansion improves results

Scenario B:

* create two conflicting notes
* query the topic
* verify composer surfaces conflict / supersession

---

## 22. Implementation Phases

## Phase 0 — bootstrap

* create Django project structure
* Docker compose for Neo4j and Qdrant
* Django settings and app config
* local model client wrappers
* health check management command

## Phase 1 — canonical article creation

* article text import
* normalize + frontmatter
* save Markdown notes
* SQLite metadata registry

## Phase 2 — vector retrieval

* chunking
* embeddings
* Qdrant collection creation
* semantic query path

## Phase 3 — graph construction

* Neo4j schema and indexes
* note/chunk lexical graph
* entity extraction and entity nodes
* note/entity links

## Phase 4 — hybrid GraphRAG query path

* planner
* graph expansion retrieval
* composer with provenance

## Phase 5 — polish

* debug tools
* re-index flows
* supersession handling
* tests and docs

---

## 23. Concrete Cypher Constraints and Indexes

```cypher
CREATE CONSTRAINT note_id_unique IF NOT EXISTS
FOR (n:Note) REQUIRE n.note_id IS UNIQUE;

CREATE CONSTRAINT chunk_id_unique IF NOT EXISTS
FOR (c:Chunk) REQUIRE c.chunk_id IS UNIQUE;

CREATE CONSTRAINT entity_id_unique IF NOT EXISTS
FOR (e:Entity) REQUIRE e.entity_id IS UNIQUE;

CREATE CONSTRAINT claim_id_unique IF NOT EXISTS
FOR (c:Claim) REQUIRE c.claim_id IS UNIQUE;

CREATE INDEX note_title_idx IF NOT EXISTS
FOR (n:Note) ON (n.title);

CREATE INDEX entity_name_idx IF NOT EXISTS
FOR (e:Entity) ON (e.canonical_name);
```

---

## 24. Pseudocode

## 24.1 Article creation flow

```python
async def create_article_from_text(text: str, source_uri: str | None = None) -> IngestResult:
    raw_doc = normalize_text(text, source_uri=source_uri)
    atomic_notes = await note_splitter.split(raw_doc)

    saved_notes = []
    for draft in atomic_notes:
        note = save_canonical_markdown(draft)
        chunks = chunk_note(note)
        embeddings = embed_chunks(chunks)
        qdrant_writer.upsert(note, chunks, embeddings)

        extracted = await graph_extractor.extract(note, chunks)
        neo4j_writer.upsert_note_bundle(note, chunks, extracted)
        sqlite_repo.mark_indexed(note.note_id)
        saved_notes.append(note)

    return IngestResult(notes=saved_notes)
```

## 24.2 Query flow

```python
async def answer_query(query: str, mode: str = "auto") -> QueryResponse:
    route = planner.choose(query, requested_mode=mode)

    if route == "semantic":
        context = semantic_retriever.search(query)
    elif route == "semantic_plus_graph":
        seed = semantic_retriever.search(query)
        context = graph_expander.expand(query, seed)
    elif route == "cypher":
        context = cypher_retriever.search(query)
    else:
        context = hybrid_retriever.search(query)

    answer = await composer.compose(query=query, context=context)
    return answer
```

---

## 25. Claude Code Execution Notes

Claude Code should implement in this order:

1. bootstrap Django project skeleton
2. settings, environment loading, and health checks
3. Django models for operational state
4. canonical Markdown note save/load
5. chunking + embeddings + Qdrant
6. semantic query path
7. Neo4j schema + lexical graph
8. entity extraction + graph links
9. hybrid retrieval planner
10. DRF API views/serializers + answer composer + provenance
11. management commands + Django admin registration
12. tests + docs

Implementation rules:

* hide third-party SDKs behind adapters
* keep models configurable via environment
* do not make Neo4j or Qdrant the source of truth
* make every write idempotent by `note_id` and `chunk_id`
* keep prompts in files, not inline strings
* use Django ORM for local operational state
* log enough detail to replay failures

---

## 26. Open Questions

1. Should raw-source archival live inside each note or a separate `sources/` directory?
2. Should claim extraction be enabled by default in MVP or only after semantic retrieval works well?
3. Should note splitting be automatic on every article creation, or optional with a review step?
4. Should reranking be introduced before Text2Cypher?

Recommended default answers for MVP:

* separate raw-source archive
* claim extraction optional but scaffolded
* automatic split with saved drafts for review
* reranking before Text2Cypher

---

## 27. Acceptance Criteria

The MVP is complete when all of the following are true:

* user can create an article and get canonical Markdown notes
* note chunks are embedded and searchable semantically
* notes, chunks, entities, and note links exist in Neo4j
* `python manage.py kb_query` returns a synthesized answer with provenance
* graph-expanded retrieval outperforms semantic-only retrieval on at least one relation-heavy test case
* re-indexing a modified note updates both indexes without duplication
* Django admin exposes the core operational models for local inspection
* the whole stack runs locally with configured OSS models

---

## 28. Recommended Defaults

### Environment variables

```bash
KB_WORKSPACE=./workspace
KB_SQLITE_PATH=./workspace/cache/kb.db
KB_NEO4J_URI=bolt://localhost:7687
KB_NEO4J_USERNAME=neo4j
KB_NEO4J_PASSWORD=please-change-me
KB_QDRANT_URL=http://localhost:6333
KB_LLM_BASE_URL=http://localhost:8000/v1
KB_LLM_MODEL=gpt-oss-20b
KB_EMBEDDING_MODEL=BAAI/bge-m3
KB_EMBEDDING_DEVICE=cpu
KB_DEFAULT_TOP_K=8
KB_ENABLE_TEXT2CYPHER=false
```

### Docker compose services

* neo4j
* qdrant
* django
* optional worker

Model servers may be launched outside docker initially.

---

## 29. Future Extensions

* reranker model
* temporal reasoning over note versions
* note recommendation during authoring
* ontology suggestion UI
* graph visualization UI
* MCP server wrapper
* local desktop app

---

## 30. Final Guidance

Do not overfit the first version to GraphRAG mechanics.
The product is a **knowledge authoring and synthesis system**.
GraphRAG is a **retrieval enhancement layer**, not the product itself.

The implementation should preserve that boundary clearly.
