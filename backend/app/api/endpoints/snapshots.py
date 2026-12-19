from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.services.snapshot_service import (
    compute_user_net_worth,
    create_snapshot,
    get_snapshot_history,
    serialize_snapshot,
)

router = APIRouter()


@router.get("")
def list_snapshots(
    range: str = Query("ALL", pattern="^(1M|3M|6M|1Y|ALL)$"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return historical net worth snapshots and live current breakdown."""
    snapshots = get_snapshot_history(db, current_user.id, range_key=range)
    current = compute_user_net_worth(db, current_user.id)
    return {
        "range": range,
        "count": len(snapshots),
        "current": current,
        "snapshots": snapshots,
    }


@router.post("")
def capture_snapshot(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Capture or update today's net worth snapshot for the current user."""
    snap = create_snapshot(db, current_user.id, deduplicate_today=True)
    return serialize_snapshot(snap)
