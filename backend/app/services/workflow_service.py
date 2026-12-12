"""Workflow mutations: status changes, document submission, notes, estimate updates.

Every mutation records its audit event in the SAME transaction as the change
(single commit), and terminal claims (SETTLED, REJECTED, AUTO_CLOSED) accept
no modifications at all. status_updated_at moves only when the status moves.
"""
from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.app import clock, constants
from backend.app.models import AuditEvent, Claim, EstimateLine
from backend.app.schemas.ops import DocumentSubmitIn, EstimateUpdateIn, NoteIn, StatusUpdateIn
from backend.app.services import evaluation_service
from backend.app.services.claim_service import (
    missing_documents_for,
    validate_documents,
    validate_estimate,
)


def get_claim_or_404(db: Session, claim_id: str) -> Claim:
    claim = db.query(Claim).filter(Claim.claim_id == claim_id).first()
    if claim is None:
        raise HTTPException(404, f"No claim found with ID '{claim_id}'. Check the claim number.")
    return claim


def _reject_terminal(claim: Claim) -> None:
    if claim.status in constants.TERMINAL_STATUSES:
        raise HTTPException(
            409,
            f"Claim '{claim.claim_id}' is {claim.status}, which is final. No further changes are possible.",
        )


def _audit(db: Session, claim: Claim, event_type: str, actor: str, text: str,
           from_status: str | None = None, to_status: str | None = None,
           visible: bool = True) -> AuditEvent:
    event = AuditEvent(
        claim_id=claim.claim_id,
        timestamp=clock.now(),
        actor=actor,
        event_type=event_type,
        from_status=from_status,
        to_status=to_status,
        text=text,
        visible_to_customer=visible,
    )
    db.add(event)
    return event


def update_status(db: Session, claim: Claim, payload: StatusUpdateIn) -> AuditEvent:
    """Controlled transition with optimistic locking. Returns the audit event."""
    _reject_terminal(claim)

    if payload.expected_status != claim.status:
        raise HTTPException(
            409,
            f"Status changed since you opened this claim: it is now '{claim.status}', "
            f"not '{payload.expected_status}'. Refresh the claim and try again.",
        )
    if payload.to_status not in constants.STATUSES:
        raise HTTPException(422, f"Unknown status '{payload.to_status}'. Valid statuses: {', '.join(constants.STATUSES)}.")
    if payload.to_status == claim.status:
        raise HTTPException(422, f"The claim is already in status '{claim.status}'.")
    if payload.to_status in constants.AUTOMATED_STATUSES:
        raise HTTPException(
            422,
            f"Status '{payload.to_status}' is assigned automatically by the triage engine / SLA job "
            "and cannot be set manually.",
        )
    allowed = constants.STATUS_TRANSITIONS.get(claim.status, set())
    if payload.to_status not in allowed:
        raise HTTPException(
            422,
            f"Transition {claim.status} -> {payload.to_status} is not allowed. "
            f"Allowed next statuses: {', '.join(sorted(allowed)) or 'none (final state)'}.",
        )
    if payload.to_status == "REJECTED" and not payload.reason.strip():
        raise HTTPException(422, "A rejection reason is required. Tell the customer (and the audit trail) why.")

    from_status = claim.status
    claim.status = payload.to_status
    claim.status_updated_at = clock.now()
    text = f"Status changed from {from_status} to {payload.to_status}."
    if payload.reason.strip():
        text += f" Reason: {payload.reason.strip()}"
    event = _audit(db, claim, "STATUS_CHANGED", payload.actor or "ops", text,
                   from_status=from_status, to_status=payload.to_status, visible=True)
    db.commit()
    db.refresh(event)
    return event


def submit_documents(db: Session, claim: Claim, payload: DocumentSubmitIn) -> Claim:
    """Checklist-style document submission (names only, no file storage)."""
    _reject_terminal(claim)
    documents = validate_documents(payload.documents)
    if payload.actor == "customer":
        if not payload.policy_no:
            raise HTTPException(422, "policy_no is required when submitting documents as a customer.")
        if payload.policy_no != claim.policy_no:
            raise HTTPException(
                403,
                f"This claim belongs to policy '{claim.policy_no}', not '{payload.policy_no}'. "
                "Documents can only be submitted by the policyholder.",
            )

    new_docs = [d for d in documents if d not in claim.documents_submitted]
    if new_docs:
        claim.documents_submitted = list(claim.documents_submitted) + new_docs
        submitter = "Customer" if payload.actor == "customer" else "Ops"
        _audit(db, claim, "DOCUMENTS_SUBMITTED", payload.actor or "customer",
               f"{submitter} submitted document(s): {', '.join(new_docs)}.", visible=True)
    else:
        _audit(db, claim, "DOCUMENTS_SUBMITTED", payload.actor or "customer",
               "Document submission received; all listed documents were already on file.", visible=True)

    missing = missing_documents_for(claim.claim_type, claim.documents_submitted)
    claim.missing_documents = missing

    # Level 2: a completed checklist re-runs the triage engine (rule R3 no
    # longer holds, so the claim moves to whatever the rules now say — review,
    # fast-track, senior review...). Re-evaluation happens inside this
    # transaction; the engine may queue status-change notifications.
    if claim.status == "DOCS_PENDING" and not missing:
        evaluation_service.reevaluate(db, claim, allow_status_change=True)

    db.commit()
    db.refresh(claim)
    return claim


def add_note(db: Session, claim: Claim, payload: NoteIn) -> AuditEvent:
    """Ops note. Private (ops-only) unless visible_to_customer is explicitly set."""
    _reject_terminal(claim)
    if not payload.text.strip():
        raise HTTPException(422, "Note text must not be empty.")
    event = _audit(db, claim, "NOTE", payload.actor or "ops", payload.text.strip(),
                   visible=payload.visible_to_customer)
    db.commit()
    db.refresh(event)
    return event


def update_estimate(db: Session, claim: Claim, payload: EstimateUpdateIn) -> Claim:
    """Replace the full estimate (checklist data, not file storage).

    Level 2: an estimate change re-runs triage. Automation-owned statuses
    (DOCS_PENDING, FAST_TRACK_APPROVED, CUSTOMER_CONFIRMATION_PENDING) may
    move to the rule's new outcome; human-held review states get fresh
    financials/flags but keep their status; terminal states are rejected
    above; APPROVED (a human decision) is not re-evaluated at all.
    """
    _reject_terminal(claim)
    validate_estimate(payload.estimate)

    claim.lines = [
        EstimateLine(position=position, item=line.item, part_type=line.part_type, amount_inr=line.amount_inr)
        for position, line in enumerate(payload.estimate)
    ]
    total = sum(line.amount_inr for line in payload.estimate)
    _audit(db, claim, "ESTIMATE_UPDATED", payload.actor or "ops",
           f"Estimate replaced with {len(payload.estimate)} line(s); gross total ₹{total:,}.", visible=True)

    if claim.status in evaluation_service.STATUS_MAY_MOVE:
        evaluation_service.reevaluate(db, claim, allow_status_change=True)
    elif claim.status in evaluation_service.REFRESH_ONLY:
        evaluation_service.reevaluate(db, claim, allow_status_change=False)

    db.commit()
    db.refresh(claim)
    return claim
