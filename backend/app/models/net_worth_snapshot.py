import uuid
from datetime import datetime
from sqlalchemy import Column, String, Float, DateTime
from app.core.database import Base


class NetWorthSnapshot(Base):
    __tablename__ = "net_worth_snapshots"

    id = Column(String, primary_key=True, index=True, default=lambda: f"snap_{uuid.uuid4().hex[:12]}")
    user_id = Column(String, nullable=False, index=True)
    taken_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    total_banking = Column(Float, nullable=False, default=0.0)
    total_stocks = Column(Float, nullable=False, default=0.0)
    total_crypto = Column(Float, nullable=False, default=0.0)
    total_real_estate = Column(Float, nullable=False, default=0.0)
    total_loans = Column(Float, nullable=False, default=0.0)
    net_worth = Column(Float, nullable=False, default=0.0)
