"""Central clock for ClaimDesk.

The buildathon world runs on IST timestamps **without a timezone suffix**
(e.g. "2026-12-12T18:00:00", see 02-rules Part C). All datetimes produced
and stored by this app are naive and represent IST.

Scenario date: the brief says "Treat today as 12 Dec 2026", so the clock
defaults to a fixed moment inside that scenario world instead of the real
wall clock. This keeps generated timestamps consistent with the seeded
policy dates and makes every run deterministic.

Determinism / testing: set CLAIMDESK_NOW (ISO, no timezone suffix) to pin
the clock to any instant, e.g. CLAIMDESK_NOW=2026-12-12T10:30:00.
"""
import os
from datetime import date, datetime

# A representative "now" inside the scenario day.
SCENARIO_NOW = datetime(2026, 12, 12, 18, 0, 0)


def now() -> datetime:
    """Current IST moment (naive, no timezone suffix)."""
    raw = os.environ.get("CLAIMDESK_NOW")
    if raw:
        parsed = datetime.fromisoformat(raw)
        if parsed.tzinfo is not None:
            raise ValueError("CLAIMDESK_NOW must be an IST timestamp without timezone suffix")
        return parsed
    return SCENARIO_NOW


def today() -> date:
    """Current scenario date."""
    return now().date()


def format_ts(value: datetime) -> str:
    """Serialize a datetime the way the API contract expects: 2026-12-12T18:00:00."""
    return value.strftime("%Y-%m-%dT%H:%M:%S")
