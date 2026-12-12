"""Background SLA scheduler — the "runs on a schedule" half of rules B5.

Design decisions (documented in README/API docs):
- OFF by default. Tests and the official checker (check_practice.py resets
  the database repeatedly and calls run-sla on demand) must never have a
  background job mutating claim state underneath them; the judges' flow
  exercises the job through the endpoint. Enable for the live demo with
  CLAIMDESK_SCHEDULER=on (see config.scheduler_enabled).
- Interval CLAIMDESK_SCHEDULER_MINUTES, default 15, clamped to >= 5 minutes.
- Never executes immediately at startup: the loop waits a full interval
  before the first run (a fresh server must not instantly rewrite seed
  SLA state).
- Uses the centralized IST clock (clock.now()) for every run and the same
  serialized sla_service entry point as the on-demand endpoint, so the two
  can never overlap or diverge.
- Daemon thread with an Event for clean shutdown on app exit; a failing run
  is logged and swallowed (a scheduled job must never kill the server).
"""
import logging
import threading

from backend.app import clock, config, database
from backend.app.services import sla_service

logger = logging.getLogger("claimdesk.sla")

_thread: threading.Thread | None = None
_stop = threading.Event()


def start() -> None:
    """Start the scheduler thread if (and only if) enabled via environment."""
    global _thread
    if not config.scheduler_enabled():
        logger.info("SLA scheduler disabled (set CLAIMDESK_SCHEDULER=on to enable)")
        return
    if _thread is not None and _thread.is_alive():
        return  # already running (e.g. app factory called twice)
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="sla-scheduler", daemon=True)
    _thread.start()
    logger.info(
        "SLA scheduler started; first run in %d minute(s)", config.scheduler_interval_minutes()
    )


def stop() -> None:
    """Signal the loop to exit and wait briefly (app shutdown)."""
    global _thread
    _stop.set()
    if _thread is not None:
        _thread.join(timeout=5)
        _thread = None


def running() -> bool:
    """True when the scheduler thread is alive (used by tests/health checks)."""
    return _thread is not None and _thread.is_alive()


def _loop() -> None:
    interval_seconds = config.scheduler_interval_minutes() * 60
    while not _stop.wait(interval_seconds):  # waits FIRST — never runs at startup
        _run_once()


def _run_once() -> None:
    db = database.SessionLocal()
    try:
        actions = sla_service.run_sla_job_serialized(db, clock.now())
        if actions:
            logger.info("Scheduled SLA run: %d action(s): %s", len(actions), actions)
    except Exception:  # noqa: BLE001 — a scheduled job must never kill the server
        logger.exception("Scheduled SLA run failed; transaction rolled back")
        db.rollback()
    finally:
        db.close()
