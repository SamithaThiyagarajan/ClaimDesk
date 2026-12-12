"""SQLAlchemy engine, session factory and declarative base.

One engine per application instance. Tests create their own engine pointed
at an isolated temporary SQLite file, so tests never touch app data.
"""
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

engine = None
SessionLocal = None


class Base(DeclarativeBase):
    pass


def init_engine(database_url: str) -> None:
    """Create/recreate the engine for the given URL.

    check_same_thread=False: FastAPI serves requests on a thread pool while
    SQLite connections are created per request via SessionLocal.
    """
    global engine, SessionLocal
    engine = create_engine(
        database_url,
        connect_args={"check_same_thread": False},
        future=True,
    )
    SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


def get_db():
    """FastAPI dependency yielding one session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
