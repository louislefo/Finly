import asyncio
import hashlib
import os
import re
import shutil
import sys
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.account import Account
from app.models.bank_connection import BankConnection
from app.models.transaction import Transaction
from app.services.categorizer_service import CategorizerService


REVOLUT_HOME_URL = "https://app.revolut.com/home"
REVOLUT_MODULE_NAME = "revolut"
REVOLUT_COOLDOWN_SECONDS = 3600  # Strict 1 sync / hour anti-fraud guard


def is_desktop_environment() -> bool:
    """Return True only when running on a local PC desktop (never in Docker or headless servers)."""
    if os.environ.get("FINLY_HEADLESS", "").strip().lower() in ("1", "true", "yes"):
        return False
    if os.environ.get("DOCKER", "").strip().lower() in ("1", "true", "yes"):
        return False
    if os.path.exists("/.dockerenv"):
        return False
    if sys.platform in ("win32", "darwin"):
        return True
    # Linux: require an active graphical display session
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def is_patchright_available() -> bool:
    """Return True if the optional patchright package is importable."""
    try:
        import patchright.async_api  # noqa: F401
        return True
    except Exception:
        return False


def get_revolut_profile_dir(user_id: str) -> str:
    safe_uid = re.sub(r"[^a-zA-Z0-9_-]", "_", str(user_id))
    return os.path.join(settings.DATA_DIR, "playwright", f"revolut-profile-{safe_uid}")


def _ensure_profile_dir(user_id: str) -> str:
    profile_dir = get_revolut_profile_dir(user_id)
    os.makedirs(profile_dir, exist_ok=True)
    try:
        os.chmod(profile_dir, 0o700)
    except Exception:
        pass
    # Clean stale Chromium lock files from previous unexpected exits
    for name in ("SingletonLock", "SingletonCookie", "SingletonSocket"):
        lock_path = os.path.join(profile_dir, name)
        if os.path.exists(lock_path) or os.path.islink(lock_path):
            try:
                os.unlink(lock_path)
            except Exception:
                pass
    return profile_dir


def get_revolut_connection(db: Session, user_id: str) -> Optional[BankConnection]:
    return (
        db.query(BankConnection)
        .filter(
            BankConnection.user_id == user_id,
            BankConnection.module_name == REVOLUT_MODULE_NAME,
        )
        .first()
    )


def get_cooldown_remaining_seconds(
    conn: Optional[BankConnection],
    now: Optional[datetime] = None,
) -> int:
    if not conn or not conn.last_synced_at:
        return 0
    ts = now or datetime.utcnow()
    elapsed = (ts - conn.last_synced_at).total_seconds()
    remaining = int(REVOLUT_COOLDOWN_SECONDS - elapsed)
    return max(0, remaining)


def get_revolut_status(db: Session, user_id: str) -> Dict[str, Any]:
    desktop = is_desktop_environment()
    patchright_ok = is_patchright_available()
    conn = get_revolut_connection(db, user_id)
    profile_dir = get_revolut_profile_dir(user_id)
    has_profile = os.path.isdir(profile_dir) and any(os.scandir(profile_dir))
    cooldown = get_cooldown_remaining_seconds(conn)

    next_allowed = None
    if conn and conn.last_synced_at and cooldown > 0:
        next_allowed = (conn.last_synced_at + timedelta(seconds=REVOLUT_COOLDOWN_SECONDS)).isoformat()

    return {
        "is_desktop": desktop,
        "patchright_installed": patchright_ok,
        "available": desktop and patchright_ok,
        "connected": bool(conn and conn.status in ("ok", "active", "connected") and has_profile),
        "status": conn.status if conn else "not_connected",
        "last_synced_at": conn.last_synced_at.isoformat() if conn and conn.last_synced_at else None,
        "cooldown_remaining_seconds": cooldown,
        "next_sync_allowed_at": next_allowed,
    }


def _reconcile_revolut_data(
    db: Session,
    user_id: str,
    wallets_payload: Dict[str, Any],
    transactions_by_pocket: Dict[str, List[Dict[str, Any]]],
) -> Dict[str, Any]:
    """Upsert Revolut pockets as Finly Accounts and reconcile Transactions."""
    conn = get_revolut_connection(db, user_id)
    uid_slug = re.sub(r"[^a-zA-Z0-9]", "", str(user_id))[-12:]
    backend_name = conn.backend_name if conn else f"revolut_{uid_slug}"
    if not conn:
        conn = BankConnection(
            id=f"conn_{uuid.uuid4().hex[:12]}",
            user_id=user_id,
            module_name=REVOLUT_MODULE_NAME,
            bank_name="Revolut",
            login="revolut-browser-session",
            password=None,
            backend_name=backend_name,
            status="connected",
            last_synced_at=datetime.utcnow(),
        )
        db.add(conn)
    else:
        conn.status = "connected"
        conn.last_synced_at = datetime.utcnow()

    accounts_synced = 0
    transactions_added = 0

    all_wallets: List[Dict[str, Any]] = []
    for wallet_list in (wallets_payload or {}).values():
        if isinstance(wallet_list, list):
            all_wallets.extend(wallet_list)

    for wallet in all_wallets:
        pockets = wallet.get("pockets") or []
        for pocket in pockets:
            if pocket.get("closed") or pocket.get("state") not in (None, "ACTIVE"):
                continue
            pocket_id = str(pocket.get("id") or "")
            if not pocket_id:
                continue
            currency = str(pocket.get("currency") or "EUR").upper()
            # Revolut retail API reports balance in minor units (cents)
            raw_balance = float(pocket.get("balance") or 0.0)
            balance = round(raw_balance / 100.0, 2)
            pocket_type = str(pocket.get("type") or "CURRENT").title()
            account_label = f"Revolut {currency} ({pocket_type})"
            bank_acc_id = f"revolut_{user_id[:8]}_{pocket_id}"

            acc = (
                db.query(Account)
                .filter(Account.user_id == user_id, Account.bank_account_id == bank_acc_id)
                .first()
            )
            if acc:
                acc.balance = balance
                acc.name = account_label
                acc.currency = currency
                acc.updated_at = datetime.utcnow()
            else:
                acc = Account(
                    id=f"acc_{uuid.uuid4().hex[:12]}",
                    user_id=user_id,
                    backend_name=backend_name,
                    bank_account_id=bank_acc_id,
                    name=account_label,
                    account_type="Compte Courant" if pocket_type.lower() == "current" else "Épargne",
                    balance=balance,
                    currency=currency,
                    bank_name="Revolut",
                    color="from-zinc-700 to-zinc-900",
                )
                db.add(acc)
                db.flush()
            accounts_synced += 1

            # Upsert transactions for this pocket
            raw_txs = transactions_by_pocket.get(pocket_id, []) or []
            for tx in raw_txs:
                tx_state = str(tx.get("state") or "COMPLETED").upper()
                if tx_state in ("DECLINED", "FAILED", "REVERTED"):
                    continue
                tx_ext_id = str(tx.get("id") or "")
                raw_amount = float(tx.get("amount") or 0.0) / 100.0
                started_ms = tx.get("completedDate") or tx.get("startedDate") or tx.get("createdDate")
                if isinstance(started_ms, (int, float)) and started_ms > 0:
                    booking_date = datetime.utcfromtimestamp(started_ms / 1000.0).strftime("%Y-%m-%d")
                else:
                    booking_date = datetime.utcnow().strftime("%Y-%m-%d")

                merchant_obj = tx.get("merchant") or {}
                merchant_name = (
                    merchant_obj.get("name")
                    or tx.get("description")
                    or tx.get("comment")
                    or "Revolut"
                )
                raw_label = str(tx.get("description") or merchant_name)
                if not tx_ext_id:
                    digest = hashlib.md5(
                        f"{pocket_id}_{booking_date}_{raw_amount}_{raw_label}".encode("utf-8")
                    ).hexdigest()[:12]
                    tx_ext_id = f"rev_{digest}"
                bank_tx_id = f"revolut_{user_id[:8]}_{tx_ext_id}"

                existing_tx = (
                    db.query(Transaction)
                    .filter(Transaction.bank_tx_id == bank_tx_id)
                    .first()
                )
                if existing_tx:
                    continue

                cat_res = CategorizerService.categorize(
                    merchant=str(merchant_name),
                    raw_label=raw_label,
                    amount=raw_amount,
                    db=db,
                    user_id=user_id,
                    account_id=acc.id,
                )
                category = cat_res.category if cat_res else "Autre"
                subcategory = cat_res.subcategory if cat_res else None

                new_tx = Transaction(
                    id=f"tx_{uuid.uuid4().hex[:12]}",
                    user_id=user_id,
                    account_id=acc.id,
                    bank_tx_id=bank_tx_id,
                    booking_date=booking_date,
                    amount=round(raw_amount, 2),
                    currency=str(tx.get("currency") or currency).upper(),
                    raw_label=raw_label,
                    merchant_name=str(merchant_name),
                    category=category,
                    subcategory=subcategory,
                    status="confirmed" if tx_state == "COMPLETED" else "pending",
                )
                db.add(new_tx)
                transactions_added += 1

    db.commit()
    return {
        "accounts_synced": accounts_synced,
        "transactions_added": transactions_added,
    }


async def _run_revolut_browser(
    user_id: str,
    headless: bool,
    timeout_seconds: int = 180,
    tx_count: int = 100,
) -> Dict[str, Any]:
    """Launch Patchright Chromium with persistent profile and passively capture Revolut retail API data."""
    if not is_desktop_environment():
        raise RuntimeError("Revolut connector is only available when Finly runs on a local PC desktop.")
    if not is_patchright_available():
        raise RuntimeError(
            "Patchright is not installed. Run: pip install patchright && patchright install chromium"
        )

    from patchright.async_api import async_playwright

    profile_dir = _ensure_profile_dir(user_id)
    state: Dict[str, Any] = {
        "wallets": None,
        "transactions": {},
        "device_id": None,
        "authed": False,
    }

    async with async_playwright() as p:
        context = await p.chromium.launch_persistent_context(
            profile_dir,
            channel="chromium",
            headless=headless,
            viewport=None,
            locale="fr-FR",
            timezone_id="Europe/Paris",
        )
        try:
            def on_request(req: Any) -> None:
                if state["device_id"]:
                    return
                if "app.revolut.com/api/" not in req.url:
                    return
                dev_id = req.headers.get("x-device-id")
                if dev_id:
                    state["device_id"] = dev_id

            async def on_response(resp: Any) -> None:
                url = resp.url
                if "app.revolut.com/api/retail/" not in url or resp.status != 200:
                    return
                if "/api/retail/user/current" in url and "/transactions" not in url:
                    state["authed"] = True
                if not state["wallets"] and re.search(r"/api/retail/wallets(\?|$)", url):
                    try:
                        state["wallets"] = await resp.json()
                    except Exception:
                        pass
                if not state["wallets"] and re.search(r"/api/retail/user/current/wallet(\?|$)", url):
                    try:
                        single = await resp.json()
                        state["wallets"] = {"PERSONAL": [single]}
                    except Exception:
                        pass
                tx_match = re.search(r"internalPocketId=([0-9a-f-]+)", url)
                if tx_match and "/transactions/last" in url:
                    try:
                        body = await resp.json()
                        if isinstance(body, list):
                            state["transactions"][tx_match.group(1)] = body
                    except Exception:
                        pass

            context.on("request", on_request)
            context.on("response", lambda r: asyncio.create_task(on_response(r)))

            page = context.pages[0] if context.pages else await context.new_page()
            await page.goto(REVOLUT_HOME_URL, wait_until="domcontentloaded", timeout=30000)

            deadline = asyncio.get_event_loop().time() + timeout_seconds
            while asyncio.get_event_loop().time() < deadline:
                if state["wallets"] is not None:
                    break
                if headless and not state["authed"] and asyncio.get_event_loop().time() > (deadline - timeout_seconds + 20):
                    # In headless mode, if no auth after 20s, session likely expired
                    break
                await asyncio.sleep(0.5)

            if state["wallets"] is None:
                return {"status": "session_expired", "wallets": None, "transactions": {}}

            # Fetch recent transactions for each active pocket using the SPA session context
            if state["device_id"]:
                for wallet_list in state["wallets"].values():
                    if not isinstance(wallet_list, list):
                        continue
                    for wallet in wallet_list:
                        for pocket in wallet.get("pockets") or []:
                            pid = pocket.get("id")
                            if not pid or pocket.get("closed") or pid in state["transactions"]:
                                continue
                            txs = await page.evaluate(
                                """async ({ url, devId }) => {
                                    try {
                                        const r = await fetch(url, {
                                            credentials: 'include',
                                            cache: 'no-store',
                                            headers: { 'x-device-id': devId },
                                        });
                                        if (r.status !== 200) return null;
                                        return await r.json();
                                    } catch {
                                        return null;
                                    }
                                }""",
                                {
                                    "url": f"/api/retail/user/current/transactions/last?count={tx_count}&internalPocketId={pid}",
                                    "devId": state["device_id"],
                                },
                            )
                            if isinstance(txs, list):
                                state["transactions"][pid] = txs

            return {
                "status": "ok",
                "wallets": state["wallets"],
                "transactions": state["transactions"],
            }
        finally:
            await context.close()


async def connect_revolut(db: Session, user_id: str) -> Dict[str, Any]:
    """Open visible Chromium window for interactive Revolut login + 2FA push, then sync."""
    capture = await _run_revolut_browser(user_id=user_id, headless=False, timeout_seconds=180)
    if capture["status"] != "ok":
        return {"status": "timeout", "detail": "Revolut authentication did not complete in time."}
    summary = _reconcile_revolut_data(db, user_id, capture["wallets"], capture["transactions"])
    return {"status": "connected", **summary}


async def sync_revolut(db: Session, user_id: str) -> Dict[str, Any]:
    """Headless sync using persisted Revolut Chromium profile with strict 1-hour cooldown."""
    if not is_desktop_environment():
        raise RuntimeError("Revolut connector is only available on a local PC desktop.")

    conn = get_revolut_connection(db, user_id)
    cooldown = get_cooldown_remaining_seconds(conn)
    if cooldown > 0:
        minutes = max(1, (cooldown + 59) // 60)
        return {
            "status": "rate_limited",
            "cooldown_remaining_seconds": cooldown,
            "detail": f"Revolut sync is limited to once per hour to prevent anti-fraud blocks. Try again in {minutes} min.",
        }

    capture = await _run_revolut_browser(user_id=user_id, headless=True, timeout_seconds=35)
    if capture["status"] != "ok":
        if conn:
            conn.status = "reconnect_required"
            db.commit()
        return {
            "status": "session_expired",
            "detail": "Revolut session expired. Please reconnect Revolut in interactive mode.",
        }

    summary = _reconcile_revolut_data(db, user_id, capture["wallets"], capture["transactions"])
    return {"status": "ok", **summary}


def disconnect_revolut(db: Session, user_id: str) -> Dict[str, Any]:
    """Remove local Revolut browser session and mark connection disconnected."""
    profile_dir = get_revolut_profile_dir(user_id)
    if os.path.isdir(profile_dir):
        shutil.rmtree(profile_dir, ignore_errors=True)
    conn = get_revolut_connection(db, user_id)
    if conn:
        db.delete(conn)
        db.commit()
    return {"status": "disconnected"}
