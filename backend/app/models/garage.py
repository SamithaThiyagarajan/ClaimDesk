from sqlalchemy import Boolean, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database import Base


class Garage(Base):
    """A repair garage; `network` drives cashless eligibility (rules M-8)."""
    __tablename__ = "garages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    garage_id: Mapped[str] = mapped_column(String(10), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    city: Mapped[str] = mapped_column(String(80), index=True)
    network: Mapped[bool] = mapped_column(Boolean)
