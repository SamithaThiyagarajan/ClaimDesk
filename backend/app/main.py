"""FastAPI application factory.

Modular monolith: routes -> services -> models, all against one database.
create_app() takes an optional database URL so tests run against an isolated
SQLite file; the running app uses backend/claimdesk.db.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from backend.app import config, database
from backend.app.routes import admin, claims, garages, meta, ops, policies, track
from backend.app.services import seed_service


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Seed a brand-new database on first startup; never touch existing data on restart."""
    db: Session = database.SessionLocal()
    try:
        seed_service.seed_if_empty(db)
    finally:
        db.close()
    yield


def create_app(db_url: str | None = None) -> FastAPI:
    database.init_engine(config.database_url(db_url))

    # Import models so Base.metadata knows every table before create_all.
    from backend.app import models  # noqa: F401
    from backend.app.database import Base

    Base.metadata.create_all(bind=database.engine)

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
