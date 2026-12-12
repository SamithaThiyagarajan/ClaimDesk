"""Customer tracking view.

Two privacy rules:
1. The customer must prove the claim is theirs (policy number must match).
2. Only customer-safe fields and customer-visible audit events are returned.

Customer-facing status messages are generated HERE, separately from the
internal state machine — the internal reason (flags, engine reasoning) never
reaches the customer. Notably, REJECT_RECOMMENDED is deliberately worded
neutrally because rules B4 forbid telling the customer about a rejection
before a human confirms it.
"""
from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.app import constants
from backend.app.models import AuditEvent, Claim, Garage, Policy
from backend.app.services.claim_service import missing_documents_for
from backend.app.services.workflow_service import get_claim_or_404

CUSTOMER_STATUS_MESSAGES = {
    "DOCS_PENDING": "We need a few documents from you before we can review your claim.",
    "MANUAL_REVIEW": "Your claim is with our claims team for review.",
    "SENIOR_REVIEW": "A senior claims specialist is reviewing your claim.",
    "APPROVED": "Good news — your claim has been approved.",
    "FAST_TRACK_APPROVED": "Good news — your claim has been approved on fast track.",
    # B4: a rejection must be confirmed by a human before the customer is told,
    # so this status is described without the word "reject".
    "REJECT_RECOMMENDED": "Your claim is going through final verification.",
    "CUSTOMER_CONFIRMATION_PENDING": "We need your decision before we can proceed — see the note from our team.",
    "SETTLED": "Your claim has been settled.",
    "REJECTED": "Your claim was not approved. Check the update from our team for details.",
    "AUTO_CLOSED": "Your claim was closed automatically because the required documents were not received in time.",
}

CUSTOMER_NEXT_STEPS = {
    "DOCS_PENDING": [
        "Check the missing documents list below.",
        "Share them with our team or hand them to your garage.",
        "Your review starts as soon as the checklist is complete.",
    ],
    "MANUAL_REVIEW": [
        "No action is needed from you right now.",
        "We will update you here as soon as the review completes.",
    ],
    "SENIOR_REVIEW": [
        "No action is needed from you right now.",
        "A senior specialist is on it; you will see the outcome here.",
    ],
    "APPROVED": ["Your claim amount is being processed for settlement."],
    "FAST_TRACK_APPROVED": ["Your claim amount is being processed for settlement."],
    "REJECT_RECOMMENDED": ["Our team is completing final checks. You do not need to do anything."],
    "CUSTOMER_CONFIRMATION_PENDING": [
        "Our team will contact you about your no-claim bonus choice.",
        "Your decision decides whether claiming is worth it for you.",
    ],
    "SETTLED": ["Payment is done. Keep this claim's documents for your records."],
    "REJECTED": ["Read the reason from our team below.", "If something looks wrong, contact our support team."],
    "AUTO_CLOSED": ["Documents were not received in time.", "Contact our support team if you still need this claim."],
}


def build_track_view(db: Session, claim_id: str, policy_no: str) -> dict:
    claim: Claim = get_claim_or_404(db, claim_id)
    if policy_no != claim.policy_no:
        raise HTTPException(
            403,
            "This claim does not belong to the given policy number. "
            "Please check the policy number on your policy document.",
        )

    policy = db.query(Policy).filter(Policy.policy_no == claim.policy_no).first()
    garage = db.query(Garage).filter(Garage.garage_id == claim.garage_id).first()
    required = list(constants.REQUIRED_DOCUMENTS[claim.claim_type])
    missing = missing_documents_for(claim.claim_type, claim.documents_submitted)

    events = (
        db.query(AuditEvent)
        .filter(AuditEvent.claim_id == claim.claim_id, AuditEvent.visible_to_customer.is_(True))
        .order_by(AuditEvent.timestamp, AuditEvent.id)
        .all()
    )

    settled_amount = (
        claim.approved_amount_inr
        if claim.status in constants.APPROVED_STATUSES and claim.approved_amount_inr is not None
        else None
    )

    # Level 2, customer-safe by construction: the payout figure appears only
    # where the rules themselves tell the customer the amount (B4) — the
    # fast-track approval and the NCB decision. Flags, the matched rule and
    # the financial breakdown are internal and never exposed here; a
    # DOCS_PENDING payout stays provisional and private to avoid anchoring.
    ncb_at_stake = (claim.decision_breakdown or {}).get("ncb_at_stake_inr")
    estimated_payable = (
        claim.estimated_payable_inr
        if claim.status in ("FAST_TRACK_APPROVED", "CUSTOMER_CONFIRMATION_PENDING")
        else None
    )

    return {
        "claim_id": claim.claim_id,
        "claim_type": claim.claim_type,
        "status": claim.status,
        "status_message": CUSTOMER_STATUS_MESSAGES.get(claim.status, "Your claim is being processed."),
        "next_steps": CUSTOMER_NEXT_STEPS.get(claim.status, ["Our team will update you here."]),
        "incident_date": claim.incident_date,
        "reported_at": claim.reported_at,
        "status_updated_at": claim.status_updated_at,
        "policy": {
            "policy_no": claim.policy_no,
            "vehicle": {
                "make_model": policy.vehicle_make_model if policy else "",
                "reg_no": policy.vehicle_reg_no if policy else "",
            },
        },
        "garage": {
            "name": garage.name if garage else "",
            "city": garage.city if garage else "",
            "network": garage.network if garage else False,
        },
        "documents": {
            "required": required,
            "submitted": claim.documents_submitted,
            "missing": missing,
        },
        "estimate_total_inr": sum(line.amount_inr for line in claim.lines),
        "settled_amount_inr": settled_amount,
        "estimated_payable_inr": estimated_payable,
        "ncb_at_stake_inr": ncb_at_stake if claim.status == "CUSTOMER_CONFIRMATION_PENDING" else None,
        "timeline": [
            {
                "timestamp": event.timestamp,
                "from_status": event.from_status,
                "to_status": event.to_status,
                "text": event.text,
            }
            for event in events
        ],
    }
