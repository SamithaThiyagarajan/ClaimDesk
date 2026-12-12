from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.schemas.garage import GarageOut
from backend.app.services import garage_service

router = APIRouter(prefix="/api", tags=["garages"])


@router.get("/garages", response_model=list[GarageOut])
def get_garages(db: Session = Depends(get_db)):
    """All garages with network membership (cashless only at network garages, M-8)."""
    return garage_service.list_garages(db)
