from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.schemas.claim import ClaimCreate, ClaimFileResponse
from backend.app.services import claim_service

router = APIRouter(prefix="/api", tags=["claims"])


@router.post("/claims", response_model=ClaimFileResponse)
def file_claim(payload: ClaimCreate, db: Session = Depends(get_db)):
    """File a claim and run the Level 2 triage engine.

    - `claim_id` optional: generated collision-safe CL-xxxx when absent; 409 when a
      supplied ID already exists.
    - `reported_at` optional: preserved when supplied, server clock (IST, no suffix) when not.
    - `vehicle_reg_no` optional: verified against the policy when supplied (customer app
      convenience; practice requests omit it).
    - The deterministic rules engine (rules Parts A & B) returns status, flags,
      estimated payable, missing documents and the B4 notification outbox
      entries — all persisted transactionally with the claim.
    """
    claim, notifications = claim_service.create_claim(db, payload)
    return ClaimFileResponse(
        claim_id=claim.claim_id,
        status=claim.status,
        flags=claim.flags or [],
        estimated_payable_inr=claim.estimated_payable_inr,
        missing_documents=claim.missing_documents or [],
        notifications=notifications,
    )
