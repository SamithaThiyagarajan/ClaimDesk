"""Missing-document calculation per rules B1."""
import pytest

from backend.app.services.claim_service import missing_documents_for


@pytest.mark.parametrize(
    "claim_type,submitted,expected",
    [
        ("accident", ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"], []),
        ("accident", ["RC", "PHOTOS"], ["DRIVING_LICENCE", "REPAIR_ESTIMATE"]),
        ("accident", [], ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"]),
        ("theft", ["RC", "DRIVING_LICENCE", "FIR", "BOTH_KEYS"], []),
        ("theft", ["RC"], ["DRIVING_LICENCE", "FIR", "BOTH_KEYS"]),
        ("flood", ["RC", "PHOTOS", "REPAIR_ESTIMATE"], []),
        ("flood", ["RC"], ["PHOTOS", "REPAIR_ESTIMATE"]),
        ("glass", ["RC", "PHOTOS", "REPAIR_ESTIMATE"], []),
        ("glass", ["RC", "REPAIR_ESTIMATE"], ["PHOTOS"]),
    ],
)
def test_missing_documents_by_type(claim_type, submitted, expected):
    assert missing_documents_for(claim_type, submitted) == expected


def test_missing_preserves_b1_order():
    assert missing_documents_for("theft", ["BOTH_KEYS", "FIR"]) == ["RC", "DRIVING_LICENCE"]


def test_duplicate_submissions_are_tolerated(client):
    payload = {
        "policy_no": "MP-1006",
        "claim_type": "glass",
        "incident_date": "2026-10-25",
        "garage_id": "G-01",
        "description": "Windshield crack.",
        "declarations": {
            "driver_had_valid_licence": True,
            "alcohol_involved": False,
            "commercial_use": False,
            "cause": "collision",
        },
        "documents_submitted": ["RC", "RC", "PHOTOS", "REPAIR_ESTIMATE"],
    }
    r = client.post("/api/claims", json=payload)
    assert r.status_code == 200
    assert r.json()["missing_documents"] == []
