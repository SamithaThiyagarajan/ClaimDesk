from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database import Base


class AuditEvent(Base):
    """Append-only audit trail. One row per recorded action on a claim.

    Seeded claims get NO invented history — rows are only written for actions
    that actually happen through this app (e.g. claim creation in Stage A).
    """
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.claim_id"), index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime)
    actor: Mapped[str] = mapped_column(String(40))          # e.g. "customer", "ops", "system"
    event_type: Mapped[str] = mapped_column(String(40))     # e.g. "CLAIM_CREATED", "NOTE"
    from_status: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    to_status: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    text: Mapped[str] = mapped_column(Text)
    visible_to_customer: Mapped[bool] = mapped_column(Boolean, default=True)
