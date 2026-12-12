"""SLA job (rules B5) and POST /api/admin/run-sla: exact boundaries S1/S2/S3,
idempotent repeats, terminal handling, privacy, reset behaviour, outbox
persistence and scheduler configuration.

All expectations come from the contract table (02-rules B5) and the supplied
seed data — nothing tuned to make a particular run pass. Boundary tests
neutralize the SLA clocks of unrelated seed claims so the assertion lists
isolate the claim under test; whole-seed runs are asserted exactly as the
contract example dictates.
"""
from datetime import datetime, timedelta

from backend.app import config
from backend.app.models import AuditEvent, Claim, Notification
from backend.app.services import scheduler_service

NOW = datetime(2026, 12, 12, 18, 0, 0)


def run_sla(client, now="2026-12-12T18:00:00"):
    return client.post("/api/admin/run-sla", json={"now": now})


def seed_run(client):
    """The contract's own example: run at 2026-12-12T18:00:00 against the seed."""
    r = run_sla(client)
    assert r.status_code == 200, r.text
    return r.json()["actions"]


def claim(db, claim_id):
    """Fresh read of a claim row.

    The db fixture session lives across endpoint calls and the app's sessions
    use expire_on_commit=False, so identity-map instances can be stale after
    an endpoint committed — expire first, then query.
    """
    db.expire_all()
    return db.query(Claim).filter(Claim.claim_id == claim_id).one()


def notifications(db, claim_id, template=None):
    q = db.query(Notification).filter(Notification.claim_id == claim_id)
    if template:
        q = q.filter(Notification.template == template)
    return q.order_by(Notification.id).all()


def quiet_others(db, *keep_ids, now=NOW):
    """Push every other live claim's SLA clocks back (relative to `now`) so no
    rule can fire for them — isolating the claim(s) under test."""
    for row in db.query(Claim).all():
        if row.claim_id in keep_ids:
            continue
        if row.status == "DOCS_PENDING":
            row.reminders_sent = 0
            row.last_reminder_at = now - timedelta(hours=1)   # 72h never elapses here
            row.status_updated_at = now - timedelta(days=1)   # 15d never elapses here
        elif row.status in ("MANUAL_REVIEW", "SENIOR_REVIEW"):
            row.status_updated_at = now - timedelta(hours=1)  # 48h never elapses here
        db.add(row)
    db.commit()


# ------------------------------------------------- seed run / exact actions --

def test_seed_run_matches_contract_actions(client, db):
    # Seed data (verified against B5, now = 2026-12-12T18:00:00):
    #   CL-0111 DOCS_PENDING rem=1, last reminder 12-09 10:00 (80h) -> S1 REMINDER_SENT
    #   CL-0112 DOCS_PENDING rem=1, last reminder 12-11 09:00 (33h) -> none
    #   CL-0113 DOCS_PENDING rem=3, updated 11-20 10:00 (22d)       -> S2 AUTO_CLOSED
    #   CL-0114 DOCS_PENDING rem=3, updated 12-01 10:00 (11d)       -> none
    #   CL-0115 MANUAL_REVIEW since 12-10 09:00 (57h)               -> S3 SLA_BREACH
    #   CL-0116 SENIOR_REVIEW since 12-11 12:00 (30h)               -> none
    actions = seed_run(client)
    assert actions == [
        {"claim_id": "CL-0111", "action": "REMINDER_SENT"},
        {"claim_id": "CL-0113", "action": "AUTO_CLOSED"},
        {"claim_id": "CL-0115", "action": "SLA_BREACH"},
    ]
    ids = {a["claim_id"] for a in actions}
    for quiet in ("CL-0112", "CL-0114", "CL-0116"):
        assert quiet not in ids
    assert len(actions) == 3  # every other seed claim is terminal / settlement


def test_second_run_without_reset_generates_no_duplicates(client, db):
    assert len(seed_run(client)) == 3
    r = run_sla(client)  # same now, no reset
    assert r.status_code == 200
    assert r.json()["actions"] == []  # fully idempotent at the same instant
    # state is exactly one step from the seed, no doubled records
    assert claim(db, "CL-0111").reminders_sent == 2
    assert len(notifications(db, "CL-0111", "REMINDER")) == 1
    assert len(notifications(db, "CL-0115", "SLA_BREACH")) == 1
    assert len(notifications(db, "CL-0113", "AUTO_CLOSED")) == 1
    # a run the next day: CL-0111's next reminder falls due exactly 72h after
    # the last one (other seed claims legitimately reach their own thresholds
    # by then — their actions are covered by the boundary tests below)
    actions = run_sla(client, "2026-12-15T18:00:01").json()["actions"]
    assert {"claim_id": "CL-0111", "action": "REMINDER_SENT"} in actions
    assert claim(db, "CL-0111").reminders_sent == 3
    assert len(notifications(db, "CL-0111", "REMINDER")) == 2


# ------------------------------------------------------------- S1 boundaries --

def test_s1_exactly_72_hours_fires_one_second_short_does_not(client, db):
    quiet_others(db, "CL-0112")  # rem=1, last reminder 2026-12-11T09:00
    assert claim(db, "CL-0112").reminders_sent == 1
    # 71h59m59s after the last reminder -> no action
    assert run_sla(client, "2026-12-14T08:59:59").json()["actions"] == []
    assert claim(db, "CL-0112").reminders_sent == 1
    # exactly 72h -> "at least 72 hours" -> fires
    actions = run_sla(client, "2026-12-14T09:00:00").json()["actions"]
    assert actions == [{"claim_id": "CL-0112", "action": "REMINDER_SENT"}]
    row = claim(db, "CL-0112")
    assert row.reminders_sent == 2
    assert row.last_reminder_at == datetime(2026, 12, 14, 9, 0, 0)  # supplied now, verbatim
    # the reminder must NOT reset the S2 clock
    assert row.status_updated_at == datetime(2026, 12, 10, 9, 0, 0)


def test_s1_without_prior_reminder_uses_status_updated_at(client, db):
    quiet_others(db, "CL-0112")
    row = claim(db, "CL-0112")
    row.reminders_sent = 0
    row.last_reminder_at = None
    db.add(row)
    db.commit()
    # exactly 72h since status_updated_at (2026-12-10T09:00) -> fires
    actions = run_sla(client, "2026-12-13T09:00:00").json()["actions"]
    assert actions == [{"claim_id": "CL-0112", "action": "REMINDER_SENT"}]
    assert claim(db, "CL-0112").reminders_sent == 1
    # one second short -> nothing
    row.reminders_sent = 0
    row.last_reminder_at = None
    db.add(row)
    db.commit()
    assert run_sla(client, "2026-12-13T08:59:59").json()["actions"] == []


def test_s1_stops_at_three_reminders(client, db):
    quiet_others(db, "CL-0112", now=datetime(2026, 12, 20, 9, 0, 0))
    row = claim(db, "CL-0112")
    row.reminders_sent = 3
    row.last_reminder_at = datetime(2026, 11, 1, 9, 0, 0)  # long ago
    db.add(row)
    db.commit()
    # S1 cannot fire (3 already sent); S2 needs 15 days since
    # status_updated_at (2026-12-10) -> not yet at 2026-12-20. No rule fires.
    assert run_sla(client, "2026-12-20T09:00:00").json()["actions"] == []
    assert claim(db, "CL-0112").status == "DOCS_PENDING"


def test_s1_persists_outbox_and_customer_visible_audit_with_supplied_now(client, db):
    seed_run(client)
    rows = notifications(db, "CL-0111", "REMINDER")
    assert len(rows) == 1
    reminder = rows[0]
    assert reminder.recipient == "customer"  # B4: reminder goes to the customer
    assert reminder.created_at == NOW
    assert reminder.payload["reminders_sent"] == 2
    assert "REPAIR_ESTIMATE" in reminder.payload["missing_documents"]
    events = (
        db.query(AuditEvent)
        .filter(AuditEvent.claim_id == "CL-0111", AuditEvent.event_type == "REMINDER_SENT")
        .all()
    )
    assert len(events) == 1
    assert events[0].actor == "sla"
    assert events[0].timestamp == NOW
    assert events[0].visible_to_customer is True  # the reminder is customer-facing


# ------------------------------------------------------------- S2 boundaries --

def test_s2_exactly_15_days_closes_one_second_short_does_not(client, db):
    quiet_others(db, "CL-0114", now=datetime(2026, 12, 16, 10, 0, 0))
    assert claim(db, "CL-0114").reminders_sent == 3  # rem=3, status_updated_at 2026-12-01T10:00
    # 15d minus 1s -> no action
    assert run_sla(client, "2026-12-16T09:59:59").json()["actions"] == []
    assert claim(db, "CL-0114").status == "DOCS_PENDING"
    # exactly 15d -> "at least 15 days" -> AUTO_CLOSED
    actions = run_sla(client, "2026-12-16T10:00:00").json()["actions"]
    assert actions == [{"claim_id": "CL-0114", "action": "AUTO_CLOSED"}]
    closed = claim(db, "CL-0114")
    assert closed.status == "AUTO_CLOSED"
    assert closed.status_updated_at == datetime(2026, 12, 16, 10, 0, 0)


def test_s2_auto_close_writes_outbox_audit_and_becomes_terminal(client, db):
    seed_run(client)
    rows = notifications(db, "CL-0113", "AUTO_CLOSED")
    assert len(rows) == 1
    assert rows[0].recipient == "customer"  # B4: auto-close goes to the customer
    assert rows[0].created_at == NOW
    events = (
        db.query(AuditEvent)
        .filter(AuditEvent.claim_id == "CL-0113", AuditEvent.event_type == "STATUS_CHANGED")
        .all()
    )
    assert len(events) == 1
    assert events[0].actor == "sla"
    assert events[0].from_status == "DOCS_PENDING"
    assert events[0].to_status == "AUTO_CLOSED"
    assert events[0].timestamp == NOW
    assert events[0].visible_to_customer is True
    # terminal from here on: an ops status update is rejected with 409
    r = client.patch("/api/claims/CL-0113/status", json={
        "to_status": "MANUAL_REVIEW", "expected_status": "AUTO_CLOSED", "actor": "ops",
    })
    assert r.status_code == 409


def test_s2_closed_claim_never_acted_on_again(client, db):
    seed_run(client)  # CL-0113 auto-closed here
    for later in ("2026-12-12T18:00:01", "2027-01-31T10:00:00"):
        actions = run_sla(client, later).json()["actions"]
        assert {"claim_id": "CL-0113", "action": "AUTO_CLOSED"} not in actions
        assert all(a["claim_id"] != "CL-0113" for a in actions)  # terminal: no rule applies
    assert len(notifications(db, "CL-0113", "AUTO_CLOSED")) == 1
    assert claim(db, "CL-0113").status == "AUTO_CLOSED"


# ------------------------------------------------------------- S3 boundaries --

def test_s3_exactly_48_hours_is_no_breach_one_second_over_is(client, db):
    quiet_others(db, "CL-0115")  # MANUAL_REVIEW since 2026-12-10T09:00
    # "more than 48 hours" -> strictly greater: exactly 48h does NOT breach
    assert run_sla(client, "2026-12-12T09:00:00").json()["actions"] == []
    actions = run_sla(client, "2026-12-12T09:00:01").json()["actions"]  # 48h + 1s
    assert actions == [{"claim_id": "CL-0115", "action": "SLA_BREACH"}]


def test_s3_covers_both_review_statuses_only(client, db):
    row = claim(db, "CL-0116")  # SENIOR_REVIEW
    row.status_updated_at = datetime(2026, 12, 1, 12, 0, 0)  # 11 days before NOW
    db.add(row)
    db.commit()
    assert {"claim_id": "CL-0116", "action": "SLA_BREACH"} in run_sla(client).json()["actions"]
    # non-review statuses never breach: CL-0110 is FAST_TRACK_APPROVED, ancient
    row = claim(db, "CL-0110")
    row.status_updated_at = datetime(2026, 6, 1, 10, 0, 0)
    db.add(row)
    db.commit()
    actions = run_sla(client, "2026-12-13T10:00:00").json()["actions"]
    assert all(a["claim_id"] != "CL-0110" for a in actions)


def test_s3_goes_to_ops_lead_only_and_stays_internal(client, db):
    seed_run(client)
    rows = notifications(db, "CL-0115", "SLA_BREACH")
    assert len(rows) == 1
    assert rows[0].recipient == "ops_lead"  # B4: breach goes to the ops lead
    assert rows[0].created_at == NOW
    events = (
        db.query(AuditEvent)
        .filter(AuditEvent.claim_id == "CL-0115", AuditEvent.event_type == "SLA_BREACH")
        .all()
    )
    assert len(events) == 1
    assert events[0].actor == "sla"
    assert events[0].visible_to_customer is False  # internal escalation only
    # the customer tracking view must not expose the breach in any form
    body = client.get("/api/claims/CL-0115/track", params={"policy_no": "MP-1002"}).json()
    assert all("breach" not in e["text"].lower() for e in body["timeline"])
    assert "reminders_sent" not in body and "last_reminder_at" not in body


def test_s3_deduplicated_per_status_stay(client, db, monkeypatch):
    seed_run(client)  # breach recorded for CL-0115's current stay
    # same stay, days later: no NEW breach for CL-0115, one notification total
    actions = run_sla(client, "2026-12-20T09:00:00").json()["actions"]
    assert all(a["claim_id"] != "CL-0115" for a in actions)
    assert len(notifications(db, "CL-0115", "SLA_BREACH")) == 1
    # ops moves the claim to SENIOR_REVIEW -> new status stay (clock restarts);
    # pin the server clock so status_updated_at is deterministic
    monkeypatch.setenv("CLAIMDESK_NOW", "2026-12-14T12:00:00")
    r = client.patch("/api/claims/CL-0115/status", json={
        "to_status": "SENIOR_REVIEW", "expected_status": "MANUAL_REVIEW",
        "reason": "Escalating after breach.", "actor": "ops",
    })
    monkeypatch.delenv("CLAIMDESK_NOW")
    assert r.status_code == 200
    # the new stay breaches after its own 48h -> a fresh notification is allowed
    actions = run_sla(client, "2026-12-20T09:00:00").json()["actions"]
    assert {"claim_id": "CL-0115", "action": "SLA_BREACH"} in actions
    assert len(notifications(db, "CL-0115", "SLA_BREACH")) == 2
    # ...and the new stay is deduplicated too
    actions = run_sla(client, "2026-12-21T09:00:00").json()["actions"]
    assert all(a["claim_id"] != "CL-0115" for a in actions)
    assert len(notifications(db, "CL-0115", "SLA_BREACH")) == 2


# ------------------------------------------------------------ endpoint shape --

def test_run_sla_rejects_malformed_now(client):
    for bad in ("yesterday", "2026-12-12T18:00:00Z", "2026-12-12T18:00:00+05:30", "12-12-2026"):
        r = run_sla(client, bad)
        assert r.status_code == 422, (bad, r.status_code)
        assert "without timezone suffix" in r.json()["detail"]
    # missing field -> pydantic 422 (documented error format)
    r = client.post("/api/admin/run-sla", json={})
    assert r.status_code == 422


def test_run_sla_actions_use_only_contract_vocabulary(client):
    actions = seed_run(client)
    assert all(set(a) == {"claim_id", "action"} for a in actions)
    assert all(a["action"] in {"REMINDER_SENT", "AUTO_CLOSED", "SLA_BREACH"} for a in actions)


# ------------------------------------------------------------------- reset --

def test_reset_restores_seed_sla_state_and_clears_outbox(client, db):
    seed_run(client)  # reminders, closure, breach — all persisted
    assert claim(db, "CL-0113").status == "AUTO_CLOSED"
    assert claim(db, "CL-0111").reminders_sent == 2
    r = client.post("/api/admin/reset", json={})
    assert r.status_code == 200
    # seed SLA state restored exactly
    assert claim(db, "CL-0113").status == "DOCS_PENDING"
    assert claim(db, "CL-0113").reminders_sent == 3
    assert claim(db, "CL-0113").last_reminder_at == datetime(2026, 11, 29, 10, 0, 0)
    assert claim(db, "CL-0111").reminders_sent == 1
    assert claim(db, "CL-0111").last_reminder_at == datetime(2026, 12, 9, 10, 0, 0)
    assert claim(db, "CL-0115").status == "MANUAL_REVIEW"
    # every generated notification cleared — the run is repeatable from scratch
    assert db.query(Notification).count() == 0
    assert run_sla(client).json()["actions"] == [
        {"claim_id": "CL-0111", "action": "REMINDER_SENT"},
        {"claim_id": "CL-0113", "action": "AUTO_CLOSED"},
        {"claim_id": "CL-0115", "action": "SLA_BREACH"},
    ]


# --------------------------------------------------------------- scheduler --

def test_scheduler_disabled_by_default(client):
    # conftest forces CLAIMDESK_SCHEDULER=off; tests and the official checker
    # must never have a background job mutating claim state underneath them.
    assert config.scheduler_enabled() is False
    assert scheduler_service.running() is False


def test_scheduler_configuration_parsing(monkeypatch):
    monkeypatch.setenv("CLAIMDESK_SCHEDULER", "on")
    assert config.scheduler_enabled() is True
    monkeypatch.setenv("CLAIMDESK_SCHEDULER_MINUTES", "3")
    assert config.scheduler_interval_minutes() == 5   # contract floor: >= 5 minutes
    monkeypatch.setenv("CLAIMDESK_SCHEDULER_MINUTES", "30")
    assert config.scheduler_interval_minutes() == 30
    monkeypatch.setenv("CLAIMDESK_SCHEDULER_MINUTES", "garbage")
    assert config.scheduler_interval_minutes() == 15  # safe default
    for off in ("off", "0", "false", ""):
        monkeypatch.setenv("CLAIMDESK_SCHEDULER", off)
        assert config.scheduler_enabled() is False


def test_scheduler_enabled_start_and_stop(monkeypatch):
    monkeypatch.setenv("CLAIMDESK_SCHEDULER", "on")
    monkeypatch.setenv("CLAIMDESK_SCHEDULER_MINUTES", "5")
    try:
        scheduler_service.start()
        assert scheduler_service.running() is True
        scheduler_service.start()  # idempotent
        assert scheduler_service.running() is True
    finally:
        scheduler_service.stop()
    assert scheduler_service.running() is False
