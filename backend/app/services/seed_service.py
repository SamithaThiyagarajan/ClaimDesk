"""Seeding and reset.

Two entry points:
- seed_if_empty(db): on first startup, load policies/garages/seed claims when
  the database is empty. Existing data is never touched on restart.
- reset_to_seed(db): wipe all six tables and reload the exact original seed
  data in ONE transaction (the route commits once at the end).

Seeded claims are inserted verbatim — including statuses, approved amounts
and SLA timestamps — with no invented audit events or notifications.
"""
import json
from datetime import date, datetime
from typing import Optional

from sqlalchemy.orm import Session

from backend.app import config
from backend.app.models import AuditEvent, Claim, EstimateLine, Garage, Notification, Policy


def _load_json(path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _parse_date(value: str) -> date:
    return date.fromisoformat(value)


def _parse_dt(value: Optional[str]) -> Optional[datetime]:
    return datetime.fromisoformat(value) if value else None


def _insert_seed(db: Session) -> dict:
    """Insert policies, garages and seed claims (no commit — caller owns the transaction)."""
    policies_payload = _load_json(config.POLICIES_FILE)["policies"]
    garages_payload = _load_json(config.GARAGES_FILE)["garages"]
    claims_payload = _load_json(config.SEED_CLAIMS_FILE)["claims"]

    for p in policies_payload:
        db.add(Policy(
            policy_no=p["policy_no"],
            holder_first_name=p["holder_first_name"],
            city=p["city"],
            vehicle_make_model=p["vehicle"]["make_model"],
            vehicle_reg_no=p["vehicle"]["reg_no"],
            first_registration_date=_parse_date(p["vehicle"]["first_registration_date"]),
            idv_inr=p["idv_inr"],
            start_date=_parse_date(p["start_date"]),
            end_date=_parse_date(p["end_date"]),
            zero_dep_addon=p["zero_dep_addon"],
            ncb_percent=p["ncb_percent"],
            base_od_premium_inr=p["base_od_premium_inr"],
        ))

    for g in garages_payload:
        db.add(Garage(garage_id=g["garage_id"], name=g["name"], city=g["city"], network=g["network"]))

    line_count = 0
    for c in claims_payload:
        claim = Claim(
            claim_id=c["claim_id"],
            policy_no=c["policy_no"],
            garage_id=c["garage_id"],
            claim_type=c["claim_type"],
            incident_date=_parse_date(c["incident_date"]),
            reported_at=_parse_dt(c["reported_at"]),
            description=c["description"],
            declarations=c["declarations"],
            documents_submitted=c["documents_submitted"],
            status=c["status"],
            status_updated_at=_parse_dt(c["status_updated_at"]),
            reminders_sent=c.get("reminders_sent", 0),
            last_reminder_at=_parse_dt(c.get("last_reminder_at")),
            approved_amount_inr=c.get("approved_amount_inr"),
            # evaluation fields stay empty for seeds; Level 2 computes them
            flags=None,
            missing_documents=None,
            estimated_payable_inr=None,
        )
        for position, line in enumerate(c.get("estimate", [])):
            claim.lines.append(EstimateLine(
                position=position,
                item=line["item"],
                part_type=line["part_type"],
                amount_inr=line["amount_inr"],
            ))
            line_count += 1
        db.add(claim)

    return {
        "policies": len(policies_payload),
        "garages": len(garages_payload),
        "claims": len(claims_payload),
        "estimate_lines": line_count,
    }


def seed_if_empty(db: Session) -> bool:
    """Seed on first startup only. Returns True if seeding happened."""
    exists = db.query(Policy.id).first() is not None or db.query(Claim.id).first() is not None
    if exists:
        return False
    _insert_seed(db)
    db.commit()
    return True


def reset_to_seed(db: Session) -> dict:
    """Transactional reset: clear everything, reload exact seed data.

    Deletes children (notifications, audit events, estimate lines) before
    claims; claims before policies/garages. The caller commits once, so any
    failure leaves the previous state untouched.
    """
    db.query(Notification).delete()
    db.query(AuditEvent).delete()
    db.query(EstimateLine).delete()
    db.query(Claim).delete()
    db.query(Policy).delete()
    db.query(Garage).delete()
    return _insert_seed(db)
