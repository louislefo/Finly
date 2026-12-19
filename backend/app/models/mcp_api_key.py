import uuid
from datetime import datetime
from sqlalchemy import Column, String, Boolean, DateTime
from app.core.database import Base


class McpApiKey(Base):
    __tablename__ = "mcp_api_keys"

    id = Column(String, primary_key=True, index=True, default=lambda: f"mcpk_{uuid.uuid4().hex[:12]}")
    user_id = Column(String, nullable=False, index=True)
    name = Column(String, nullable=False)
    key_prefix = Column(String, nullable=False)
    key_hash = Column(String, unique=True, index=True, nullable=False)
    scope = Column(String, default="read_write", nullable=False)  # "read" | "read_write"
    is_active = Column(Boolean, default=True, nullable=False)
    last_used_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
