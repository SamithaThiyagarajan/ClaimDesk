"""Policy lookup: valid, mismatched registration, unknown policy, missing params,
and expiry tolerance (M-7 is a Level 2 rule, never a lookup rejection)."""


def test_valid_lookup_returns_policy_and_vehicle(client):
    r = client.get("/api/policies/lookup", params={"policy_no": "MP-1001", "reg_no": "KA-01-AB-1234"})
    assert r.status_code == 200
    body = r.json()
    assert body["policy_no"] == "MP-1001"
    assert body["holder_first_name"] == "Arjun"
    assert body["vehicle"] == {
        "make_model": "Hyundai i20",
        "reg_no": "KA-01-AB-1234",
        "first_registration_date": "2024-08-10",
    }
    assert body["idv_inr"] == 650000
    assert body["zero_dep_addon"] is True
    assert body["start_date"] == "2026-08-10"
    assert body["end_date"] == "2027-08-09"


def test_registration_mismatch_is_friendly(client):
    r = client.get("/api/policies/lookup", params={"policy_no": "MP-1001", "reg_no": "KA-01-ZZ-9999"})
    assert r.status_code == 400
    assert "does not match" in r.json()["detail"]


def test_unknown_policy_is_friendly(client):
    r = client.get("/api/policies/lookup", params={"policy_no": "MP-9999", "reg_no": "KA-01-AB-1234"})
    assert r.status_code == 404
    assert "No policy found" in r.json()["detail"]


def test_expired_policy_still_lookupable(client):
    # MP-1005 ended 2026-11-27 (before the 2026-12-12 scenario date) — lookup must work.
    r = client.get("/api/policies/lookup", params={"policy_no": "MP-1005", "reg_no": "DL-8C-JK-9090"})
    assert r.status_code == 200
    assert r.json()["policy_no"] == "MP-1005"


def test_missing_params_rejected(client):
    r = client.get("/api/policies/lookup", params={"policy_no": "MP-1001"})
    assert r.status_code == 422
    r = client.get("/api/policies/lookup")
    assert r.status_code == 422
