import json
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.investment import InvestmentHolding
from app.models.project import Project
from app.models.loan import Loan
from app.models.net_worth_snapshot import NetWorthSnapshot
from app.services.loan_service import LoanService


RANGE_DAYS: Dict[str, Optional[int]] = {
    "1M": 30,
    "3M": 90,
    "6M": 180,
    "1Y": 365,
    "ALL": None,
}


def compute_user_net_worth(db: Session, user_id: str) -> Dict[str, float]:
    """Compute current net worth breakdown across all asset classes for a user."""
    accounts = db.query(Account).filter(Account.user_id == user_id).all()
    total_banking = 0.0
    for acc in accounts:
        bal = float(acc.balance or 0.0)
        # Exclude mortgage/loan pseudo-accounts if tracked separately via Loan model
        acc_type_lower = (acc.account_type or "").lower()
        if "immobilier" in acc_type_lower or "real_estate" in acc_type_lower:
            continue
        total_banking += bal

    holdings = db.query(InvestmentHolding).filter(InvestmentHolding.user_id == user_id).all()
    total_stocks = 0.0
    total_crypto = 0.0
    for h in holdings:
        auth_val = getattr(h, "authoritative_value_eur", None)
        if auth_val is not None:
            val = float(auth_val)
        else:
            price = float(h.current_price or h.buy_price or 0.0)
            val = float(h.quantity or 0.0) * price

        if (h.asset_type or "").lower() == "crypto":
            total_crypto += val
        else:
            total_stocks += val

    # Real estate valuation from real estate projects and real estate accounts
    total_real_estate = 0.0
    for acc in accounts:
        acc_type_lower = (acc.account_type or "").lower()
        if "immobilier" in acc_type_lower or "real_estate" in acc_type_lower:
            total_real_estate += float(acc.balance or 0.0)

    re_projects = db.query(Project).filter(
        Project.user_id == user_id,
        Project.project_type == "real_estate",
    ).all()
    for p in re_projects:
        prop_val = 0.0
        if p.real_estate_data:
            try:
                data = json.loads(p.real_estate_data) if isinstance(p.real_estate_data, str) else p.real_estate_data
                prop_val = float(
                    data.get("propertyValue")
                    or data.get("property_value")
                    or data.get("estimatedValue")
                    or data.get("estimated_value")
                    or 0.0
                )
            except Exception:
                prop_val = 0.0
        if prop_val <= 0 and p.target_amount:
            prop_val = float(p.target_amount or 0.0)
        total_real_estate += prop_val

    # Liabilities from Loan model
    loans = db.query(Loan).filter(Loan.user_id == user_id).all()
    total_loans = 0.0
    for loan in loans:
        try:
            live = LoanService.calculate_live_status(
                principal=float(loan.principal_amount or 0.0),
                annual_rate_pct=float(loan.interest_rate or 0.0),
                duration_months=int(loan.duration_months or 0),
                insurance_rate_pct=float(loan.insurance_rate or 0.0),
                start_date_str=loan.start_date or "",
            )
            total_loans += float(live.get("remaining_balance", 0.0))
        except Exception:
            total_loans += float(loan.principal_amount or 0.0)

    net_worth = total_banking + total_stocks + total_crypto + total_real_estate - total_loans

    return {
        "total_banking": round(total_banking, 2),
        "total_stocks": round(total_stocks, 2),
        "total_crypto": round(total_crypto, 2),
        "total_real_estate": round(total_real_estate, 2),
        "total_loans": round(total_loans, 2),
        "net_worth": round(net_worth, 2),
    }


def serialize_snapshot(snap: NetWorthSnapshot) -> Dict[str, Any]:
    return {
        "id": snap.id,
        "taken_at": snap.taken_at.isoformat() if snap.taken_at else None,
        "date": snap.taken_at.strftime("%Y-%m-%d") if snap.taken_at else None,
        "total_banking": round(float(snap.total_banking or 0.0), 2),
        "total_stocks": round(float(snap.total_stocks or 0.0), 2),
        "total_crypto": round(float(snap.total_crypto or 0.0), 2),
        "total_real_estate": round(float(snap.total_real_estate or 0.0), 2),
        "total_loans": round(float(snap.total_loans or 0.0), 2),
        "net_worth": round(float(snap.net_worth or 0.0), 2),
    }


def create_snapshot(
    db: Session,
    user_id: str,
    deduplicate_today: bool = False,
    now: Optional[datetime] = None,
) -> NetWorthSnapshot:
    """Capture a net worth snapshot for the user. Updates today's entry when deduplicate_today is True."""
    ts = now or datetime.utcnow()
    totals = compute_user_net_worth(db, user_id)

    if deduplicate_today:
        day_start = datetime(ts.year, ts.month, ts.day, 0, 0, 0)
        day_end = day_start + timedelta(days=1)
        existing = (
            db.query(NetWorthSnapshot)
            .filter(
                NetWorthSnapshot.user_id == user_id,
                NetWorthSnapshot.taken_at >= day_start,
                NetWorthSnapshot.taken_at < day_end,
            )
            .order_by(NetWorthSnapshot.taken_at.desc())
            .first()
        )
        if existing:
            existing.taken_at = ts
            existing.total_banking = totals["total_banking"]
            existing.total_stocks = totals["total_stocks"]
            existing.total_crypto = totals["total_crypto"]
            existing.total_real_estate = totals["total_real_estate"]
            existing.total_loans = totals["total_loans"]
            existing.net_worth = totals["net_worth"]
            db.commit()
            db.refresh(existing)
            return existing

    snap = NetWorthSnapshot(
        user_id=user_id,
        taken_at=ts,
        total_banking=totals["total_banking"],
        total_stocks=totals["total_stocks"],
        total_crypto=totals["total_crypto"],
        total_real_estate=totals["total_real_estate"],
        total_loans=totals["total_loans"],
        net_worth=totals["net_worth"],
    )
    db.add(snap)
    db.commit()
    db.refresh(snap)
    return snap


def get_snapshot_history(
    db: Session,
    user_id: str,
    range_key: str = "ALL",
) -> List[Dict[str, Any]]:
    """Return chronological net worth snapshots for the requested period."""
    key = (range_key or "ALL").upper()
    days = RANGE_DAYS.get(key, None)

    query = db.query(NetWorthSnapshot).filter(NetWorthSnapshot.user_id == user_id)
    if days is not None:
        cutoff = datetime.utcnow() - timedelta(days=days)
        query = query.filter(NetWorthSnapshot.taken_at >= cutoff)

    rows = query.order_by(NetWorthSnapshot.taken_at.asc()).all()
    return [serialize_snapshot(r) for r in rows]
