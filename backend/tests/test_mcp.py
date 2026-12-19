import pytest
import uuid
import json
from app.core.database import SessionLocal
from app.models.account import Account
from app.models.transaction import Transaction
from app.models.budget import Budget
from app.models.investment import InvestmentHolding
from app.models.user import User
from app.mcp.service import (
    get_net_worth_data,
    get_budget_status_data,
    search_transactions_data,
    get_cashflow_forecast_data,
)
from app.mcp.server import create_mcp_server


@pytest.fixture
def mcp_test_data():
    db = SessionLocal()
    test_uid = f"usr_{uuid.uuid4().hex[:8]}"

    user = User(
        id=test_uid,
        email=f"mcp_user_{test_uid}@finly.local",
        hashed_password="hashed_pwd",
        full_name="MCP Tester",
        role="member",
    )
    db.add(user)

    acc1 = Account(
        id=f"acc_chk_{test_uid}",
        user_id=test_uid,
        bank_account_id=f"ext_chk_{test_uid}",
        name="Compte Principal",
        account_type="Compte Courant",
        balance=3500.50,
        currency="EUR",
        bank_name="BoursoBank",
    )
    acc2 = Account(
        id=f"acc_sav_{test_uid}",
        user_id=test_uid,
        bank_account_id=f"ext_sav_{test_uid}",
        name="Livret A",
        account_type="Livret A",
        balance=12000.00,
        currency="EUR",
        bank_name="BoursoBank",
    )
    db.add_all([acc1, acc2])

    holding = InvestmentHolding(
        id=f"hld_{test_uid}",
        user_id=test_uid,
        account_id=acc1.id,
        symbol="CW8.PA",
        name="Amundi MSCI World",
        asset_type="etf",
        quantity=20.0,
        buy_price=450.0,
        current_price=510.0,
        currency="EUR",
    )
    db.add(holding)

    budget = Budget(
        id=f"bdg_{test_uid}",
        user_id=test_uid,
        category="Alimentation",
        monthly_limit=600.0,
    )
    db.add(budget)

    tx1 = Transaction(
        id=f"tx1_{test_uid}",
        user_id=test_uid,
        bank_tx_id=f"btx1_{test_uid}",
        account_id=acc1.id,
        booking_date="2026-09-15",
        amount=-85.40,
        currency="EUR",
        raw_label="CARREFOUR MARKET PARIS",
        merchant_name="Carrefour",
        category="Alimentation",
        tags="#groceries",
    )
    tx2 = Transaction(
        id=f"tx2_{test_uid}",
        user_id=test_uid,
        bank_tx_id=f"btx2_{test_uid}",
        account_id=acc1.id,
        booking_date="2026-09-01",
        amount=3200.00,
        currency="EUR",
        raw_label="VIR SALAIRE ACME CORP",
        merchant_name="ACME Corp",
        category="Revenus",
    )
    tx3 = Transaction(
        id=f"tx3_{test_uid}",
        user_id=test_uid,
        bank_tx_id=f"btx3_{test_uid}",
        account_id=acc1.id,
        booking_date="2026-08-10",
        amount=-15.99,
        currency="EUR",
        raw_label="CB NETFLIX.COM",
        merchant_name="Netflix",
        category="Abonnements",
    )
    tx4 = Transaction(
        id=f"tx4_{test_uid}",
        user_id=test_uid,
        bank_tx_id=f"btx4_{test_uid}",
        account_id=acc1.id,
        booking_date="2026-09-10",
        amount=-15.99,
        currency="EUR",
        raw_label="CB NETFLIX.COM",
        merchant_name="Netflix",
        category="Abonnements",
    )
    db.add_all([tx1, tx2, tx3, tx4])
    db.commit()

    yield {
        "user_id": test_uid,
        "acc1_id": acc1.id,
        "acc2_id": acc2.id,
    }

    # Cleanup
    db.query(Transaction).filter(Transaction.user_id == test_uid).delete()
    db.query(Budget).filter(Budget.user_id == test_uid).delete()
    db.query(InvestmentHolding).filter(InvestmentHolding.user_id == test_uid).delete()
    db.query(Account).filter(Account.user_id == test_uid).delete()
    db.query(User).filter(User.id == test_uid).delete()
    db.commit()
    db.close()


def test_mcp_get_net_worth(mcp_test_data):
    db = SessionLocal()
    try:
        user_id = mcp_test_data["user_id"]
        res = get_net_worth_data(db, user_id=user_id)

        assert res["total_net_worth"] == round(3500.50 + 12000.00 + (20.0 * 510.0), 2)
        assert res["breakdown"]["checking"] == 3500.50
        assert res["breakdown"]["savings"] == 12000.00
        assert res["breakdown"]["brokerage_pea"] == (20.0 * 510.0)
        assert res["accounts_count"] == 2
        assert res["holdings_count"] == 1
    finally:
        db.close()


def test_mcp_get_budget_status(mcp_test_data):
    db = SessionLocal()
    try:
        user_id = mcp_test_data["user_id"]
        res = get_budget_status_data(db, user_id=user_id, month="2026-09")

        assert res["month"] == "2026-09"
        assert res["total_budget_limit"] == 600.0
        assert len(res["budgets"]) == 1

        b_item = res["budgets"][0]
        assert b_item["category"] == "Alimentation"
        assert b_item["spent"] == 85.40
        assert b_item["remaining"] == round(600.0 - 85.40, 2)
        assert not b_item["is_over_budget"]
    finally:
        db.close()


def test_mcp_search_transactions(mcp_test_data):
    db = SessionLocal()
    try:
        user_id = mcp_test_data["user_id"]

        # Search by keyword
        res_carrefour = search_transactions_data(db, query="Carrefour", user_id=user_id)
        assert res_carrefour["total_count"] == 1
        assert res_carrefour["transactions"][0]["merchant_name"] == "Carrefour"

        # Search by category
        res_cat = search_transactions_data(db, category="Alimentation", user_id=user_id)
        assert res_cat["total_count"] == 1

        # Search by min/max amount
        res_income = search_transactions_data(db, min_amount=1000.0, user_id=user_id)
        assert res_income["total_count"] == 1
        assert res_income["transactions"][0]["amount"] == 3200.00

        # Search by tag
        res_tag = search_transactions_data(db, query="#groceries", user_id=user_id)
        assert res_tag["total_count"] == 1
    finally:
        db.close()


def test_mcp_get_cashflow_forecast(mcp_test_data):
    db = SessionLocal()
    try:
        user_id = mcp_test_data["user_id"]
        res = get_cashflow_forecast_data(db, months_ahead=3, user_id=user_id)

        assert res["current_liquid_balance"] == round(3500.50 + 12000.00, 2)
        assert res["months_ahead"] == 3
        assert len(res["projections"]) == 3

        # Recurring Netflix subscription should be detected
        merchants = [m["merchant"] for m in res["top_recurring_merchants"]]
        assert "Netflix" in merchants
    finally:
        db.close()


def test_mcp_server_factory():
    server = create_mcp_server()
    assert server.name == "Finly"


def test_mcp_streamable_http_and_api_keys(mcp_test_data):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.core.security import create_access_token
    from app.models.mcp_api_key import McpApiKey

    client = TestClient(app)
    user_id = mcp_test_data["user_id"]
    acc1_id = mcp_test_data["acc1_id"]
    jwt_token = create_access_token({"sub": user_id, "role": "member"})
    jwt_headers = {"Authorization": f"Bearer {jwt_token}"}

    # 1. Status & endpoints catalog via Settings JWT
    status_res = client.get("/api/v1/mcp/status", headers=jwt_headers)
    assert status_res.status_code == 200
    status_body = status_res.json()
    assert status_body["enabled"] is True
    assert status_body["tools_count"] == 2
    assert status_body["endpoints_count"] >= 20

    ep_res = client.get("/api/v1/mcp/endpoints", headers=jwt_headers)
    assert ep_res.status_code == 200
    assert ep_res.json()["total_endpoints"] == status_body["endpoints_count"]

    # 2. Unauthenticated MCP POST must return 401
    unauth = client.post("/api/v1/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
    assert unauth.status_code == 401

    # 3. Create Read & Write API key and a Read-only API key
    rw_res = client.post("/api/v1/mcp/keys", json={"name": "Cursor RW", "scope": "read_write"}, headers=jwt_headers)
    assert rw_res.status_code == 201
    rw_key = rw_res.json()["api_key"]
    rw_id = rw_res.json()["id"]
    assert rw_key.startswith("fnl_mcp_")

    ro_res = client.post("/api/v1/mcp/keys", json={"name": "Viewer RO", "scope": "read"}, headers=jwt_headers)
    assert ro_res.status_code == 201
    ro_key = ro_res.json()["api_key"]
    ro_id = ro_res.json()["id"]

    # List keys (must never expose plaintext api_key)
    list_res = client.get("/api/v1/mcp/keys", headers=jwt_headers)
    assert list_res.status_code == 200
    assert len(list_res.json()) == 2
    assert "api_key" not in list_res.json()[0]

    mcp_rw_headers = {"Authorization": f"Bearer {rw_key}"}
    mcp_ro_headers = {"Authorization": f"Bearer {ro_key}"}

    try:
        # 4. Initialize + notification + ping + tools/list
        init_res = client.post(
            "/api/v1/mcp",
            headers=mcp_rw_headers,
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
        )
        assert init_res.status_code == 200
        assert init_res.json()["result"]["serverInfo"]["name"] == "Finly"

        notif_res = client.post(
            "/api/v1/mcp",
            headers=mcp_rw_headers,
            json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        )
        assert notif_res.status_code == 202

        tools_res = client.post(
            "/api/v1/mcp",
            headers=mcp_rw_headers,
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        )
        assert tools_res.status_code == 200
        tools = tools_res.json()["result"]["tools"]
        assert [t["name"] for t in tools] == ["list_endpoints", "execute_endpoint"]

        # 5. Call list_endpoints (filtered by category)
        call_list = client.post(
            "/api/v1/mcp",
            headers=mcp_rw_headers,
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "list_endpoints", "arguments": {"category": "transactions"}},
            },
        )
        assert call_list.status_code == 200
        list_payload = json.loads(call_list.json()["result"]["content"][0]["text"])
        names = [e["name"] for e in list_payload["endpoints"]]
        assert "search_transactions" in names
        assert "create_transaction" in names

        # 6. Call execute_endpoint for sorted search_transactions
        call_search = client.post(
            "/api/v1/mcp",
            headers=mcp_rw_headers,
            json={
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "execute_endpoint",
                    "arguments": {
                        "endpoint": "search_transactions",
                        "params": {"sort_by": "amount", "sort_order": "asc", "limit": 2},
                    },
                },
            },
        )
        assert call_search.status_code == 200
        search_payload = json.loads(call_search.json()["result"]["content"][0]["text"])
        assert search_payload["returned_count"] == 2
        assert search_payload["transactions"][0]["amount"] == -85.40

        # 7. Scope check: read-only key cannot call write endpoint
        ro_write = client.post(
            "/api/v1/mcp",
            headers=mcp_ro_headers,
            json={
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "execute_endpoint",
                    "arguments": {
                        "endpoint": "upsert_budget",
                        "params": {"category": "Loisirs", "monthly_limit": 200.0},
                    },
                },
            },
        )
        assert ro_write.status_code == 200
        assert ro_write.json()["result"]["isError"] is True

        # 8. Write endpoint succeeds with read_write key (create + update + delete transaction)
        rw_create = client.post(
            "/api/v1/mcp",
            headers=mcp_rw_headers,
            json={
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {
                    "name": "execute_endpoint",
                    "arguments": {
                        "endpoint": "create_transaction",
                        "params": {
                            "account_id": acc1_id,
                            "amount": -42.0,
                            "raw_label": "MCP TEST CAFE",
                            "category": "Alimentation",
                            "update_account_balance": False,
                        },
                    },
                },
            },
        )
        assert rw_create.status_code == 200
        assert rw_create.json()["result"]["isError"] is False
        created_tx_id = json.loads(rw_create.json()["result"]["content"][0]["text"])["transaction"]["id"]

        rw_delete = client.post(
            "/api/v1/mcp",
            headers=mcp_rw_headers,
            json={
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {
                    "name": "execute_endpoint",
                    "arguments": {
                        "endpoint": "delete_transaction",
                        "params": {"transaction_id": created_tx_id},
                    },
                },
            },
        )
        assert rw_delete.status_code == 200
        assert json.loads(rw_delete.json()["result"]["content"][0]["text"])["deleted"] is True

        # 9. Revoke key and verify subsequent MCP call fails with 401
        del_res = client.delete(f"/api/v1/mcp/keys/{rw_id}", headers=jwt_headers)
        assert del_res.status_code == 200

        after_revoke = client.post(
            "/api/v1/mcp",
            headers=mcp_rw_headers,
            json={"jsonrpc": "2.0", "id": 8, "method": "ping"},
        )
        assert after_revoke.status_code == 401
    finally:
        # Cleanup keys
        db = SessionLocal()
        try:
            db.query(McpApiKey).filter(McpApiKey.user_id == user_id).delete()
            db.commit()
        finally:
            db.close()
