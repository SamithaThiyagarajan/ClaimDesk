"""Customer tracking: policy verification, customer-safe payload, status messages,
timeline privacy, no invented history for seeds."""
from backend.tests.test_claim_create import practice_claim
from backend.tests.test_queue_priority import review_claim


def track(client, claim_id="CL-0111", policy_no="MP-1010"):
    return client.get(f"/api/claims/{claim_id}/track", params={"policy_no": policy_no})


def test_track_happy_path(client):
    r = track(client)  # CL-0111: DOCS_PENDING on MP-1001
    assert r.status_code == 200
    body = r.json()
    assert body["claim_id"] == "CL-0111"
    assert body["status"] == "DOCS_PENDING"
    assert body["status_message"] == "We need a few documents from you before we can review your claim."
    assert any("missing documents" in s.lower() for s in body["next_steps"])
    assert body["policy"] == {"policy_no": "MP-1010", "vehicle": {"make_model": "Toyota Innova Crysta", "reg_no": "KA-05-UV-5566"}}
    assert body["garage"]["name"] == "Silk Board Motors"
    assert body["documents"] == {
        "required": ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
        "submitted": ["RC", "PHOTOS"],
        "missing": ["DRIVING_LICENCE", "REPAIR_ESTIMATE"],
    }
    assert body["estimate_total_inr"] == 17500
    assert body["settled_amount_inr"] is None  # nothing approved yet
    assert body["timeline"] == []  # seed claim: no invented history


def test_track_requires_matching_policy(client):
    assert track(client, policy_no="MP-1002").status_code == 403
    body = track(client, policy_no="MP-1002").json()
    assert "does not belong to the given policy" in body["detail"]
    assert client.get("/api/claims/CL-0111/track").status_code == 422  # policy_no missing
    assert track(client, claim_id="CL-9999").status_code == 404


def test_track_customer_safe_fields_only(client):
    body = track(client, claim_id="CL-0113", policy_no="MP-1009").json()
    # internal fields never leak — including the Level 2 decision fields
    for forbidden in ("flags", "reminders_sent", "last_reminder_at", "declarations", "actor",
                      "visible_to_customer", "matched_rule_id", "decision_reason", "decision_breakdown"):
        assert forbidden not in body
    # DOCS_PENDING with 3 reminders still reads customer-friendly
    assert body["status"] == "DOCS_PENDING"
    assert body["documents"]["missing"] == ["DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"]
    # a provisional payout is not shown to the customer while documents are missing
    assert body["estimated_payable_inr"] is None
    assert body["ncb_at_stake_inr"] is None


def test_track_status_messages_customer_friendly(client):
    # a human-approved rejection (MANUAL_REVIEW -> REJECTED) is told as it is
    client.patch("/api/claims/CL-0115/status", json={
        "to_status": "REJECTED", "expected_status": "MANUAL_REVIEW",
        "reason": "Driver unlicensed.",
    })
    rejected = track(client, claim_id="CL-0115", policy_no="MP-1002").json()
    assert rejected["status"] == "REJECTED"
    assert "not approved" in rejected["status_message"]
    assert any("Reason: Driver unlicensed." in e["text"] for e in rejected["timeline"])

    # settled claim shows the amount
    settled = track(client, claim_id="CL-0101", policy_no="MP-1008").json()
    assert settled["status"] == "SETTLED"
    assert settled["settled_amount_inr"] == 18000
    assert "settled" in settled["status_message"].lower()


def test_reject_recommended_wording_neutral(client):
    # B4: no automatic rejection messaging. REJECT_RECOMMENDED can only be set by
    # the Level 2 engine, so we verify the customer-facing wording at the copy level.
    from backend.app.services.tracking_service import CUSTOMER_STATUS_MESSAGES
    message = CUSTOMER_STATUS_MESSAGES["REJECT_RECOMMENDED"]
    assert "reject" not in message.lower()  # neutral until a human confirms


def test_track_timeline_shows_visible_events_only(client):
    # new claim (engine MANUAL_REVIEW via early-claim override): filing is
    # visible; the internal TRIAGE event is not; private note is not; shared
    # note and the ops status change are.
    filed = client.post("/api/claims", json=review_claim(claim_id="PC-TRK")).json()
    client.post("/api/claims/PC-TRK/notes", json={"text": "internal: verify estimate", "actor": "ops"})
    client.post("/api/claims/PC-TRK/notes", json={
        "text": "We are reviewing your claim.", "actor": "ops", "visible_to_customer": True,
    })
    client.patch("/api/claims/PC-TRK/status", json={
        "to_status": "APPROVED", "expected_status": filed["status"],
    })
    body = track(client, claim_id="PC-TRK", policy_no="MP-1006").json()
    texts = [e["text"] for e in body["timeline"]]
    assert len(texts) == 3  # created + shared note + status change (TRIAGE stays internal)
    assert any("internal: verify estimate" not in t for t in texts)
    assert all("internal" not in t for t in texts)
    assert body["status"] == "APPROVED"
    # ops update flows to the customer view
    assert any(e["to_status"] == "APPROVED" for e in body["timeline"])


def test_track_settled_amount_hidden_until_approved(client):
    # MANUAL_REVIEW seed has no approved amount
    body = track(client, claim_id="CL-0115", policy_no="MP-1002").json()
    assert body["settled_amount_inr"] is None
