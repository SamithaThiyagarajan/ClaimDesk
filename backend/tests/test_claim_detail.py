"""Ops claim detail: complete nested payload, computed missing docs, audit history."""


def test_detail_returns_complete_claim(client):
    r = client.get("/api/claims/CL-0101")
    assert r.status_code == 200
    body = r.json()

    # claim core
    assert body["claim_id"] == "CL-0101"
    assert body["status"] == "SETTLED"
    assert body["approved_amount_inr"] == 18000
    assert body["declarations"]["cause"] == "collision"
    assert body["documents_submitted"] == ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"]
    assert body["missing_documents"] == []
    assert body["flags"] == []

    # policy + vehicle
    assert body["policy"]["policy_no"] == "MP-1008"
    assert body["policy"]["holder_first_name"] == "Priyanka"
    assert body["policy"]["vehicle"] == {
        "make_model": "Hyundai Creta",
        "reg_no": "WB-06-QR-1122",
        "first_registration_date": "2024-12-20",
    }
    assert body["policy"]["idv_inr"] == 1200000

    # garage
    assert body["garage"] == {
        "garage_id": "G-08",
        "name": "Salt Lake Garage",
        "city": "Kolkata",
        "network": True,
    }

    # estimate
    assert len(body["estimate"]) == 4
    assert body["estimate"][0] == {"position": 0, "item": "Rear bumper", "part_type": "plastic", "amount_inr": 9000}
    assert body["estimate_total_inr"] == 19000

    # seed claims have no invented history
    assert body["history"] == []
    assert body["reminders_sent"] == 0


def test_detail_computes_missing_documents_for_seeds(client):
    body = client.get("/api/claims/CL-0111").json()  # DOCS_PENDING seed, RC+PHOTOS submitted
    assert body["missing_documents"] == ["DRIVING_LICENCE", "REPAIR_ESTIMATE"]


def test_detail_includes_recorded_history_after_changes(client):
    client.post("/api/claims/CL-0115/notes", json={"text": "Check with garage.", "actor": "ops"})
    body = client.get("/api/claims/CL-0115").json()
    assert len(body["history"]) == 1
    event = body["history"][0]
    assert event["event_type"] == "NOTE"
    assert event["actor"] == "ops"
    assert event["visible_to_customer"] is False


def test_detail_404(client):
    r = client.get("/api/claims/CL-9999")
    assert r.status_code == 404
    assert "No claim found" in r.json()["detail"]
