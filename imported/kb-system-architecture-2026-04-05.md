# Knowledge Base System Architecture — Ingestion and Retrieval

Source: internal documentation
Fetched: 2026-04-05
Publisher: Internal

## Why this matters
This document describes the end-to-end architecture of the local-first knowledge base system built on Django, Qdrant, and Neo4j. Understanding the ingestion and retrieval pipelines is essential for anyone extending, debugging, or operating the system. It serves as the authoritative reference for how articles become searchable knowledge and how queries produce cited answers.

## Article Ingestion Pipeline

### Text normalization
Every article enters the system through `create_article_from_text`. The raw text is first normalized: line endings are cleaned, consecutive blank lines are collapsed, language is auto-detected, and a SHA-256 content hash is computed. The hash serves as the identity key for deduplication at both the article and note level.

### LLM-powered atomic splitting
The normalized text is sent to a local LLM (vLLM-compatible endpoint) with a structured prompt (`split_atomic_notes.md`). The LLM decomposes the article into self-contained atomic notes, each with a title, body, tags, and source type. This design ensures each note captures a single coherent idea, making retrieval more precise than searching over monolithic documents. If the LLM is unavailable, the entire article is stored as a single note.

### Two-tier deduplication
Before creating any records, the system checks for duplicates at two levels:

1. **Article-level**: If an article with the same content hash already exists, the system reuses it and short-circuits.
2. **Note-level**: Each atomic note's content hash is checked against existing notes. If a match is found, the existing note is linked to the new article without creating a duplicate.

This prevents redundant storage and indexing when the same content is imported multiple times or when different articles share overlapping material.

### Chunking
Each new note is chunked using a hybrid strategy. First, the text is split on markdown headings to preserve section boundaries. Then, sections exceeding 700 tokens are further split with 10% overlap. Token counting uses tiktoken with the `cl100k_base` encoding. The minimum chunk size is 300 tokens. Each chunk receives a unique ID (`{note_id}_chunk_{index}`) and its own SHA-256 hash.

### Vector indexing (Qdrant)
Chunks are embedded using the BAAI/bge-m3 model via SentenceTransformers, producing L2-normalized vectors. These are upserted into a Qdrant collection (`note_chunks`) with cosine distance. Each point carries a payload with the chunk text, note metadata (title, tags, language, status, source type), and timestamps. Point IDs are deterministic MD5 hashes of the chunk ID, making upserts idempotent.

### Graph indexing (Neo4j)
In parallel with vector indexing, the system builds a knowledge graph in Neo4j:

- **Note** and **Chunk** nodes are created with a `HAS_CHUNK` relationship.
- Sequential chunks within a note are linked with `NEXT` relationships for traversal.
- A **Source** node is created and linked via `FROM_SOURCE` for provenance tracking.
- The LLM extracts named entities (person, organization, technology, concept, event, location, product) from each chunk. These become **Entity** nodes linked to chunks via `MENTIONS` relationships.
- Inter-entity relationships (`RELATED_TO`, `PART_OF`, `DEPENDS_ON`) are also extracted and stored.
- **Topic** nodes are derived from the top entities and linked to notes via `ABOUT`.

Uniqueness constraints exist on `Note.note_id`, `Chunk.chunk_id`, `Entity.entity_id`, and `Source.source_id`. Indexes cover `Note.title` and `Entity.canonical_name`.

### Filesystem and database persistence
Each note is saved as a canonical markdown file under the workspace directory. Django ORM records are created for `Article`, `NoteFile`, `ChunkRecord`, and `ArticleNote` (the many-to-many join). The `indexed_at` timestamp is set only after both vector and graph indexing complete successfully. Both indexing steps are non-fatal — failures are logged as warnings but do not block note creation.

## Query and Retrieval Pipeline

### Mode routing
When a query arrives, the `RetrievalPlanner` selects the retrieval strategy. If the LLM router is enabled, the query is sent to the LLM with a prompt that classifies it into one of three modes:

- **semantic**: Simple factual lookups and single-concept questions.
- **semantic_plus_graph**: Multi-hop reasoning that spans multiple entities or relationships.
- **cypher**: Structural queries about notes themselves (counts, supersession, dependencies).

If the LLM router is unavailable, a heuristic fallback scores the query for structural phrases, relation phrases, and named entity density.

### Semantic retrieval
The query is embedded with the same BAAI/bge-m3 model used at ingestion time. The embedding is sent to Qdrant for a cosine similarity search over the `note_chunks` collection, filtered to `status = "active"`. Results are deduplicated by chunk ID, grouped by note, and sorted by descending score. Only the highest-scoring chunk per note is kept for ranking.

### Graph expansion
For `semantic_plus_graph` mode, the semantic results serve as a seed. The system queries Neo4j to find entities mentioned in the seed notes, then performs a 1-2 hop traversal to discover chunks from other notes that share those entities. These graph-discovered chunks are merged into the result set with a base score of 0.5.

### Fallback search
If Qdrant is unavailable, a local keyword retriever queries SQLite directly. It scores chunks using exact phrase matching (+6.0 in title, +4.0 in content), per-term frequency bonuses, and a term coverage ratio. This ensures the system degrades gracefully rather than failing entirely.

### Knowledge decay scoring
When enabled, each note's score is multiplied by an exponential decay factor: `max(floor, exp(-λ × age_days))`. The decay rate λ is determined by the note's tags:

- Evergreen or reference notes: λ = 0.0005 (very slow decay)
- News or current-events notes: λ = 0.01 (fast decay)
- Notes tagged `no-decay`: λ = 0.0
- All others: the configured default (0.002)

This causes stale knowledge to naturally rank lower over time without being deleted.

### Source credibility scoring
When enabled, each note's score is further multiplied by a credibility factor. The system resolves credibility in order of specificity: per-note override, registry match by source type and domain, registry match by domain only, registry match by type only, then the global default (0.8). The registry supports wildcard domain patterns (e.g., `*.medium.com` → 0.6, `arxiv.org` → 0.95).

### Answer composition
The top-ranked chunks, along with any graph-discovered entities, are formatted into a context block and sent to the LLM with a synthesis prompt (`synthesize_answer.md`). The LLM produces a JSON response containing:

- **summary**: A 1-2 sentence abstract.
- **answer**: A full markdown answer where every paragraph cites its source as `[note_id:chunk_id]`.
- **conflicts**: Any contradictions detected between notes.

If the LLM is unavailable, the system falls back to concatenating chunks with their citations.

### Query logging and access tracking
Every query is logged to a `QueryLog` model with the query text, mode used, latency, result count, answer, provenance, and any conflicts. The `NoteFile.last_accessed_at` and `access_count` fields are updated for all retrieved notes, feeding back into the decay scoring system.

## Infrastructure

The system runs on three backing services:

- **SQLite**: Django ORM storage for articles, notes, chunks, query logs, and credibility registry. Local-first, no server required.
- **Qdrant**: Vector store for chunk embeddings. Runs as a Docker container on port 6333.
- **Neo4j Community Edition**: Knowledge graph for entity relationships and multi-hop traversal. Runs as a Docker container on ports 7474 (HTTP) and 7687 (Bolt).

The embedding model (BAAI/bge-m3) runs locally via SentenceTransformers. The LLM runs on a separate vLLM-compatible endpoint. All configuration is managed through environment variables loaded from `.env` into Django settings and exposed via the `KBConfig` dataclass.
