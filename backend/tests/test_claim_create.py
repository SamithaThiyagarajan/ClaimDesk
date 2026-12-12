"""Claim creation: exact response contract, generated vs supplied IDs, 409 duplicates,
server-generated reported_at, optional registration verification, audit event."""
from datetime import datetime

import pytest

from backend.app.models import AuditEvent, Claim

import copy

BASE_CLAIM = {
    "policy_no": "MP-1006",
    "claim_type": "accident",
    "incident_date": "2026-12-01",
    "reported_at": "2026-12-01T20:00:00",
    "garage_id": "G-01",
    "description": "Reversed into a pole; rear bumper cracked.",
    "declarations": {
        "driver_had_valid_licence": True,
        "alcohol_involved": False,
        "commercial_use": False,
        "cause": "collision",
    },
    "documents_submitted": ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
    "estimate": [
        {"item": "Rear bumper", "part_type": "plastic", "amount_inr": 7000},
        {"item": "Paint", "part_type": "paint", "amount_inr": 3000},
        {"item": "Labour", "part_type": "labour", "amount_inr": 2000},
    ],
}

RESPONSE_FIELDS = {
    "claim_id", "status", "flags", "estimated_payable_inr", "missing_documents", "notifications"
}


def practice_claim(**overrides):
    payload = copy.deepcopy(BASE_CLAIM)  # deep copy: tests may mutate nested declarations
    payload.update(overrides)
    return payload


def test_create_without_supplied_id(client, db):
    r = client.post("/api/claims", json=practice_claim())
    assert r.status_code == 200
    body = r.json()
    # exact response contract: these six fields and nothing else
    assert set(body) == RESPONSE_FIELDS
    assert body["claim_id"] == "CL-0117"  # first free id after the seed max (CL-0116)
    assert body["status"] == "MANUAL_REVIEW"  # complete docs -> provisional MANUAL_REVIEW
    assert body["flags"] == []
    assert body["estimated_payable_inr"] is None
    assert body["missing_documents"] == []
    assert body["notifications"] == []

    stored = db.query(Claim).filter(Claim.claim_id == "CL-0117").one()
    assert stored.reported_at == datetime(2026, 12, 1, 20, 0, 0)  # supplied value preserved
    assert [(l.item, l.part_type, l.amount_inr) for l in stored.lines] == [
        ("Rear bumper", "plastic", 7000),
        ("Paint", "paint", 3000),
        ("Labour", "labour", 2000),
    ]


def test_create_with_supplied_id(client, db):
    r = client.post("/api/claims", json=practice_claim(claim_id="PC-1"))
    assert r.status_code == 200
    assert r.json()["claim_id"] == "PC-1"
    assert db.query(Claim).filter(Claim.claim_id == "PC-1").count() == 1


def test_duplicate_supplied_id_returns_409(client):
    client.post("/api/claims", json=practice_claim(claim_id="PC-1"))
    r = client.post("/api/claims", json=practice_claim(claim_id="PC-1"))
    assert r.status_code == 409
    assert "already exists" in r.json()["detail"]


def test_duplicate_with_seed_claim_id_returns_409(client):
    r = client.post("/api/claims", json=practice_claim(claim_id="CL-0101"))
    assert r.status_code == 409


def test_generated_id_avoids_collision_with_supplied(client, db):
    client.post("/api/claims", json=practice_claim(claim_id="CL-0117"))
    body = client.post("/api/claims", json=practice_claim()).json()
    assert body["claim_id"] == "CL-0118"


def test_server_generated_reported_at(client, db, monkeypatch):
    monkeypatch.setenv("CLAIMDESK_NOW", "2026-12-12T10:30:00")
    r = client.post("/api/claims", json=practice_claim(reported_at=None))
    assert r.status_code == 200
    stored = db.query(Claim).filter(Claim.claim_id == r.json()["claim_id"]).one()
    assert stored.reported_at == datetime(2026, 12, 12, 10, 30, 0)
    assert stored.status_updated_at == datetime(2026, 12, 12, 10, 30, 0)


def test_creation_writes_audit_event(client, db):
    body = client.post("/api/claims", json=practice_claim(claim_id="PC-9")).json()
    events = db.query(AuditEvent).filter(AuditEvent.claim_id == body["claim_id"]).all()
    assert len(events) == 1
    event = events[0]
    assert event.event_type == "CLAIM_CREATED"
    assert event.actor == "customer"
    assert event.from_status is None
    assert event.to_status == body["status"]
    assert event.visible_to_customer is True
    assert event.timestamp is not None


def test_optional_registration_verification(client):
    ok = client.post("/api/claims", json=practice_claim(vehicle_reg_no="KA-03-LM-4321"))
    assert ok.status_code == 200  # matches MP-1006's vehicle
    bad = client.post("/api/claims", json=practice_claim(vehicle_reg_no="KA-01-AB-1234"))
    assert bad.status_code == 422
    assert "does not match" in bad.json()["detail"]
    # practice-style request without the field is unaffected
    assert client.post("/api/claims", json=practice_claim()).status_code == 200


def test_docs_pending_when_documents_missing(client, db):
    payload = practice_claim(
        documents_submitted=["RC", "PHOTOS"], claim_id="PC-2"
    )
    r = client.post("/api/claims", json=payload)
    body = r.json()
    assert body["status"] == "DOCS_PENDING"
    assert body["missing_documents"] == ["DRIVING_LICENCE", "REPAIR_ESTIMATE"]
    stored = db.query(Claim).filter(Claim.claim_id == "PC-2").one()
    assert stored.missing_documents == ["DRIVING_LICENCE", "REPAIR_ESTIMATE"]


def test_empty_estimate_allowed(client, db):
    r = client.post("/api/claims", json=practice_claim(estimate=[], claim_id="PC-EMPTY"))
    assert r.status_code == 200
    stored = db.query(Claim).filter(Claim.claim_id == "PC-EMPTY").one()
    assert stored.lines == []
