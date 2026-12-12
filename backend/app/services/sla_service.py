"""SLA job — rules B5 (S1 reminders, S2 auto-close, S3 breach detection).

Runs on a schedule (services/scheduler_service.py) or on demand
(``POST /api/admin/run-sla`` with a supplied ``now``); both paths call the
same :func:`run_sla_job_serialized`, which serializes with a process-wide
lock so scheduled and on-demand runs can never overlap, and commits once
per run (claim fields + notification outbox + audit events in one
transaction).

Contract (02-rules B5, quoted):
- S1  DOCS_PENDING, fewer than 3 reminders sent, and at least 72 hours
      since the last reminder (or since status_updated_at if no reminder
      has been sent)                       -> REMINDER, reminders_sent += 1
- S2  DOCS_PENDING, 3 reminders already sent, and at least 15 days since
      status_updated_at                    -> status AUTO_CLOSED + AUTO_CLOSED
- S3  MANUAL_REVIEW or SENIOR_REVIEW, and more than 48 hours since
      status_updated_at                    -> SLA_BREACH to the ops lead

B4: REMINDER / AUTO_CLOSED go to the customer; SLA_BREACH goes to the ops
lead only and its audit event is internal (never on the customer timeline).

Implementation decisions where the contract is silent (documented in
PROJECT_STATUS.md / DECISION notes below):
- At most ONE action per claim per run, evaluated S1 -> S2 -> S3 against the
  claim's state at the start of the run (S1 must not hand a claim to S2 in
  the same breath — the customer just got a fresh reminder).
- Reminders never touch status_updated_at (it backs the S2 15-day clock and
  the "time in status" the queue shows).
- S3 is deduplicated per status stay: a breach notification is sent only if
  no SLA_BREACH notification exists for the claim with created_at >= the
  current status_updated_at. The contract does not say whether repeated
  scheduled runs should re-alert; without dedup a 5-minute schedule would
  spam the ops lead for one old claim. Ops moving the claim to another
  review status starts a new stay (new status_updated_at) and may trigger
  a fresh breach — which is the point of the rule.
- Every timestamp written by the job (last_reminder_at, status_updated_at,
  notification created_at, audit timestamps) is the SUPPLIED ``now`` — the
  job is fully deterministic for a given (db, now) pair.
"""
import logging
import threading
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from backend.app import constants
from backend.app.models import AuditEvent, Claim, Notification
from backend.app.services.claim_service import missing_documents_for

logger = logging.getLogger("claimdesk.sla")

# Serializes scheduled and on-demand runs (single process, SQLite single
# writer — a lock is exactly the right weight here).
_job_lock = threading.Lock()

ACTION_REMINDER = "REMINDER_SENT"
ACTION_AUTO_CLOSED = "AUTO_CLOSED"
ACTION_SLA_BREACH = "SLA_BREACH"


def run_sla_job_serialized(db: Session, now: datetime) -> list[dict]:
    """One full SLA pass, serialized against other runs, one commit.

    Returns the actions for the response:
    ``[{"claim_id": ..., "action": "REMINDER_SENT"|"AUTO_CLOSED"|"SLA_BREACH"}]``
    in claim_id order (deterministic for the judges and for tests).
    """
    with _job_lock:
        actions = run_sla_job(db, now)
        db.commit()
    return actions


def run_sla_job(db: Session, now: datetime) -> list[dict]:
    """Apply rules B5 to every claim against the supplied ``now`` (no commit —
    the serialized wrapper owns the transaction)."""
    actions: list[dict] = []
    claims = db.query(Claim).order_by(Claim.claim_id).all()
    for claim in claims:
        action = _apply_rules(db, claim, now)
        if action is not None:
            actions.append({"claim_id": claim.claim_id, "action": action})
    return actions


def _apply_rules(db: Session, claim: Claim, now: datetime) -> str | None:
    """One action max per claim per run (see module docstring)."""
    if claim.status == constants.STATUS_DOCS_PENDING:
        sent = claim.reminders_sent or 0
        if sent < constants.REMINDER_MAX:
            # S1: clock reference is the last reminder, or the status change
            # when no reminder has ever been sent. "At least 72 hours" -> >=.
            reference = claim.last_reminder_at or claim.status_updated_at
            if reference is not None and now - reference >= timedelta(hours=constants.REMINDER_INTERVAL_HOURS):
                _send_reminder(db, claim, now, sent + 1)
                return ACTION_REMINDER
        elif claim.status_updated_at is not None and (
            now - claim.status_updated_at >= timedelta(days=constants.AUTO_CLOSE_DAYS)
        ):
            # S2: reminders exhausted and the claim has sat untouched for
            # 15+ days. "At least 15 days" -> >=.
            _auto_close(db, claim, now)
            return ACTION_AUTO_CLOSED
    elif claim.status in ("MANUAL_REVIEW", "SENIOR_REVIEW"):
        # S3: "more than 48 hours" -> strictly greater. Deduplicated per
        # status stay (implementation decision — see module docstring).
        if claim.status_updated_at is not None and now - claim.status_updated_at > timedelta(
            hours=constants.REVIEW_SLA_HOURS
        ):
            hours = (now - claim.status_updated_at).total_seconds() / 3600
            if not _breach_already_notified(db, claim):
                _notify_breach(db, claim, now, claim.status, hours)
                return ACTION_SLA_BREACH
    return None


# ------------------------------------------------------------------ actions --

def _send_reminder(db: Session, claim: Claim, now: datetime, count: int) -> None:
    """S1: outbox REMINDER (B4 -> customer) + audit event + SLA state.

    status_updated_at deliberately untouched (S2's 15-day clock and the
    queue's time-in-status keep running)."""
    claim.reminders_sent = count
    claim.last_reminder_at = now
    # Compute from the submitted documents, not the stored column: seed rows
    # predate the column, and this is the source of truth in either case.
    missing = missing_documents_for(claim.claim_type, claim.documents_submitted or ())
    db.add(Notification(
        claim_id=claim.claim_id,
        template=constants.TEMPLATE_REMINDER,
        recipient=constants.RECIPIENT_CUSTOMER,
        created_at=now,
        payload={"missing_documents": missing, "reminders_sent": count},
    ))
    listed = f" Missing: {', '.join(missing)}." if missing else ""
    db.add(AuditEvent(
        claim_id=claim.claim_id,
        timestamp=now,
        actor=constants.SLA_ACTOR,
        event_type="REMINDER_SENT",
        from_status=None,
        to_status=None,
        text=f"Reminder {count} of {constants.REMINDER_MAX} sent to the customer about pending documents.{listed}",
        visible_to_customer=True,  # the reminder itself is customer-facing (B4)
    ))


def _auto_close(db: Session, claim: Claim, now: datetime) -> None:
    """S2: DOCS_PENDING -> AUTO_CLOSED (terminal), outbox + audit event."""
    from_status = claim.status
    claim.status = "AUTO_CLOSED"
    claim.status_updated_at = now
    db.add(Notification(
        claim_id=claim.claim_id,
        template=constants.TEMPLATE_AUTO_CLOSED,
        recipient=constants.RECIPIENT_CUSTOMER,
        created_at=now,
        payload={},
    ))
    db.add(AuditEvent(
        claim_id=claim.claim_id,
        timestamp=now,
        actor=constants.SLA_ACTOR,
        event_type="STATUS_CHANGED",
        from_status=from_status,
        to_status="AUTO_CLOSED",
        text=(
            "Automatically closed (SLA rule S2): the claim waited in "
            f"{from_status} for 15+ days after {constants.REMINDER_MAX} reminders. "
            "The customer has been notified; our team can still help if they reach out."
        ),
        visible_to_customer=True,  # B4 tells the customer about auto-close
    ))


def _notify_breach(db: Session, claim: Claim, now: datetime, status: str, hours: float) -> None:
    """S3: SLA_BREACH to the OPS LEAD only; audit event stays internal."""
    db.add(Notification(
        claim_id=claim.claim_id,
        template=constants.TEMPLATE_SLA_BREACH,
        recipient=constants.RECIPIENT_OPS_LEAD,
        created_at=now,
        payload={"status": status, "hours_in_status": round(hours, 1)},
    ))
    db.add(AuditEvent(
        claim_id=claim.claim_id,
        timestamp=now,
        actor=constants.SLA_ACTOR,
        event_type="SLA_BREACH",
        from_status=None,
        to_status=None,
        text=(
            f"SLA breach: {status} for {hours:.1f}h, more than the "
            f"{constants.REVIEW_SLA_HOURS}h limit. Ops lead notified."
        ),
        visible_to_customer=False,  # internal escalation — never on the customer timeline
    ))


def _breach_already_notified(db: Session, claim: Claim) -> bool:
    """True when an SLA_BREACH notification exists since the current status
    stay began (created_at >= status_updated_at) — dedup per status stay."""
    return (
        db.query(Notification.id)
        .filter(
            Notification.claim_id == claim.claim_id,
            Notification.template == constants.TEMPLATE_SLA_BREACH,
            Notification.created_at >= claim.status_updated_at,
        )
        .first()
        is not None
    )
