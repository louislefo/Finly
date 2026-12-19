from fastapi import APIRouter
from app.api.endpoints import (
    auth,
    woob,
    accounts,
    transactions,
    categories,
    projects,
    budgets,
    sync,
    rates,
    real_estate,
    admin,
    system,
    investments,
    rules,
    assistant,
    loans,
    mcp,
    snapshots,
    search,
    crypto_wallets,
    revolut,
)

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
api_router.include_router(admin.router, prefix="/admin", tags=["Administration"])
api_router.include_router(categories.router, prefix="/categories", tags=["Categories"])
api_router.include_router(rules.router, prefix="/rules", tags=["Categorization Rules"])
api_router.include_router(assistant.router, prefix="/assistant", tags=["Assistant IA"])
api_router.include_router(loans.router, prefix="/loans", tags=["Loans & Liabilities"])
api_router.include_router(budgets.router, prefix="/budgets", tags=["Budgets"])
api_router.include_router(woob.router, prefix="/woob", tags=["Woob Bank Integration"])
api_router.include_router(revolut.router, prefix="/revolut", tags=["Revolut Desktop Connector"])
api_router.include_router(accounts.router, prefix="/accounts", tags=["Accounts"])
api_router.include_router(transactions.router, prefix="/transactions", tags=["Transactions"])
api_router.include_router(projects.router, prefix="/projects", tags=["Projects"])
api_router.include_router(rates.router, prefix="/rates", tags=["Rates"])
api_router.include_router(real_estate.router, prefix="/real-estate", tags=["Real Estate"])
api_router.include_router(investments.router, prefix="/investments", tags=["Investments & Stocks"])
api_router.include_router(crypto_wallets.router, prefix="/crypto", tags=["Crypto On-Chain Wallets"])
api_router.include_router(snapshots.router, prefix="/snapshots", tags=["Net Worth Snapshots"])
api_router.include_router(search.router, prefix="/search", tags=["Global Search"])
api_router.include_router(sync.router, prefix="/sync", tags=["Sync"])
api_router.include_router(system.router, prefix="/system", tags=["System & Updates"])
api_router.include_router(mcp.router, prefix="/mcp", tags=["MCP Server"])
