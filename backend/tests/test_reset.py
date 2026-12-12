"""Admin reset: exact seed restoration and clearing of generated records."""
from fastapi.testclient import TestClient

from backend.tests.test_claim_create import practice_claim


def test_reset_restores_exact_seed_state(db_url):
    from backend.app.main import create_app
    from backend.app import database
    from backend.app.models import AuditEvent, Claim, EstimateLine, Notification, Policy

    with TestClient(create_app(db_url)) as client:
        # Generate extra data: new claims + audit events
        client.post("/api/claims", json=practice_claim(claim_id="PC-1"))
        client.post("/api/claims", json=practice_claim())
        r = client.post("/api/admin/reset")
        assert r.status_code == 200
        assert r.json()["ok"] is True

        session = database.SessionLocal()
        try:
            claims = session.query(Claim).all()
            assert len(claims) == 13
            assert {c.claim_id for c in claims} == {
                "CL-0101", "CL-0102", "CL-0103", "CL-0104", "CL-0105", "CL-0106",
                "CL-0110", "CL-0111", "CL-0112", "CL-0113", "CL-0114", "CL-0115", "CL-0116",
            }
            # generated records cleared
            assert session.query(AuditEvent).count() == 0
            assert session.query(Notification).count() == 0
            # policies and garages exact
            assert session.query(Policy).count() == 12
            assert session.query(Policy).filter(Policy.policy_no == "MP-1005").one().end_date.strftime("%Y-%m-%d") == "2026-11-27"
            # seed claim fields intact after reset
            settled = session.query(Claim).filter(Claim.claim_id == "CL-0102").one()
            assert settled.approved_amount_inr == 26500
            assert settled.status == "SETTLED"
            docs_pending = session.query(Claim).filter(Claim.claim_id == "CL-0113").one()
            assert docs_pending.reminders_sent == 3
            # seed estimate lines intact (4+4+3+2+2+3+3+3+2+2+3+4+1 = 36)
            assert session.query(EstimateLine).count() == 36
        finally:
            session.close()


def test_reset_clears_generated_claim_ids(db_url):
    from backend.app.main import create_app
    from backend.app import database
    from backend.app.models import Claim

    with TestClient(create_app(db_url)) as client:
        client.post("/api/claims", json=practice_claim(claim_id="PC-1"))
        client.post("/api/admin/reset")
        # PC-1 is gone -> filing it again must succeed
        assert client.post("/api/claims", json=practice_claim(claim_id="PC-1")).status_code == 200


def test_seed_estimate_line_count_matches_source():
    import json
    from pathlib import Path

    seed = json.load(open(Path(__file__).resolve().parents[2] / "data" / "seed_claims.json"))
    total = sum(len(c["estimate"]) for c in seed["claims"])
    assert total == 36  # guards the reset test's expectation against seed edits
