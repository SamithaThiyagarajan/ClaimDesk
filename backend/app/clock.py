"""Central clock for ClaimDesk.

The buildathon world runs on IST timestamps **without a timezone suffix**
(e.g. "2026-12-12T18:00:00", see 02-rules Part C). All datetimes produced
and stored by this app are naive and represent IST.

Default: the real current time converted to IST (UTC+5:30), so newly filed
claims and time-in-status are truthful during the demo. The scenario date in
the brief is 12 Dec 2026, which is the real "today" of the buildathon.

Determinism / testing: set CLAIMDESK_NOW (ISO, no timezone suffix) to pin
the clock to any instant, e.g. CLAIMDESK_NOW=2026-12-12T10:30:00.
"""
import os
from datetime import date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


def now() -> datetime:
    """Current IST moment (naive, no timezone suffix, second precision —
    matching the seed data and the API contract examples)."""
    raw = os.environ.get("CLAIMDESK_NOW")
    if raw:
        parsed = datetime.fromisoformat(raw)
        if parsed.tzinfo is not None:
            raise ValueError("CLAIMDESK_NOW must be an IST timestamp without timezone suffix")
        return parsed
    return datetime.now(IST).replace(tzinfo=None, microsecond=0)


def today() -> date:
    """Current scenario date."""
    return now().date()


def format_ts(value: datetime) -> str:
    """Serialize a datetime the way the API contract expects: 2026-12-12T18:00:00."""
    return value.strftime("%Y-%m-%dT%H:%M:%S")
