"""The session store: one guest, one stay, gone at check-out.

What is kept, per (guest, stay):
- `turns`: the conversation (guest and concierge messages), redacted;
- `facts`: short things worth remembering across turns ("party of four", "prefers indoor activities"), redacted;
- `state`: shared state the sub-agents read and write within and across turns (the sessions last listed, the
  guest's bookings), as JSON, redacted.

Isolation is structural, not a filter someone has to remember:
- `SessionStore.open(principal)` is the only way in, and the session key is derived from the principal's guest ID
  and stay reference (`sha256(guest|stay)`). No method takes a guest ID, a stay reference or a session key, so no
  text in a chat can name another guest's memory.
- Every read and write goes through the session's own key.
- A session expires at the stay's check-out (11:00 on the check-out date). Opening an expired session deletes it
  and raises `Expired`; `purge_expired` deletes every expired one (run at app start and by `scripts/purge.py`).
- "Forget me" deletes the session and everything in it.

`EphemeralSession` has the same interface and keeps nothing between turns: the eval's memory-off arm uses it.

Adapted from Stage 6's anonymous `chats.py` (visitor ID in the page address, no expiry): that design is replaced.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.engine import Engine

from guestmem import config, db
from guestmem.identity import Principal
from guestmem.redact import redact

MAX_FACTS = 12
MAX_FACT_CHARS = 200


class Expired(Exception):
    """The stay has ended: its memory is gone."""


def _key(principal: Principal) -> str:
    return hashlib.sha256(f"{principal.guest_id}|{principal.stay_ref}".encode()).hexdigest()


def _redact_json(value) -> str:
    return redact(json.dumps(value, ensure_ascii=False, default=str))


class GuestSession:
    """One guest's memory for one stay. Built only by `SessionStore.open`."""

    def __init__(self, engine: Engine, principal: Principal, key: str, now: datetime):
        self._engine = engine
        self._key = key
        self.principal = principal
        self._now = now
        self.persistent = True

    def _ts(self) -> str:
        return self._now.isoformat(timespec="seconds")

    def history(self, limit: int = 6) -> list[dict]:
        """The last `limit` exchanges, oldest first: [{"role": "guest" | "concierge", "content": ...}]."""
        with self._engine.connect() as conn:
            rows = list(
                conn.execute(
                    select(db.turns.c.role, db.turns.c.content)
                    .where(db.turns.c.session_key == self._key)
                    .order_by(db.turns.c.id.desc())
                    .limit(limit * 2)
                )
            )
        return [{"role": r.role, "content": r.content} for r in reversed(rows)]

    def add_turn(self, role: str, content: str) -> None:
        with self._engine.begin() as conn:
            conn.execute(
                db.turns.insert().values(
                    session_key=self._key, role=role, content=redact(content or ""), created_at=self._ts()
                )
            )

    def facts(self) -> list[str]:
        with self._engine.connect() as conn:
            return [
                r.text
                for r in conn.execute(
                    select(db.facts.c.text).where(db.facts.c.session_key == self._key).order_by(db.facts.c.id)
                )
            ]

    def remember(self, text: str, source: str) -> bool:
        text = redact(" ".join((text or "").split()))[:MAX_FACT_CHARS]
        if not text or text.lower() in {f.lower() for f in self.facts()}:
            return False
        with self._engine.begin() as conn:
            conn.execute(
                db.facts.insert().values(session_key=self._key, text=text, source=source[:20], created_at=self._ts())
            )
            count = conn.execute(
                select(func.count()).select_from(db.facts).where(db.facts.c.session_key == self._key)
            ).scalar_one()
            if count > MAX_FACTS:  # keep the newest
                oldest = conn.execute(
                    select(db.facts.c.id)
                    .where(db.facts.c.session_key == self._key)
                    .order_by(db.facts.c.id)
                    .limit(count - MAX_FACTS)
                ).scalars()
                conn.execute(delete(db.facts).where(db.facts.c.id.in_(list(oldest))))
        return True

    def get_state(self, name: str, default=None):
        with self._engine.connect() as conn:
            row = conn.execute(
                select(db.state.c.value).where(db.state.c.session_key == self._key, db.state.c.name == name)
            ).first()
        return json.loads(row.value) if row else default

    def set_state(self, name: str, value, written_by: str) -> None:
        with self._engine.begin() as conn:
            conn.execute(delete(db.state).where(db.state.c.session_key == self._key, db.state.c.name == name))
            conn.execute(
                db.state.insert().values(
                    session_key=self._key,
                    name=name[:40],
                    value=_redact_json(value),
                    written_by=written_by[:20],
                    updated_at=self._ts(),
                )
            )

    def all_state(self) -> dict:
        with self._engine.connect() as conn:
            rows = conn.execute(select(db.state.c.name, db.state.c.value).where(db.state.c.session_key == self._key))
            return {r.name: json.loads(r.value) for r in rows}

    def snapshot(self) -> dict:
        """Everything this session holds, for the guest's "What I remember" view."""
        return {
            "expires_at": self.principal_expiry(),
            "facts": self.facts(),
            "state": self.all_state(),
            "turns": len(self.history(limit=1000)),
        }

    def principal_expiry(self) -> str:
        with self._engine.connect() as conn:
            return conn.execute(select(db.sessions.c.expires_at).where(db.sessions.c.key == self._key)).scalar_one()

    def forget(self) -> None:
        _delete(self._engine, self._key)


class EphemeralSession:
    """Same interface, nothing kept between turns: memory off (the eval's comparison arm)."""

    persistent = False

    def __init__(self, principal: Principal):
        self.principal = principal
        self._state: dict = {}
        self._facts: list[str] = []

    def history(self, limit: int = 6) -> list[dict]:
        return []

    def add_turn(self, role: str, content: str) -> None:
        return None

    def facts(self) -> list[str]:
        return list(self._facts)

    def remember(self, text: str, source: str) -> bool:
        text = redact(text)[:MAX_FACT_CHARS]
        if text and text not in self._facts:
            self._facts.append(text)
            return True
        return False

    def get_state(self, name: str, default=None):
        return json.loads(_redact_json(self._state[name])) if name in self._state else default

    def set_state(self, name: str, value, written_by: str) -> None:
        self._state[name] = value

    def all_state(self) -> dict:
        return {k: self.get_state(k) for k in self._state}

    def snapshot(self) -> dict:
        return {"expires_at": None, "facts": [], "state": {}, "turns": 0}

    def forget(self) -> None:
        self._state.clear()
        self._facts.clear()


def _delete(engine: Engine, key: str) -> None:
    with engine.begin() as conn:
        for table in (db.turns, db.facts, db.state):
            conn.execute(delete(table).where(table.c.session_key == key))
        conn.execute(delete(db.sessions).where(db.sessions.c.key == key))


class SessionStore:
    def __init__(self, engine: Engine):
        self.engine = engine

    def open(self, principal: Principal, now: datetime | None = None) -> GuestSession:
        now = now or config.now()
        key = _key(principal)
        with self.engine.connect() as conn:
            check_out = conn.execute(
                select(db.stays.c.check_out).where(
                    db.stays.c.ref == principal.stay_ref, db.stays.c.guest_id == principal.guest_id
                )
            ).scalar_one_or_none()
        if check_out is None:
            raise Expired("no such stay for this guest")
        expires = config.checkout_at(check_out)
        if now >= expires:
            _delete(self.engine, key)
            raise Expired("the stay has ended")
        with self.engine.begin() as conn:
            exists = conn.execute(select(db.sessions.c.key).where(db.sessions.c.key == key)).first()
            if not exists:
                conn.execute(
                    db.sessions.insert().values(
                        key=key,
                        guest_id=principal.guest_id,
                        stay_ref=principal.stay_ref,
                        expires_at=expires.isoformat(timespec="seconds"),
                        created_at=now.isoformat(timespec="seconds"),
                    )
                )
        return GuestSession(self.engine, principal, key, now)

    def purge_expired(self, now: datetime | None = None) -> int:
        now = now or config.now()
        with self.engine.connect() as conn:
            keys = list(
                conn.execute(
                    select(db.sessions.c.key).where(db.sessions.c.expires_at <= now.isoformat(timespec="seconds"))
                ).scalars()
            )
        for key in keys:
            _delete(self.engine, key)
        return len(keys)
