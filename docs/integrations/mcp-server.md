# Model Context Protocol (MCP)

Finly includes an embedded **Model Context Protocol (MCP)** server powered by **Streamable HTTP (JSON-RPC 2.0)** and an optional local **Stdio** fallback. It works identically in both **Hosted (Docker)** and **Local Desktop (PC)** installations, with zero extra ports or separate daemons.

---

## Architecture: 2-Tool Meta-MCP

To keep AI assistant context windows compact and fast, Finly exposes strictly **2 MCP tools**:

1. **`list_endpoints`** — Discovers all available Finly endpoints with their category, access level (`read` or `write`), description, and JSON parameter schema. Supports optional `category`, `access`, and `search` filters.
2. **`execute_endpoint`** — Executes any registered Finly endpoint (`endpoint` + `params`), strictly scoped to the authenticated user.

---

## Quick Setup (Hosted & Desktop)

1. Open **Settings -> MCP Server** (`/compte?tab=mcp`) in Finly.
2. Copy the auto-detected **Streamable HTTP Endpoint**:
   - **Hosted (Docker)**: `https://your-domain.com/api/v1/mcp`
   - **Desktop / PC**: `http://127.0.0.1:8000/api/v1/mcp` (or the active port if `8000` is unavailable)
3. Generate a personal **API Key** (`Read & Write` or `Read Only`). The secret (`fnl_mcp_...`) is displayed once and stored hashed (SHA-256) in SQLite.
4. Paste the generated JSON configuration into your MCP client (Cursor, Claude Desktop, VS Code, Windsurf, or Antigravity):

```json
{
  "mcpServers": {
    "finly": {
      "url": "http://127.0.0.1:8000/api/v1/mcp",
      "headers": {
        "Authorization": "Bearer fnl_mcp_YOUR_API_KEY"
      }
    }
  }
}
```

---

## Local Stdio Fallback

For legacy stdio-only clients on the same machine:

```json
{
  "mcpServers": {
    "finly": {
      "command": "python",
      "args": ["-m", "app.mcp.server"],
      "cwd": "/path/to/Finly/backend"
    }
  }
}
```

Optional environment variables for Stdio mode:
- `FINLY_MCP_USER_ID`: Explicitly target a specific user ID (defaults to the first active user).
- `FINLY_MCP_READ_ONLY=true`: Restrict stdio execution to read-only endpoints.

---

## Registered Endpoints

All endpoints below are discovered via `list_endpoints` and executed via `execute_endpoint`.

### Read, Filter & Sort Endpoints
- `get_financial_overview`: Consolidated net worth, gross assets, liabilities, monthly income/expenses, and savings rate.
- `get_net_worth`: Detailed asset breakdown (checking, savings, life insurance, brokerage/PEA, crypto) and liabilities.
- `list_accounts`: List accounts with filtering (`bank_name`, `account_type`, `search`) and sorting (`balance`, `name`, `updated_at`).
- `search_transactions`: Full search, filtering (`query`, `category`, `subcategory`, `start_date`, `end_date`, `min_amount`, `max_amount`, `account_id`, `status`, `tx_type`, `tag`, `is_excluded_from_budget`), sorting, and pagination.
- `get_budget_status`: Monthly budget limits, spent amounts, remaining balances, and unbudgeted spending with sorting.
- `get_cashflow_forecast`: Multi-month cashflow projections and recurring expense detection.
- `list_investments`: Filter and sort stocks, ETFs, crypto, and fund holdings with live P&L.
- `list_loans`: Filter and sort active loans and liabilities.
- `list_projects`: Filter and sort savings and real-estate projects with progress tracking.
- `list_categories`: List all user categories and subcategories.
- `list_rules`: List automatic categorization rules sorted by priority.
- `get_bank_sync_health`: Connected banking modules status and last sync timestamps.

### Write Endpoints (Requires `Read & Write` API Key)
- `create_transaction`, `update_transaction`, `bulk_update_transactions`, `delete_transaction`
- `create_account`, `update_account`
- `upsert_budget`, `delete_budget`
- `create_category`
- `create_rule`, `delete_rule`
- `create_project`, `update_project`, `delete_project`
- `create_investment`, `update_investment`, `delete_investment`
- `create_loan`, `delete_loan`
