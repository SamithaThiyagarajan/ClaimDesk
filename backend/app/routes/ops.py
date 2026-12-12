"""Ops desk endpoints: queue, claim detail, and workflow mutations."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models import AuditEvent, Garage, Notification, Policy
from backend.app.schemas.ops import (
    ClaimDetailOut,
    DocumentSubmitIn,
    DocumentsOut,
    EstimateOut,
    EstimateUpdateIn,
    HistoryEventOut,
    NoteIn,
    NoteOut,
    QueueClaimOut,
    QueueOut,
    StatusUpdateIn,
    StatusUpdateOut,
)
from backend.app.services import queue_service, workflow_service
from backend.app.services.claim_service import missing_documents_for

router = APIRouter(prefix="/api", tags=["ops"])


@router.get("/claims", response_model=QueueOut)
def claims_queue(
    q: str | None = Query(default=None, description="Search by claim ID or policy number"),
    status: str | None = Query(default=None),
    claim_type: str | None = Query(default=None),
    flags: str | None = Query(default=None, description="Comma-separated; claim matches if it has ANY"),
    sort: str = Query(default="attention", description="attention (default) | newest | oldest"),
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """Ops queue. Default order: claims needing action first, longest wait in
    current status on top; settled/rejected/auto-closed claims sink to the end."""
    claims, total = queue_service.list_claims(
        db, q=q, status=status, claim_type=claim_type, flags=flags, sort=sort, limit=limit, offset=offset
    )
    garages, policies = queue_service.load_reference_data(db)
    return QueueOut(
        items=[QueueClaimOut(**queue_service.queue_item(db, c, garages, policies)) for c in claims],
        total=total,
    )


@router.get("/claims/{claim_id}", response_model=ClaimDetailOut)
def claim_detail(claim_id: str, db: Session = Depends(get_db)):
    """Complete claim for the ops detail screen: policy, vehicle, garage,
    declarations, documents, estimate, flags and full audit history."""
    claim = workflow_service.get_claim_or_404(db, claim_id)
    policy = db.query(Policy).filter(Policy.policy_no == claim.policy_no).first()
    garage = db.query(Garage).filter(Garage.garage_id == claim.garage_id).first()
    history = (
        db.query(AuditEvent)
        .filter(AuditEvent.claim_id == claim.claim_id)
        .order_by(AuditEvent.timestamp, AuditEvent.id)
        .all()
    )
    notifications = (
        db.query(Notification)
        .filter(Notification.claim_id == claim.claim_id)
        .order_by(Notification.created_at, Notification.id)
        .all()
    )
    return ClaimDetailOut(
        claim_id=claim.claim_id,
        claim_type=claim.claim_type,
        status=claim.status,
        status_updated_at=claim.status_updated_at,
        incident_date=claim.incident_date,
        reported_at=claim.reported_at,
        description=claim.description,
        declarations=claim.declarations,
        documents_submitted=claim.documents_submitted,
        missing_documents=missing_documents_for(claim.claim_type, claim.documents_submitted),
        flags=claim.flags or [],
        estimated_payable_inr=claim.estimated_payable_inr,
        approved_amount_inr=claim.approved_amount_inr,
        matched_rule_id=claim.matched_rule_id,
        decision_reason=claim.decision_reason,
        decision_breakdown=claim.decision_breakdown,
        reminders_sent=claim.reminders_sent,
        last_reminder_at=claim.last_reminder_at,
        policy={
            "policy_no": policy.policy_no,
            "holder_first_name": policy.holder_first_name,
            "city": policy.city,
            "vehicle": {
                "make_model": policy.vehicle_make_model,
                "reg_no": policy.vehicle_reg_no,
                "first_registration_date": policy.first_registration_date,
            },
            "idv_inr": policy.idv_inr,
            "start_date": policy.start_date,
            "end_date": policy.end_date,
            "zero_dep_addon": policy.zero_dep_addon,
            "ncb_percent": policy.ncb_percent,
            "base_od_premium_inr": policy.base_od_premium_inr,
        } if policy else None,
        garage={
            "garage_id": garage.garage_id,
            "name": garage.name,
            "city": garage.city,
            "network": garage.network,
        } if garage else None,
        estimate=[
            {"position": line.position, "item": line.item, "part_type": line.part_type, "amount_inr": line.amount_inr}
            for line in claim.lines
        ],
        estimate_total_inr=sum(line.amount_inr for line in claim.lines),
        history=[
            {
                "timestamp": event.timestamp,
                "actor": event.actor,
                "event_type": event.event_type,
                "from_status": event.from_status,
                "to_status": event.to_status,
                "text": event.text,
                "visible_to_customer": event.visible_to_customer,
            }
            for event in history
        ],
        notifications=[
            {
                "template": n.template,
                "recipient": n.recipient,
                "created_at": n.created_at,
                "payload": n.payload,
            }
            for n in notifications
        ],
    )


@router.patch("/claims/{claim_id}/status", response_model=StatusUpdateOut)
def update_status(claim_id: str, payload: StatusUpdateIn, db: Session = Depends(get_db)):
    """Controlled status transition (see API.md for the matrix).

    - 409 if the claim is terminal or `expected_status` no longer matches
      (someone else moved it first — optimistic locking).
    - 422 for unknown/automated statuses, disallowed transitions, or a
      rejection without a reason.
    """
    claim = workflow_service.get_claim_or_404(db, claim_id)
    event = workflow_service.update_status(db, claim, payload)
    return StatusUpdateOut(
        claim_id=claim.claim_id,
        previous_status=event.from_status,
        status=claim.status,
        status_updated_at=claim.status_updated_at,
    )


@router.post("/claims/{claim_id}/documents", response_model=DocumentsOut)
def submit_documents(claim_id: str, payload: DocumentSubmitIn, db: Session = Depends(get_db)):
    """Checklist document submission. Customer requests must include their
    matching policy_no. DOCS_PENDING claims whose checklist becomes complete
    move to MANUAL_REVIEW (provisional until Level 2 re-evaluation)."""
    claim = workflow_service.get_claim_or_404(db, claim_id)
    claim = workflow_service.submit_documents(db, claim, payload)
    return DocumentsOut(
        claim_id=claim.claim_id,
        documents_submitted=claim.documents_submitted,
        missing_documents=missing_documents_for(claim.claim_type, claim.documents_submitted),
        status=claim.status,
    )


@router.post("/claims/{claim_id}/notes", response_model=NoteOut)
def add_note(claim_id: str, payload: NoteIn, db: Session = Depends(get_db)):
    """Add an ops note. Private to ops unless `visible_to_customer` is true."""
    claim = workflow_service.get_claim_or_404(db, claim_id)
    event = workflow_service.add_note(db, claim, payload)
    return NoteOut(claim_id=claim.claim_id, note=HistoryEventOut(
        timestamp=event.timestamp,
        actor=event.actor,
        event_type=event.event_type,
        from_status=event.from_status,
        to_status=event.to_status,
        text=event.text,
        visible_to_customer=event.visible_to_customer,
    ))


@router.put("/claims/{claim_id}/estimate", response_model=EstimateOut)
def update_estimate(claim_id: str, payload: EstimateUpdateIn, db: Session = Depends(get_db)):
    """Replace the whole estimate with the supplied lines."""
    claim = workflow_service.get_claim_or_404(db, claim_id)
    claim = workflow_service.update_estimate(db, claim, payload)
    return EstimateOut(
        claim_id=claim.claim_id,
        status=claim.status,
        estimate=[
            {"position": line.position, "item": line.item, "part_type": line.part_type, "amount_inr": line.amount_inr}
            for line in claim.lines
        ],
        estimate_total_inr=sum(line.amount_inr for line in claim.lines),
    )
