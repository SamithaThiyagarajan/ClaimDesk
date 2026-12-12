"""Customer-facing claim tracking."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.schemas.track import TrackOut
from backend.app.services import tracking_service

router = APIRouter(prefix="/api", tags=["customer"])


@router.get("/claims/{claim_id}/track", response_model=TrackOut)
def track_claim(claim_id: str, policy_no: str = Query(min_length=1), db: Session = Depends(get_db)):
    """Customer view of a claim. The policy number must match the claim
    (proof of ownership). Returns customer-safe information, a plain-language
    status message, next steps and customer-visible history only."""
    return tracking_service.build_track_view(db, claim_id, policy_no)
