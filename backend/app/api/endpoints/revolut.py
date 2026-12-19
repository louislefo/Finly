from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.services.revolut_service import (
    connect_revolut,
    disconnect_revolut,
    get_revolut_status,
    is_desktop_environment,
    is_patchright_available,
    sync_revolut,
)

router = APIRouter()


@router.get("/status")
def revolut_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return Revolut connector availability (PC-only), session status, and cooldown info."""
    return get_revolut_status(db, current_user.id)


@router.post("/connect")
async def revolut_connect(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Launch visible Patchright Chromium window for interactive Revolut login + 2FA."""
    if not is_desktop_environment():
        raise HTTPException(
            status_code=400,
            detail="Revolut connector is only available when Finly runs on a local PC desktop.",
        )
    if not is_patchright_available():
        raise HTTPException(
            status_code=400,
            detail="Patchright is not installed. Run: pip install patchright && patchright install chromium",
        )
    try:
        return await connect_revolut(db, current_user.id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/sync")
async def revolut_sync(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Synchronize Revolut pockets and transactions (enforces 1-hour anti-ban cooldown)."""
    if not is_desktop_environment():
        raise HTTPException(
            status_code=400,
            detail="Revolut connector is only available when Finly runs on a local PC desktop.",
        )
    if not is_patchright_available():
        raise HTTPException(
            status_code=400,
            detail="Patchright is not installed. Run: pip install patchright && patchright install chromium",
        )
    try:
        res = await sync_revolut(db, current_user.id)
        if res.get("status") == "rate_limited":
            raise HTTPException(status_code=429, detail=res.get("detail"))
        return res
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.delete("/session")
def revolut_disconnect(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Clear local Revolut Chromium profile and disconnect."""
    return disconnect_revolut(db, current_user.id)
