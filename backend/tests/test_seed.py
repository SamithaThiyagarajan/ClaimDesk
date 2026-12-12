"""First-start seeding: exact counts, preserved seed fields, no duplication on restart,
and no invented history for seeded claims."""
from datetime import datetime

from backend.app.models import AuditEvent, Claim, Garage, Policy


def test_first_start_seeds_exact_counts(client, db):
    assert db.query(Policy).count() == 12
    assert db.query(Garage).count() == 11
    assert db.query(Claim).count() == 13


def test_seed_fields_preserved_verbatim(client, db):
    claim = db.query(Claim).filter(Claim.claim_id == "CL-0101").one()
    assert claim.status == "SETTLED"
    assert claim.approved_amount_inr == 18000
    assert claim.status_updated_at == datetime(2026, 2, 18, 12, 0, 0)
    assert claim.reported_at == datetime(2026, 2, 10, 19, 20, 0)
    assert claim.reminders_sent == 0
    assert claim.last_reminder_at is None
    assert claim.declarations["cause"] == "collision"
    assert claim.documents_submitted == ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"]
    assert [(l.item, l.part_type, l.amount_inr) for l in claim.lines] == [
        ("Rear bumper", "plastic", 9000),
        ("Tail lamp", "plastic", 4000),
        ("Paint", "paint", 3000),
        ("Labour", "labour", 3000),
    ]

    # SLA state carried over from the seed file
    late = db.query(Claim).filter(Claim.claim_id == "CL-0113").one()
    assert late.status == "DOCS_PENDING"
    assert late.reminders_sent == 3
    assert late.last_reminder_at == datetime(2026, 11, 29, 10, 0, 0)

    # Theft compatibility: 'total' part type line with the policy IDV as amount
    theft = db.query(Claim).filter(Claim.claim_id == "CL-0116").one()
    assert theft.status == "SENIOR_REVIEW"
    assert [(l.item, l.part_type, l.amount_inr) for l in theft.lines] == [
        ("Vehicle (theft)", "total", 380000)
    ]

    # Policy stored with all original fields
    policy = db.query(Policy).filter(Policy.policy_no == "MP-1001").one()
    assert policy.holder_first_name == "Arjun"
    assert policy.vehicle_reg_no == "KA-01-AB-1234"
    assert policy.vehicle_make_model == "Hyundai i20"
    assert policy.first_registration_date == datetime(2024, 8, 10).date()
    assert policy.idv_inr == 650000
    assert policy.zero_dep_addon is True
    assert policy.ncb_percent == 20
    assert policy.base_od_premium_inr == 14000


def test_no_invented_history_for_seed_claims(client, db):
    assert db.query(AuditEvent).count() == 0


def test_restart_does_not_duplicate(db_url):
    from backend.app.main import create_app
    from fastapi.testclient import TestClient
    from backend.app import database

    with TestClient(create_app(db_url)):
        pass  # first start seeds
    with TestClient(create_app(db_url)):
        pass  # restart must not overwrite or duplicate

    database.init_engine(db_url)
    session = database.SessionLocal()
    try:
        assert session.query(Claim).count() == 13
        assert session.query(Policy).count() == 12
        assert session.query(AuditEvent).count() == 0
    finally:
        session.close()
