"""Claim filing (Stage A).

Flow: validate -> resolve references -> resolve claim_id -> compute missing
documents -> assign provisional status -> persist claim + estimate lines +
audit event in ONE commit.

Validation policy:
- Enums are the exact values confirmed from the supplied data/rules.
- `cause` is free text (the rules never enumerate its values).
- Unknown policy/garage references and mismatches are rejected with friendly
  messages; policy expiry is NOT checked at filing time (that is Level 2 R1).
- Practice payloads (data/practice_claims.json) must pass unchanged.
"""
import re
from datetime import date, datetime
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.app import clock, constants
from backend.app.models import AuditEvent, Claim, EstimateLine, Garage, Policy
from backend.app.schemas.claim import ClaimCreate
from backend.app.services import evaluation_service
from backend.app.services.policy_service import find_policy, verify_registration

_CLAIM_ID_RE = re.compile(r"^CL-(\d+)$")


class _ValidationError(HTTPException):
    def __init__(self, message: str):
        super().__init__(status_code=422, detail=message)


def parse_incident_date(raw: str) -> date:
    try:
        parsed = date.fromisoformat(raw)
    except ValueError:
        raise _ValidationError("incident_date must be a date in YYYY-MM-DD format, e.g. 2026-12-12")
    return parsed


def parse_reported_at(raw: Optional[str]) -> Optional[datetime]:
    if raw is None:
        return None
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        raise _ValidationError(
            "reported_at must be an IST timestamp without timezone suffix, e.g. 2026-12-12T18:00:00"
        )
    if parsed.tzinfo is not None:
        raise _ValidationError(
            "reported_at must be an IST timestamp without timezone suffix, e.g. 2026-12-12T18:00:00"
        )
    return parsed


def validate_claim_type(value: str) -> str:
    if value not in constants.CLAIM_TYPES:
        raise _ValidationError(
            f"Unknown claim type '{value}'. Valid types: {', '.join(constants.CLAIM_TYPES)}."
        )
    return value


def validate_documents(values: list[str]) -> list[str]:
    """Validate names against the supplied document set; dedupe preserving order."""
    for value in values:
        if value not in constants.DOCUMENT_NAMES:
            raise _ValidationError(
                f"Unknown document '{value}'. Valid documents: {', '.join(constants.DOCUMENT_NAMES)}."
            )
    return list(dict.fromkeys(values))


def validate_estimate(lines: list) -> None:
    for line in lines:
        if line.part_type not in constants.PART_TYPES:
            raise _ValidationError(
                f"Unknown part type '{line.part_type}'. "
                f"Valid part types: {', '.join(constants.PART_TYPES)}."
            )


def missing_documents_for(claim_type: str, submitted: list[str]) -> list[str]:
    """Rules B1: required documents by claim type, minus what was submitted."""
    required = constants.REQUIRED_DOCUMENTS[claim_type]
    submitted_set = set(submitted)
    return [doc for doc in required if doc not in submitted_set]


def generate_claim_id(db: Session) -> str:
    """Next free CL-xxxx id (max numeric suffix + 1), collision-safe: re-checks
    the table and increments until unused, so supplied IDs like 'CL-0117' are
    never collided into."""
    numbers = [
        int(m.group(1))
        for (claim_id,) in db.query(Claim.claim_id).all()
        if (m := _CLAIM_ID_RE.match(claim_id))
    ]
    candidate = max(numbers, default=100) + 1
    while db.query(Claim.id).filter(Claim.claim_id == f"CL-{candidate:04d}").first() is not None:
        candidate += 1
    return f"CL-{candidate:04d}"


def create_claim(db: Session, payload: ClaimCreate) -> tuple[Claim, list[str]]:
    """Validate and persist a new claim, then run Level 2 triage.

    Everything (claim + estimate lines + evaluation fields + audit events +
    notification outbox rows) commits atomically. Returns the claim and the
    queued notification template names for the filing response.
    """
    claim_type = validate_claim_type(payload.claim_type)
    documents = validate_documents(payload.documents_submitted)
    validate_estimate(payload.estimate)
    incident_date = parse_incident_date(payload.incident_date)
    reported_at = parse_reported_at(payload.reported_at) or clock.now()

    if not payload.description.strip():
        raise _ValidationError("description must not be empty")
    if not payload.declarations.cause.strip():
        raise _ValidationError("declarations.cause must not be empty")

    # References
    try:
        policy = find_policy(db, payload.policy_no)
    except Exception:
        raise _ValidationError(
            f"No policy found with number '{payload.policy_no}'. "
            "Check the policy number and vehicle registration."
        )
    if payload.vehicle_reg_no is not None:
        try:
            verify_registration(policy, payload.vehicle_reg_no)
        except Exception:
            raise _ValidationError(
                f"The registration '{payload.vehicle_reg_no}' does not match the vehicle "
                f"registered under policy '{policy.policy_no}'."
            )
    garage = db.query(Garage).filter(Garage.garage_id == payload.garage_id).first()
    if garage is None:
        raise _ValidationError(
            f"Unknown garage '{payload.garage_id}'. Choose a garage from the garage list."
        )

    # Claim ID: supplied (409 on duplicate) or generated (collision-safe)
    if payload.claim_id:
        claim_id = payload.claim_id.strip()
        if db.query(Claim.id).filter(Claim.claim_id == claim_id).first() is not None:
            raise HTTPException(status_code=409, detail=f"Claim ID '{claim_id}' already exists.")
    else:
        claim_id = generate_claim_id(db)

    missing = missing_documents_for(claim_type, documents)
    now = clock.now()

    claim = Claim(
        claim_id=claim_id,
        policy_no=policy.policy_no,
        garage_id=garage.garage_id,
        claim_type=claim_type,
        incident_date=incident_date,
        reported_at=reported_at,
        description=payload.description.strip(),
        declarations=payload.declarations.model_dump(),
        documents_submitted=documents,
        # placeholder until the triage engine runs below (same transaction)
        status=constants.STATUS_MANUAL_REVIEW,
        status_updated_at=now,
        reminders_sent=0,
        last_reminder_at=None,
        approved_amount_inr=None,
        flags=[],
        missing_documents=missing,
    )
    for position, line in enumerate(payload.estimate):
        claim.lines.append(EstimateLine(
            position=position,
            item=line.item,
            part_type=line.part_type,
            amount_inr=line.amount_inr,
        ))

    # Customer-visible filing event FIRST (audit order matters: the claim's
    # story begins with the customer, the internal triage record follows).
    # Its to_status is finalised after the engine runs, below.
    doc_note = (
        f"Missing documents: {', '.join(claim.missing_documents)}."
        if claim.missing_documents
        else "All required documents received."
    )
    created_event = AuditEvent(
        claim_id=claim_id,
        timestamp=now,
        actor="customer",
        event_type="CLAIM_CREATED",
        from_status=None,
        to_status=claim.status,
        text=f"Claim filed as '{claim_type}' with {len(payload.estimate)} estimate line(s). {doc_note}",
        visible_to_customer=True,
    )
    db.add(created_event)

    # Level 2 triage: pure engine decides status/flags/payout; the evaluation
    # service persists them with an internal TRIAGE audit event and the B4
    # notification outbox rows. No commit inside — one commit below.
    db.add(claim)
    notifications = evaluation_service.evaluate_new_claim(db, claim)
    created_event.to_status = claim.status  # engine outcome, not the placeholder

    db.commit()
    db.refresh(claim)
    return claim, notifications
