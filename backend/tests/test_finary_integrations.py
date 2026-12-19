import os
import uuid
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.core.security import create_access_token
from app.main import app
from app.models.account import Account
from app.models.bank_connection import BankConnection
from app.models.investment import InvestmentHolding
from app.models.transaction import Transaction
from app.models.user import User
from app.services.crypto_sync_service import (
    decode_aggregate3_results,
    encode_aggregate3_calls,
    encode_balance_of_calldata,
    fetch_btc_balances,
    fetch_solana_balances,
    fetch_xrpl_balances,
    validate_crypto_address,
)
from app.services.revolut_service import (
    get_cooldown_remaining_seconds,
    is_desktop_environment,
)


@pytest.fixture
def auth_client():
    client = TestClient(app)
    db = SessionLocal()
    uid = uuid.uuid4().hex[:8]
    user = User(
        id=f"usr_int_{uid}",
        email=f"int_tester_{uid}@finly.local",
        hashed_password="test_hashed_password",
        full_name="Integration Tester",
        role="member",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    db.close()

    token = create_access_token(data={"sub": user.id, "email": user.email})
    client.headers = {"Authorization": f"Bearer {token}"}
    return client, user


# ----- 1. Net Worth Snapshots -----

def test_net_worth_snapshots_capture_and_deduplicate(auth_client):
    client, user = auth_client
    db = SessionLocal()
    acc = Account(
        id=f"acc_{uuid.uuid4().hex[:8]}",
        user_id=user.id,
        bank_account_id=f"ext_{uuid.uuid4().hex[:8]}",
        name="Main Checking",
        account_type="Compte Courant",
        balance=5000.0,
        currency="EUR",
        bank_name="BoursoBank",
    )
    holding = InvestmentHolding(
        id=f"inv_{uuid.uuid4().hex[:8]}",
        user_id=user.id,
        symbol="ETH",
        name="Ether",
        asset_type="crypto",
        quantity=2.0,
        current_price=2500.0,
        authoritative_value_eur=5200.0,
    )
    db.add_all([acc, holding])
    db.commit()
    db.close()

    res1 = client.post("/api/v1/snapshots")
    assert res1.status_code == 200
    snap1 = res1.json()
    assert snap1["total_banking"] == 5000.0
    assert snap1["total_crypto"] == 5200.0
    assert snap1["net_worth"] == 10200.0

    # Second capture on the same day should deduplicate (update in place)
    res2 = client.post("/api/v1/snapshots")
    assert res2.status_code == 200
    assert res2.json()["id"] == snap1["id"]

    hist = client.get("/api/v1/snapshots?range=1M")
    assert hist.status_code == 200
    data = hist.json()
    assert data["count"] == 1
    assert data["current"]["net_worth"] == 10200.0


# ----- 2. Global Command Search -----

def test_global_search_scoped_to_user(auth_client):
    client, user = auth_client
    db = SessionLocal()
    acc = Account(
        id=f"acc_{uuid.uuid4().hex[:8]}",
        user_id=user.id,
        bank_account_id=f"ext_{uuid.uuid4().hex[:8]}",
        name="Livret Alpha Unique",
        account_type="Épargne",
        balance=1200.0,
        currency="EUR",
        bank_name="Fortuneo",
    )
    tx = Transaction(
        id=f"tx_{uuid.uuid4().hex[:8]}",
        user_id=user.id,
        account_id=acc.id,
        bank_tx_id=f"btx_{uuid.uuid4().hex[:8]}",
        booking_date="2026-12-01",
        amount=-42.5,
        raw_label="CARREFOUR ALPHA MARKET",
        merchant_name="Carrefour Alpha",
        category="Alimentation",
    )
    db.add_all([acc, tx])
    db.commit()
    db.close()

    # Short query (<2 chars) returns empty
    short_res = client.get("/api/v1/search?q=a")
    assert short_res.status_code == 200
    assert short_res.json()["accounts"] == []

    res = client.get("/api/v1/search?q=Alpha")
    assert res.status_code == 200
    body = res.json()
    assert len(body["accounts"]) == 1
    assert body["accounts"][0]["name"] == "Livret Alpha Unique"
    assert len(body["transactions"]) == 1
    assert body["transactions"][0]["merchant_name"] == "Carrefour Alpha"


# ----- 3. Dynamic Woob Introspection -----

def test_woob_dynamic_modules_and_schema(auth_client):
    client, _ = auth_client
    mods = client.get("/api/v1/woob/modules")
    assert mods.status_code == 200
    assert isinstance(mods.json(), list)
    assert len(mods.json()) >= 18

    schema = client.get("/api/v1/woob/modules/cragr/schema")
    assert schema.status_code == 200
    body = schema.json()
    assert body["module"] == "cragr"
    assert isinstance(body["fields"], list)


# ----- 4. Multi-Chain Crypto Sync -----

def test_crypto_address_validation():
    validate_crypto_address("bitcoin", "bc1qxy2kgdygjrsqtzq2n0yrf2493p83kkfjhx0wlh")
    validate_crypto_address("ethereum", "0x742d35Cc6634C0532925a3b844Bc454e4438f44e")
    validate_crypto_address("solana", "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM")
    validate_crypto_address("xrpl", "rDsbeomae4FXwgQTJp9Rs64Qg9vDiTCdBv")

    with pytest.raises(ValueError):
        validate_crypto_address("bitcoin", "not-a-btc-address")
    with pytest.raises(ValueError):
        validate_crypto_address("ethereum", "0x1234")


def test_multicall3_abi_helpers():
    calldata = encode_balance_of_calldata("0x742d35Cc6634C0532925a3b844Bc454e4438f44e")
    assert calldata.startswith("70a08231")
    assert len(calldata) == 8 + 64

    agg = encode_aggregate3_calls([
        ("0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48", True, calldata),
    ])
    assert agg.startswith("0x82ad56cb")

    # Decode synthetic (bool, bytes)[] with 1 element: (true, 0x...000f4240) = 1_000_000 (1 USDC)
    # word0=0x20, word1=0x01 (len), word2=0x20 (offset to tuple0),
    # tuple0: bool=1, offset=0x40, bytes_len=0x20, value=0xf4240
    synthetic = (
        "0x"
        + "0" * 62 + "20"
        + "0" * 63 + "1"
        + "0" * 62 + "20"
        + "0" * 63 + "1"
        + "0" * 62 + "40"
        + "0" * 62 + "20"
        + "0" * 58 + "0f4240"
    )
    decoded = decode_aggregate3_results(synthetic)
    assert len(decoded) == 1
    assert decoded[0][0] is True
    assert int(decoded[0][1], 16) == 1_000_000


@pytest.mark.asyncio
async def test_btc_xrpl_solana_fetchers_mocked():
    mock_client = AsyncMock(spec=httpx.AsyncClient)

    btc_resp = MagicMock(spec=httpx.Response)
    btc_resp.status_code = 200
    btc_resp.json.return_value = {"chain_stats": {"funded_txo_sum": 250_000_000, "spent_txo_sum": 50_000_000}}
    mock_client.get.return_value = btc_resp

    btc = await fetch_btc_balances("bc1qxy2kgdygjrsqtzq2n0yrf2493p83kkfjhx0wlh", mock_client)
    assert btc.native.symbol == "BTC"
    assert btc.native.amount == 2.0

    xrpl_resp = MagicMock(spec=httpx.Response)
    xrpl_resp.status_code = 200
    xrpl_resp.json.return_value = {"result": {"account_data": {"Balance": "15000000"}}}
    mock_client.post.return_value = xrpl_resp

    xrpl = await fetch_xrpl_balances("rDsbeomae4FXwgQTJp9Rs64Qg9vDiTCdBv", mock_client)
    assert xrpl.native.symbol == "XRP"
    assert xrpl.native.amount == 15.0

    sol_bal = MagicMock(spec=httpx.Response)
    sol_bal.status_code = 200
    sol_bal.json.return_value = {"result": {"value": 3_000_000_000}}
    sol_stake = MagicMock(spec=httpx.Response)
    sol_stake.status_code = 200
    sol_stake.json.return_value = {
        "result": [
            {
                "account": {
                    "lamports": 5_002_282_880,
                    "data": {"parsed": {"info": {"meta": {"rentExemptReserve": "2282880"}}}},
                }
            }
        ]
    }
    mock_client.post.side_effect = [sol_bal, sol_stake]
    sol = await fetch_solana_balances("9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM", mock_client)
    assert sol.native.amount == 3.0
    assert len(sol.tokens) == 1
    assert sol.tokens[0].symbol == "SOL.STK"
    assert sol.tokens[0].amount == 5.0


def test_crypto_address_crud_endpoints(auth_client):
    client, _ = auth_client
    add_res = client.post(
        "/api/v1/crypto/addresses",
        json={
            "label": "Cold BTC",
            "chain": "bitcoin",
            "address": "bc1qxy2kgdygjrsqtzq2n0yrf2493p83kkfjhx0wlh",
            "sync_now": False,
        },
    )
    assert add_res.status_code == 200
    addr_id = add_res.json()["address"]["id"]

    list_res = client.get("/api/v1/crypto/addresses")
    assert list_res.status_code == 200
    assert any(a["id"] == addr_id for a in list_res.json()["addresses"])

    del_res = client.delete(f"/api/v1/crypto/addresses/{addr_id}")
    assert del_res.status_code == 200


# ----- 5. PC-Only Revolut Patchright Connector -----

def test_revolut_desktop_only_and_cooldown(auth_client, monkeypatch):
    client, user = auth_client

    # Simulate Docker / headless server environment
    monkeypatch.setenv("FINLY_HEADLESS", "1")
    assert is_desktop_environment() is False

    status_res = client.get("/api/v1/revolut/status")
    assert status_res.status_code == 200
    assert status_res.json()["is_desktop"] is False
    assert status_res.json()["available"] is False

    conn_res = client.post("/api/v1/revolut/connect")
    assert conn_res.status_code == 400

    # Simulate local PC desktop environment + recent sync within 1 hour -> 429 cooldown
    monkeypatch.delenv("FINLY_HEADLESS", raising=False)
    db = SessionLocal()
    rev_conn = BankConnection(
        id=f"conn_{uuid.uuid4().hex[:8]}",
        user_id=user.id,
        module_name="revolut",
        bank_name="Revolut",
        login="revolut-browser-session",
        backend_name=f"revolut_{uuid.uuid4().hex[:8]}",
        status="connected",
        last_synced_at=datetime.utcnow() - timedelta(minutes=10),
    )
    db.add(rev_conn)
    db.commit()
    db.refresh(rev_conn)
    assert get_cooldown_remaining_seconds(rev_conn) > 2900
    db.close()

    with patch("app.api.endpoints.revolut.is_desktop_environment", return_value=True), \
         patch("app.services.revolut_service.is_desktop_environment", return_value=True), \
         patch("app.api.endpoints.revolut.is_patchright_available", return_value=True):
        sync_res = client.post("/api/v1/revolut/sync")
        assert sync_res.status_code == 429
