"""Input validation: enum values, dates, references, amounts — friendly 422s.
Practice payloads must always pass."""
import pytest

from backend.tests.test_claim_create import practice_claim


@pytest.mark.parametrize(
    "overrides, fragment",
    [
        ({"claim_type": "storm"}, "Unknown claim type"),
        ({"documents_submitted": ["RC", "PASSPORT"]}, "Unknown document"),
        ({"estimate": [{"item": "X", "part_type": "wood", "amount_inr": 100}]}, "Unknown part type"),
        ({"estimate": [{"item": "X", "part_type": "metal", "amount_inr": -5}]}, "amount_inr"),
        ({"incident_date": "12-12-2026"}, "YYYY-MM-DD"),
        ({"reported_at": "2026-12-12T18:00:00Z"}, "without timezone suffix"),
        ({"reported_at": "yesterday evening"}, "IST timestamp"),
        ({"policy_no": "MP-9999"}, "No policy found"),
        ({"garage_id": "G-99"}, "Unknown garage"),
        ({"description": "   "}, "description"),
    ],
)
def test_invalid_inputs_rejected_with_friendly_errors(client, overrides, fragment):
    r = client.post("/api/claims", json=practice_claim(**overrides))
    assert r.status_code == 422, r.text
    detail = r.json()["detail"]
    # domain errors are plain strings; primitive-type errors (pydantic) are lists
    detail_text = detail if isinstance(detail, str) else str(detail)
    assert fragment in detail_text


def test_declaration_typo_rejected(client):
    payload = practice_claim()
    payload["declarations"]["alcohol_invlov"] = True  # typo key
    r = client.post("/api/claims", json=payload)
    assert r.status_code == 422


def test_declaration_bool_type_enforced(client):
    payload = practice_claim()
    payload["declarations"]["alcohol_involved"] = "maybe"  # not a coercible boolean
    r = client.post("/api/claims", json=payload)
    assert r.status_code == 422


def test_cause_must_be_non_empty(client):
    payload = practice_claim()
    payload["declarations"]["cause"] = "  "
    r = client.post("/api/claims", json=payload)
    assert r.status_code == 422
    assert "cause" in r.json()["detail"]


def test_free_text_cause_accepted(client):
    # 'cause' values are not enumerated by the rules — free text must pass
    # (seed claims use 'collision'; hidden claims may describe other causes).
    r = client.post("/api/claims", json=practice_claim(
        claim_type="theft",
        declarations={
            "driver_had_valid_licence": True,
            "alcohol_involved": False,
            "commercial_use": False,
            "cause": "vehicle taken without consent",
        },
        estimate=[{"item": "Vehicle (theft)", "part_type": "total", "amount_inr": 400000}],
    ))
    assert r.status_code == 200


@pytest.mark.parametrize(
    "claim_type,docs,expected_status,expected_rule",
    [
        # MP-1006 (no zero-dep): 7000*50% + 3000*75% + 2000 - 1000 = 6750,
        # network garage -> R7. Theft pays IDV 380000 - 1000 = 379000 -> R4.
        ("accident", ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"], "FAST_TRACK_APPROVED", "R7"),
        ("theft", ["RC", "DRIVING_LICENCE", "FIR", "BOTH_KEYS"], "SENIOR_REVIEW", "R4"),
        ("flood", ["RC", "PHOTOS", "REPAIR_ESTIMATE"], "FAST_TRACK_APPROVED", "R7"),
        ("glass", ["RC", "PHOTOS", "REPAIR_ESTIMATE"], "FAST_TRACK_APPROVED", "R7"),
    ],
)
def test_every_practice_shape_is_accepted(client, claim_type, docs, expected_status, expected_rule):
    """All four claim types with their full document set must file cleanly and
    receive the engine outcome the rules produce for this payload."""
    r = client.post("/api/claims", json=practice_claim(claim_type=claim_type, documents_submitted=docs))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == expected_status
    assert r.json()["claim_id"]
    stored = client.get(f"/api/claims/{body['claim_id']}").json()
    assert stored["matched_rule_id"] == expected_rule
