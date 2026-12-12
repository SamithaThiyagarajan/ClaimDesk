"""Ops queue: default 'attention' ordering, search, filters, sorting, paging."""
from fastapi.testclient import TestClient

from backend.tests.test_claim_create import practice_claim

SEED_NON_TERMINAL = {"CL-0104", "CL-0110", "CL-0111", "CL-0112", "CL-0113", "CL-0114", "CL-0115", "CL-0116"}
SEED_TERMINAL = {"CL-0101", "CL-0102", "CL-0103", "CL-0105", "CL-0106"}


def test_queue_default_attention_order(client, monkeypatch):
    # Pinned clock for a deterministic expected order (real time varies between runs).
    monkeypatch.setenv("CLAIMDESK_NOW", "2026-12-12T18:00:00")
    body = client.get("/api/claims").json()
    assert body["total"] == 13
    ids = [i["claim_id"] for i in body["items"]]
    assert set(ids) == SEED_NON_TERMINAL | SEED_TERMINAL

    # Priority tiers (see test_queue_priority.py for the full contract):
    # CL-0115 has sat in MANUAL_REVIEW for 57h (> 48h S3 breach) -> top of the queue;
    # CL-0104 (approved for settlement since 2026-10-14) must NOT outrank it anymore.
    assert ids[0] == "CL-0115"
    assert ids.index("CL-0116") < ids.index("CL-0104")  # review before settlement
    assert ids.index("CL-0104") < ids.index("CL-0111")  # settlement before customer-dependent
    assert {i for i in ids[8:]} == SEED_TERMINAL        # terminal claims last

    # queue item shape includes ops-relevant summary fields (first item = CL-0115)
    first = body["items"][0]
    assert first["holder_first_name"] == "Sneha"           # MP-1002
    assert first["garage_name"] == "Baner Auto Works"      # G-03
    assert first["garage_network"] is True
    assert first["missing_documents_count"] == 0
    assert first["estimate_total_inr"] == 33000
    assert first["hours_in_status"] > 48


def test_newly_filed_claim_appears_in_queue(client, db):
    r = client.post("/api/claims", json=practice_claim(claim_id="PC-Q1"))
    assert r.status_code == 200
    body = client.get("/api/claims", params={"q": "PC-Q1"}).json()
    assert body["total"] == 1
    item = body["items"][0]
    assert item["status"] == "FAST_TRACK_APPROVED"  # engine: R7 (payout 6750, network garage)
    assert item["policy_no"] == "MP-1006"
    assert item["holder_first_name"] == "Neha"


def test_queue_search_by_claim_id_and_policy(client):
    by_id = client.get("/api/claims", params={"q": "CL-011"}).json()
    assert by_id["total"] == 7  # CL-0110..CL-0116
    by_policy = client.get("/api/claims", params={"q": "MP-1008"}).json()
    assert {i["claim_id"] for i in by_policy["items"]} == {"CL-0101", "CL-0102"}
    by_policy_lower = client.get("/api/claims", params={"q": "mp-1008"}).json()  # case-insensitive
    assert by_policy_lower["total"] == 2
    assert client.get("/api/claims", params={"q": "NOPE-123"}).json()["total"] == 0


def test_queue_filters(client, db):
    docs_pending = client.get("/api/claims", params={"status": "DOCS_PENDING"}).json()
    assert docs_pending["total"] == 4
    glass = client.get("/api/claims", params={"claim_type": "glass"}).json()
    assert {i["claim_id"] for i in glass["items"]} == {"CL-0104", "CL-0112"}
    combined = client.get("/api/claims", params={"status": "DOCS_PENDING", "claim_type": "glass"}).json()
    assert {i["claim_id"] for i in combined["items"]} == {"CL-0112"}
    # unknown filter values are rejected with friendly errors
    assert client.get("/api/claims", params={"status": "WIBBLE"}).status_code == 422
    assert client.get("/api/claims", params={"claim_type": "hail"}).status_code == 422
    assert client.get("/api/claims", params={"sort": "random"}).status_code == 422


def test_queue_flag_filter(client, db):
    # flags are a Level 2 field; the filter works on whatever flags exist (seed: none)
    assert client.get("/api/claims", params={"flags": "HIGH_VALUE"}).json()["total"] == 0
    # simulate a flagged claim (Level 2 will write this column)
    from backend.app.models import Claim
    row = db.query(Claim).filter(Claim.claim_id == "CL-0115").one()
    row.flags = ["HIGH_VALUE"]
    db.add(row)
    db.commit()
    hit = client.get("/api/claims", params={"flags": "HIGH_VALUE"}).json()
    assert {i["claim_id"] for i in hit["items"]} == {"CL-0115"}
    multi = client.get("/api/claims", params={"flags": "NCB_ADVISORY,HIGH_VALUE"}).json()
    assert {i["claim_id"] for i in multi["items"]} == {"CL-0115"}


def test_queue_sort_by_reported_date(client):
    newest = client.get("/api/claims", params={"sort": "newest"}).json()["items"]
    assert newest[0]["claim_id"] == "CL-0112"  # reported 2026-12-10T09:00, latest
    oldest = client.get("/api/claims", params={"sort": "oldest"}).json()["items"]
    assert oldest[0]["claim_id"] == "CL-0101"  # reported 2026-02-10T19:20, earliest


def test_queue_paging(client):
    page = client.get("/api/claims", params={"limit": 5, "offset": 0}).json()
    assert len(page["items"]) == 5 and page["total"] == 13
    page2 = client.get("/api/claims", params={"limit": 5, "offset": 5}).json()
    assert len(page2["items"]) == 5
    first_page_ids = {i["claim_id"] for i in page["items"]}
    second_page_ids = {i["claim_id"] for i in page2["items"]}
    assert not first_page_ids & second_page_ids
