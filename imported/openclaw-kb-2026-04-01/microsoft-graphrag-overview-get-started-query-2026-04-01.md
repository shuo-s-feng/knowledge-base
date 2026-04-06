# Microsoft GraphRAG - Overview, Getting Started, and Query Engine

Source URLs:
- https://microsoft.github.io/graphrag/
- https://microsoft.github.io/graphrag/get_started/
- https://microsoft.github.io/graphrag/query/overview/

Fetched on: 2026-04-01

## What GraphRAG is

GraphRAG is Microsoft’s structured and hierarchical approach to Retrieval-Augmented Generation (RAG). Instead of relying only on naive semantic search over text chunks, it extracts a knowledge graph from raw text, builds a hierarchy of communities, generates summaries for those communities, and then uses those graph-derived structures during query time.

Compared with baseline vector RAG, GraphRAG is intended to perform better on:
- questions that require connecting disparate facts across a corpus
- questions that require a holistic understanding of a large collection or a long document
- private or enterprise datasets that are not part of the base model’s training data

GraphRAG positions itself as especially useful when baseline RAG fails to “connect the dots” or summarize broad themes across many documents.

## Core GraphRAG process

GraphRAG has two major runtime phases: indexing and querying.

### 1. Index phase

During indexing, GraphRAG:
- splits the corpus into TextUnits
- extracts entities, relationships, and key claims from those text units
- performs hierarchical graph clustering using the Leiden technique
- generates bottom-up summaries for graph communities and sub-communities

The resulting artifacts are used later at query time.

### 2. Query phase

At query time, GraphRAG uses the indexed graph structures and summaries to supply better context to the LLM.

The main supported query modes are:
- Global Search
- Local Search
- DRIFT Search
- Basic Search
- Question Generation

## Query engine overview

The Query Engine is GraphRAG’s retrieval layer operating over completed indexes.

### Local Search

Local Search combines knowledge-graph data with raw text chunks to answer questions about specific entities or concepts.

Best for:
- entity-centric questions
- relationship questions
- targeted factual investigation inside the corpus

Example style of question:
- “Who is Scrooge and what are his main relationships?”

### Global Search

Global Search searches across AI-generated community reports using a map-reduce style process.

Best for:
- corpus-wide theme discovery
- high-level synthesis
- broad summarization across many documents

Tradeoff:
- more resource intensive than local search

Example style of question:
- “What are the top themes in this story?”

### DRIFT Search

DRIFT Search extends local search by incorporating community information into the search process. This broadens the retrieval starting point and tends to surface a wider variety of relevant facts.

Best for:
- richer local exploration
- questions where nearby entity context alone is too narrow
- cases where community context helps refine follow-up questions

### Basic Search

Basic Search is a simple vector-RAG baseline inside GraphRAG. It exists mainly to support comparison against the graph-based methods.

Best for:
- straightforward chunk retrieval
- baseline comparisons
- cases where standard top-k semantic retrieval is sufficient

### Question Generation

Question Generation produces candidate next questions from a list of user queries.

Useful for:
- follow-up question suggestions in a conversation
- investigation workflows
- exploratory research over a dataset

## Getting started workflow

### Requirements
- Python 3.10 to 3.12

### Basic setup
1. Create a project directory
2. Create a Python virtual environment
3. Install graphrag from PyPI
4. Run `graphrag init`
5. Configure model credentials and settings
6. Put input text files into the `input` directory
7. Run `graphrag index`
8. Query the indexed dataset with different methods

### What `graphrag init` creates
Running `graphrag init` creates:
- `.env`
- `settings.yaml`
- `input/`

Purpose of each:
- `input/`: location for source text files
- `.env`: environment variables, including `GRAPHRAG_API_KEY`
- `settings.yaml`: pipeline and model configuration

### Model configuration notes
#### OpenAI mode
- update `GRAPHRAG_API_KEY` in `.env`

#### Azure OpenAI mode
- configure chat and embeddings endpoints in `settings.yaml`
- set fields such as:
  - `model_provider: azure`
  - `model`
  - `deployment_name`
  - `api_base`
  - `api_version`

#### Azure managed identity
- set `auth_type: azure_managed_identity`
- remove the API key from model config
- authenticate with Azure CLI

## CLI usage examples

### Initialize
- `graphrag init`

### Build index
- `graphrag index`

### Global query
- `graphrag query "What are the top themes in this story?"`

### Local query
- `graphrag query "Who is Scrooge and what are his main relationships?" --method local`

## Operational cautions

### Resource consumption
The docs explicitly warn that GraphRAG can consume a lot of LLM resources.

Practical implication:
- start with small tutorial or sample datasets
- validate the pipeline on inexpensive/faster models first
- avoid launching large indexing jobs before understanding the cost profile

### Prompt tuning
Microsoft explicitly recommends prompt tuning rather than assuming the out-of-box setup will deliver optimal results.

### Versioning and migration
The docs note that versioning can introduce breaking changes.

Important recommendation from the docs:
- run `graphrag init --root [path] --force` between minor version bumps to refresh config format
- use the migration notebook between major version bumps if you want to avoid re-indexing
- back up configs and prompts because init may overwrite them

## When to use which query mode

Use Local Search when:
- the user asks about a specific entity, character, concept, or relationship
- precise grounded retrieval is more important than broad synthesis

Use Global Search when:
- the user asks for themes, patterns, trends, values, or big-picture summaries
- understanding the corpus as a whole matters

Use DRIFT Search when:
- you want a broader, richer variant of local search
- the answer depends on both entity-level detail and community context

Use Basic Search when:
- a standard semantic top-k chunk retrieval is enough
- you want a baseline for comparison

Use Question Generation when:
- you want the system to suggest next investigative questions
- the workflow is exploratory rather than single-shot QA

## Practical takeaway for KB

GraphRAG is best understood as a graph-augmented retrieval framework for complex reasoning over private corpora. Its value is strongest when ordinary vector RAG struggles with multi-hop synthesis or large-scale thematic understanding. The main tradeoff is increased indexing/query complexity and potentially high LLM cost, especially for global-style reasoning.

## Source notes

This note is a distilled summary based on the official Microsoft GraphRAG documentation pages listed above, not a verbatim mirror.
