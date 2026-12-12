"""Persistence across a restart: data written before the restart survives, and the
restart's first-start seeding does not wipe or duplicate anything."""
from fastapi.testclient import TestClient

from backend.tests.test_claim_create import practice_claim


def test_data_survives_restart(db_url):
    from backend.app.main import create_app
    from backend.app import database
    from backend.app.models import Claim

    with TestClient(create_app(db_url)) as client:
        r = client.post("/api/claims", json=practice_claim(claim_id="PC-1"))
        assert r.status_code == 200

    # Simulate a restart: fresh app instance + fresh engine on the same database file.
    database.init_engine(db_url)
    with TestClient(create_app(db_url)) as client:
        # the restarted app still serves the persisted claim (no re-seed overwrite)
        r = client.post("/api/claims", json=practice_claim(claim_id="PC-1"))
        assert r.status_code == 409  # PC-1 persisted across the restart
        client.post("/api/claims", json=practice_claim())  # generated id continues after seeds

    session = database.SessionLocal()
    try:
        assert session.query(Claim).count() == 15  # 13 seeds + PC-1 + 1 generated
        assert session.query(Claim).filter(Claim.claim_id == "PC-1").count() == 1
        generated = [
            c.claim_id for c in session.query(Claim).all()
        ]
        assert "CL-0117" in generated  # generation respected persisted data after restart
    finally:
        session.close()
