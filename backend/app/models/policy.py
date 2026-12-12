from datetime import date

from sqlalchemy import Boolean, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database import Base


class Policy(Base):
    """A motor policy, loaded from data/policies.json.

    The nested `vehicle` object in the JSON is flattened into columns so the
    original fields are all preserved and queryable (reg_no is used for the
    policy lookup contract).
    """
    __tablename__ = "policies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    policy_no: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    holder_first_name: Mapped[str] = mapped_column(String(80))
    city: Mapped[str] = mapped_column(String(80))
    vehicle_make_model: Mapped[str] = mapped_column(String(120))
    vehicle_reg_no: Mapped[str] = mapped_column(String(32), index=True)
    first_registration_date: Mapped[date]
    idv_inr: Mapped[int] = mapped_column(Integer)
    start_date: Mapped[date]
    end_date: Mapped[date]
    zero_dep_addon: Mapped[bool] = mapped_column(Boolean)
    ncb_percent: Mapped[int] = mapped_column(Integer)
    base_od_premium_inr: Mapped[int] = mapped_column(Integer)
