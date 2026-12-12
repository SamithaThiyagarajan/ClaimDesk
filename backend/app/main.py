"""FastAPI application factory.

Modular monolith: routes -> services -> models, all against one database.
create_app() takes an optional database URL so tests run against an isolated
SQLite file; the running app uses backend/claimdesk.db.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from backend.app import config, database
from backend.app.routes import admin, claims, garages, meta, ops, policies, track
from backend.app.services import scheduler_service, seed_service

# Columns added after the first release. SQLite cannot add them via
# create_all on an existing database, so startup ALTERs the table when a
# column is missing. Additive-only, so old rows stay valid (NULL = not yet
# evaluated).
_ADDED_COLUMNS = {
    "claims": [
        ("matched_rule_id", "VARCHAR(8)"),
        ("decision_reason", "TEXT"),
        ("decision_breakdown", "JSON"),
    ],
}


def _migrate_additive() -> None:
    inspector = inspect(database.engine)
    with database.engine.begin() as conn:
        for table, columns in _ADDED_COLUMNS.items():
            if table not in inspector.get_table_names():
                continue  # create_all made it fresh with every column
            present = {c["name"] for c in inspector.get_columns(table)}
            for name, ddl in columns:
                if name not in present:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Seed a brand-new database on first startup; never touch existing data on
    restart. Starts the background SLA scheduler ONLY when enabled via
    CLAIMDESK_SCHEDULER (off by default — tests and the official checker run
    with it disabled; see services/scheduler_service.py)."""
    db: Session = database.SessionLocal()
    try:
        seed_service.seed_if_empty(db)
    finally:
        db.close()
    scheduler_service.start()
    yield
    scheduler_service.stop()


def create_app(db_url: str | None = None) -> FastAPI:
    database.init_engine(config.database_url(db_url))

    # Import models so Base.metadata knows every table before create_all.
    from backend.app import models  # noqa: F401
    from backend.app.database import Base

    Base.metadata.create_all(bind=database.engine)
    _migrate_additive()

    app = FastAPI(title="ClaimDesk API", version="0.1.0", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(policies.router)
    app.include_router(garages.router)
    app.include_router(claims.router)
    app.include_router(ops.router)
    app.include_router(track.router)
    app.include_router(meta.router)
    app.include_router(admin.router)
    return app


app = create_app()
