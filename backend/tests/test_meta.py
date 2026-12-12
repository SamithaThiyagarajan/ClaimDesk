"""Metadata endpoint: frontend reads business vocabularies from the backend,
so rules are never duplicated across apps."""
from backend.app import constants


def test_meta_matches_backend_constants(client):
    body = client.get("/api/meta").json()
    assert body["claim_types"] == list(constants.CLAIM_TYPES)
    assert body["required_documents"] == constants.REQUIRED_DOCUMENTS
    assert body["document_names"] == list(constants.DOCUMENT_NAMES)
    assert body["part_types"] == list(constants.PART_TYPES)
    assert body["statuses"] == list(constants.STATUSES)
    assert body["terminal_statuses"] == list(constants.TERMINAL_STATUSES)
    assert body["automated_statuses"] == list(constants.AUTOMATED_STATUSES)


def test_meta_required_documents_by_type(client):
    body = client.get("/api/meta").json()
    assert body["required_documents"] == {
        "accident": ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
        "theft": ["RC", "DRIVING_LICENCE", "FIR", "BOTH_KEYS"],
        "flood": ["RC", "PHOTOS", "REPAIR_ESTIMATE"],
        "glass": ["RC", "PHOTOS", "REPAIR_ESTIMATE"],
    }


def test_meta_transitions_mirror_the_matrix(client):
    body = client.get("/api/meta").json()
    assert body["status_transitions"]["DOCS_PENDING"] == ["MANUAL_REVIEW"]
    assert set(body["status_transitions"]["MANUAL_REVIEW"]) == {"DOCS_PENDING", "SENIOR_REVIEW", "APPROVED", "REJECTED"}
    assert body["status_transitions"]["SETTLED"] == []  # terminal: no outgoing transitions


def test_meta_frontend_can_build_filing_checklist(client):
    """The filing flow needs checklist + part types BEFORE a claim exists —
    the track endpoint only covers existing claims, so /api/meta is the source."""
    body = client.get("/api/meta").json()
    # every claim type has a checklist, and every checklist document is a valid document name
    for claim_type in body["claim_types"]:
        assert set(body["required_documents"][claim_type]) <= set(body["document_names"])
    # theft lines use the 'total' part type; it is advertised
    assert "total" in body["part_types"]
