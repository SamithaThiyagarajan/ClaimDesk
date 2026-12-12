from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database import Base


class Notification(Base):
    """Outbox record (rules B4). Nothing is sent in Stage A; the table exists
    so notifications written later are first-class persisted records."""
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.claim_id"), index=True)
    template: Mapped[str] = mapped_column(String(40))   # ACK, DOCS_MISSING, APPROVED, ...
    recipient: Mapped[str] = mapped_column(String(20))  # "customer" | "ops_lead"
    created_at: Mapped[datetime] = mapped_column(DateTime)
    payload: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True, default=None)
