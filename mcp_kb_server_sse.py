"""MCP Streamable HTTP server for remote clients (e.g. ChatGPT).

Runs the knowledge-base MCP over Streamable HTTP via a Cloudflare Tunnel.
Security relies on the tunnel URL being private and the tunnel
being encrypted end-to-end through Cloudflare.
"""

import os

from dotenv import load_dotenv

load_dotenv()

from mcp.server.fastmcp.server import TransportSecuritySettings

from mcp_kb_server import mcp

if __name__ == "__main__":
    port = int(os.environ.get("MCP_SSE_PORT", "8001"))
    mcp.settings.host = "0.0.0.0"
    mcp.settings.port = port
    mcp.settings.streamable_http_path = "/mcp"
    mcp.settings.transport_security = TransportSecuritySettings(
        allowed_hosts=["mcp-kb.shuo.one", "localhost:8001", "127.0.0.1:8001"],
    )
    mcp.run(transport="streamable-http")
