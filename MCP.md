# Knowledge Base MCP Integration

Connect to the Knowledge Base from AI assistants (Claude Code, ChatGPT, etc.)
via the [Model Context Protocol](https://modelcontextprotocol.io/).

## Architecture

```
┌──────────────┐  stdio   ┌──────────────────┐  HTTP  ┌────────────┐
│  Claude Code │◄────────►│  mcp_kb_server   │◄──────►│  Django    │
└──────────────┘          └──────────────────┘        │  :8000     │
                                                      └────┬───────┘
┌──────────────┐  HTTPS   ┌──────────────────┐  HTTP  │    │
│   ChatGPT    │◄────────►│  Cloudflare      │◄──────►│  Neo4j
│  (or other)  │  tunnel  │  mcp_kb_server   │        │  Qdrant
└──────────────┘          │  _sse.py :8001   │        └────────────┘
                          └──────────────────┘
```

- **Local clients** (Claude Code) connect via stdio to `mcp_kb_server.py`.
- **Remote clients** (ChatGPT) connect via Streamable HTTP to `mcp_kb_server_sse.py`,
  exposed through a Cloudflare Tunnel at `https://mcp-kb.shuo.one/mcp`.

---

## Prerequisites

- Python 3.11+, [uv](https://docs.astral.sh/uv/)
- Neo4j and Qdrant running (see [Quick start](#quick-start))
- Django API server running on port 8000
- For remote access: [cloudflared](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/) CLI

---

## Quick start

```bash
# 1. Start infrastructure
make services          # Neo4j + Qdrant via Docker Compose

# 2. Start Django API
make run               # Django dev server on :8000

# 3. (Optional) Start remote access
make mcp-sse           # MCP Streamable HTTP server on :8001
make tunnel            # Cloudflare tunnel → mcp-kb.shuo.one
```

---

## Available tools

The MCP server exposes 11 tools:

### Query

| Tool | Description |
|------|-------------|
| `kb_query` | Search the knowledge base with a natural-language question. Supports modes: `auto`, `semantic`, `semantic_plus_graph`, `cypher`, `hybrid`. |

### Notes

| Tool | Description |
|------|-------------|
| `kb_list_notes` | List all notes, sorted by most recently updated. |
| `kb_get_note` | Get full content and metadata for a note by ID. |
| `kb_update_note` | Update a note's content/metadata. Re-chunks and re-indexes automatically. |
| `kb_delete_note` | Delete a note and all associated data (chunks, vectors, graph nodes). |

### Articles

| Tool | Description |
|------|-------------|
| `kb_create_article` | Create an article (async). Returns a job ID to track progress. |
| `kb_list_articles` | List all articles, sorted by most recently updated. |
| `kb_get_article` | Get article detail with full text and child notes. |
| `kb_update_article` | Queue an async article update. |
| `kb_delete_article` | Queue an async article delete. |

### Jobs

| Tool | Description |
|------|-------------|
| `kb_job_status` | Check the status of an async job by its UUID. |

---

## Client setup

### Claude Code (local, stdio)

Add to your Claude Code MCP config (e.g. `~/.claude.json` or project `.mcp.json`):

```json
{
  "mcpServers": {
    "knowledge-base": {
      "command": "uv",
      "args": ["run", "python", "mcp_kb_server.py"],
      "cwd": "/path/to/knowledge-base"
    }
  }
}
```

No additional services needed beyond Django + Neo4j + Qdrant.

### ChatGPT (remote, Streamable HTTP)

1. **Start the MCP server and tunnel:**

   ```bash
   make mcp-sse    # Terminal 1
   make tunnel     # Terminal 2
   ```

2. **Add the connector in ChatGPT:**

   Go to **Settings → Apps → Advanced settings → Create app** and fill in:

   | Field | Value |
   |-------|-------|
   | Name | Knowledge Base |
   | MCP Server URL | `https://mcp-kb.shuo.one/mcp` |
   | Authentication | No Auth |

3. Check the acknowledgement checkbox and click **Create**.

The connector appears under "Enabled apps" with a DEV badge.

### Other MCP clients

Any client supporting MCP Streamable HTTP can connect to
`https://mcp-kb.shuo.one/mcp` (when the server and tunnel are running).

---

## Environment variables

Add these to `.env` for remote access (see `.env.example`):

```bash
MCP_SSE_PORT=8001              # Port for the Streamable HTTP server
CLOUDFLARE_TUNNEL_TOKEN=...    # Token from Cloudflare dashboard
```

---

## Running with Docker Compose

To start everything including the Cloudflare tunnel:

```bash
# Start Neo4j + Qdrant + cloudflared
docker compose --profile remote up -d

# Start Django + MCP server manually
make run       # Terminal 1
make mcp-sse   # Terminal 2
```

Or use the convenience target:

```bash
make serve-remote   # docker compose --profile remote up -d
make run            # Django
make mcp-sse        # MCP server
```

---

## Makefile reference

| Target | Description |
|--------|-------------|
| `make services` | Start Neo4j + Qdrant |
| `make services-down` | Stop Neo4j + Qdrant |
| `make run` | Start Django dev server |
| `make mcp-sse` | Start MCP Streamable HTTP server (port 8001) |
| `make tunnel` | Start Cloudflare tunnel |
| `make serve-remote` | Start all services + tunnel for remote access |

---

## Security

Remote access relies on:

- **Cloudflare Tunnel** encryption (end-to-end TLS between Cloudflare edge and local server)
- **Obscurity** of the tunnel URL — there is no authentication on the MCP endpoint itself
- ChatGPT connects with "No Auth" since it does not support bearer tokens for MCP

For production use, consider adding authentication via OAuth or a reverse proxy.

---

## Troubleshooting

**502 errors through the tunnel**

- Make sure the MCP server is running (`make mcp-sse`) and responding on port 8001.
- Check for duplicate `cloudflared` processes: `ps aux | grep cloudflared`.
- If using Docker Compose with `--profile remote`, the Docker container's `cloudflared`
  may conflict with a locally-running `cloudflared`. Stop one of them.

**ChatGPT "Create" button disabled**

- The form must be filled using keyboard input (not programmatic DOM manipulation)
  for React to register the values.
- The MCP server must be reachable at the URL for ChatGPT to validate it.

**MCP server won't start**

- Ensure `mcp` and `uvicorn` are installed: `uv sync`
- Check that `.env` is present (the server uses `python-dotenv` to load it).
