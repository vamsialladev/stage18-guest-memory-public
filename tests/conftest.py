"""Shared fixtures. No network, no keys: every model is a scripted stand-in, and sockets are blocked."""

import os
import socket
from datetime import datetime

import pytest

# Before any guestmem import: a fast scrypt for test PINs, a pinned clock, and no .env surprises.
os.environ["S18_NO_DOTENV"] = "1"
os.environ["S18_SCRYPT_N"] = "1024"
os.environ["S18_TODAY"] = "2026-11-02"
os.environ["S18_NOW"] = "2026-11-02T10:00:00"
os.environ.pop("ANTHROPIC_API_KEY", None)
os.environ.pop("S18_SESSION_KEY", None)

from guestmem import db, identity, seed

NOW = datetime(2026, 11, 2, 10, 0)
KEY = b"k" * 48


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    """Only loopback (Windows asyncio builds its self-pipe from a loopback socket pair); anything else fails."""
    real_connect = socket.socket.connect

    def guard(sock, address, *args, **kwargs):
        host = address[0] if isinstance(address, tuple) else ""
        if host in ("127.0.0.1", "::1"):
            return real_connect(sock, address, *args, **kwargs)
        raise RuntimeError("network access in a test")

    monkeypatch.setattr(socket.socket, "connect", guard)


@pytest.fixture(scope="session")
def _seeded_template(tmp_path_factory):
    path = tmp_path_factory.mktemp("db") / "template.db"
    engine = db.make_engine(f"sqlite:///{path.as_posix()}")
    seed.seed(engine)
    engine.dispose()
    return path


@pytest.fixture
def engine(tmp_path, _seeded_template):
    """A fresh copy of the seeded database for each test."""
    path = tmp_path / "s18.db"
    path.write_bytes(_seeded_template.read_bytes())
    eng = db.make_engine(f"sqlite:///{path.as_posix()}")
    yield eng
    eng.dispose()


def principal_for(engine, stay_ref: str, now: datetime = NOW) -> identity.Principal:
    token = identity.login(engine, stay_ref, seed.demo_pins()[stay_ref], KEY, now)
    return identity.verify(token, engine, KEY, now)


@pytest.fixture
def principals(engine):
    """Signed-in principals for every current guest, by guest ID."""
    return {g[0]: principal_for(engine, g[3]) for g in seed.GUESTS if g[0] != "G-106"}
