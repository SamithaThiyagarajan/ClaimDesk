"""Level 2 API behaviour: engine-driven filing responses, re-evaluation when
documents/estimates change, notification outbox persistence, re-evaluation
policy (human decisions preserved) and customer-safe exposure of payouts."""
from backend.app.models import AuditEvent, Notification
from backend.tests.test_claim_create import practice_claim
from backend.tests.test_queue_priority import review_claim  # engine MANUAL_REVIEW (early claim)


def outbox(db, claim_id):
    return (
        db.query(Notification)
        .filter(Notification.claim_id == claim_id)
        .order_by(Notification.id)
        .all()
    )


def triage_events(db, claim_id):
    return (
        db.query(AuditEvent)
        .filter(AuditEvent.claim_id == claim_id, AuditEvent.event_type == "TRIAGE")
        .all()
    )


def test_filing_queues_notifications_in_outbox(client, db):
    body = client.post("/api/claims", json=practice_claim(claim_id="L2-1")).json()
    assert body["status"] == "FAST_TRACK_APPROVED"
    assert body["notifications"] == ["ACK", "APPROVED"]
    rows = outbox(db, "L2-1")
    assert [r.template for r in rows] == ["ACK", "APPROVED"]
    assert all(r.recipient == "customer" for r in rows)
    approved = rows[1]
    assert approved.payload == {"estimated_payable_inr": 6750}  # B4: APPROVED carries the amount
    # nothing is really sent; the outbox is the record
    assert approved.created_at is not None


def test_reject_recommended_queues_no_customer_notification(client, db):
    body = client.post("/api/claims", json=practice_claim(
        claim_id="L2-R2",
        declarations={"driver_had_valid_licence": False, "alcohol_involved": False,
                      "commercial_use": False, "cause": "collision"},
    )).json()
    assert body["status"] == "REJECT_RECOMMENDED"
    assert body["notifications"] == ["ACK"]  # B4: a human must confirm first
    assert [r.template for r in outbox(db, "L2-R2")] == ["ACK"]


def test_document_completion_reevaluates_to_fast_track(client, db):
    filed = client.post("/api/claims", json=practice_claim(
        claim_id="L2-2", documents_submitted=["RC"],
    )).json()
    assert filed["status"] == "DOCS_PENDING"
    assert filed["notifications"] == ["ACK", "DOCS_MISSING"]
    assert filed["missing_documents"] == ["DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"]
    assert filed["estimated_payable_inr"] == 6750  # provisional payout kept by R3

    r = client.post("/api/claims/L2-2/documents", json={
        "documents": ["DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
        "actor": "customer", "policy_no": "MP-1006",
    })
    assert r.status_code == 200
    assert r.json()["status"] == "FAST_TRACK_APPROVED"  # engine: R3 no longer holds -> R7

    # outbox grew by exactly the status-change notification (event-based B4)
    assert [t.template for t in outbox(db, "L2-2")] == ["ACK", "DOCS_MISSING", "APPROVED"]
    events = (
        db.query(AuditEvent)
        .filter(AuditEvent.claim_id == "L2-2")
        .order_by(AuditEvent.id)
        .all()
    )
    status_events = [e for e in events if e.event_type == "STATUS_CHANGED"]
    assert len(status_events) == 1
    assert status_events[0].actor == "engine"
    assert status_events[0].from_status == "DOCS_PENDING"
    assert status_events[0].to_status == "FAST_TRACK_APPROVED"
    assert status_events[0].visible_to_customer is True
    # the internal decision record stays ops-only
    assert len(triage_events(db, "L2-2")) == 2  # filing + re-evaluation
    assert all(e.visible_to_customer is False for e in triage_events(db, "L2-2"))


def test_estimate_increase_demotes_fast_track_to_review(client, db):
    filed = client.post("/api/claims", json=practice_claim(claim_id="L2-3")).json()
    assert filed["status"] == "FAST_TRACK_APPROVED"

    r = client.put("/api/claims/L2-3/estimate", json={
        "estimate": [{"item": "Shell", "part_type": "glass", "amount_inr": 27000}],
        "actor": "ops",
    })
    assert r.status_code == 200
    # payout 27000 - 1000 = 26000 > 25000 -> the automated approval no longer holds
    assert r.json()["status"] == "MANUAL_REVIEW"
    detail = client.get("/api/claims/L2-3").json()
    assert detail["matched_rule_id"] == "R8"
    assert detail["estimated_payable_inr"] == 26000
    assert detail["decision_breakdown"]["total_after_depreciation_inr"] == 27000  # pre-deductible
    assert detail["decision_breakdown"]["deductible_inr"] == 1000


def test_estimate_change_refreshes_human_held_review_without_moving_status(client, db):
    # CL-0115: seed MANUAL_REVIEW (a human-owned state). The engine would
    # fast-track the new small estimate, but re-evaluation must not override
    # the human placement — financials refresh, status and SLA clock stay.
    before = client.get("/api/claims/CL-0115").json()
    r = client.put("/api/claims/CL-0115/estimate", json={
        "estimate": [{"item": "Windshield", "part_type": "glass", "amount_inr": 5000}],
        "actor": "ops",
    })
    assert r.status_code == 200
    after = client.get("/api/claims/CL-0115").json()
    assert after["status"] == "MANUAL_REVIEW"                     # unchanged
    assert after["status_updated_at"] == before["status_updated_at"]  # SLA clock untouched
    assert after["matched_rule_id"] == "R7"                       # engine opinion recorded
    assert after["estimated_payable_inr"] == 4000                 # fresh financials
    assert outbox(db, "CL-0115") == []                            # no notifications on refresh
    assert len(triage_events(db, "CL-0115")) == 1                 # one internal record


def test_ncb_decision_retriages_when_estimate_changes(client, db):
    # MP-1006: NCB stake = 50% x 8000 = 4000. glass 2500 -> payout 1500 < 4000 -> R6.
    filed = client.post("/api/claims", json=practice_claim(
        claim_id="L2-4",
        estimate=[{"item": "Windshield", "part_type": "glass", "amount_inr": 2500}],
    )).json()
    assert filed["status"] == "CUSTOMER_CONFIRMATION_PENDING"
    assert filed["flags"] == ["NCB_ADVISORY"]
    assert filed["notifications"] == ["ACK", "NCB_ADVISORY"]

    # still below the stake: refresh only, status held
    client.put("/api/claims/L2-4/estimate", json={
        "estimate": [{"item": "Windshield", "part_type": "glass", "amount_inr": 3000}],
    })
    assert client.get("/api/claims/L2-4").json()["status"] == "CUSTOMER_CONFIRMATION_PENDING"

    # above the stake: payout 5000 -> R6 no longer matches -> fast-track
    r = client.put("/api/claims/L2-4/estimate", json={
        "estimate": [{"item": "Windshield", "part_type": "glass", "amount_inr": 6000}],
    })
    assert r.json()["status"] == "FAST_TRACK_APPROVED"
    assert [t.template for t in outbox(db, "L2-4")] == ["ACK", "NCB_ADVISORY", "APPROVED"]
    assert outbox(db, "L2-4")[2].payload == {"estimated_payable_inr": 5000}


def test_human_approved_claim_is_not_reevaluated(client, db):
    filed = client.post("/api/claims", json=review_claim(claim_id="L2-5")).json()
    assert filed["status"] == "MANUAL_REVIEW"
    r = client.patch("/api/claims/L2-5/status", json={
        "to_status": "APPROVED", "expected_status": "MANUAL_REVIEW", "reason": "Verified with garage.",
    })
    assert r.status_code == 200
    triage_before = len(triage_events(db, "L2-5"))

    client.put("/api/claims/L2-5/estimate", json={
        "estimate": [{"item": "Panel", "part_type": "metal", "amount_inr": 30000}],
    })
    # APPROVED is a confirmed human decision: estimate updates replace the
    # lines but never re-triage the claim
    assert len(triage_events(db, "L2-5")) == triage_before
    detail = client.get("/api/claims/L2-5").json()
    assert detail["status"] == "APPROVED"
    assert detail["matched_rule_id"] == "R5"  # decision fields frozen at the human outcome


def test_customer_track_exposes_payout_only_where_rules_allow(client):
    fast = client.post("/api/claims", json=practice_claim(claim_id="L2-6")).json()
    body = client.get("/api/claims/L2-6/track", params={"policy_no": "MP-1006"}).json()
    assert body["status"] == "FAST_TRACK_APPROVED"
    assert body["estimated_payable_inr"] == 6750   # B4 tells the customer this amount
    assert body["ncb_at_stake_inr"] is None
    for internal in ("flags", "matched_rule_id", "decision_reason", "decision_breakdown"):
        assert internal not in body

    # L2-7/L2-8 use an incident date far from L2-6 and from the MP-1006 seed
    # claims, so no duplicate flag perturbs the rule under test.
    ncb = client.post("/api/claims", json=practice_claim(
        claim_id="L2-7",
        incident_date="2026-09-01",
        reported_at="2026-09-01T10:00:00",
        estimate=[{"item": "Windshield", "part_type": "glass", "amount_inr": 2500}],
    )).json()
    assert ncb["status"] == "CUSTOMER_CONFIRMATION_PENDING"
    body = client.get("/api/claims/L2-7/track", params={"policy_no": "MP-1006"}).json()
    assert body["estimated_payable_inr"] == 1500   # B4: the NCB advisory carries both figures
    assert body["ncb_at_stake_inr"] == 4000

    docs = client.post("/api/claims", json=practice_claim(
        claim_id="L2-8",
        incident_date="2026-09-01",
        reported_at="2026-09-01T10:00:00",
        documents_submitted=["RC"],
    )).json()
    assert docs["status"] == "DOCS_PENDING"
    body = client.get("/api/claims/L2-8/track", params={"policy_no": "MP-1006"}).json()
    assert body["estimated_payable_inr"] is None   # provisional payout stays private
