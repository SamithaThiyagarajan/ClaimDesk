"""Queue priority contract (Stage C): overdue reviews first, then other review
decisions, settlement tasks, customer-dependent claims, terminal claims.

The overdue boundary is the organizer's S3 threshold (rules B5): a review is
breached after MORE than 48 hours in the same status."""
from datetime import datetime, timedelta

from backend.tests.test_claim_create import practice_claim

# Expected full seed order with the clock pinned to 2026-12-12T18:00:00:
#   tier 0 overdue review:    CL-0115 (MANUAL_REVIEW since 12-10 09:00 -> 57h)
#   tier 1 other reviews:     CL-0116 (SENIOR_REVIEW since 12-11 12:00 -> 30h)
#   tier 2 settlement:        CL-0104 (FAST_TRACK since 10-14), CL-0110 (since 12-05)
#   tier 3 customer-dependent: CL-0113 (11-20), CL-0114 (12-01), CL-0111 (12-08), CL-0112 (12-10)
#   tier 4 terminal (oldest status change first):
#       CL-0101 (02-18), CL-0103 (06-10), CL-0102 (08-01), CL-0105 (10-23), CL-0106 (11-14)
EXPECTED_SEED_ORDER = [
    "CL-0115", "CL-0116",
    "CL-0104", "CL-0110",
    "CL-0113", "CL-0114", "CL-0111", "CL-0112",
    "CL-0101", "CL-0103", "CL-0102", "CL-0105", "CL-0106",
]


def test_full_priority_order_with_pinned_clock(client, monkeypatch):
    monkeypatch.setenv("CLAIMDESK_NOW", "2026-12-12T18:00:00")
    ids = [i["claim_id"] for i in client.get("/api/claims").json()["items"]]
    assert ids == EXPECTED_SEED_ORDER


# A payload the engine places in MANUAL_REVIEW: incident within 15 days of
# MP-1006's start_date (2026-07-01) -> EARLY_CLAIM -> rule R5. Level 2 files
# the old practice payload as FAST_TRACK_APPROVED, so review-status queue
# tests use this override to get a genuinely engine-decided review claim.
def review_claim(**overrides):
    return practice_claim(
        incident_date="2026-07-05",
        reported_at="2026-07-05T10:00:00",
        **overrides,
    )


def test_s3_boundary_splits_reviews_at_48_hours(client, db, monkeypatch):
    """49h-old review -> overdue (tier 0); exactly 48h and 47h -> normal review (tier 1).
    Within a tier the older status change comes first."""
    monkeypatch.setenv("CLAIMDESK_NOW", "2026-12-12T18:00:00")
    from backend.app.models import Claim

    for cid, hours in (("PQ-49", 49), ("PQ-48", 48), ("PQ-47", 47)):
        r = client.post("/api/claims", json=review_claim(claim_id=cid))
        assert r.status_code == 200
        assert r.json()["status"] == "MANUAL_REVIEW"  # engine R5, as the test requires
        row = db.query(Claim).filter(Claim.claim_id == cid).one()
        row.status_updated_at = datetime(2026, 12, 12, 18, 0, 0) - timedelta(hours=hours)
        db.add(row)
        db.commit()

    ids = [i["claim_id"] for i in client.get("/api/claims").json()["items"]]
    # tier 0: CL-0115 (57h, oldest) then PQ-49 (49h)
    # tier 1: PQ-48, PQ-47, then CL-0116 (30h, youngest)
    assert ids[:5] == ["CL-0115", "PQ-49", "PQ-48", "PQ-47", "CL-0116"]


def test_newly_filed_claim_does_not_jump_over_overdue_reviews(client, monkeypatch):
    """A fresh engine-decided MANUAL_REVIEW claim (0h) ranks below overdue
    reviews but above settlement."""
    monkeypatch.setenv("CLAIMDESK_NOW", "2026-12-12T18:00:00")
    filed = client.post("/api/claims", json=review_claim(claim_id="PQ-FRESH")).json()
    assert filed["status"] == "MANUAL_REVIEW"
    ids = [i["claim_id"] for i in client.get("/api/claims").json()["items"]]
    assert ids.index("CL-0115") < ids.index("PQ-FRESH")     # overdue review wins
    assert ids.index("PQ-FRESH") < ids.index("CL-0104")     # fresh review beats settlement


def test_settlement_tasks_rank_above_customer_dependent(client, monkeypatch):
    monkeypatch.setenv("CLAIMDESK_NOW", "2026-12-12T18:00:00")
    ids = [i["claim_id"] for i in client.get("/api/claims").json()["items"]]
    settlement = ids.index("CL-0104")
    docs_pending = ids.index("CL-0113")
    assert settlement < docs_pending


def test_terminal_claims_come_last_regardless_of_age(client, monkeypatch):
    monkeypatch.setenv("CLAIMDESK_NOW", "2026-12-12T18:00:00")
    ids = [i["claim_id"] for i in client.get("/api/claims").json()["items"]]
    # every terminal claim is behind every non-terminal one
    assert all(ids.index(t) > ids.index(n) for t in ("CL-0101", "CL-0105", "CL-0106") for n in ("CL-0115", "CL-0113"))
