"""Ops queue: search, filters, sorting.

Default 'attention' order groups claims by what the ops person must do next
(using the organizer's SLA threshold from rules B5/S3), longest wait first
inside each group:

  0. overdue review decisions   - MANUAL_REVIEW / SENIOR_REVIEW in status for
                                  more than 48 hours (S3 breach)
  1. other review decisions     - reviews inside the 48h window, and
                                  REJECT_RECOMMENDED (a human must confirm or
                                  overturn the engine's recommendation)
  2. settlement tasks           - FAST_TRACK_APPROVED / APPROVED awaiting money
  3. customer-dependent         - DOCS_PENDING / CUSTOMER_CONFIRMATION_PENDING
                                  (ball is in the customer's court)
  4. terminal                   - SETTLED / REJECTED / AUTO_CLOSED
"""
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from backend.app import clock, constants
from backend.app.models import Claim, Garage, Policy
from backend.app.services.claim_service import missing_documents_for

_REVIEW_STATUSES = ("MANUAL_REVIEW", "SENIOR_REVIEW")
_SETTLEMENT_STATUSES = ("FAST_TRACK_APPROVED", "APPROVED")
_CUSTOMER_STATUSES = ("DOCS_PENDING", "CUSTOMER_CONFIRMATION_PENDING")


def priority_tier(claim: Claim, now: datetime) -> int:
    """0 overdue review · 1 review decision · 2 settlement · 3 customer-dependent · 4 terminal.

    The overdue boundary is the organizer's S3 threshold (rules B5): a review
    is breached after MORE than 48 hours in the same status."""
    if claim.status in _REVIEW_STATUSES:
        hours = (now - claim.status_updated_at).total_seconds() / 3600
        return 0 if hours > constants.REVIEW_SLA_HOURS else 1
    if claim.status == "REJECT_RECOMMENDED":
        return 1
    if claim.status in _SETTLEMENT_STATUSES:
        return 2
    if claim.status in _CUSTOMER_STATUSES:
        return 3
    return 4


def _validate_filters(status: str | None, claim_type: str | None, sort: str) -> None:
    if status is not None and status not in constants.STATUSES:
        raise HTTPException(422, f"Unknown status filter '{status}'. Valid statuses: {', '.join(constants.STATUSES)}.")
    if claim_type is not None and claim_type not in constants.CLAIM_TYPES:
        raise HTTPException(422, f"Unknown claim type filter '{claim_type}'. Valid types: {', '.join(constants.CLAIM_TYPES)}.")
    if sort not in ("attention", "newest", "oldest"):
        raise HTTPException(422, "sort must be one of: attention (default), newest, oldest.")


def list_claims(
    db: Session,
    q: str | None = None,
    status: str | None = None,
    claim_type: str | None = None,
    flags: str | None = None,
    sort: str = "attention",
    limit: int = 200,
    offset: int = 0,
) -> tuple[list[Claim], int]:
    """Returns (page_of_claims, total_after_filters)."""
    _validate_filters(status, claim_type, sort)

    query = db.query(Claim)
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(or_(Claim.claim_id.ilike(like), Claim.policy_no.ilike(like)))
    if status:
        query = query.filter(Claim.status == status)
    if claim_type:
        query = query.filter(Claim.claim_type == claim_type)
    claims = query.all()

    if flags:  # comma-separated; a claim matches when it carries ANY of them
        wanted = {f.strip() for f in flags.split(",") if f.strip()}
        claims = [c for c in claims if wanted & set(c.flags or [])]

    if sort == "attention":
        # priority tiers first, longest wait in current status inside each tier
        now = clock.now()
        claims.sort(key=lambda c: (priority_tier(c, now), c.status_updated_at, c.claim_id))
    elif sort == "newest":
        claims.sort(key=lambda c: (c.reported_at, c.claim_id), reverse=True)
    else:  # oldest
        claims.sort(key=lambda c: (c.reported_at, c.claim_id))

    total = len(claims)
    return claims[offset:offset + limit], total


def queue_item(db: Session, claim: Claim, garages: dict, policies: dict) -> dict:
    garage = garages.get(claim.garage_id)
    policy = policies.get(claim.policy_no)
    now = clock.now()
    return {
        "claim_id": claim.claim_id,
        "policy_no": claim.policy_no,
        "holder_first_name": policy.holder_first_name if policy else "",
        "claim_type": claim.claim_type,
        "status": claim.status,
        "flags": claim.flags or [],
        "incident_date": claim.incident_date,
        "reported_at": claim.reported_at,
        "status_updated_at": claim.status_updated_at,
        "garage_id": claim.garage_id,
        "garage_name": garage.name if garage else "",
        "garage_network": garage.network if garage else False,
        "missing_documents_count": len(missing_documents_for(claim.claim_type, claim.documents_submitted)),
        "estimate_total_inr": sum(line.amount_inr for line in claim.lines),
        "hours_in_status": round((now - claim.status_updated_at).total_seconds() / 3600, 1),
    }


def load_reference_data(db: Session) -> tuple[dict, dict]:
    garages = {g.garage_id: g for g in db.query(Garage).all()}
    policies = {p.policy_no: p for p in db.query(Policy).all()}
    return garages, policies
