"""Settings from the environment (README: Configuration). Secrets have no defaults and are never logged.

Adapted from Stage 6's `concierge/config.py` (711803c): Streamlit secrets and the Neon URL handling were dropped
(this app is FastAPI and local only); the simulated clock is kept, renamed S18_TODAY / S18_NOW.
"""

from __future__ import annotations

import os
from datetime import date, datetime, time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
if not os.getenv("S18_NO_DOTENV"):  # tests set it, so a key in .env never reaches a test process
    load_dotenv(ROOT / ".env")

DATA_DIR = ROOT / "data"
DOCS_DIR = DATA_DIR / "docs"
RUNTIME_DIR = ROOT / "runtime"
PROPERTIES = {"beach-resort": "Beach Resort", "mountain-lodge": "Mountain Lodge"}
SCHEDULE_DAYS = 14
TOP_K = int(os.getenv("S18_TOP_K", "4"))
CHECKOUT_TIME = time(11, 0)  # stays end at 11:00 on the check-out date; tokens and memory end with them
SESSION_HOURS = float(os.getenv("S18_SESSION_HOURS", "8"))
PORT = int(os.getenv("S18_PORT", "18018"))
MODEL_ALIAS = os.getenv("S18_MODEL_ALIAS", "concierge-default")
TENANT_ID = "s18-concierge"


def env(name: str, default: str = "") -> str:
    return os.getenv(name, default)


def database_url() -> str:
    return os.getenv("S18_DATABASE_URL") or f"sqlite:///{(RUNTIME_DIR / 's18.db').as_posix()}"


def today() -> date:
    """The resort's today. S18_TODAY pins it (the eval uses 2026-11-02 so answers never go stale)."""
    pinned = os.getenv("S18_TODAY", "")
    return date.fromisoformat(pinned) if pinned else now().date()


def now() -> datetime:
    pinned = os.getenv("S18_NOW", "")
    return datetime.fromisoformat(pinned) if pinned else datetime.now().replace(microsecond=0)


def checkout_at(check_out: str) -> datetime:
    return datetime.combine(date.fromisoformat(check_out), CHECKOUT_TIME)
