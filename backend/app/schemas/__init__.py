"""Pydantic request/response schemas.

Layering: Pydantic validates *structure and primitive types* (fast, standard
422s). Domain validation (enums, dates, references, duplicates) lives in the
service layer so every error message is friendly and every response shape is
consistent: {"detail": "<message>"}.
"""
from backend.app.schemas.policy import PolicyLookupOut, VehicleOut
from backend.app.schemas.garage import GarageOut
from backend.app.schemas.claim import (
    ClaimCreate,
    ClaimFileResponse,
    Declarations,
    EstimateLineIn,
)

__all__ = [
    "PolicyLookupOut",
    "VehicleOut",
    "GarageOut",
    "ClaimCreate",
    "ClaimFileResponse",
    "Declarations",
    "EstimateLineIn",
]
