"""Policy lookup: policy number + vehicle registration (problem statement 3.1).

Friendly errors:
- unknown policy number -> 404
- registration mismatch -> 400

An expired policy is still returned: activity on the incident date is a
Level 2 triage rule (M-7 / R1), never a lookup-time rejection.
"""
from sqlalchemy.orm import Session

from backend.app.models import Policy


class PolicyNotFoundError(Exception):
    pass


class RegistrationMismatchError(Exception):
    pass


def find_policy(db: Session, policy_no: str) -> Policy:
    policy = db.query(Policy).filter(Policy.policy_no == policy_no).first()
    if policy is None:
        raise PolicyNotFoundError(policy_no)
    return policy


def verify_registration(policy: Policy, reg_no: str) -> None:
    """Case-insensitive comparison; formatting differences are tolerated."""
    if policy.vehicle_reg_no.replace(" ", "").upper() != reg_no.replace(" ", "").upper():
        raise RegistrationMismatchError(reg_no)
