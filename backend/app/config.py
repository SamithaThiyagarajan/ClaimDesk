"""Application configuration.

Paths are resolved from this file's location so the app works from any
working directory. The dataset folder supplied by the organizers is the
source of truth and is never modified by the app.
"""
import os
from pathlib import Path

# backend/app/config.py -> parents[2] is the repository root (D:\ClaimDesk)
REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("CLAIMDESK_DATA_DIR", REPO_ROOT / "data"))

# Persistent SQLite database for the running app (gitignored; rebuildable from seed).
DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "claimdesk.db"
DEFAULT_DATABASE_URL = f"sqlite:///{DEFAULT_DB_PATH}"

# CORS: the two independent frontends (customer app, ops app).
CORS_ORIGINS = [
    "http://localhost:3000",
    "http://localhost:3001",
]

# Seed files (supplied, read-only)
POLICIES_FILE = DATA_DIR / "policies.json"
GARAGES_FILE = DATA_DIR / "garages.json"
SEED_CLAIMS_FILE = DATA_DIR / "seed_claims.json"


def database_url(override: str | None = None) -> str:
    """Resolve the database URL: explicit argument > env var > default file."""
    return override or os.environ.get("CLAIMDESK_DATABASE_URL") or DEFAULT_DATABASE_URL
