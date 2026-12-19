const API_BASE_URL =
  typeof window !== "undefined"
    ? process.env.NEXT_PUBLIC_API_URL || "/api/v1"
    : process.env.BACKEND_INTERNAL_URL || "http://127.0.0.1:8000/api/v1"

function getAuthHeaders(): HeadersInit {
  if (typeof window === "undefined") {
    return { "Content-Type": "application/json" }
  }
  const token = localStorage.getItem("finly_token")
  const lang = localStorage.getItem("finly_language") || "en"
  return {
    "Content-Type": "application/json",
    "Accept-Language": lang,
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  }
}

export interface McpStatus {
  enabled: boolean
  runtime_mode: "hosted" | "desktop" | "local"
  protocol_version: string
  tools_count: number
  endpoints_count: number
  read_endpoints_count: number
  write_endpoints_count: number
  active_keys_count: number
}

export interface McpEndpointMetadata {
  name: string
  category: string
  access: "read" | "write"
  description: string
  parameters: Record<string, unknown>
}

export interface McpEndpointsCatalog {
  total_endpoints: number
  allow_write: boolean
  categories: string[]
  endpoints: McpEndpointMetadata[]
}

export interface McpApiKeyItem {
  id: string
  name: string
  key_prefix: string
  scope: "read" | "read_write"
  is_active: boolean
  last_used_at: string | null
  created_at: string
}

export interface McpApiKeyCreated extends McpApiKeyItem {
  api_key: string
}

export const McpAPI = {
  async getStatus(): Promise<McpStatus> {
    const res = await fetch(`${API_BASE_URL}/mcp/status`, {
      method: "GET",
      headers: getAuthHeaders(),
    })
    if (!res.ok) {
      throw new Error(`Failed to fetch MCP status (${res.status})`)
    }
    return res.json()
  },

  async getEndpoints(): Promise<McpEndpointsCatalog> {
    const res = await fetch(`${API_BASE_URL}/mcp/endpoints`, {
      method: "GET",
      headers: getAuthHeaders(),
    })
    if (!res.ok) {
      throw new Error(`Failed to fetch MCP endpoints (${res.status})`)
    }
    return res.json()
  },

  async listKeys(): Promise<McpApiKeyItem[]> {
    const res = await fetch(`${API_BASE_URL}/mcp/keys`, {
      method: "GET",
      headers: getAuthHeaders(),
    })
    if (!res.ok) {
      throw new Error(`Failed to list MCP API keys (${res.status})`)
    }
    return res.json()
  },

  async createKey(name: string, scope: "read" | "read_write" = "read_write"): Promise<McpApiKeyCreated> {
    const res = await fetch(`${API_BASE_URL}/mcp/keys`, {
      method: "POST",
      headers: getAuthHeaders(),
      body: JSON.stringify({ name, scope }),
    })
    if (!res.ok) {
      throw new Error(`Failed to create MCP API key (${res.status})`)
    }
    return res.json()
  },

  async revokeKey(keyId: string): Promise<{ deleted: boolean; id: string }> {
    const res = await fetch(`${API_BASE_URL}/mcp/keys/${encodeURIComponent(keyId)}`, {
      method: "DELETE",
      headers: getAuthHeaders(),
    })
    if (!res.ok) {
      throw new Error(`Failed to revoke MCP API key (${res.status})`)
    }
    return res.json()
  },
}
