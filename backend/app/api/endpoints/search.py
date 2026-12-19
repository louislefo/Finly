from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.account import Account
from app.models.investment import InvestmentHolding
from app.models.loan import Loan
from app.models.project import Project
from app.models.transaction import Transaction
from app.models.user import User

router = APIRouter()


@router.get("")
def global_search(
    q: str = Query("", description="Search query (minimum 2 characters)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Unified multi-entity search scoped to the authenticated user."""
    query_str = (q or "").strip()
    if len(query_str) < 2:
        return {
            "query": query_str,
            "accounts": [],
            "transactions": [],
            "investments": [],
            "projects": [],
            "loans": [],
        }

    needle = f"%{query_str}%"

    accounts = (
        db.query(Account)
        .filter(
            Account.user_id == current_user.id,
            or_(
                Account.name.ilike(needle),
                Account.bank_name.ilike(needle),
                Account.iban.ilike(needle),
                Account.account_type.ilike(needle),
            ),
        )
        .limit(6)
        .all()
    )

    transactions = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == current_user.id,
            or_(
                Transaction.raw_label.ilike(needle),
                Transaction.merchant_name.ilike(needle),
                Transaction.category.ilike(needle),
                Transaction.subcategory.ilike(needle),
                Transaction.tags.ilike(needle),
            ),
        )
        .order_by(Transaction.booking_date.desc())
        .limit(10)
        .all()
    )

    investments = (
        db.query(InvestmentHolding)
        .filter(
            InvestmentHolding.user_id == current_user.id,
            or_(
                InvestmentHolding.symbol.ilike(needle),
                InvestmentHolding.name.ilike(needle),
                InvestmentHolding.sector.ilike(needle),
            ),
        )
        .limit(6)
        .all()
    )

    projects = (
        db.query(Project)
        .filter(
            Project.user_id == current_user.id,
            or_(
                Project.name.ilike(needle),
                Project.description.ilike(needle),
                Project.category.ilike(needle),
            ),
        )
        .limit(5)
        .all()
    )

    loans = (
        db.query(Loan)
        .filter(
            Loan.user_id == current_user.id,
            or_(
                Loan.name.ilike(needle),
                Loan.lender_name.ilike(needle),
                Loan.loan_type.ilike(needle),
            ),
        )
        .limit(5)
        .all()
    )

    return {
        "query": query_str,
        "accounts": [
            {
                "id": a.id,
                "name": a.name,
                "bank_name": a.bank_name,
                "account_type": a.account_type,
                "balance": float(a.balance or 0.0),
                "currency": a.currency or "EUR",
            }
            for a in accounts
        ],
        "transactions": [
            {
                "id": tx.id,
                "account_id": tx.account_id,
                "booking_date": tx.booking_date,
                "merchant_name": tx.merchant_name,
                "raw_label": tx.raw_label,
                "category": tx.category,
                "amount": float(tx.amount or 0.0),
                "currency": tx.currency or "EUR",
            }
            for tx in transactions
        ],
        "investments": [
            {
                "id": inv.id,
                "symbol": inv.symbol,
                "name": inv.name,
                "asset_type": inv.asset_type,
                "quantity": float(inv.quantity or 0.0),
                "current_price": float(inv.current_price or 0.0),
                "authoritative_value_eur": getattr(inv, "authoritative_value_eur", None),
                "currency": inv.currency or "EUR",
            }
            for inv in investments
        ],
        "projects": [
            {
                "id": p.id,
                "name": p.name,
                "project_type": p.project_type,
                "current_amount": float(p.current_amount or 0.0),
                "target_amount": float(p.target_amount or 0.0),
                "status": p.status,
            }
            for p in projects
        ],
        "loans": [
            {
                "id": l.id,
                "name": l.name,
                "lender_name": l.lender_name,
                "loan_type": l.loan_type,
                "principal_amount": float(l.principal_amount or 0.0),
            }
            for l in loans
        ],
    }
