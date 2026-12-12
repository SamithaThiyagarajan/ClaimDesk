"""Documents, notes and estimate updates: checklist recalculation, transitions,
privacy defaults, atomic audit events, SLA-clock untouched for non-status edits."""
from datetime import datetime

from backend.app.models import AuditEvent, Claim


def get_claim(db, claim_id):
    return db.query(Claim).filter(Claim.claim_id == claim_id).one()


def test_document_submission_completes_checklist_and_moves_status(client, db):
    # CL-0111: DOCS_PENDING, has RC+PHOTOS, missing DRIVING_LICENCE + REPAIR_ESTIMATE.
    # Level 2: reported 18 days after the incident -> LATE_INTIMATION, so once the
    # checklist completes the engine moves it to MANUAL_REVIEW (rule R5).
    before = get_claim(db, "CL-0111").status_updated_at

    r = client.post("/api/claims/CL-0111/documents", json={
        "documents": ["DRIVING_LICENCE"], "actor": "customer", "policy_no": "MP-1010",
    })
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "DOCS_PENDING"  # still one document short
    assert body["missing_documents"] == ["REPAIR_ESTIMATE"]
    assert body["documents_submitted"] == ["RC", "PHOTOS", "DRIVING_LICENCE"]

    r = client.post("/api/claims/CL-0111/documents", json={
        "documents": ["REPAIR_ESTIMATE"], "actor": "customer", "policy_no": "MP-1010",
    })
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "MANUAL_REVIEW"  # engine: R5 (late intimation) -> review
    assert body["missing_documents"] == []

    claim = get_claim(db, "CL-0111")
    assert claim.status_updated_at > before  # status changed, SLA clock moved
    assert claim.matched_rule_id == "R5"
    assert claim.flags == ["LATE_INTIMATION"]
    assert claim.estimated_payable_inr is not None  # engine priced the repair
    events = db.query(AuditEvent).filter(AuditEvent.claim_id == "CL-0111").order_by(AuditEvent.id).all()
    assert [e.event_type for e in events] == [
        "DOCUMENTS_SUBMITTED",       # first submission (one doc short)
        "DOCUMENTS_SUBMITTED",       # second submission (checklist completed)
        "STATUS_CHANGED",            # engine re-evaluation moved the status
        "TRIAGE",                    # internal decision record (ops-only)
    ]
    assert events[2].from_status == "DOCS_PENDING" and events[2].to_status == "MANUAL_REVIEW"
    assert events[2].actor == "engine"
    assert "from DOCS_PENDING to MANUAL_REVIEW" in events[2].text  # correct wording
    assert events[3].visible_to_customer is False  # never on the customer timeline


def test_document_submission_wrong_policy_403(client):
    r = client.post("/api/claims/CL-0111/documents", json={
        "documents": ["DRIVING_LICENCE"], "actor": "customer", "policy_no": "MP-9999",
    })
    assert r.status_code == 403
    assert "belongs to policy 'MP-1010'" in r.json()["detail"]


def test_document_submission_ops_needs_no_policy_check(client):
    r = client.post("/api/claims/CL-0111/documents", json={
        "documents": ["DRIVING_LICENCE"], "actor": "ops",
    })
    assert r.status_code == 200
    assert "DRIVING_LICENCE" in r.json()["documents_submitted"]


def test_document_submission_validation(client):
    r = client.post("/api/claims/CL-0112/documents", json={
        "documents": ["PASSPORT"], "actor": "ops",
    })
    assert r.status_code == 422
    assert "Unknown document" in r.json()["detail"]
    r = client.post("/api/claims/CL-0112/documents", json={"documents": [], "actor": "ops"})
    assert r.status_code == 422
    r = client.post("/api/claims/CL-0112/documents", json={"documents": ["RC"], "actor": "customer"})
    assert r.status_code == 422  # customer without policy_no
    assert "policy_no is required" in r.json()["detail"]


def test_duplicate_document_submission_is_idempotent(client, db):
    payload = {"documents": ["DRIVING_LICENCE", "RC"], "actor": "ops"}  # RC already on file
    r1 = client.post("/api/claims/CL-0113/documents", json=payload)
    assert r1.status_code == 200
    docs = r1.json()["documents_submitted"]
    assert docs.count("RC") == 1
    r2 = client.post("/api/claims/CL-0113/documents", json=payload)
    assert r2.json()["documents_submitted"] == docs  # no change


def test_notes_private_by_default(client, db):
    r = client.post("/api/claims/CL-0115/notes", json={"text": "Suspect inflated estimate — verify with garage.", "actor": "ops"})
    assert r.status_code == 200
    assert r.json()["note"]["visible_to_customer"] is False
    # customer timeline must NOT include the private note
    track = client.get("/api/claims/CL-0115/track", params={"policy_no": "MP-1002"}).json()
    assert all("Suspect inflated" not in e["text"] for e in track["timeline"])
    # ops detail DOES include it
    detail = client.get("/api/claims/CL-0115").json()
    assert any("Suspect inflated" in e["text"] for e in detail["history"])


def test_note_shared_with_customer_visible_in_track(client):
    client.post("/api/claims/CL-0115/notes", json={
        "text": "We received your documents; review has started.",
        "actor": "ops",
        "visible_to_customer": True,
    })
    track = client.get("/api/claims/CL-0115/track", params={"policy_no": "MP-1002"}).json()
    assert any("review has started" in e["text"] for e in track["timeline"])


def test_note_cannot_be_empty(client):
    assert client.post("/api/claims/CL-0115/notes", json={"text": "   "}).status_code == 422


def test_estimate_update_replaces_and_audits(client, db):
    before = get_claim(db, "CL-0115").status_updated_at
    r = client.put("/api/claims/CL-0115/estimate", json={
        "estimate": [
            {"item": "Bonnet (replaced panel)", "part_type": "metal", "amount_inr": 14000},
            {"item": "Labour", "part_type": "labour", "amount_inr": 5000},
        ],
        "actor": "ops",
    })
    assert r.status_code == 200
    body = r.json()
    assert body["estimate_total_inr"] == 19000
    assert len(body["estimate"]) == 2

    claim = get_claim(db, "CL-0115")
    assert claim.status_updated_at == before  # non-status edit: SLA clock untouched
    events = db.query(AuditEvent).filter(AuditEvent.claim_id == "CL-0115").all()
    assert any(e.event_type == "ESTIMATE_UPDATED" and "₹19,000" in e.text for e in events)


def test_estimate_update_validation(client):
    r = client.put("/api/claims/CL-0115/estimate", json={
        "estimate": [{"item": "X", "part_type": "wood", "amount_inr": 100}],
    })
    assert r.status_code == 422
    r = client.put("/api/claims/CL-0115/estimate", json={
        "estimate": [{"item": "X", "part_type": "metal", "amount_inr": -1}],
    })
    assert r.status_code == 422


def test_seed_history_never_invented_only_action_events(client, db):
    # a seed claim nobody touched still has zero audit events
    assert db.query(AuditEvent).filter(AuditEvent.claim_id == "CL-0104").count() == 0
