"""Shared fixtures. Every test gets its own SQLite file in a temp directory,
so tests never touch the running app's database (backend/claimdesk.db)."""
import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app

# The background SLA scheduler is off by default, but a developer's shell may
# export CLAIMDESK_SCHEDULER=on — tests must never have a background job
# mutating claim state underneath them (rule B5 runs are driven explicitly).
import os

os.environ["CLAIMDESK_SCHEDULER"] = "off"


@pytest.fixture()
def db_url(tmp_path) -> str:
    return f"sqlite:///{tmp_path / 'test.db'}"


@pytest.fixture()
def app(db_url):
    return create_app(db_url)


@pytest.fixture()
def client(app):
    # Context manager runs the lifespan (first-start seeding).
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def db(app):
    """A session against the same database the client uses."""
    from backend.app import database

    session = database.SessionLocal()
    try:
        yield session
    finally:
        session.close()
