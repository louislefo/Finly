"""
Finly MCP Service Layer
Provides user-scoped read, filter, sort, and write database operations for MCP endpoints.
"""

import uuid
from datetime import datetime
from typing import Dict, Any, List, Optional
from collections import defaultdict
from sqlalchemy.orm import Session
from sqlalchemy import func, or_, asc, desc

from app.models.account import Account
from app.models.transaction import Transaction
from app.models.budget import Budget
from app.models.investment import InvestmentHolding
from app.models.loan import Loan
from app.models.project import Project
from app.models.category import Category
from app.models.categorization_rule import CategorizationRule
from app.models.bank_connection import BankConnection


def _mask_iban(iban: Optional[str]) -> Optional[str]:
    if not iban:
        return None
    clean = iban.replace(" ", "")
    if len(clean) <= 8:
        return clean
    return f"{clean[:4]}****{clean[-4:]}"


def _sort_direction(sort_order: Optional[str]):
    return asc if (sort_order or "desc").lower() == "asc" else desc


def _estimate_loan_monthly_payment(principal: float, annual_rate_pct: float, duration_months: int, insurance_rate_pct: float = 0.0) -> float:
    if duration_months <= 0 or principal <= 0:
        return 0.0
    monthly_rate = (annual_rate_pct / 100.0) / 12.0
    if monthly_rate == 0:
        base = principal / duration_months
    else:
        base = principal * (monthly_rate * (1 + monthly_rate) ** duration_months) / (((1 + monthly_rate) ** duration_months) - 1)
    insurance = (principal * (insurance_rate_pct / 100.0)) / 12.0
    return round(base + insurance, 2)


# =============================================================================
# READ / FILTER / SORT OPERATIONS
# =============================================================================


def get_net_worth_data(db: Session, user_id: Optional[str] = None) -> Dict[str, Any]:
    """Computes aggregated wealth breakdown by asset type."""
    account_query = db.query(Account)
    if user_id:
        account_query = account_query.filter(Account.user_id == user_id)
    accounts = account_query.all()

    holding_query = db.query(InvestmentHolding)
    if user_id:
        holding_query = holding_query.filter(InvestmentHolding.user_id == user_id)
    holdings = holding_query.all()

    loan_query = db.query(Loan)
    if user_id:
        loan_query = loan_query.filter(Loan.user_id == user_id)
    loans = loan_query.all()

    breakdown = {
        "checking": 0.0,
        "savings": 0.0,
        "life_insurance": 0.0,
        "brokerage_pea": 0.0,
        "crypto": 0.0,
        "other": 0.0,
    }

    accounts_list = []
    for acc in accounts:
        balance = float(acc.balance or 0.0)
        acc_type = (acc.account_type or "").lower()
        acc_name = (acc.name or "").lower()

        is_savings = any(k in acc_type or k in acc_name for k in ["livret", "epargne", "épargne", "ldd", "lep", "csl", "savings"])
        is_life_ins = any(k in acc_type or k in acc_name for k in ["assurance", "assurance-vie", "assurance vie", "av", "per", "capitalisation"])
        is_brokerage = any(k in acc_type or k in acc_name for k in ["pea", "titre", "titres", "bourse", "cto", "brokerage"])
        is_crypto = any(k in acc_type or k in acc_name for k in ["crypto", "binance", "kraken", "coinbase"])

        if is_crypto:
            breakdown["crypto"] += balance
            category = "Crypto"
        elif is_life_ins:
            breakdown["life_insurance"] += balance
            category = "Life Insurance"
        elif is_brokerage:
            breakdown["brokerage_pea"] += balance
            category = "Brokerage & PEA"
        elif is_savings:
            breakdown["savings"] += balance
            category = "Savings"
        else:
            breakdown["checking"] += balance
            category = "Checking"

        accounts_list.append({
            "id": acc.id,
            "name": acc.name,
            "bank_name": acc.bank_name,
            "type": acc.account_type,
            "category": category,
            "balance": round(balance, 2),
            "currency": acc.currency or "EUR",
            "iban": _mask_iban(acc.iban),
        })

    holdings_list = []
    total_investments_val = 0.0
    for h in holdings:
        qty = float(h.quantity or 0.0)
        price = float(h.current_price if h.current_price is not None and h.current_price > 0 else (h.buy_price or 0.0))
        val = round(qty * price, 2)
        total_investments_val += val

        asset_t = (h.asset_type or "stock").lower()
        if asset_t == "crypto":
            breakdown["crypto"] += val
        else:
            breakdown["brokerage_pea"] += val

        holdings_list.append({
            "id": h.id,
            "symbol": h.symbol,
            "name": h.name,
            "asset_type": h.asset_type,
            "quantity": qty,
            "current_price": price,
            "total_value": val,
            "pru": float(h.buy_price or 0.0),
            "currency": h.currency or "EUR",
        })

    total_liabilities = round(sum(float(l.principal_amount or 0.0) for l in loans), 2)
    total_bank_balance = sum(acc["balance"] for acc in accounts_list)
    gross_assets = round(total_bank_balance + total_investments_val, 2)
    total_net_worth = round(gross_assets - total_liabilities, 2)

    return {
        "total_net_worth": total_net_worth,
        "gross_assets": gross_assets,
        "total_liabilities": total_liabilities,
        "currency": "EUR",
        "breakdown": {k: round(v, 2) for k, v in breakdown.items()},
        "accounts_count": len(accounts_list),
        "holdings_count": len(holdings_list),
        "loans_count": len(loans),
        "accounts": accounts_list,
        "holdings": holdings_list,
        "as_of": datetime.utcnow().isoformat(),
    }


def get_financial_overview_data(db: Session, user_id: Optional[str] = None, month: Optional[str] = None) -> Dict[str, Any]:
    """High-level financial summary: net worth, assets, liabilities, current month income/expenses and savings rate."""
    if not month:
        month = datetime.utcnow().strftime("%Y-%m")

    nw = get_net_worth_data(db, user_id=user_id)

    tx_query = db.query(Transaction).filter(Transaction.booking_date.like(f"{month}%"))
    if user_id:
        tx_query = tx_query.filter(Transaction.user_id == user_id)
    month_txs = tx_query.all()

    monthly_income = round(sum(float(t.amount) for t in month_txs if float(t.amount or 0) > 0), 2)
    monthly_expenses = round(
        sum(abs(float(t.amount)) for t in month_txs if float(t.amount or 0) < 0 and not t.is_excluded_from_budget),
        2,
    )
    net_savings = round(monthly_income - monthly_expenses, 2)
    savings_rate = round((net_savings / monthly_income * 100.0), 1) if monthly_income > 0 else 0.0

    return {
        "month": month,
        "total_net_worth": nw["total_net_worth"],
        "gross_assets": nw["gross_assets"],
        "total_liabilities": nw["total_liabilities"],
        "breakdown": nw["breakdown"],
        "monthly_income": monthly_income,
        "monthly_expenses": monthly_expenses,
        "monthly_net_savings": net_savings,
        "savings_rate_percent": savings_rate,
        "accounts_count": nw["accounts_count"],
        "holdings_count": nw["holdings_count"],
        "loans_count": nw["loans_count"],
        "currency": "EUR",
        "as_of": datetime.utcnow().isoformat(),
    }


def list_accounts_data(
    db: Session,
    user_id: Optional[str] = None,
    bank_name: Optional[str] = None,
    account_type: Optional[str] = None,
    search: Optional[str] = None,
    sort_by: str = "balance",
    sort_order: str = "desc",
) -> Dict[str, Any]:
    """Lists user accounts with optional filtering and sorting."""
    q = db.query(Account)
    if user_id:
        q = q.filter(Account.user_id == user_id)
    if bank_name:
        q = q.filter(Account.bank_name.ilike(f"%{bank_name.strip()}%"))
    if account_type:
        q = q.filter(Account.account_type.ilike(f"%{account_type.strip()}%"))
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(or_(Account.name.ilike(term), Account.bank_name.ilike(term), Account.account_type.ilike(term)))

    sort_map = {
        "balance": Account.balance,
        "name": Account.name,
        "bank_name": Account.bank_name,
        "updated_at": Account.updated_at,
        "created_at": Account.created_at,
    }
    order_col = sort_map.get((sort_by or "balance").lower(), Account.balance)
    accounts = q.order_by(_sort_direction(sort_order)(order_col)).all()

    items = [
        {
            "id": a.id,
            "name": a.name,
            "bank_name": a.bank_name,
            "account_type": a.account_type,
            "balance": round(float(a.balance or 0.0), 2),
            "currency": a.currency or "EUR",
            "iban": _mask_iban(a.iban),
            "updated_at": a.updated_at.isoformat() if a.updated_at else None,
        }
        for a in accounts
    ]
    return {
        "count": len(items),
        "total_balance": round(sum(i["balance"] for i in items), 2),
        "accounts": items,
    }


def get_budget_status_data(
    db: Session,
    user_id: Optional[str] = None,
    month: Optional[str] = None,
    sort_by: str = "percentage_used",
    sort_order: str = "desc",
) -> Dict[str, Any]:
    """Computes active budget limits and real-time consumption rates with sorting."""
    if not month:
        month = datetime.utcnow().strftime("%Y-%m")

    budget_query = db.query(Budget)
    if user_id:
        budget_query = budget_query.filter(Budget.user_id == user_id)
    budgets = budget_query.all()

    tx_query = db.query(Transaction).filter(
        Transaction.booking_date.like(f"{month}%"),
        Transaction.amount < 0,
        Transaction.is_excluded_from_budget == False,
    )
    if user_id:
        tx_query = tx_query.filter(Transaction.user_id == user_id)
    transactions = tx_query.all()

    spent_by_category = defaultdict(float)
    for tx in transactions:
        cat = tx.category or "Divers"
        spent_by_category[cat] += abs(float(tx.amount or 0.0))

    budget_items = []
    total_limit = 0.0
    total_spent = 0.0

    for b in budgets:
        limit = float(b.monthly_limit or 0.0)
        spent = round(spent_by_category.get(b.category, 0.0), 2)
        remaining = round(limit - spent, 2)
        pct = round((spent / limit * 100) if limit > 0 else 0.0, 1)

        total_limit += limit
        total_spent += spent

        budget_items.append({
            "id": b.id,
            "category": b.category,
            "monthly_limit": limit,
            "spent": spent,
            "remaining": remaining,
            "percentage_used": pct,
            "is_over_budget": spent > limit,
        })

    valid_sort_keys = {"percentage_used", "spent", "remaining", "monthly_limit", "category"}
    sort_key = sort_by if sort_by in valid_sort_keys else "percentage_used"
    reverse = (sort_order or "desc").lower() != "asc"
    budget_items.sort(key=lambda item: item[sort_key], reverse=reverse)

    budgeted_categories = {b.category for b in budgets}
    unbudgeted_items = []
    for cat, spent_amount in spent_by_category.items():
        if cat not in budgeted_categories:
            spent_val = round(spent_amount, 2)
            total_spent += spent_val
            unbudgeted_items.append({
                "category": cat,
                "monthly_limit": 0.0,
                "spent": spent_val,
                "remaining": -spent_val,
                "percentage_used": 100.0 if spent_val > 0 else 0.0,
                "is_over_budget": spent_val > 0,
            })
    unbudgeted_items.sort(key=lambda item: item["spent"], reverse=True)

    total_limit = round(total_limit, 2)
    total_spent = round(total_spent, 2)
    total_remaining = round(total_limit - total_spent, 2)
    overall_pct = round((total_spent / total_limit * 100) if total_limit > 0 else 0.0, 1)

    return {
        "month": month,
        "total_budget_limit": total_limit,
        "total_spent": total_spent,
        "total_remaining": total_remaining,
        "overall_percentage_used": overall_pct,
        "is_overall_over_budget": total_spent > total_limit if total_limit > 0 else False,
        "budgets": budget_items,
        "unbudgeted_spending": unbudgeted_items,
        "as_of": datetime.utcnow().isoformat(),
    }


def search_transactions_data(
    db: Session,
    query: Optional[str] = None,
    category: Optional[str] = None,
    subcategory: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    min_amount: Optional[float] = None,
    max_amount: Optional[float] = None,
    account_id: Optional[str] = None,
    status: Optional[str] = None,
    tx_type: Optional[str] = None,
    tag: Optional[str] = None,
    is_excluded_from_budget: Optional[bool] = None,
    sort_by: str = "booking_date",
    sort_order: str = "desc",
    limit: int = 50,
    offset: int = 0,
    user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Searches, filters, and sorts transactions with pagination."""
    limit = min(max(1, int(limit)), 200)
    offset = max(0, int(offset))

    filters = []

    if user_id:
        filters.append(Transaction.user_id == user_id)
    if account_id:
        filters.append(Transaction.account_id == account_id)
    if query:
        q_term = f"%{query.strip()}%"
        filters.append(
            or_(
                Transaction.raw_label.ilike(q_term),
                Transaction.merchant_name.ilike(q_term),
                Transaction.tags.ilike(q_term),
            )
        )
    if category:
        cat_term = f"%{category.strip()}%"
        filters.append(or_(Transaction.category.ilike(cat_term), Transaction.subcategory.ilike(cat_term)))
    if subcategory:
        filters.append(Transaction.subcategory.ilike(f"%{subcategory.strip()}%"))
    if start_date:
        filters.append(Transaction.booking_date >= start_date.strip())
    if end_date:
        filters.append(Transaction.booking_date <= end_date.strip())
    if min_amount is not None:
        filters.append(Transaction.amount >= float(min_amount))
    if max_amount is not None:
        filters.append(Transaction.amount <= float(max_amount))
    if status:
        filters.append(Transaction.status == status.strip())
    if tx_type == "expense":
        filters.append(Transaction.amount < 0)
    elif tx_type == "income":
        filters.append(Transaction.amount > 0)
    if tag:
        filters.append(Transaction.tags.ilike(f"%{tag.strip()}%"))
    if is_excluded_from_budget is not None:
        filters.append(Transaction.is_excluded_from_budget == bool(is_excluded_from_budget))

    total_count = db.query(func.count(Transaction.id)).filter(*filters).scalar() or 0

    sort_map = {
        "booking_date": Transaction.booking_date,
        "amount": Transaction.amount,
        "merchant_name": Transaction.merchant_name,
        "category": Transaction.category,
        "created_at": Transaction.created_at,
    }
    order_col = sort_map.get((sort_by or "booking_date").lower(), Transaction.booking_date)
    direction = _sort_direction(sort_order)

    tx_rows = (
        db.query(Transaction)
        .filter(*filters)
        .order_by(direction(order_col), Transaction.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    transactions_list = [
        {
            "id": tx.id,
            "account_id": tx.account_id,
            "booking_date": tx.booking_date,
            "amount": round(float(tx.amount), 2),
            "currency": tx.currency or "EUR",
            "raw_label": tx.raw_label,
            "merchant_name": tx.merchant_name,
            "category": tx.category or "Divers",
            "subcategory": tx.subcategory,
            "status": tx.status or "confirmed",
            "is_user_classified": bool(tx.is_user_classified),
            "is_excluded_from_budget": bool(tx.is_excluded_from_budget),
            "project_id": tx.project_id,
            "tags": [t.strip() for t in tx.tags.split(",") if t.strip()] if tx.tags else [],
        }
        for tx in tx_rows
    ]

    return {
        "total_count": total_count,
        "returned_count": len(transactions_list),
        "limit": limit,
        "offset": offset,
        "sort_by": sort_by,
        "sort_order": sort_order,
        "transactions": transactions_list,
    }


def get_cashflow_forecast_data(
    db: Session,
    months_ahead: int = 3,
    user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Computes upcoming cashflow forecast based on recurring debits and historical trends."""
    months_ahead = min(max(1, int(months_ahead)), 12)

    acc_query = db.query(Account)
    if user_id:
        acc_query = acc_query.filter(Account.user_id == user_id)
    accounts = acc_query.all()
    current_liquid_balance = sum(float(a.balance or 0.0) for a in accounts)

    tx_query = db.query(Transaction)
    if user_id:
        tx_query = tx_query.filter(Transaction.user_id == user_id)
    transactions = tx_query.all()

    monthly_inflows = defaultdict(float)
    monthly_outflows = defaultdict(float)
    merchant_occurrences = defaultdict(list)

    for tx in transactions:
        b_date = tx.booking_date or ""
        if len(b_date) >= 7:
            m_key = b_date[:7]
            amt = float(tx.amount or 0.0)
            if amt > 0:
                monthly_inflows[m_key] += amt
            else:
                monthly_outflows[m_key] += abs(amt)

            if tx.merchant_name or tx.raw_label:
                m_label = tx.merchant_name or tx.raw_label
                merchant_occurrences[m_label].append(amt)

    recent_months = sorted(set(list(monthly_inflows.keys()) + list(monthly_outflows.keys())))[-3:]
    if recent_months:
        avg_monthly_inflow = sum(monthly_inflows[m] for m in recent_months) / len(recent_months)
        avg_monthly_outflow = sum(monthly_outflows[m] for m in recent_months) / len(recent_months)
    else:
        avg_monthly_inflow = 0.0
        avg_monthly_outflow = 0.0

    recurring_expenses = []
    recurring_monthly_sum = 0.0

    for m_label, amounts in merchant_occurrences.items():
        neg_amounts = [a for a in amounts if a < 0]
        if len(neg_amounts) >= 2:
            avg_amt = abs(sum(neg_amounts) / len(neg_amounts))
            recurring_expenses.append({
                "merchant": m_label,
                "estimated_monthly_amount": round(avg_amt, 2),
                "occurrences_count": len(neg_amounts),
            })
            recurring_monthly_sum += avg_amt

    now = datetime.utcnow()
    curr_year = now.year
    curr_month = now.month

    projections = []
    running_balance = current_liquid_balance

    for i in range(1, months_ahead + 1):
        target_month_num = curr_month + i
        target_year = curr_year + (target_month_num - 1) // 12
        target_month = ((target_month_num - 1) % 12) + 1
        month_str = f"{target_year:04d}-{target_month:02d}"

        expected_inflow = round(avg_monthly_inflow, 2)
        expected_outflow = round(avg_monthly_outflow, 2)
        net_cashflow = round(expected_inflow - expected_outflow, 2)
        running_balance = round(running_balance + net_cashflow, 2)

        projections.append({
            "month": month_str,
            "projected_inflow": expected_inflow,
            "projected_outflow": expected_outflow,
            "projected_net_cashflow": net_cashflow,
            "projected_end_balance": running_balance,
            "is_positive": net_cashflow >= 0,
        })

    return {
        "current_liquid_balance": round(current_liquid_balance, 2),
        "historical_avg_monthly_inflow": round(avg_monthly_inflow, 2),
        "historical_avg_monthly_outflow": round(avg_monthly_outflow, 2),
        "estimated_fixed_recurring_burn": round(recurring_monthly_sum, 2),
        "months_ahead": months_ahead,
        "projections": projections,
        "top_recurring_merchants": sorted(recurring_expenses, key=lambda x: x["estimated_monthly_amount"], reverse=True)[:10],
        "as_of": datetime.utcnow().isoformat(),
    }


def list_investments_data(
    db: Session,
    user_id: Optional[str] = None,
    asset_type: Optional[str] = None,
    sector: Optional[str] = None,
    search: Optional[str] = None,
    sort_by: str = "total_value",
    sort_order: str = "desc",
) -> Dict[str, Any]:
    """Lists investment holdings with filtering and sorting."""
    q = db.query(InvestmentHolding)
    if user_id:
        q = q.filter(InvestmentHolding.user_id == user_id)
    if asset_type:
        q = q.filter(InvestmentHolding.asset_type.ilike(asset_type.strip()))
    if sector:
        q = q.filter(InvestmentHolding.sector.ilike(f"%{sector.strip()}%"))
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(or_(InvestmentHolding.symbol.ilike(term), InvestmentHolding.name.ilike(term)))

    holdings = q.all()
    items = []
    for h in holdings:
        qty = float(h.quantity or 0.0)
        buy_p = float(h.buy_price or 0.0)
        curr_p = float(h.current_price if h.current_price and h.current_price > 0 else buy_p)
        total_val = round(qty * curr_p, 2)
        cost_basis = round(qty * buy_p, 2)
        gain_loss = round(total_val - cost_basis, 2)
        gain_loss_pct = round((gain_loss / cost_basis * 100.0), 2) if cost_basis > 0 else 0.0
        items.append({
            "id": h.id,
            "symbol": h.symbol,
            "name": h.name,
            "asset_type": h.asset_type,
            "quantity": qty,
            "buy_price": buy_p,
            "current_price": curr_p,
            "total_value": total_val,
            "gain_loss": gain_loss,
            "gain_loss_percent": gain_loss_pct,
            "currency": h.currency or "EUR",
            "sector": h.sector,
            "notes": h.notes,
        })

    valid_sort = {"total_value", "gain_loss", "gain_loss_percent", "symbol", "quantity", "name"}
    key = sort_by if sort_by in valid_sort else "total_value"
    items.sort(key=lambda x: x[key] or 0, reverse=(sort_order or "desc").lower() != "asc")

    return {
        "count": len(items),
        "total_portfolio_value": round(sum(i["total_value"] for i in items), 2),
        "total_gain_loss": round(sum(i["gain_loss"] for i in items), 2),
        "holdings": items,
    }


def list_loans_data(
    db: Session,
    user_id: Optional[str] = None,
    loan_type: Optional[str] = None,
    sort_by: str = "principal_amount",
    sort_order: str = "desc",
) -> Dict[str, Any]:
    """Lists loans and liabilities with filtering and sorting."""
    q = db.query(Loan)
    if user_id:
        q = q.filter(Loan.user_id == user_id)
    if loan_type:
        q = q.filter(Loan.loan_type.ilike(loan_type.strip()))

    sort_map = {
        "principal_amount": Loan.principal_amount,
        "interest_rate": Loan.interest_rate,
        "duration_months": Loan.duration_months,
        "start_date": Loan.start_date,
        "name": Loan.name,
    }
    col = sort_map.get((sort_by or "principal_amount").lower(), Loan.principal_amount)
    loans = q.order_by(_sort_direction(sort_order)(col)).all()

    items = []
    for l in loans:
        monthly = l.monthly_payment if l.monthly_payment is not None else _estimate_loan_monthly_payment(
            float(l.principal_amount or 0.0),
            float(l.interest_rate or 0.0),
            int(l.duration_months or 0),
            float(l.insurance_rate or 0.0),
        )
        items.append({
            "id": l.id,
            "name": l.name,
            "loan_type": l.loan_type,
            "lender_name": l.lender_name,
            "principal_amount": round(float(l.principal_amount or 0.0), 2),
            "interest_rate": float(l.interest_rate or 0.0),
            "insurance_rate": float(l.insurance_rate or 0.0),
            "duration_months": int(l.duration_months or 0),
            "start_date": l.start_date,
            "monthly_payment": round(float(monthly), 2),
            "rate_type": l.rate_type,
            "notes": l.notes,
        })

    return {
        "count": len(items),
        "total_principal": round(sum(i["principal_amount"] for i in items), 2),
        "total_monthly_payments": round(sum(i["monthly_payment"] for i in items), 2),
        "loans": items,
    }


def list_projects_data(
    db: Session,
    user_id: Optional[str] = None,
    status: Optional[str] = None,
    project_type: Optional[str] = None,
    sort_by: str = "deadline",
    sort_order: str = "asc",
) -> Dict[str, Any]:
    """Lists savings and real-estate projects with filtering and sorting."""
    q = db.query(Project)
    if user_id:
        q = q.filter(Project.user_id == user_id)
    if status:
        q = q.filter(Project.status == status.strip())
    if project_type:
        q = q.filter(Project.project_type == project_type.strip())

    projects = q.all()
    items = []
    for p in projects:
        target = float(p.target_amount or 0.0)
        current = float(p.current_amount or 0.0)
        progress = round((current / target * 100.0), 1) if target > 0 else 0.0
        items.append({
            "id": p.id,
            "name": p.name,
            "description": p.description,
            "project_type": p.project_type,
            "target_amount": round(target, 2),
            "current_amount": round(current, 2),
            "progress_percent": progress,
            "monthly_contribution": round(float(p.monthly_contribution or 0.0), 2),
            "deadline": p.deadline,
            "category": p.category,
            "status": p.status,
            "linked_account_id": p.linked_account_id,
        })

    valid_sort = {"deadline", "target_amount", "current_amount", "progress_percent", "name"}
    key = sort_by if sort_by in valid_sort else "deadline"
    items.sort(key=lambda x: x[key] or "", reverse=(sort_order or "asc").lower() != "asc")

    return {
        "count": len(items),
        "projects": items,
    }


def list_categories_data(db: Session, user_id: Optional[str] = None) -> Dict[str, Any]:
    """Lists all user categories and subcategories."""
    q = db.query(Category)
    if user_id:
        q = q.filter(or_(Category.user_id == user_id, Category.user_id.is_(None)))
    rows = q.order_by(Category.name.asc()).all()
    items = [
        {
            "id": c.id,
            "name": c.name,
            "parent_id": c.parent_id,
            "parent_name": c.parent_name,
            "icon": c.icon,
            "color": c.color,
        }
        for c in rows
    ]
    return {"count": len(items), "categories": items}


def list_rules_data(
    db: Session,
    user_id: Optional[str] = None,
    is_active: Optional[bool] = None,
) -> Dict[str, Any]:
    """Lists automatic categorization rules sorted by priority."""
    q = db.query(CategorizationRule)
    if user_id:
        q = q.filter(CategorizationRule.user_id == user_id)
    if is_active is not None:
        q = q.filter(CategorizationRule.is_active == bool(is_active))
    rows = q.order_by(CategorizationRule.priority.desc(), CategorizationRule.created_at.desc()).all()
    items = [
        {
            "id": r.id,
            "name": r.name,
            "is_active": bool(r.is_active),
            "priority": int(r.priority or 0),
            "pattern": r.pattern,
            "match_type": r.match_type,
            "apply_to_field": r.apply_to_field,
            "account_id": r.account_id,
            "amount_type": r.amount_type,
            "min_amount": r.min_amount,
            "max_amount": r.max_amount,
            "category": r.category,
            "subcategory": r.subcategory,
            "tags": r.tags,
            "is_excluded_from_budget": bool(r.is_excluded_from_budget),
        }
        for r in rows
    ]
    return {"count": len(items), "rules": items}


def get_bank_sync_health_data(db: Session, user_id: Optional[str] = None) -> Dict[str, Any]:
    """Returns connection status and sync timestamps for connected banking modules."""
    q = db.query(BankConnection)
    if user_id:
        q = q.filter(BankConnection.user_id == user_id)
    rows = q.order_by(BankConnection.bank_name.asc()).all()
    items = [
        {
            "id": c.id,
            "bank_name": c.bank_name,
            "module_name": c.module_name,
            "status": c.status,
            "last_synced_at": c.last_synced_at.isoformat() if c.last_synced_at else None,
            "created_at": c.created_at.isoformat() if c.created_at else None,
        }
        for c in rows
    ]
    return {"count": len(items), "connections": items}


# =============================================================================
# WRITE OPERATIONS (strictly scoped to user_id)
# =============================================================================


def create_transaction_data(
    db: Session,
    user_id: str,
    account_id: str,
    amount: float,
    raw_label: str,
    booking_date: Optional[str] = None,
    merchant_name: Optional[str] = None,
    category: str = "Divers",
    subcategory: Optional[str] = None,
    tags: Optional[List[str]] = None,
    is_excluded_from_budget: bool = False,
    project_id: Optional[str] = None,
    status: str = "confirmed",
    update_account_balance: bool = True,
) -> Dict[str, Any]:
    """Creates a manual transaction for the user."""
    account = db.query(Account).filter(Account.id == account_id, Account.user_id == user_id).first()
    if not account:
        raise ValueError(f"Account '{account_id}' not found for current user.")

    tx_id = f"tx_{uuid.uuid4().hex[:12]}"
    b_date = (booking_date or datetime.utcnow().strftime("%Y-%m-%d")).strip()
    tags_str = ",".join(t.strip() for t in tags if t.strip()) if isinstance(tags, list) else (tags or None)

    tx = Transaction(
        id=tx_id,
        user_id=user_id,
        bank_tx_id=f"manual_{uuid.uuid4().hex[:16]}",
        account_id=account_id,
        booking_date=b_date,
        value_date=b_date,
        amount=float(amount),
        currency=account.currency or "EUR",
        raw_label=raw_label.strip(),
        merchant_name=(merchant_name or raw_label).strip(),
        category=category or "Divers",
        subcategory=subcategory,
        is_user_classified=True,
        is_excluded_from_budget=bool(is_excluded_from_budget),
        project_id=project_id,
        status=status or "confirmed",
        tags=tags_str,
    )
    db.add(tx)
    if update_account_balance:
        account.balance = round(float(account.balance or 0.0) + float(amount), 2)
    db.commit()
    db.refresh(tx)

    return {
        "created": True,
        "transaction": {
            "id": tx.id,
            "account_id": tx.account_id,
            "booking_date": tx.booking_date,
            "amount": round(float(tx.amount), 2),
            "raw_label": tx.raw_label,
            "merchant_name": tx.merchant_name,
            "category": tx.category,
            "subcategory": tx.subcategory,
            "tags": [t.strip() for t in tx.tags.split(",") if t.strip()] if tx.tags else [],
        },
        "new_account_balance": round(float(account.balance or 0.0), 2),
    }


def update_transaction_data(
    db: Session,
    user_id: str,
    transaction_id: str,
    category: Optional[str] = None,
    subcategory: Optional[str] = None,
    merchant_name: Optional[str] = None,
    tags: Optional[List[str]] = None,
    is_excluded_from_budget: Optional[bool] = None,
    project_id: Optional[str] = None,
    status: Optional[str] = None,
    amount: Optional[float] = None,
    booking_date: Optional[str] = None,
) -> Dict[str, Any]:
    """Updates fields on an existing transaction belonging to the user."""
    tx = db.query(Transaction).filter(Transaction.id == transaction_id, Transaction.user_id == user_id).first()
    if not tx:
        raise ValueError(f"Transaction '{transaction_id}' not found.")

    if category is not None:
        tx.category = category.strip()
        tx.is_user_classified = True
    if subcategory is not None:
        tx.subcategory = subcategory.strip() or None
    if merchant_name is not None:
        tx.merchant_name = merchant_name.strip()
    if tags is not None:
        tx.tags = ",".join(t.strip() for t in tags if t.strip()) if isinstance(tags, list) else str(tags)
    if is_excluded_from_budget is not None:
        tx.is_excluded_from_budget = bool(is_excluded_from_budget)
    if project_id is not None:
        tx.project_id = project_id.strip() or None
    if status is not None:
        tx.status = status.strip()
    if amount is not None:
        tx.amount = float(amount)
    if booking_date is not None:
        tx.booking_date = booking_date.strip()

    db.commit()
    db.refresh(tx)
    return {
        "updated": True,
        "transaction": {
            "id": tx.id,
            "booking_date": tx.booking_date,
            "amount": round(float(tx.amount), 2),
            "merchant_name": tx.merchant_name,
            "category": tx.category,
            "subcategory": tx.subcategory,
            "is_excluded_from_budget": bool(tx.is_excluded_from_budget),
            "project_id": tx.project_id,
            "status": tx.status,
            "tags": [t.strip() for t in tx.tags.split(",") if t.strip()] if tx.tags else [],
        },
    }


def bulk_update_transactions_data(
    db: Session,
    user_id: str,
    transaction_ids: Optional[List[str]] = None,
    query: Optional[str] = None,
    current_category: Optional[str] = None,
    new_category: Optional[str] = None,
    new_subcategory: Optional[str] = None,
    add_tag: Optional[str] = None,
    is_excluded_from_budget: Optional[bool] = None,
) -> Dict[str, Any]:
    """Bulk updates transactions matching explicit IDs or search/category filters."""
    if not transaction_ids and not query and not current_category:
        raise ValueError("Provide at least one selector: transaction_ids, query, or current_category.")

    q = db.query(Transaction).filter(Transaction.user_id == user_id)
    if transaction_ids:
        q = q.filter(Transaction.id.in_(transaction_ids))
    if query:
        term = f"%{query.strip()}%"
        q = q.filter(or_(Transaction.raw_label.ilike(term), Transaction.merchant_name.ilike(term)))
    if current_category:
        q = q.filter(Transaction.category.ilike(current_category.strip()))

    rows = q.all()
    updated_count = 0
    for tx in rows:
        if new_category is not None:
            tx.category = new_category.strip()
            tx.is_user_classified = True
        if new_subcategory is not None:
            tx.subcategory = new_subcategory.strip() or None
        if is_excluded_from_budget is not None:
            tx.is_excluded_from_budget = bool(is_excluded_from_budget)
        if add_tag:
            existing = [t.strip() for t in (tx.tags or "").split(",") if t.strip()]
            if add_tag.strip() not in existing:
                existing.append(add_tag.strip())
                tx.tags = ",".join(existing)
        updated_count += 1

    db.commit()
    return {"updated_count": updated_count}


def delete_transaction_data(db: Session, user_id: str, transaction_id: str) -> Dict[str, Any]:
    """Deletes a transaction belonging to the user."""
    tx = db.query(Transaction).filter(Transaction.id == transaction_id, Transaction.user_id == user_id).first()
    if not tx:
        raise ValueError(f"Transaction '{transaction_id}' not found.")
    db.delete(tx)
    db.commit()
    return {"deleted": True, "transaction_id": transaction_id}


def create_account_data(
    db: Session,
    user_id: str,
    name: str,
    bank_name: str = "Manual",
    account_type: str = "Compte Courant",
    balance: float = 0.0,
    currency: str = "EUR",
    iban: Optional[str] = None,
) -> Dict[str, Any]:
    """Creates a manual bank or investment account."""
    acc_id = f"acc_{uuid.uuid4().hex[:12]}"
    acc = Account(
        id=acc_id,
        user_id=user_id,
        bank_account_id=f"manual_{uuid.uuid4().hex[:12]}",
        name=name.strip(),
        bank_name=bank_name.strip(),
        account_type=account_type.strip(),
        balance=round(float(balance), 2),
        currency=(currency or "EUR").upper(),
        iban=iban,
    )
    db.add(acc)
    db.commit()
    db.refresh(acc)
    return {
        "created": True,
        "account": {
            "id": acc.id,
            "name": acc.name,
            "bank_name": acc.bank_name,
            "account_type": acc.account_type,
            "balance": round(float(acc.balance or 0.0), 2),
            "currency": acc.currency,
        },
    }


def update_account_data(
    db: Session,
    user_id: str,
    account_id: str,
    name: Optional[str] = None,
    balance: Optional[float] = None,
    account_type: Optional[str] = None,
    bank_name: Optional[str] = None,
    iban: Optional[str] = None,
) -> Dict[str, Any]:
    """Updates an existing account belonging to the user."""
    acc = db.query(Account).filter(Account.id == account_id, Account.user_id == user_id).first()
    if not acc:
        raise ValueError(f"Account '{account_id}' not found.")
    if name is not None:
        acc.name = name.strip()
    if balance is not None:
        acc.balance = round(float(balance), 2)
    if account_type is not None:
        acc.account_type = account_type.strip()
    if bank_name is not None:
        acc.bank_name = bank_name.strip()
    if iban is not None:
        acc.iban = iban.strip() or None
    acc.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(acc)
    return {
        "updated": True,
        "account": {
            "id": acc.id,
            "name": acc.name,
            "bank_name": acc.bank_name,
            "account_type": acc.account_type,
            "balance": round(float(acc.balance or 0.0), 2),
            "currency": acc.currency,
        },
    }


def upsert_budget_data(db: Session, user_id: str, category: str, monthly_limit: float) -> Dict[str, Any]:
    """Creates or updates a monthly budget envelope for a category."""
    cat = category.strip()
    existing = db.query(Budget).filter(Budget.user_id == user_id, Budget.category == cat).first()
    if existing:
        existing.monthly_limit = round(float(monthly_limit), 2)
        existing.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(existing)
        return {
            "action": "updated",
            "budget": {"id": existing.id, "category": existing.category, "monthly_limit": existing.monthly_limit},
        }
    budget = Budget(
        id=f"bdg_{uuid.uuid4().hex[:12]}",
        user_id=user_id,
        category=cat,
        monthly_limit=round(float(monthly_limit), 2),
    )
    db.add(budget)
    db.commit()
    db.refresh(budget)
    return {
        "action": "created",
        "budget": {"id": budget.id, "category": budget.category, "monthly_limit": budget.monthly_limit},
    }


def delete_budget_data(
    db: Session,
    user_id: str,
    budget_id: Optional[str] = None,
    category: Optional[str] = None,
) -> Dict[str, Any]:
    """Deletes a budget by ID or category name."""
    if not budget_id and not category:
        raise ValueError("Provide either budget_id or category.")
    q = db.query(Budget).filter(Budget.user_id == user_id)
    if budget_id:
        q = q.filter(Budget.id == budget_id)
    else:
        q = q.filter(Budget.category == category.strip())
    budget = q.first()
    if not budget:
        raise ValueError("Budget not found.")
    deleted_id = budget.id
    db.delete(budget)
    db.commit()
    return {"deleted": True, "budget_id": deleted_id}


def create_category_data(
    db: Session,
    user_id: str,
    name: str,
    parent_name: Optional[str] = None,
    icon: str = "Tag",
    color: str = "#818cf8",
) -> Dict[str, Any]:
    """Creates a custom category or subcategory."""
    parent_id = None
    if parent_name:
        parent = db.query(Category).filter(
            or_(Category.user_id == user_id, Category.user_id.is_(None)),
            Category.name == parent_name.strip(),
        ).first()
        if parent:
            parent_id = parent.id

    cat = Category(
        id=f"cat_{uuid.uuid4().hex[:12]}",
        user_id=user_id,
        name=name.strip(),
        parent_id=parent_id,
        parent_name=parent_name.strip() if parent_name else None,
        icon=icon or "Tag",
        color=color or "#818cf8",
    )
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return {
        "created": True,
        "category": {
            "id": cat.id,
            "name": cat.name,
            "parent_name": cat.parent_name,
            "icon": cat.icon,
            "color": cat.color,
        },
    }


def create_rule_data(
    db: Session,
    user_id: str,
    name: str,
    pattern: str,
    category: str,
    match_type: str = "contains",
    apply_to_field: str = "all",
    amount_type: str = "any",
    min_amount: Optional[float] = None,
    max_amount: Optional[float] = None,
    subcategory: Optional[str] = None,
    tags: Optional[str] = None,
    priority: int = 10,
    is_excluded_from_budget: bool = False,
) -> Dict[str, Any]:
    """Creates an automatic categorization rule."""
    rule = CategorizationRule(
        id=f"rule_{uuid.uuid4().hex[:12]}",
        user_id=user_id,
        name=name.strip(),
        is_active=True,
        priority=int(priority),
        pattern=pattern.strip(),
        match_type=match_type or "contains",
        apply_to_field=apply_to_field or "all",
        amount_type=amount_type or "any",
        min_amount=float(min_amount) if min_amount is not None else None,
        max_amount=float(max_amount) if max_amount is not None else None,
        category=category.strip(),
        subcategory=subcategory.strip() if subcategory else None,
        tags=tags,
        is_excluded_from_budget=bool(is_excluded_from_budget),
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return {
        "created": True,
        "rule": {
            "id": rule.id,
            "name": rule.name,
            "pattern": rule.pattern,
            "match_type": rule.match_type,
            "category": rule.category,
            "subcategory": rule.subcategory,
            "priority": rule.priority,
        },
    }


def delete_rule_data(db: Session, user_id: str, rule_id: str) -> Dict[str, Any]:
    """Deletes a categorization rule belonging to the user."""
    rule = db.query(CategorizationRule).filter(CategorizationRule.id == rule_id, CategorizationRule.user_id == user_id).first()
    if not rule:
        raise ValueError(f"Rule '{rule_id}' not found.")
    db.delete(rule)
    db.commit()
    return {"deleted": True, "rule_id": rule_id}


def create_project_data(
    db: Session,
    user_id: str,
    name: str,
    target_amount: float,
    deadline: str,
    current_amount: float = 0.0,
    monthly_contribution: float = 0.0,
    project_type: str = "savings",
    category: str = "Général",
    description: Optional[str] = None,
    status: str = "in_progress",
) -> Dict[str, Any]:
    """Creates a financial project / savings goal."""
    project = Project(
        id=f"prj_{uuid.uuid4().hex[:12]}",
        user_id=user_id,
        name=name.strip(),
        description=description,
        project_type=project_type or "savings",
        target_amount=round(float(target_amount), 2),
        current_amount=round(float(current_amount), 2),
        monthly_contribution=round(float(monthly_contribution), 2),
        deadline=deadline.strip(),
        category=category or "Général",
        status=status or "in_progress",
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return {
        "created": True,
        "project": {
            "id": project.id,
            "name": project.name,
            "target_amount": project.target_amount,
            "current_amount": project.current_amount,
            "deadline": project.deadline,
            "status": project.status,
        },
    }


def update_project_data(
    db: Session,
    user_id: str,
    project_id: str,
    name: Optional[str] = None,
    target_amount: Optional[float] = None,
    current_amount: Optional[float] = None,
    monthly_contribution: Optional[float] = None,
    deadline: Optional[str] = None,
    status: Optional[str] = None,
    description: Optional[str] = None,
) -> Dict[str, Any]:
    """Updates an existing project."""
    project = db.query(Project).filter(Project.id == project_id, Project.user_id == user_id).first()
    if not project:
        raise ValueError(f"Project '{project_id}' not found.")
    if name is not None:
        project.name = name.strip()
    if target_amount is not None:
        project.target_amount = round(float(target_amount), 2)
    if current_amount is not None:
        project.current_amount = round(float(current_amount), 2)
    if monthly_contribution is not None:
        project.monthly_contribution = round(float(monthly_contribution), 2)
    if deadline is not None:
        project.deadline = deadline.strip()
    if status is not None:
        project.status = status.strip()
    if description is not None:
        project.description = description
    db.commit()
    db.refresh(project)
    return {
        "updated": True,
        "project": {
            "id": project.id,
            "name": project.name,
            "target_amount": project.target_amount,
            "current_amount": project.current_amount,
            "deadline": project.deadline,
            "status": project.status,
        },
    }


def delete_project_data(db: Session, user_id: str, project_id: str) -> Dict[str, Any]:
    """Deletes a project belonging to the user."""
    project = db.query(Project).filter(Project.id == project_id, Project.user_id == user_id).first()
    if not project:
        raise ValueError(f"Project '{project_id}' not found.")
    db.delete(project)
    db.commit()
    return {"deleted": True, "project_id": project_id}


def create_investment_data(
    db: Session,
    user_id: str,
    symbol: str,
    name: str,
    quantity: float,
    buy_price: float,
    current_price: Optional[float] = None,
    asset_type: str = "stock",
    currency: str = "EUR",
    sector: Optional[str] = None,
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    """Creates a new investment holding."""
    holding = InvestmentHolding(
        id=f"inv_{uuid.uuid4().hex[:12]}",
        user_id=user_id,
        symbol=symbol.strip().upper(),
        name=name.strip(),
        asset_type=(asset_type or "stock").lower(),
        quantity=float(quantity),
        buy_price=float(buy_price),
        current_price=float(current_price) if current_price is not None else float(buy_price),
        currency=(currency or "EUR").upper(),
        sector=sector,
        notes=notes,
    )
    db.add(holding)
    db.commit()
    db.refresh(holding)
    return {
        "created": True,
        "holding": {
            "id": holding.id,
            "symbol": holding.symbol,
            "name": holding.name,
            "asset_type": holding.asset_type,
            "quantity": holding.quantity,
            "buy_price": holding.buy_price,
            "current_price": holding.current_price,
        },
    }


def update_investment_data(
    db: Session,
    user_id: str,
    holding_id: str,
    quantity: Optional[float] = None,
    buy_price: Optional[float] = None,
    current_price: Optional[float] = None,
    sector: Optional[str] = None,
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    """Updates an existing investment holding."""
    holding = db.query(InvestmentHolding).filter(InvestmentHolding.id == holding_id, InvestmentHolding.user_id == user_id).first()
    if not holding:
        raise ValueError(f"Investment holding '{holding_id}' not found.")
    if quantity is not None:
        holding.quantity = float(quantity)
    if buy_price is not None:
        holding.buy_price = float(buy_price)
    if current_price is not None:
        holding.current_price = float(current_price)
    if sector is not None:
        holding.sector = sector
    if notes is not None:
        holding.notes = notes
    holding.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(holding)
    return {
        "updated": True,
        "holding": {
            "id": holding.id,
            "symbol": holding.symbol,
            "quantity": holding.quantity,
            "buy_price": holding.buy_price,
            "current_price": holding.current_price,
        },
    }


def delete_investment_data(db: Session, user_id: str, holding_id: str) -> Dict[str, Any]:
    """Deletes an investment holding."""
    holding = db.query(InvestmentHolding).filter(InvestmentHolding.id == holding_id, InvestmentHolding.user_id == user_id).first()
    if not holding:
        raise ValueError(f"Investment holding '{holding_id}' not found.")
    db.delete(holding)
    db.commit()
    return {"deleted": True, "holding_id": holding_id}


def create_loan_data(
    db: Session,
    user_id: str,
    name: str,
    principal_amount: float,
    interest_rate: float,
    duration_months: int,
    start_date: str,
    loan_type: str = "mortgage",
    lender_name: Optional[str] = None,
    insurance_rate: float = 0.30,
    monthly_payment: Optional[float] = None,
    rate_type: str = "fixed",
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    """Creates a loan / liability record."""
    computed_monthly = (
        float(monthly_payment)
        if monthly_payment is not None
        else _estimate_loan_monthly_payment(float(principal_amount), float(interest_rate), int(duration_months), float(insurance_rate))
    )
    loan = Loan(
        id=f"loan_{uuid.uuid4().hex[:12]}",
        user_id=user_id,
        name=name.strip(),
        loan_type=loan_type or "mortgage",
        lender_name=lender_name,
        principal_amount=round(float(principal_amount), 2),
        interest_rate=float(interest_rate),
        insurance_rate=float(insurance_rate),
        duration_months=int(duration_months),
        start_date=start_date.strip(),
        monthly_payment=computed_monthly,
        rate_type=rate_type or "fixed",
        notes=notes,
    )
    db.add(loan)
    db.commit()
    db.refresh(loan)
    return {
        "created": True,
        "loan": {
            "id": loan.id,
            "name": loan.name,
            "principal_amount": loan.principal_amount,
            "interest_rate": loan.interest_rate,
            "duration_months": loan.duration_months,
            "monthly_payment": loan.monthly_payment,
        },
    }


def delete_loan_data(db: Session, user_id: str, loan_id: str) -> Dict[str, Any]:
    """Deletes a loan belonging to the user."""
    loan = db.query(Loan).filter(Loan.id == loan_id, Loan.user_id == user_id).first()
    if not loan:
        raise ValueError(f"Loan '{loan_id}' not found.")
    db.delete(loan)
    db.commit()
    return {"deleted": True, "loan_id": loan_id}
