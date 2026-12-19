from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.crypto_address import CryptoAddress, SUPPORTED_CRYPTO_CHAINS
from app.models.investment import InvestmentHolding
from app.models.user import User
from app.services.crypto_sync_service import (
    sync_all_user_crypto_addresses,
    sync_crypto_address,
    validate_crypto_address,
)

router = APIRouter()


class CreateCryptoAddressRequest(BaseModel):
    label: str
    chain: str
    address: str
    notes: Optional[str] = None
    sync_now: bool = True


def _serialize_address(db: Session, addr: CryptoAddress) -> dict:
    holdings = (
        db.query(InvestmentHolding)
        .filter(
            InvestmentHolding.user_id == addr.user_id,
            InvestmentHolding.crypto_address_id == addr.id,
        )
        .all()
    )
    total_eur = 0.0
    serialized_holdings = []
    for h in holdings:
        if h.authoritative_value_eur is not None:
            val_eur = float(h.authoritative_value_eur)
        else:
            val_eur = float(h.quantity or 0.0) * float(h.current_price or 0.0)
        total_eur += val_eur
        serialized_holdings.append({
            "id": h.id,
            "symbol": h.symbol,
            "name": h.name,
            "quantity": float(h.quantity or 0.0),
            "current_price": float(h.current_price or 0.0),
            "value_eur": round(val_eur, 2),
            "authoritative_value_eur": h.authoritative_value_eur,
            "contract_address": h.contract_address,
            "coin_id": h.coin_id,
        })

    serialized_holdings.sort(key=lambda x: x["value_eur"], reverse=True)
    return {
        "id": addr.id,
        "label": addr.label,
        "chain": addr.chain,
        "address": addr.address,
        "notes": addr.notes,
        "last_synced_at": addr.last_synced_at.isoformat() if addr.last_synced_at else None,
        "total_eur": round(total_eur, 2),
        "holdings": serialized_holdings,
    }


@router.get("/chains")
def list_supported_chains():
    return {
        "chains": list(SUPPORTED_CRYPTO_CHAINS),
        "zerion_enabled": bool(settings.ZERION_API_KEY),
    }


@router.get("/addresses")
def list_crypto_addresses(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        db.query(CryptoAddress)
        .filter(CryptoAddress.user_id == current_user.id)
        .order_by(CryptoAddress.created_at.desc())
        .all()
    )
    serialized = [_serialize_address(db, r) for r in rows]
    total_eur = round(sum(item["total_eur"] for item in serialized), 2)
    return {
        "total_eur": total_eur,
        "zerion_enabled": bool(settings.ZERION_API_KEY),
        "addresses": serialized,
    }


@router.post("/addresses")
async def add_crypto_address(
    req: CreateCryptoAddressRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    chain = req.chain.lower().strip()
    address = req.address.strip()
    try:
        validate_crypto_address(chain, address)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    existing = (
        db.query(CryptoAddress)
        .filter(
            CryptoAddress.user_id == current_user.id,
            CryptoAddress.chain == chain,
            CryptoAddress.address == address,
        )
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="This wallet address is already tracked on this chain.")

    addr = CryptoAddress(
        user_id=current_user.id,
        label=req.label.strip() or f"{chain.title()} Wallet",
        chain=chain,
        address=address,
        notes=req.notes,
    )
    db.add(addr)
    db.commit()
    db.refresh(addr)

    sync_result = None
    if req.sync_now:
        sync_result = await sync_crypto_address(db, addr)
        db.refresh(addr)

    return {
        "address": _serialize_address(db, addr),
        "sync": sync_result,
    }


@router.delete("/addresses/{address_id}")
def delete_crypto_address(
    address_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    addr = (
        db.query(CryptoAddress)
        .filter(CryptoAddress.id == address_id, CryptoAddress.user_id == current_user.id)
        .first()
    )
    if not addr:
        raise HTTPException(status_code=404, detail="Crypto address not found.")

    db.query(InvestmentHolding).filter(
        InvestmentHolding.user_id == current_user.id,
        InvestmentHolding.crypto_address_id == addr.id,
    ).delete()
    db.delete(addr)
    db.commit()
    return {"status": "deleted", "id": address_id}


@router.post("/addresses/{address_id}/sync")
async def sync_single_address(
    address_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    addr = (
        db.query(CryptoAddress)
        .filter(CryptoAddress.id == address_id, CryptoAddress.user_id == current_user.id)
        .first()
    )
    if not addr:
        raise HTTPException(status_code=404, detail="Crypto address not found.")

    sync_result = await sync_crypto_address(db, addr)
    db.refresh(addr)
    return {
        "address": _serialize_address(db, addr),
        "sync": sync_result,
    }


@router.post("/sync")
async def sync_all_addresses(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    summary = await sync_all_user_crypto_addresses(db, current_user.id)
    return summary
