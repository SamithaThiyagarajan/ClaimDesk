from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.services import seed_service

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.post("/reset")
def admin_reset(db: Session = Depends(get_db)):
    """Reset the database to exactly the original seed data (API contract Part C).

    Clears generated claims, audit events, notes and notifications, then reloads
    policies, garages and seed claims. One session, one commit -> transactional:
    a failure leaves the previous data untouched.
    """
    counts = seed_service.reset_to_seed(db)
    db.commit()
    return {"ok": True, "counts": counts}
