from datetime import date

from pydantic import BaseModel


class VehicleOut(BaseModel):
    make_model: str
    reg_no: str
    first_registration_date: date


class PolicyLookupOut(BaseModel):
    """Policy + vehicle details returned by the lookup endpoint."""
    policy_no: str
    holder_first_name: str
    city: str
    vehicle: VehicleOut
    idv_inr: int
    start_date: date
    end_date: date
    zero_dep_addon: bool
    ncb_percent: int
    base_od_premium_inr: int
