"""
Finly 2-Tool Meta-MCP Registry
Single source of truth for discovering (`list_endpoints`) and executing (`execute_endpoint`)
all Finly MCP capabilities across both Streamable HTTP and Stdio transports.
"""

import inspect
from typing import Any, Callable, Dict, List, Optional
from sqlalchemy.orm import Session

from app.mcp import service


class EndpointSpec:
    def __init__(
        self,
        name: str,
        category: str,
        access: str,  # "read" | "write"
        description: str,
        parameters: Dict[str, Any],
        handler: Callable[..., Dict[str, Any]],
    ):
        self.name = name
        self.category = category
        self.access = access
        self.description = description
        self.parameters = parameters
        self.handler = handler

    def to_metadata(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "category": self.category,
            "access": self.access,
            "description": self.description,
            "parameters": self.parameters,
        }


ENDPOINT_SPECS: List[EndpointSpec] = [
    # --- Wealth & Overview ---
    EndpointSpec(
        name="get_financial_overview",
        category="wealth",
        access="read",
        description="Get consolidated net worth, gross assets, liabilities, monthly income/expenses, and savings rate.",
        parameters={
            "type": "object",
            "properties": {
                "month": {"type": "string", "description": "Target month in YYYY-MM format (defaults to current month)."},
            },
        },
        handler=service.get_financial_overview_data,
    ),
    EndpointSpec(
        name="get_net_worth",
        category="wealth",
        access="read",
        description="Get detailed net worth breakdown across checking, savings, life insurance, brokerage/PEA, crypto, and liabilities.",
        parameters={"type": "object", "properties": {}},
        handler=service.get_net_worth_data,
    ),
    # --- Accounts & Sync ---
    EndpointSpec(
        name="list_accounts",
        category="accounts",
        access="read",
        description="List bank and investment accounts with optional filtering and sorting.",
        parameters={
            "type": "object",
            "properties": {
                "bank_name": {"type": "string", "description": "Filter by bank name substring."},
                "account_type": {"type": "string", "description": "Filter by account type substring."},
                "search": {"type": "string", "description": "Search across name, bank, and type."},
                "sort_by": {"type": "string", "enum": ["balance", "name", "bank_name", "updated_at", "created_at"]},
                "sort_order": {"type": "string", "enum": ["asc", "desc"]},
            },
        },
        handler=service.list_accounts_data,
    ),
    EndpointSpec(
        name="create_account",
        category="accounts",
        access="write",
        description="Create a new manual bank or investment account.",
        parameters={
            "type": "object",
            "required": ["name"],
            "properties": {
                "name": {"type": "string"},
                "bank_name": {"type": "string"},
                "account_type": {"type": "string"},
                "balance": {"type": "number"},
                "currency": {"type": "string"},
                "iban": {"type": "string"},
            },
        },
        handler=service.create_account_data,
    ),
    EndpointSpec(
        name="update_account",
        category="accounts",
        access="write",
        description="Update an existing account's name, balance, bank, type, or IBAN.",
        parameters={
            "type": "object",
            "required": ["account_id"],
            "properties": {
                "account_id": {"type": "string"},
                "name": {"type": "string"},
                "balance": {"type": "number"},
                "account_type": {"type": "string"},
                "bank_name": {"type": "string"},
                "iban": {"type": "string"},
            },
        },
        handler=service.update_account_data,
    ),
    EndpointSpec(
        name="get_bank_sync_health",
        category="sync",
        access="read",
        description="Get connection health and last synchronization timestamps for connected banking modules.",
        parameters={"type": "object", "properties": {}},
        handler=service.get_bank_sync_health_data,
    ),
    # --- Transactions ---
    EndpointSpec(
        name="search_transactions",
        category="transactions",
        access="read",
        description="Search, filter, and sort transactions with pagination.",
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Keyword matching label, merchant, or tags."},
                "category": {"type": "string"},
                "subcategory": {"type": "string"},
                "start_date": {"type": "string", "description": "YYYY-MM-DD lower bound."},
                "end_date": {"type": "string", "description": "YYYY-MM-DD upper bound."},
                "min_amount": {"type": "number"},
                "max_amount": {"type": "number"},
                "account_id": {"type": "string"},
                "status": {"type": "string"},
                "tx_type": {"type": "string", "enum": ["expense", "income", "all"]},
                "tag": {"type": "string"},
                "is_excluded_from_budget": {"type": "boolean"},
                "sort_by": {"type": "string", "enum": ["booking_date", "amount", "merchant_name", "category", "created_at"]},
                "sort_order": {"type": "string", "enum": ["asc", "desc"]},
                "limit": {"type": "integer", "default": 50},
                "offset": {"type": "integer", "default": 0},
            },
        },
        handler=service.search_transactions_data,
    ),
    EndpointSpec(
        name="create_transaction",
        category="transactions",
        access="write",
        description="Create a manual transaction (negative amount for expense, positive for income).",
        parameters={
            "type": "object",
            "required": ["account_id", "amount", "raw_label"],
            "properties": {
                "account_id": {"type": "string"},
                "amount": {"type": "number"},
                "raw_label": {"type": "string"},
                "booking_date": {"type": "string", "description": "YYYY-MM-DD (defaults to today)."},
                "merchant_name": {"type": "string"},
                "category": {"type": "string"},
                "subcategory": {"type": "string"},
                "tags": {"type": "array", "items": {"type": "string"}},
                "is_excluded_from_budget": {"type": "boolean"},
                "project_id": {"type": "string"},
                "status": {"type": "string"},
                "update_account_balance": {"type": "boolean", "default": True},
            },
        },
        handler=service.create_transaction_data,
    ),
    EndpointSpec(
        name="update_transaction",
        category="transactions",
        access="write",
        description="Update a transaction's category, subcategory, merchant, tags, budget exclusion, project, status, or amount.",
        parameters={
            "type": "object",
            "required": ["transaction_id"],
            "properties": {
                "transaction_id": {"type": "string"},
                "category": {"type": "string"},
                "subcategory": {"type": "string"},
                "merchant_name": {"type": "string"},
                "tags": {"type": "array", "items": {"type": "string"}},
                "is_excluded_from_budget": {"type": "boolean"},
                "project_id": {"type": "string"},
                "status": {"type": "string"},
                "amount": {"type": "number"},
                "booking_date": {"type": "string"},
            },
        },
        handler=service.update_transaction_data,
    ),
    EndpointSpec(
        name="bulk_update_transactions",
        category="transactions",
        access="write",
        description="Bulk recategorize, tag, or exclude multiple transactions by IDs, search query, or current category.",
        parameters={
            "type": "object",
            "properties": {
                "transaction_ids": {"type": "array", "items": {"type": "string"}},
                "query": {"type": "string"},
                "current_category": {"type": "string"},
                "new_category": {"type": "string"},
                "new_subcategory": {"type": "string"},
                "add_tag": {"type": "string"},
                "is_excluded_from_budget": {"type": "boolean"},
            },
        },
        handler=service.bulk_update_transactions_data,
    ),
    EndpointSpec(
        name="delete_transaction",
        category="transactions",
        access="write",
        description="Delete a transaction by its ID.",
        parameters={
            "type": "object",
            "required": ["transaction_id"],
            "properties": {"transaction_id": {"type": "string"}},
        },
        handler=service.delete_transaction_data,
    ),
    # --- Budgets & Cashflow ---
    EndpointSpec(
        name="get_budget_status",
        category="budgets",
        access="read",
        description="Get monthly budget limits, spent amounts, remaining balances, and unbudgeted spending with sorting.",
        parameters={
            "type": "object",
            "properties": {
                "month": {"type": "string", "description": "YYYY-MM (defaults to current month)."},
                "sort_by": {"type": "string", "enum": ["percentage_used", "spent", "remaining", "monthly_limit", "category"]},
                "sort_order": {"type": "string", "enum": ["asc", "desc"]},
            },
        },
        handler=service.get_budget_status_data,
    ),
    EndpointSpec(
        name="upsert_budget",
        category="budgets",
        access="write",
        description="Create or update a monthly budget limit for a category.",
        parameters={
            "type": "object",
            "required": ["category", "monthly_limit"],
            "properties": {
                "category": {"type": "string"},
                "monthly_limit": {"type": "number"},
            },
        },
        handler=service.upsert_budget_data,
    ),
    EndpointSpec(
        name="delete_budget",
        category="budgets",
        access="write",
        description="Delete a monthly budget envelope by budget_id or category name.",
        parameters={
            "type": "object",
            "properties": {
                "budget_id": {"type": "string"},
                "category": {"type": "string"},
            },
        },
        handler=service.delete_budget_data,
    ),
    EndpointSpec(
        name="get_cashflow_forecast",
        category="budgets",
        access="read",
        description="Compute forward-looking cashflow projections and recurring subscription burn.",
        parameters={
            "type": "object",
            "properties": {
                "months_ahead": {"type": "integer", "default": 3, "minimum": 1, "maximum": 12},
            },
        },
        handler=service.get_cashflow_forecast_data,
    ),
    # --- Categories & Rules ---
    EndpointSpec(
        name="list_categories",
        category="categories",
        access="read",
        description="List all user categories and subcategories.",
        parameters={"type": "object", "properties": {}},
        handler=service.list_categories_data,
    ),
    EndpointSpec(
        name="create_category",
        category="categories",
        access="write",
        description="Create a new category or subcategory.",
        parameters={
            "type": "object",
            "required": ["name"],
            "properties": {
                "name": {"type": "string"},
                "parent_name": {"type": "string"},
                "icon": {"type": "string"},
                "color": {"type": "string"},
            },
        },
        handler=service.create_category_data,
    ),
    EndpointSpec(
        name="list_rules",
        category="rules",
        access="read",
        description="List automatic categorization rules sorted by priority.",
        parameters={
            "type": "object",
            "properties": {
                "is_active": {"type": "boolean"},
            },
        },
        handler=service.list_rules_data,
    ),
    EndpointSpec(
        name="create_rule",
        category="rules",
        access="write",
        description="Create an automatic categorization rule for incoming transactions.",
        parameters={
            "type": "object",
            "required": ["name", "pattern", "category"],
            "properties": {
                "name": {"type": "string"},
                "pattern": {"type": "string"},
                "category": {"type": "string"},
                "match_type": {"type": "string", "enum": ["contains", "exact", "regex", "starts_with", "ends_with"]},
                "apply_to_field": {"type": "string", "enum": ["all", "raw_label", "merchant_name"]},
                "amount_type": {"type": "string", "enum": ["any", "expense", "income"]},
                "min_amount": {"type": "number"},
                "max_amount": {"type": "number"},
                "subcategory": {"type": "string"},
                "tags": {"type": "string"},
                "priority": {"type": "integer"},
                "is_excluded_from_budget": {"type": "boolean"},
            },
        },
        handler=service.create_rule_data,
    ),
    EndpointSpec(
        name="delete_rule",
        category="rules",
        access="write",
        description="Delete an automatic categorization rule by ID.",
        parameters={
            "type": "object",
            "required": ["rule_id"],
            "properties": {"rule_id": {"type": "string"}},
        },
        handler=service.delete_rule_data,
    ),
    # --- Investments ---
    EndpointSpec(
        name="list_investments",
        category="investments",
        access="read",
        description="List stocks, ETFs, crypto, and fund holdings with filtering and sorting.",
        parameters={
            "type": "object",
            "properties": {
                "asset_type": {"type": "string", "enum": ["stock", "etf", "crypto", "commodity", "fund"]},
                "sector": {"type": "string"},
                "search": {"type": "string"},
                "sort_by": {"type": "string", "enum": ["total_value", "gain_loss", "gain_loss_percent", "symbol", "quantity", "name"]},
                "sort_order": {"type": "string", "enum": ["asc", "desc"]},
            },
        },
        handler=service.list_investments_data,
    ),
    EndpointSpec(
        name="create_investment",
        category="investments",
        access="write",
        description="Add a new stock, ETF, or crypto holding.",
        parameters={
            "type": "object",
            "required": ["symbol", "name", "quantity", "buy_price"],
            "properties": {
                "symbol": {"type": "string"},
                "name": {"type": "string"},
                "quantity": {"type": "number"},
                "buy_price": {"type": "number"},
                "current_price": {"type": "number"},
                "asset_type": {"type": "string", "enum": ["stock", "etf", "crypto", "commodity", "fund"]},
                "currency": {"type": "string"},
                "sector": {"type": "string"},
                "notes": {"type": "string"},
            },
        },
        handler=service.create_investment_data,
    ),
    EndpointSpec(
        name="update_investment",
        category="investments",
        access="write",
        description="Update quantity, average buy price, current price, sector, or notes on a holding.",
        parameters={
            "type": "object",
            "required": ["holding_id"],
            "properties": {
                "holding_id": {"type": "string"},
                "quantity": {"type": "number"},
                "buy_price": {"type": "number"},
                "current_price": {"type": "number"},
                "sector": {"type": "string"},
                "notes": {"type": "string"},
            },
        },
        handler=service.update_investment_data,
    ),
    EndpointSpec(
        name="delete_investment",
        category="investments",
        access="write",
        description="Delete an investment holding by ID.",
        parameters={
            "type": "object",
            "required": ["holding_id"],
            "properties": {"holding_id": {"type": "string"}},
        },
        handler=service.delete_investment_data,
    ),
    # --- Loans ---
    EndpointSpec(
        name="list_loans",
        category="loans",
        access="read",
        description="List active loans and liabilities with filtering and sorting.",
        parameters={
            "type": "object",
            "properties": {
                "loan_type": {"type": "string", "enum": ["mortgage", "student", "auto", "consumer", "personal", "other"]},
                "sort_by": {"type": "string", "enum": ["principal_amount", "interest_rate", "duration_months", "start_date", "name"]},
                "sort_order": {"type": "string", "enum": ["asc", "desc"]},
            },
        },
        handler=service.list_loans_data,
    ),
    EndpointSpec(
        name="create_loan",
        category="loans",
        access="write",
        description="Create a new loan or credit line.",
        parameters={
            "type": "object",
            "required": ["name", "principal_amount", "interest_rate", "duration_months", "start_date"],
            "properties": {
                "name": {"type": "string"},
                "principal_amount": {"type": "number"},
                "interest_rate": {"type": "number"},
                "duration_months": {"type": "integer"},
                "start_date": {"type": "string", "description": "YYYY-MM or YYYY-MM-DD"},
                "loan_type": {"type": "string"},
                "lender_name": {"type": "string"},
                "insurance_rate": {"type": "number"},
                "monthly_payment": {"type": "number"},
                "rate_type": {"type": "string", "enum": ["fixed", "variable"]},
                "notes": {"type": "string"},
            },
        },
        handler=service.create_loan_data,
    ),
    EndpointSpec(
        name="delete_loan",
        category="loans",
        access="write",
        description="Delete a loan by ID.",
        parameters={
            "type": "object",
            "required": ["loan_id"],
            "properties": {"loan_id": {"type": "string"}},
        },
        handler=service.delete_loan_data,
    ),
    # --- Projects ---
    EndpointSpec(
        name="list_projects",
        category="projects",
        access="read",
        description="List savings and real-estate projects with filtering and sorting.",
        parameters={
            "type": "object",
            "properties": {
                "status": {"type": "string", "enum": ["future", "in_progress", "completed", "paused"]},
                "project_type": {"type": "string", "enum": ["savings", "real_estate", "general"]},
                "sort_by": {"type": "string", "enum": ["deadline", "target_amount", "current_amount", "progress_percent", "name"]},
                "sort_order": {"type": "string", "enum": ["asc", "desc"]},
            },
        },
        handler=service.list_projects_data,
    ),
    EndpointSpec(
        name="create_project",
        category="projects",
        access="write",
        description="Create a new savings or real-estate project.",
        parameters={
            "type": "object",
            "required": ["name", "target_amount", "deadline"],
            "properties": {
                "name": {"type": "string"},
                "target_amount": {"type": "number"},
                "deadline": {"type": "string", "description": "YYYY-MM-DD"},
                "current_amount": {"type": "number"},
                "monthly_contribution": {"type": "number"},
                "project_type": {"type": "string", "enum": ["savings", "real_estate", "general"]},
                "category": {"type": "string"},
                "description": {"type": "string"},
                "status": {"type": "string", "enum": ["future", "in_progress", "completed", "paused"]},
            },
        },
        handler=service.create_project_data,
    ),
    EndpointSpec(
        name="update_project",
        category="projects",
        access="write",
        description="Update an existing project's amounts, deadline, or status.",
        parameters={
            "type": "object",
            "required": ["project_id"],
            "properties": {
                "project_id": {"type": "string"},
                "name": {"type": "string"},
                "target_amount": {"type": "number"},
                "current_amount": {"type": "number"},
                "monthly_contribution": {"type": "number"},
                "deadline": {"type": "string"},
                "status": {"type": "string"},
                "description": {"type": "string"},
            },
        },
        handler=service.update_project_data,
    ),
    EndpointSpec(
        name="delete_project",
        category="projects",
        access="write",
        description="Delete a project by ID.",
        parameters={
            "type": "object",
            "required": ["project_id"],
            "properties": {"project_id": {"type": "string"}},
        },
        handler=service.delete_project_data,
    ),
]

ENDPOINT_MAP: Dict[str, EndpointSpec] = {spec.name: spec for spec in ENDPOINT_SPECS}

MCP_TOOLS_SCHEMA: List[Dict[str, Any]] = [
    {
        "name": "list_endpoints",
        "description": (
            "Discover all available Finly MCP endpoints (read, filter, sort, and write) along with their "
            "categories, access levels, and JSON parameter schemas. Call this first to know which endpoints can be executed."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": {
                    "type": "string",
                    "description": "Optional category filter (wealth, accounts, transactions, budgets, categories, rules, investments, loans, projects, sync).",
                },
                "access": {
                    "type": "string",
                    "enum": ["read", "write"],
                    "description": "Optional access level filter.",
                },
                "search": {
                    "type": "string",
                    "description": "Optional keyword search across endpoint names and descriptions.",
                },
            },
        },
    },
    {
        "name": "execute_endpoint",
        "description": (
            "Execute any Finly endpoint discovered via list_endpoints. Supports full read, filter, sort, and write "
            "operations scoped strictly to the authenticated Finly user."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["endpoint"],
            "properties": {
                "endpoint": {
                    "type": "string",
                    "description": "Exact endpoint name returned by list_endpoints (e.g., 'search_transactions', 'upsert_budget').",
                },
                "params": {
                    "type": "object",
                    "description": "JSON object of parameters matching the endpoint's parameter schema.",
                    "default": {},
                },
            },
        },
    },
]


def list_available_endpoints(
    category: Optional[str] = None,
    access: Optional[str] = None,
    search: Optional[str] = None,
    allow_write: bool = True,
) -> Dict[str, Any]:
    """Returns filtered endpoint metadata from ENDPOINT_SPECS."""
    results = []
    for spec in ENDPOINT_SPECS:
        if spec.access == "write" and not allow_write:
            continue
        if category and spec.category.lower() != category.strip().lower():
            continue
        if access and spec.access.lower() != access.strip().lower():
            continue
        if search:
            q = search.strip().lower()
            if q not in spec.name.lower() and q not in spec.description.lower() and q not in spec.category.lower():
                continue
        results.append(spec.to_metadata())

    categories = sorted({spec.category for spec in ENDPOINT_SPECS})
    return {
        "total_endpoints": len(results),
        "allow_write": allow_write,
        "categories": categories,
        "endpoints": results,
    }


def execute_registered_endpoint(
    db: Session,
    user_id: Optional[str],
    endpoint: str,
    params: Optional[Dict[str, Any]] = None,
    allow_write: bool = True,
) -> Dict[str, Any]:
    """Validates permissions & parameters and executes a registered endpoint."""
    spec = ENDPOINT_MAP.get((endpoint or "").strip())
    if not spec:
        raise ValueError(
            f"Unknown endpoint '{endpoint}'. Call list_endpoints first to inspect valid endpoint names."
        )

    if spec.access == "write" and not allow_write:
        raise PermissionError(
            f"Endpoint '{endpoint}' requires a 'read_write' API key scope. Current key is read-only."
        )

    if spec.access == "write" and not user_id:
        raise PermissionError("Write endpoints require an authenticated user context.")

    call_params = dict(params or {})
    # Never allow caller to spoof user_id
    call_params.pop("user_id", None)

    # Check required parameters from JSON schema
    required_fields = spec.parameters.get("required", [])
    missing = [f for f in required_fields if f not in call_params or call_params[f] is None]
    if missing:
        raise ValueError(f"Missing required parameter(s) for '{endpoint}': {', '.join(missing)}")

    # Filter kwargs to accepted handler parameters
    sig = inspect.signature(spec.handler)
    accepted_keys = set(sig.parameters.keys()) - {"db", "user_id"}
    unknown = [k for k in call_params.keys() if k not in accepted_keys]
    if unknown:
        raise ValueError(f"Unknown parameter(s) for '{endpoint}': {', '.join(unknown)}")

    return spec.handler(db=db, user_id=user_id, **call_params)
