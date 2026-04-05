.PHONY: help run test lint fmt check migrate shell services services-down reset \
       reindex query health stats ingest article mcp-sse tunnel serve-remote

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

# ── Dev server ────────────────────────────────────────────────────────

run: ## Start Django dev server
	uv run python manage.py runserver

shell: ## Open Django shell
	uv run python manage.py shell

migrate: ## Run migrations
	uv run python manage.py migrate

migrations: ## Create new migrations
	uv run python manage.py makemigrations

# ── Quality ───────────────────────────────────────────────────────────

test: ## Run tests
	uv run pytest

test-unit: ## Run unit tests only
	uv run pytest tests/unit

lint: ## Lint with ruff
	uv run ruff check .

fmt: ## Format with ruff
	uv run ruff format .
	uv run ruff check --fix .

check: lint ## Lint + type check
	uv run mypy .

# ── Infrastructure ────────────────────────────────────────────────────

services: ## Start Neo4j and Qdrant
	docker compose up -d

services-down: ## Stop Neo4j and Qdrant
	docker compose down

mcp-sse: ## Start MCP SSE server (for remote access)
	uv run python mcp_kb_server_sse.py

tunnel: ## Start Cloudflare tunnel (standalone, requires cloudflared CLI)
	cloudflared tunnel run kb-mcp

serve-remote: ## Start all services + tunnel for remote MCP access
	docker compose --profile remote up -d

reset: ## Reset all KB data (graph + vector + db)
	uv run python manage.py reset_kb_data

# ── Knowledge base operations ─────────────────────────────────────────

ingest: ## Ingest a note (NOTE=path)
	uv run python manage.py ingest_note $(NOTE)

article: ## Create an article (TITLE=... BODY=...)
	uv run python manage.py create_article --title "$(TITLE)" --body "$(BODY)"

reindex: ## Reindex all notes into vector store
	uv run python manage.py reindex_all

query: ## Run a KB query (Q="your question")
	uv run python manage.py kb_query "$(Q)"

health: ## Run health check
	uv run python manage.py health_check

stats: ## Show graph and vector stats
	uv run python manage.py graph_stats
	uv run python manage.py vector_stats
