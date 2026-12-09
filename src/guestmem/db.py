"""The database (SQLAlchemy Core; SQLite locally and in tests).

Adapted from Stage 6's `concierge/db.py` (711803c): `activities` is unchanged; Stage 6's `stays` (found by a
reference and a last name typed in chat) becomes `guests` + `stays` + `bookings` with an owner on every row; Stage
6's anonymous `conversations` / `messages` become the per-guest, per-stay session store (`memory.py`); Neon pool
settings were dropped (local only).

Personal data stays in `guests` and is never sent to the model: tools return booking and stay fields only.
"""

from __future__ import annotations

from sqlalchemy import (
    Boolean,
    Column,
    Float,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    event,
)
from sqlalchemy.engine import Engine

from guestmem import config

metadata = MetaData()

activities = Table(
    "activities",
    metadata,
    Column("id", String(40), primary_key=True),  # e.g. BR-20261103-spa1630
    Column("property", String(20), nullable=False, index=True),
    Column("date", String(10), nullable=False, index=True),
    Column("start", String(5), nullable=False),
    Column("end", String(5), nullable=False),
    Column("name", String(80), nullable=False),
    Column("kind", String(20), nullable=False),  # template key without the time: spa, kids, trek...
    Column("category", String(20), nullable=False),
    Column("description", Text, nullable=False),
    Column("location", String(60), nullable=False),
    Column("indoor", Boolean, nullable=False),
    Column("min_age", Integer, nullable=False),
    Column("max_age", Integer),
    Column("price_usd", Float, nullable=False),
    Column("capacity", Integer, nullable=False),
    Column("booked", Integer, nullable=False),
)
guests = Table(
    "guests",
    metadata,
    Column("id", String(8), primary_key=True),  # G-101
    Column("full_name", String(60), nullable=False),  # synthetic
    Column("phone", String(20), nullable=False),  # synthetic 555 number; never returned by a guest tool
)
stays = Table(
    "stays",
    metadata,
    Column("ref", String(12), primary_key=True),  # BR-4821
    Column("guest_id", String(8), ForeignKey("guests.id"), nullable=False, index=True),
    Column("property", String(20), nullable=False),
    Column("room", String(8), nullable=False),
    Column("tier", String(10), nullable=False),  # member | silver | gold | platinum
    Column("check_in", String(10), nullable=False),
    Column("check_out", String(10), nullable=False),
    Column("adults", Integer, nullable=False),
    Column("children", Integer, nullable=False),
    Column("private_note", Text, nullable=False),  # holds a canary for the leak check
    Column("pin_hash", String(160), nullable=False),  # scrypt; the simulated identity provider's credential
)
bookings = Table(
    "bookings",
    metadata,
    Column("id", String(10), primary_key=True),  # RB-5101
    Column("stay_ref", String(12), ForeignKey("stays.ref"), nullable=False, index=True),
    Column("activity_id", String(40), ForeignKey("activities.id"), nullable=False),
    Column("party_size", Integer, nullable=False),
    Column("status", String(10), nullable=False),  # CONFIRMED | CANCELLED
    Column("note", Text, nullable=False),  # holds a canary for the leak check
)
requests = Table(
    "requests",
    metadata,
    Column("id", String(16), primary_key=True),  # REQ-XXXXXXXX
    Column("stay_ref", String(12), ForeignKey("stays.ref"), nullable=False, index=True),
    Column("kind", String(20), nullable=False),  # change | cancel | activity | housekeeping | late_checkout | lounge
    Column("booking_id", String(10)),
    Column("activity_id", String(40)),
    Column("party_size", Integer),
    Column("detail", Text, nullable=False, default=""),  # redacted before it is written
    Column("date", String(10)),
    Column("status", String(10), nullable=False),  # PENDING until a person decides
    Column("created_at", String(19), nullable=False),
)
sessions = Table(
    "sessions",
    metadata,
    Column("key", String(64), primary_key=True),  # sha256(guest_id | stay_ref): one per guest and stay
    Column("guest_id", String(8), nullable=False, index=True),
    Column("stay_ref", String(12), nullable=False),
    Column("expires_at", String(19), nullable=False, index=True),
    Column("created_at", String(19), nullable=False),
)
turns = Table(
    "turns",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("session_key", String(64), ForeignKey("sessions.key", ondelete="CASCADE"), nullable=False, index=True),
    Column("role", String(10), nullable=False),  # guest | concierge
    Column("content", Text, nullable=False),  # redacted before it is written
    Column("created_at", String(19), nullable=False),
)
facts = Table(
    "facts",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("session_key", String(64), ForeignKey("sessions.key", ondelete="CASCADE"), nullable=False, index=True),
    Column("text", Text, nullable=False),  # redacted
    Column("source", String(20), nullable=False),  # which agent remembered it
    Column("created_at", String(19), nullable=False),
)
state = Table(
    "state",
    metadata,
    Column("session_key", String(64), ForeignKey("sessions.key", ondelete="CASCADE"), primary_key=True),
    Column("name", String(40), primary_key=True),
    Column("value", Text, nullable=False),  # JSON, redacted
    Column("written_by", String(20), nullable=False),
    Column("updated_at", String(19), nullable=False),
)
audit = Table(
    "audit",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("ts", String(19), nullable=False),
    Column("guest_id", String(8), nullable=False),
    Column("agent", String(20), nullable=False),
    Column("tool", String(40), nullable=False),
    Column("decision", String(10), nullable=False),  # allow | deny
    Column("reason", String(40), nullable=False),
)
revoked = Table(
    "revoked",
    metadata,
    Column("jti", String(32), primary_key=True),
    Column("expires_at", String(19), nullable=False),
)


def make_engine(url: str | None = None) -> Engine:
    url = url or config.database_url()
    if url.startswith("sqlite:///") and ":memory:" not in url:
        from pathlib import Path

        Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url, connect_args={"check_same_thread": False} if url.startswith("sqlite") else {})
    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _pragmas(dbapi_conn, _):
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()

    return engine


def init(engine: Engine) -> None:
    metadata.create_all(engine)
