"""Customer-facing tracking schema. Deliberately narrow: no internal fields
(flags, reminders, SLA state, internal-only audit events)."""
from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel


class TrackVehicleOut(BaseModel):
    make_model: str
    reg_no: str


class TrackPolicyOut(BaseModel):
    policy_no: str
    vehicle: TrackVehicleOut


class TrackGarageOut(BaseModel):
    name: str
    city: str
    network: bool


class TrackDocumentsOut(BaseModel):
    required: list[str]
    submitted: list[str]
    missing: list[str]


class TrackEventOut(BaseModel):
    timestamp: datetime
    from_status: Optional[str] = None
    to_status: Optional[str] = None
    text: str


class TrackOut(BaseModel):
    claim_id: str
    claim_type: str
    status: str
    status_message: str            # customer-friendly one-liner, generated separately from internal state
    next_steps: list[str]          # what the customer should do / what happens next
    incident_date: date
    reported_at: datetime
    status_updated_at: datetime
    policy: TrackPolicyOut
    garage: TrackGarageOut
    documents: TrackDocumentsOut
    estimate_total_inr: int
    settled_amount_inr: Optional[int] = None  # shown only once money is approved/settled
    # Level 2, customer-safe: the payout appears only where the rules tell the
    # customer the amount (fast-track approval; the NCB decision, which also
    # carries the NCB at stake). Flags / rule id / breakdown stay internal.
    estimated_payable_inr: Optional[int] = None
    ncb_at_stake_inr: Optional[int] = None
    timeline: list[TrackEventOut]             # customer-visible history only
