"""Garage listing with network membership (rules M-8 relies on `network`)."""
from sqlalchemy.orm import Session

from backend.app.models import Garage


def list_garages(db: Session) -> list[Garage]:
    return db.query(Garage).order_by(Garage.garage_id).all()
