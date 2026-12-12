"""Schemas for the ops desk: queue, claim detail, and workflow mutations."""
from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, Field

from backend.app.schemas.policy import VehicleOut
from backend.app.schemas.claim import EstimateLineIn


# ---- Queue ----

class QueueClaimOut(BaseModel):
    claim_id: str
    policy_no: str
    holder_first_name: str
    claim_type: str
    status: str
    flags: list[str]
    incident_date: date
    reported_at: datetime
    status_updated_at: datetime
    garage_id: str
    garage_name: str
    garage_network: bool
    missing_documents_count: int
    estimate_total_inr: int
    hours_in_status: float


class QueueOut(BaseModel):
    items: list[QueueClaimOut]
    total: int


# ---- Claim detail ----

class PolicyBriefOut(BaseModel):
    policy_no: str
    holder_first_name: str
    city: str
    vehicle: VehicleOut
    idv_inr: int
    start_date: date
    end_date: date
    zero_dep_addon: bool
    ncb_percent: int
    base_od_premium_inr: int


class GarageBriefOut(BaseModel):
    garage_id: str
    name: str
    city: str
    network: bool


class EstimateLineOut(BaseModel):
    position: int
    item: str
    part_type: str
    amount_inr: int


class HistoryEventOut(BaseModel):
    timestamp: datetime
    actor: str
    event_type: str
    from_status: Optional[str] = None
    to_status: Optional[str] = None
    text: str
    visible_to_customer: bool


class NotificationOut(BaseModel):
    """One outbox entry (rules B4: recorded, not really sent)."""
    template: str
    recipient: str
    created_at: datetime
    payload: Optional[dict] = None


class ClaimDetailOut(BaseModel):
    claim_id: str
    claim_type: str
    status: str
    status_updated_at: datetime
    incident_date: date
    reported_at: datetime
    description: str
    declarations: dict
    documents_submitted: list[str]
    missing_documents: list[str]
    flags: list[str]
    estimated_payable_inr: Optional[int] = None
    approved_amount_inr: Optional[int] = None
    matched_rule_id: Optional[str] = None
    decision_reason: Optional[str] = None
    decision_breakdown: Optional[dict] = None
    reminders_sent: int
    last_reminder_at: Optional[datetime] = None
    policy: PolicyBriefOut
    garage: GarageBriefOut
    estimate: list[EstimateLineOut]
    estimate_total_inr: int
    history: list[HistoryEventOut]
    notifications: list[NotificationOut] = []


# ---- Workflow mutation inputs ----

class StatusUpdateIn(BaseModel):
    to_status: str = Field(min_length=1)
    expected_status: str = Field(min_length=1)  # optimistic locking: 409 if the claim moved
    reason: str = ""                            # mandatory (non-empty) when to_status == REJECTED
    actor: str = "ops"


class DocumentSubmitIn(BaseModel):
    documents: list[str] = Field(min_length=1)
    actor: str = "customer"                     # "customer" requests require a matching policy_no
    policy_no: Optional[str] = None


class NoteIn(BaseModel):
    text: str = Field(min_length=1)
    actor: str = "ops"
    visible_to_customer: bool = False           # private by default


class EstimateUpdateIn(BaseModel):
    estimate: list[EstimateLineIn]
    actor: str = "ops"


# ---- Workflow mutation outputs ----

class StatusUpdateOut(BaseModel):
    claim_id: str
    previous_status: str
    status: str
    status_updated_at: datetime


class DocumentsOut(BaseModel):
    claim_id: str
    documents_submitted: list[str]
    missing_documents: list[str]
    status: str


class NoteOut(BaseModel):
    claim_id: str
    note: HistoryEventOut


class EstimateOut(BaseModel):
    claim_id: str
    status: str                                  # post-re-evaluation status (estimate changes re-triage)
    estimate: list[EstimateLineOut]
    estimate_total_inr: int
