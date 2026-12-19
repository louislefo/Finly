"""
Finly MCP HTTP Transport & API Key Management Endpoints
- POST /api/v1/mcp       : Streamable HTTP MCP JSON-RPC 2.0 server (Bearer API key auth)
- GET  /api/v1/mcp/status: Runtime mode and MCP server status (JWT auth)
- GET  /api/v1/mcp/endpoints: Available meta-MCP endpoint catalog (JWT auth)
- GET/POST/DELETE /api/v1/mcp/keys: Per-user MCP API key lifecycle (JWT auth)
"""

import hashlib
import json
import secrets
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.mcp_api_key import McpApiKey
from app.models.user import User
from app.mcp.registry import (
    ENDPOINT_SPECS,
    MCP_TOOLS_SCHEMA,
    list_available_endpoints,
    execute_registered_endpoint,
)
from app.api.endpoints.system import is_running_in_container, is_running_in_desktop

router = APIRouter()

MCP_PROTOCOL_VERSION = "2025-03-26"
SUPPORTED_PROTOCOL_VERSIONS = {"2025-03-26", "2024-11-05"}
API_KEY_PREFIX = "fnl_mcp_"


def _hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.strip().encode("utf-8")).hexdigest()


def _extract_bearer_token(request: Request) -> Optional[str]:
    auth_header = request.headers.get("authorization") or ""
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    x_api_key = request.headers.get("x-api-key")
    if x_api_key:
        return x_api_key.strip()
    return None


def _authenticate_mcp_key(request: Request, db: Session) -> McpApiKey:
    raw_key = _extract_bearer_token(request)
    if not raw_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing MCP API key. Provide 'Authorization: Bearer fnl_mcp_...'.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    key_hash = _hash_api_key(raw_key)
    key_record = (
        db.query(McpApiKey)
        .filter(McpApiKey.key_hash == key_hash, McpApiKey.is_active == True)
        .first()
    )
    if not key_record:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked MCP API key.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.query(User).filter(User.id == key_record.user_id, User.is_active == True).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Associated Finly user is inactive or missing.",
        )

    key_record.last_used_at = datetime.utcnow()
    db.commit()
    return key_record


def _jsonrpc_result(req_id: Any, result: Dict[str, Any]) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _jsonrpc_error(req_id: Any, code: int, message: str, data: Optional[Any] = None) -> Dict[str, Any]:
    err: Dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": req_id, "error": err}


def _handle_jsonrpc_message(
    payload: Dict[str, Any],
    key_record: McpApiKey,
    db: Session,
) -> Optional[Dict[str, Any]]:
    """Processes a single JSON-RPC 2.0 MCP message. Returns None for notifications."""
    if not isinstance(payload, dict) or payload.get("jsonrpc") != "2.0":
        return _jsonrpc_error(payload.get("id") if isinstance(payload, dict) else None, -32600, "Invalid Request")

    method = payload.get("method")
    req_id = payload.get("id")
    params = payload.get("params") or {}

    # JSON-RPC notifications have no 'id' and require no response body
    if req_id is None:
        return None

    if not isinstance(method, str):
        return _jsonrpc_error(req_id, -32600, "Invalid Request: missing method")

    if method == "initialize":
        client_version = params.get("protocolVersion") if isinstance(params, dict) else None
        negotiated_version = (
            client_version if client_version in SUPPORTED_PROTOCOL_VERSIONS else MCP_PROTOCOL_VERSION
        )
        return _jsonrpc_result(
            req_id,
            {
                "protocolVersion": negotiated_version,
                "capabilities": {
                    "tools": {"listChanged": False},
                },
                "serverInfo": {
                    "name": "Finly",
                    "version": settings.VERSION,
                },
                "instructions": (
                    "Finly MCP Server uses 2 meta-tools: call 'list_endpoints' first to discover all available "
                    "read, filter, sort, and write endpoints, then call 'execute_endpoint' with the endpoint name and params."
                ),
            },
        )

    if method == "ping":
        return _jsonrpc_result(req_id, {})

    if method == "tools/list":
        return _jsonrpc_result(req_id, {"tools": MCP_TOOLS_SCHEMA})

    if method == "tools/call":
        if not isinstance(params, dict):
            return _jsonrpc_error(req_id, -32602, "Invalid params")

        tool_name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            return _jsonrpc_error(req_id, -32602, "Tool arguments must be an object")

        allow_write = key_record.scope == "read_write"

        if tool_name == "list_endpoints":
            result_data = list_available_endpoints(
                category=arguments.get("category"),
                access=arguments.get("access"),
                search=arguments.get("search"),
                allow_write=allow_write,
            )
            return _jsonrpc_result(
                req_id,
                {
                    "content": [{"type": "text", "text": json.dumps(result_data, indent=2, ensure_ascii=False)}],
                    "isError": False,
                },
            )

        if tool_name == "execute_endpoint":
            endpoint_name = arguments.get("endpoint")
            endpoint_params = arguments.get("params") or {}
            if not isinstance(endpoint_name, str) or not endpoint_name.strip():
                return _jsonrpc_result(
                    req_id,
                    {
                        "content": [{"type": "text", "text": json.dumps({"error": "Missing required 'endpoint' string."})}],
                        "isError": True,
                    },
                )
            if not isinstance(endpoint_params, dict):
                return _jsonrpc_result(
                    req_id,
                    {
                        "content": [{"type": "text", "text": json.dumps({"error": "'params' must be a JSON object."})}],
                        "isError": True,
                    },
                )
            try:
                result_data = execute_registered_endpoint(
                    db=db,
                    user_id=key_record.user_id,
                    endpoint=endpoint_name,
                    params=endpoint_params,
                    allow_write=allow_write,
                )
                return _jsonrpc_result(
                    req_id,
                    {
                        "content": [{"type": "text", "text": json.dumps(result_data, indent=2, ensure_ascii=False)}],
                        "isError": False,
                    },
                )
            except (ValueError, PermissionError) as exc:
                return _jsonrpc_result(
                    req_id,
                    {
                        "content": [{"type": "text", "text": json.dumps({"error": str(exc)}, ensure_ascii=False)}],
                        "isError": True,
                    },
                )
            except Exception as exc:
                return _jsonrpc_result(
                    req_id,
                    {
                        "content": [{"type": "text", "text": json.dumps({"error": f"Execution error: {str(exc)}"}, ensure_ascii=False)}],
                        "isError": True,
                    },
                )

        return _jsonrpc_error(req_id, -32602, f"Unknown tool: '{tool_name}'. Available tools: list_endpoints, execute_endpoint.")

    return _jsonrpc_error(req_id, -32601, f"Method not found: {method}")


# =============================================================================
# STREAMABLE HTTP MCP ENDPOINT
# =============================================================================


@router.post("", include_in_schema=True)
@router.post("/", include_in_schema=False)
async def mcp_streamable_http_post(request: Request, db: Session = Depends(get_db)):
    """MCP Streamable HTTP endpoint (JSON-RPC 2.0 over HTTP POST)."""
    key_record = _authenticate_mcp_key(request, db)

    try:
        body = await request.json()
    except Exception:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=_jsonrpc_error(None, -32700, "Parse error: invalid JSON body"),
        )

    # Support JSON-RPC batch requests as well as single requests
    if isinstance(body, list):
        responses = []
        for item in body:
            res = _handle_jsonrpc_message(item, key_record, db)
            if res is not None:
                responses.append(res)
        if not responses:
            return Response(status_code=status.HTTP_202_ACCEPTED)
        return JSONResponse(content=responses)

    res = _handle_jsonrpc_message(body, key_record, db)
    if res is None:
        return Response(status_code=status.HTTP_202_ACCEPTED)
    return JSONResponse(content=res)


@router.get("", include_in_schema=True)
@router.get("/", include_in_schema=False)
async def mcp_streamable_http_get():
    """Stateless Streamable HTTP server returns 405 for SSE GET streams."""
    return Response(status_code=status.HTTP_405_METHOD_NOT_ALLOWED)


# =============================================================================
# SETTINGS MANAGEMENT ENDPOINTS (JWT Authenticated)
# =============================================================================


class McpKeyCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    scope: str = Field(default="read_write", pattern="^(read|read_write)$")


class McpKeyResponse(BaseModel):
    id: str
    name: str
    key_prefix: str
    scope: str
    is_active: bool
    last_used_at: Optional[str] = None
    created_at: str


class McpKeyCreateResponse(McpKeyResponse):
    api_key: str


def _serialize_key(record: McpApiKey) -> Dict[str, Any]:
    return {
        "id": record.id,
        "name": record.name,
        "key_prefix": record.key_prefix,
        "scope": record.scope,
        "is_active": bool(record.is_active),
        "last_used_at": record.last_used_at.isoformat() if record.last_used_at else None,
        "created_at": record.created_at.isoformat() if record.created_at else datetime.utcnow().isoformat(),
    }


@router.get("/status")
def get_mcp_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns MCP server status, runtime environment, and counts for the Settings UI."""
    if is_running_in_container():
        runtime_mode = "hosted"
    elif is_running_in_desktop():
        runtime_mode = "desktop"
    else:
        runtime_mode = "local"

    active_keys = (
        db.query(McpApiKey)
        .filter(McpApiKey.user_id == current_user.id, McpApiKey.is_active == True)
        .count()
    )

    read_count = sum(1 for s in ENDPOINT_SPECS if s.access == "read")
    write_count = sum(1 for s in ENDPOINT_SPECS if s.access == "write")

    return {
        "enabled": True,
        "runtime_mode": runtime_mode,
        "protocol_version": MCP_PROTOCOL_VERSION,
        "tools_count": len(MCP_TOOLS_SCHEMA),
        "endpoints_count": len(ENDPOINT_SPECS),
        "read_endpoints_count": read_count,
        "write_endpoints_count": write_count,
        "active_keys_count": active_keys,
    }


@router.get("/endpoints")
def get_mcp_endpoints(current_user: User = Depends(get_current_user)):
    """Returns the catalog of all registered MCP endpoints for display in Settings."""
    return list_available_endpoints(allow_write=True)


@router.get("/keys", response_model=List[McpKeyResponse])
def list_mcp_keys(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Lists all MCP API keys belonging to the authenticated user."""
    records = (
        db.query(McpApiKey)
        .filter(McpApiKey.user_id == current_user.id, McpApiKey.is_active == True)
        .order_by(McpApiKey.created_at.desc())
        .all()
    )
    return [_serialize_key(r) for r in records]


@router.post("/keys", response_model=McpKeyCreateResponse, status_code=status.HTTP_201_CREATED)
def create_mcp_key(
    payload: McpKeyCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generates a new personal MCP API key and returns the plaintext secret once."""
    raw_secret = f"{API_KEY_PREFIX}{secrets.token_hex(24)}"
    key_prefix = raw_secret[:14]
    key_hash = _hash_api_key(raw_secret)

    record = McpApiKey(
        id=f"mcpk_{uuid.uuid4().hex[:12]}",
        user_id=current_user.id,
        name=payload.name.strip(),
        key_prefix=key_prefix,
        key_hash=key_hash,
        scope=payload.scope,
        is_active=True,
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    data = _serialize_key(record)
    data["api_key"] = raw_secret
    return data


@router.delete("/keys/{key_id}")
def revoke_mcp_key(
    key_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Revokes and deletes an MCP API key belonging to the authenticated user."""
    record = (
        db.query(McpApiKey)
        .filter(McpApiKey.id == key_id, McpApiKey.user_id == current_user.id)
        .first()
    )
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="MCP API key not found.")

    db.delete(record)
    db.commit()
    return {"deleted": True, "id": key_id}
