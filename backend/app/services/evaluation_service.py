"""Level 2 evaluation: bridge between the pure engine and persistence.

Responsibilities (all inside the CALLER's transaction — nothing here commits):
- assemble engine facts from ORM rows (claim, policy, garage, sibling claims),
- apply an EngineDecision to the claim (fields + status + audit + notifications),
- re-evaluate existing claims when documents/estimates change, honouring the
  re-evaluation policy (STATUS_MAY_MOVE / REFRESH_ONLY below).

Explainability: every evaluation writes an internal TRIAGE audit event with
the matched rule, the full human-readable reason and the outcome, and the
claim row keeps rule id, reason and the financial breakdown (shown on the ops
detail screen).
"""
from sqlalchemy.orm import Session

from backend.app import clock
from backend.app.engine import (
    ClaimFacts,
    EngineDecision,
    EstimateLineFacts,
    OtherClaimFacts,
    PolicyFacts,
    evaluate_claim,
)
from backend.app.models import AuditEvent, Claim, Garage, Notification, Policy

# Re-evaluation policy (product decision; the contract does not spell it out):
# - the engine may MOVE a claim only while the claim sits in a status that
#   automation itself owns and no human has taken over:
#     DOCS_PENDING (documents/estimates arrive), FAST_TRACK_APPROVED and
#     CUSTOMER_CONFIRMATION_PENDING (a changed estimate re-triages the
#     automated outcome),
# - MANUAL_REVIEW / SENIOR_REVIEW / REJECT_RECOMMENDED get their financials
#   and flags refreshed but the status never moves (humans are engaged there;
#   their placements are never overwritten),
# - APPROVED / SETTLED / REJECTED / AUTO_CLOSED are never re-evaluated
#   (terminal states and confirmed human decisions).
STATUS_MAY_MOVE = ("DOCS_PENDING", "FAST_TRACK_APPROVED", "CUSTOMER_CONFIRMATION_PENDING")
REFRESH_ONLY = ("MANUAL_REVIEW", "SENIOR_REVIEW", "REJECT_RECOMMENDED")

ACTOR = "engine"


def build_facts(db: Session, claim: Claim):
    """Engine inputs from ORM rows; (claim_facts, policy_facts, network, others)
    or None when a reference row is missing (should not happen: FKs)."""
    policy = db.query(Policy).filter(Policy.policy_no == claim.policy_no).first()
    garage = db.query(Garage).filter(Garage.garage_id == claim.garage_id).first()
    if policy is None or garage is None:
        return None
    claim_facts = ClaimFacts(
        claim_id=claim.claim_id,
        policy_no=claim.policy_no,
        claim_type=claim.claim_type,
        incident_date=claim.incident_date,
        reported_at=claim.reported_at,
        declarations=dict(claim.declarations or {}),
        documents_submitted=tuple(claim.documents_submitted or ()),
        estimate=tuple(
            EstimateLineFacts(line.item, line.part_type, line.amount_inr)
            for line in claim.lines
        ),
    )
    policy_facts = PolicyFacts(
        policy_no=policy.policy_no,
        start_date=policy.start_date,
        end_date=policy.end_date,
        idv_inr=policy.idv_inr,
        zero_dep_addon=policy.zero_dep_addon,
        ncb_percent=policy.ncb_percent,
        base_od_premium_inr=policy.base_od_premium_inr,
        first_registration_date=policy.first_registration_date,
    )
    others = tuple(
        OtherClaimFacts(other.claim_id, other.status, other.incident_date)
        for other in db.query(Claim)
        .filter(Claim.policy_no == claim.policy_no, Claim.claim_id != claim.claim_id)
        .all()
    )
    return claim_facts, policy_facts, bool(garage.network), others


def apply_decision(db: Session, claim: Claim, decision: EngineDecision) -> None:
    """Persist the decision on the claim row (fields + status; no audit/
    notifications — callers add those around this)."""
    claim.status = decision.status
    claim.status_updated_at = clock.now()
    claim.flags = list(decision.flags)
    claim.missing_documents = list(decision.missing_documents)
    claim.estimated_payable_inr = decision.estimated_payable_inr
    claim.matched_rule_id = decision.rule_id
    claim.decision_reason = decision.reason
    claim.decision_breakdown = {
        **decision.breakdown,
        "ncb_at_stake_inr": decision.ncb_at_stake_inr,
    }


def _triage_event(db: Session, claim: Claim, decision: EngineDecision, note: str = "") -> None:
    """Internal (ops-only) audit event with the full explainable decision."""
    flags = f" Flags: {', '.join(decision.flags)}." if decision.flags else ""
    suffix = f" ({note})" if note else ""
    db.add(AuditEvent(
        claim_id=claim.claim_id,
        timestamp=clock.now(),
        actor=ACTOR,
        event_type="TRIAGE",
        from_status=None,
        to_status=decision.status,
        text=(
            f"Rule {decision.rule_id}: {decision.reason} "
            f"Estimated payable ₹{decision.estimated_payable_inr:,}.{flags}{suffix}"
        ),
        visible_to_customer=False,
    ))


def _customer_status_text(from_status: str, decision: EngineDecision) -> str:
    if decision.status == "FAST_TRACK_APPROVED":
        return f"Automated checks approved this claim on fast track. Estimated payout ₹{decision.estimated_payable_inr:,}."
    return f"Automated checks moved this claim from {from_status} to {decision.status}."


def _notify(db: Session, claim: Claim, template: str, payload: dict) -> str:
    """One outbox row (rules B4: nothing is really sent)."""
    db.add(Notification(
        claim_id=claim.claim_id,
        template=template,
        recipient="customer",
        created_at=clock.now(),
        payload=payload,
    ))
    return template


def _status_change_notifications(db: Session, claim: Claim, decision: EngineDecision) -> list[str]:
    """B4 templates for the status a claim has just reached (event-based, so
    re-evaluations that keep the status queue nothing)."""
    names: list[str] = []
    if decision.status == "DOCS_PENDING":
        names.append(_notify(db, claim, "DOCS_MISSING", {
            "missing_documents": list(decision.missing_documents),
        }))
    elif decision.status == "FAST_TRACK_APPROVED":
        names.append(_notify(db, claim, "APPROVED", {
            "estimated_payable_inr": decision.estimated_payable_inr,
        }))
    elif decision.status == "CUSTOMER_CONFIRMATION_PENDING":
        names.append(_notify(db, claim, "NCB_ADVISORY", {
            "estimated_payable_inr": decision.estimated_payable_inr,
            "ncb_at_stake_inr": decision.ncb_at_stake_inr,
        }))
    # SENIOR_REVIEW / MANUAL_REVIEW / REJECT_RECOMMENDED: no automatic message
    # (B4 — a human must confirm any rejection before the customer is told).
    return names


def evaluate_new_claim(db: Session, claim: Claim) -> list[str]:
    """Run triage for a freshly filed claim, persist everything and return the
    queued notification template names (the filing response field)."""
    facts = build_facts(db, claim)
    if facts is None:  # defensive: reference data always exists (FKs)
        return ["ACK"]
    decision = evaluate_claim(claim=facts[0], policy=facts[1], garage_network=facts[2],
                              other_claims=facts[3], now=clock.now())
    apply_decision(db, claim, decision)
    _triage_event(db, claim, decision, note="at filing")
    names = [_notify(db, claim, "ACK", {})]  # B4: any new claim -> customer ACK
    for template in _status_change_notifications(db, claim, decision):
        if template not in names:
            names.append(template)
    return names


def reevaluate(db: Session, claim: Claim, *, allow_status_change: bool) -> None:
    """Re-run triage for an existing claim after documents/estimates changed.

    Status movement follows REEVALUATION_POLICY: only automation-owned states
    may move (when `allow_status_change`), refresh-only states keep their
    status but get fresh flags/payout/breakdown, terminal states never get
    here (the workflow layer rejects them first).
    """
    facts = build_facts(db, claim)
    if facts is None:
        return
    decision = evaluate_claim(claim=facts[0], policy=facts[1], garage_network=facts[2],
                              other_claims=facts[3], now=clock.now())

    may_move = allow_status_change and claim.status in STATUS_MAY_MOVE
    if may_move and decision.status != claim.status:
        from_status = claim.status
        apply_decision(db, claim, decision)
        db.add(AuditEvent(
            claim_id=claim.claim_id,
            timestamp=clock.now(),
            actor=ACTOR,
            event_type="STATUS_CHANGED",
            from_status=from_status,
            to_status=decision.status,
            text=_customer_status_text(from_status, decision),
            visible_to_customer=True,
        ))
        _status_change_notifications(db, claim, decision)
        _triage_event(db, claim, decision, note=f"re-evaluated after change; {from_status} -> {decision.status}")
    else:
        # Status unchanged (engine agrees, or a human-held state): refresh the
        # financials/flags/rule fields only — status and the SLA clock
        # (status_updated_at) stay untouched.
        _apply_without_status(db, claim, decision)
        _triage_event(db, claim, decision, note="re-evaluated after change; status kept")


def _apply_without_status(db: Session, claim: Claim, decision: EngineDecision) -> None:
    """Refresh financials/flags/rule fields WITHOUT touching status or SLA
    timestamps (used for human-held review states)."""
    claim.flags = list(decision.flags)
    claim.missing_documents = list(decision.missing_documents)
    claim.estimated_payable_inr = decision.estimated_payable_inr
    claim.matched_rule_id = decision.rule_id
    claim.decision_reason = decision.reason
    claim.decision_breakdown = {
        **decision.breakdown,
        "ncb_at_stake_inr": decision.ncb_at_stake_inr,
    }
