from datetime import date, datetime
from typing import Optional

from sqlalchemy import Date, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database import Base


class Claim(Base):
    """A filed claim.

    Filing-time fields (top of the model) come straight from the supplied
    claim schema. Evaluation fields (flags, estimated_payable_inr) stay
    nullable until Level 2 computes them. SLA fields (status_updated_at,
    reminders_sent, last_reminder_at) and approved_amount_inr are preserved
    exactly as supplied for seed claims.
    """
    __tablename__ = "claims"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    claim_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)

    # References (business keys; seeded data satisfies referential integrity)
    policy_no: Mapped[str] = mapped_column(String(20), ForeignKey("policies.policy_no"), index=True)
    garage_id: Mapped[str] = mapped_column(String(10), ForeignKey("garages.garage_id"), index=True)

    # Filing-time fields
    claim_type: Mapped[str] = mapped_column(String(20), index=True)
    incident_date: Mapped[date] = mapped_column(Date)
    reported_at: Mapped[datetime] = mapped_column(DateTime)
    description: Mapped[str] = mapped_column(Text)
    declarations: Mapped[dict] = mapped_column(JSON)          # 4 declaration keys, stored as JSON
    documents_submitted: Mapped[list] = mapped_column(JSON)   # document names, stored as JSON

    # Provisional workflow state (Stage A)
    status: Mapped[str] = mapped_column(String(40), index=True)
    status_updated_at: Mapped[datetime] = mapped_column(DateTime)

    # SLA state (rules B5; preserved verbatim from seed)
    reminders_sent: Mapped[int] = mapped_column(Integer, default=0)
    last_reminder_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True, default=None)

    # Outcome / evaluation fields — nullable until Level 2
    approved_amount_inr: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None)
    estimated_payable_inr: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None)
    flags: Mapped[Optional[list]] = mapped_column(JSON, nullable=True, default=None)
    missing_documents: Mapped[Optional[list]] = mapped_column(JSON, nullable=True, default=None)

    # Level 2 triage decision (engine output, persisted for explainability)
    matched_rule_id: Mapped[Optional[str]] = mapped_column(String(8), nullable=True, default=None)
    decision_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True, default=None)
    decision_breakdown: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True, default=None)

    # One-to-many: estimate lines stored in their own table
    lines: Mapped[list["EstimateLine"]] = relationship(
        back_populates="claim",
        cascade="all, delete-orphan",
        order_by="EstimateLine.position",
    )


class EstimateLine(Base):
    """One repair estimate line belonging to a claim."""
    __tablename__ = "estimate_lines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    claim_row_id: Mapped[int] = mapped_column(ForeignKey("claims.id"), index=True)
    position: Mapped[int] = mapped_column(Integer)  # preserves submission order
    item: Mapped[str] = mapped_column(String(160))
    part_type: Mapped[str] = mapped_column(String(20), index=True)
    amount_inr: Mapped[int] = mapped_column(Integer)

    claim: Mapped[Claim] = relationship(back_populates="lines")
