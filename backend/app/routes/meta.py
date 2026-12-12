"""Metadata endpoint: single source of truth for frontend dropdowns and checklists.

The frontends read claim types, required documents, part types and statuses
from here instead of hard-coding business rules (no duplication)."""
from fastapi import APIRouter

from backend.app import constants

router = APIRouter(prefix="/api", tags=["meta"])


@router.get("/meta")
def metadata():
    return {
        "claim_types": list(constants.CLAIM_TYPES),
        "required_documents": constants.REQUIRED_DOCUMENTS,
        "document_names": list(constants.DOCUMENT_NAMES),
        "part_types": list(constants.PART_TYPES),
        "statuses": list(constants.STATUSES),
        "terminal_statuses": list(constants.TERMINAL_STATUSES),
        "automated_statuses": list(constants.AUTOMATED_STATUSES),
        "status_transitions": {s: sorted(constants.STATUS_TRANSITIONS.get(s, set())) for s in constants.STATUSES},
    }
