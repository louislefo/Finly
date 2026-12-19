import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime
from app.core.database import Base


SUPPORTED_CRYPTO_CHAINS = (
    "bitcoin",
    "ethereum",
    "polygon",
    "arbitrum",
    "optimism",
    "base",
    "hyperevm",
    "xrpl",
    "solana",
)


class CryptoAddress(Base):
    __tablename__ = "crypto_addresses"

    id = Column(String, primary_key=True, index=True, default=lambda: f"caddr_{uuid.uuid4().hex[:12]}")
    user_id = Column(String, nullable=False, index=True)
    label = Column(String, nullable=False)
    chain = Column(String, nullable=False, index=True)
    address = Column(String, nullable=False)
    notes = Column(String, nullable=True)
    last_synced_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
