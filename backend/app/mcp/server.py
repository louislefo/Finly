"""
Finly Model Context Protocol (MCP) Server — Stdio CLI Fallback
Exposes the same 2-tool Meta-MCP interface (`list_endpoints`, `execute_endpoint`)
over stdio for legacy local CLI clients. For remote/hosted or desktop HTTP access,
use the embedded Streamable HTTP endpoint at `/api/v1/mcp`.
"""

import os
import json
import argparse
from typing import Optional, Dict, Any

try:
    from mcp.server.fastmcp import FastMCP
except (ImportError, ModuleNotFoundError):
    try:
        from mcp.server.mcpserver import MCPServer as FastMCP
    except (ImportError, ModuleNotFoundError):
        from mcp.server import FastMCP

from app.core.database import SessionLocal
from app.models.user import User
from app.mcp.registry import list_available_endpoints, execute_registered_endpoint


def _resolve_stdio_user_id() -> Optional[str]:
    """Resolves target user_id from FINLY_MCP_USER_ID env or falls back to the first active user."""
    env_uid = os.environ.get("FINLY_MCP_USER_ID")
    if env_uid:
        return env_uid.strip()
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.is_active == True).order_by(User.created_at.asc()).first()
        return user.id if user else None
    finally:
        db.close()


def create_mcp_server() -> FastMCP:
    """Creates and configures the Finly 2-tool Meta-MCP Server instance."""
    server = FastMCP(
        name="Finly",
        instructions=(
            "Finly MCP Server exposes personal finance data and actions through 2 meta-tools: "
            "call list_endpoints to discover available capabilities, then call execute_endpoint to run them."
        ),
    )

    allow_write = os.environ.get("FINLY_MCP_READ_ONLY", "false").lower() not in ("true", "1", "yes")

    @server.tool(
        name="list_endpoints",
        description="Discover all available Finly MCP endpoints with categories, access levels, and parameter schemas.",
    )
    def list_endpoints(
        category: Optional[str] = None,
        access: Optional[str] = None,
        search: Optional[str] = None,
    ) -> str:
        data = list_available_endpoints(
            category=category,
            access=access,
            search=search,
            allow_write=allow_write,
        )
        return json.dumps(data, indent=2, ensure_ascii=False)

    @server.tool(
        name="execute_endpoint",
        description="Execute any Finly endpoint discovered via list_endpoints with JSON parameters.",
    )
    def execute_endpoint(
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> str:
        db = SessionLocal()
        try:
            user_id = _resolve_stdio_user_id()
            result = execute_registered_endpoint(
                db=db,
                user_id=user_id,
                endpoint=endpoint,
                params=params or {},
                allow_write=allow_write,
            )
            return json.dumps(result, indent=2, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"error": str(exc)}, indent=2, ensure_ascii=False)
        finally:
            db.close()

    return server


def main():
    parser = argparse.ArgumentParser(description="Finly Model Context Protocol (MCP) Server (Stdio)")
    parser.add_argument(
        "--transport",
        choices=["stdio"],
        default="stdio",
        help="Transport protocol (stdio). For HTTP/remote access, connect directly to /api/v1/mcp.",
    )
    parser.parse_args()
    server = create_mcp_server()
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
