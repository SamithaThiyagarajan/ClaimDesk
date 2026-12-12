from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.schemas.policy import PolicyLookupOut
from backend.app.services import policy_service
from backend.app.services.policy_service import PolicyNotFoundError, RegistrationMismatchError

router = APIRouter(prefix="/api", tags=["policies"])


@router.get("/policies/lookup", response_model=PolicyLookupOut)
def lookup_policy(
    policy_no: str = Query(min_length=1),
    reg_no: str = Query(min_length=1),
    db: Session = Depends(get_db),
):
    """Identify a policy by policy number + vehicle registration (PS 3.1).

    Returns the policy and vehicle details. Expired policies are returned
    normally — policy activity on the incident date is a Level 2 rule (M-7).
    """
    try:
        policy = policy_service.find_policy(db, policy_no)
    except PolicyNotFoundError:
        raise HTTPException(
            status_code=404,
            detail=f"No policy found with number '{policy_no}'. "
                   "Please check the number on your policy document.",
        )
    try:
        policy_service.verify_registration(policy, reg_no)
    except RegistrationMismatchError:
        raise HTTPException(
            status_code=400,
            detail=f"The registration '{reg_no}' does not match the vehicle "
                   f"registered under policy '{policy.policy_no}'. "
                   "Please check your registration certificate (RC).",
        )
    return PolicyLookupOut(
        policy_no=policy.policy_no,
        holder_first_name=policy.holder_first_name,
        city=policy.city,
        vehicle={
            "make_model": policy.vehicle_make_model,
            "reg_no": policy.vehicle_reg_no,
            "first_registration_date": policy.first_registration_date,
        },
        idv_inr=policy.idv_inr,
        start_date=policy.start_date,
        end_date=policy.end_date,
        zero_dep_addon=policy.zero_dep_addon,
        ncb_percent=policy.ncb_percent,
        base_od_premium_inr=policy.base_od_premium_inr,
    )
