"""Status management: transition matrix, optimistic locking, rejection reasons,
automated-status protection, terminal states, audit trail."""
from datetime import datetime

from backend.app.models import AuditEvent, Claim


def transition(client, claim_id, to_status, expected=None, reason="", actor="ops"):
    return client.patch(f"/api/claims/{claim_id}/status", json={
        "to_status": to_status,
        "expected_status": expected,
        "reason": reason,
        "actor": actor,
    })


def test_manual_review_to_approved(client, db):
    before = db.query(Claim).filter(Claim.claim_id == "CL-0115").one().status_updated_at
    r = transition(client, "CL-0115", "APPROVED", expected="MANUAL_REVIEW")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["previous_status"] == "MANUAL_REVIEW"
    assert body["status"] == "APPROVED"

    claim = db.query(Claim).filter(Claim.claim_id == "CL-0115").one()
    assert claim.status == "APPROVED"
    assert claim.status_updated_at > before  # status change moves the SLA clock

    events = db.query(AuditEvent).filter(AuditEvent.claim_id == "CL-0115").all()
    assert len(events) == 1
    assert events[0].event_type == "STATUS_CHANGED"
    assert events[0].from_status == "MANUAL_REVIEW" and events[0].to_status == "APPROVED"


def test_docs_pending_to_manual_review_allowed(client):
    assert transition(client, "CL-0111", "MANUAL_REVIEW", expected="DOCS_PENDING").status_code == 200


def test_disallowed_transition_rejected(client):
    # DOCS_PENDING can only go to MANUAL_REVIEW (missing docs never => rejection)
    r = transition(client, "CL-0111", "REJECTED", expected="DOCS_PENDING", reason="docs never came")
    assert r.status_code == 422
    assert "not allowed" in r.json()["detail"]
    # unknown target status
    r = transition(client, "CL-0111", "WIBBLE", expected="DOCS_PENDING")
    assert r.status_code == 422
    assert "Unknown status" in r.json()["detail"]


def test_automated_statuses_cannot_be_assigned_manually(client):
    for auto in ("FAST_TRACK_APPROVED", "REJECT_RECOMMENDED", "CUSTOMER_CONFIRMATION_PENDING", "AUTO_CLOSED"):
        r = transition(client, "CL-0115", auto, expected="MANUAL_REVIEW")
        assert r.status_code == 422, auto
        assert "automatically" in r.json()["detail"]


def test_rejection_requires_reason(client):
    r = transition(client, "CL-0115", "REJECTED", expected="MANUAL_REVIEW", reason="")
    assert r.status_code == 422
    assert "rejection reason is required" in r.json()["detail"]
    r = transition(client, "CL-0115", "REJECTED", expected="MANUAL_REVIEW", reason="   ")
    assert r.status_code == 422
    # a real reason goes through, and the audit trail records it
    ok = transition(client, "CL-0115", "REJECTED", expected="MANUAL_REVIEW", reason="Driver unlicensed, verified with RTO.")
    assert ok.status_code == 200
    event = client.get("/api/claims/CL-0115").json()["history"][0]
    assert event["to_status"] == "REJECTED"
    assert "Reason: Driver unlicensed, verified with RTO." in event["text"]


def test_stale_expected_status_returns_409(client):
    # first move succeeds; second attempt with the same expected_status is stale
    assert transition(client, "CL-0115", "SENIOR_REVIEW", expected="MANUAL_REVIEW").status_code == 200
    r = transition(client, "CL-0115", "APPROVED", expected="MANUAL_REVIEW")
    assert r.status_code == 409
    assert "Status changed since you opened this claim" in r.json()["detail"]
    # retrying with the fresh status works
    assert transition(client, "CL-0115", "APPROVED", expected="SENIOR_REVIEW").status_code == 200


def test_terminal_states_blocked(client):
    # SETTLED seed claim: no status change, no note, no documents, no estimate
    assert transition(client, "CL-0101", "APPROVED", expected="SETTLED").status_code == 409
    assert client.post("/api/claims/CL-0101/notes", json={"text": "x"}).status_code == 409
    assert client.post("/api/claims/CL-0101/documents", json={"documents": ["RC"]}).status_code == 409
    assert client.put("/api/claims/CL-0101/estimate", json={"estimate": []}).status_code == 409
    assert "final" in transition(client, "CL-0101", "APPROVED", expected="SETTLED").json()["detail"]

    # REJECTED seed claim equally blocked
    assert transition(client, "CL-0105", "MANUAL_REVIEW", expected="REJECTED").status_code == 409

    # but approved claims can still settle
    assert transition(client, "CL-0115", "APPROVED", expected="MANUAL_REVIEW").status_code == 200
    assert transition(client, "CL-0115", "SETTLED", expected="APPROVED").status_code == 200


def test_no_op_transition_rejected(client):
    r = transition(client, "CL-0115", "MANUAL_REVIEW", expected="MANUAL_REVIEW")
    assert r.status_code == 422
    assert "already in status" in r.json()["detail"]


def test_status_update_on_unknown_claim_404(client):
    assert transition(client, "CL-9999", "APPROVED", expected="MANUAL_REVIEW").status_code == 404
