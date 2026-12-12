"""Schemas for filing a claim.

`ClaimCreate` accepts exactly the supplied practice input schema
(data/practice_claims.json), with two Stage A allowances:
- `claim_id` and `reported_at` are optional (server generates them when absent);
- `vehicle_reg_no` is an optional extra field so the customer app can have its
  registration verified at filing time; practice requests omit it.
"""
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class Declarations(BaseModel):
    """The four declaration keys used by every supplied claim."""
    model_config = ConfigDict(extra="forbid")  # typos become visible 422s, not silent data loss

    driver_had_valid_licence: bool
    alcohol_involved: bool
    commercial_use: bool
    cause: str = Field(min_length=1)  # free text; the rules never enumerate cause values


class EstimateLineIn(BaseModel):
    item: str = Field(min_length=1, max_length=160)
    part_type: str = Field(min_length=1)
    amount_inr: int = Field(ge=0)  # non-negative amounts


class ClaimCreate(BaseModel):
    model_config = ConfigDict(extra="ignore")  # tolerate unknown extra keys from external scripts

    claim_id: Optional[str] = None            # supplied -> used as-is (409 if duplicate); absent -> generated
    policy_no: str = Field(min_length=1)
    claim_type: str = Field(min_length=1)
    incident_date: str = Field(min_length=1)  # "YYYY-MM-DD", parsed in the service for friendly errors
    reported_at: Optional[str] = None         # IST without timezone suffix; server clock when absent
    garage_id: str = Field(min_length=1)
    description: str = Field(min_length=1)
    declarations: Declarations
    documents_submitted: list[str] = Field(default_factory=list)
    estimate: list[EstimateLineIn] = Field(default_factory=list)  # empty allowed (garage may add later)
    vehicle_reg_no: Optional[str] = None      # optional verification for customer submissions


class ClaimFileResponse(BaseModel):
    """The exact Stage A response contract for POST /api/claims."""
    claim_id: str
    status: str
    flags: list[str] = []
    estimated_payable_inr: Optional[int] = None
    missing_documents: list[str] = []
    notifications: list[str] = []
