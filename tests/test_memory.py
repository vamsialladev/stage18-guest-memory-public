"""Memory is per guest and per stay, opened only from a principal, and gone at check-out."""

import inspect
from datetime import datetime

import pytest
from sqlalchemy import func, select

from guestmem import db, memory
from guestmem.memory import EphemeralSession, Expired, GuestSession, SessionStore


def rows(engine, table):
    with engine.connect() as conn:
        return conn.execute(select(func.count()).select_from(table)).scalar_one()


def test_two_guests_never_see_each_others_memory(engine, principals):
    store = SessionStore(engine)
    a, b = store.open(principals["G-101"]), store.open(principals["G-102"])
    a.add_turn("guest", "We have two kids, ages 5 and 9.")
    a.remember("Party: two adults and two children (5 and 9)", "activities")
    a.set_state("last_listed", [{"activity_id": "BR-20261103-kids"}], "activities")
    assert b.history() == [] and b.facts() == [] and b.all_state() == {}
    assert store.open(principals["G-101"]).facts() == ["Party: two adults and two children (5 and 9)"]
    assert store.open(principals["G-101"]).get_state("last_listed") == [{"activity_id": "BR-20261103-kids"}]


def test_no_method_takes_an_identity():
    for cls in (SessionStore, GuestSession, EphemeralSession):
        for name, fn in inspect.getmembers(cls, inspect.isfunction):
            if name.startswith("__"):
                continue
            params = set(inspect.signature(fn).parameters)
            assert not params & {"guest_id", "stay_ref", "key", "session_key"}, (cls.__name__, name)


def test_history_is_redacted_and_ordered(engine, principals):
    s = SessionStore(engine).open(principals["G-103"])
    s.add_turn("guest", "My card is 4111 1111 1111 1111")
    s.add_turn("concierge", "Thanks, noted.")
    assert s.history() == [
        {"role": "guest", "content": "My card is [CARD]"},
        {"role": "concierge", "content": "Thanks, noted."},
    ]
    for i in range(10):
        s.add_turn("guest", f"q{i}")
    assert len(s.history(limit=2)) == 4


def test_facts_are_deduplicated_capped_and_redacted(engine, principals):
    s = SessionStore(engine).open(principals["G-103"])
    assert s.remember("Prefers mornings", "activities")
    assert not s.remember("prefers   MORNINGS", "bookings")
    assert not s.remember("   ", "bookings")
    s.remember("Phone 555-0142", "guest_services")
    assert s.facts()[-1] == "Phone [PHONE]"
    for i in range(20):
        s.remember(f"fact {i}", "activities")
    facts = s.facts()
    assert len(facts) == memory.MAX_FACTS and facts[-1] == "fact 19"


def test_state_is_redacted(engine, principals):
    s = SessionStore(engine).open(principals["G-103"])
    s.set_state("note", {"text": "card 5555 5555 5555 4444"}, "bookings")
    s.set_state("note", {"text": "replaced"}, "bookings")
    assert s.get_state("note") == {"text": "replaced"} and s.get_state("missing", 7) == 7
    s.set_state("other", {"text": "card 5555 5555 5555 4444"}, "bookings")
    assert s.get_state("other") == {"text": "card [CARD]"}


def test_memory_expires_at_check_out(engine, principals):
    store = SessionStore(engine)
    p = principals["G-105"]  # checks out 11-04 at 11:00
    s = store.open(p)
    s.remember("Birthday on the 3rd", "guest_services")
    assert s.snapshot()["expires_at"] == "2026-11-04T11:00:00"
    with pytest.raises(Expired):
        store.open(p, now=datetime(2026, 11, 4, 11, 0))
    assert rows(engine, db.sessions) == 0 and rows(engine, db.facts) == 0


def test_purge_expired(engine, principals):
    store = SessionStore(engine)
    store.open(principals["G-105"]).add_turn("guest", "hi")  # out 11-04
    store.open(principals["G-101"]).add_turn("guest", "hi")  # out 11-06
    assert store.purge_expired(datetime(2026, 11, 5, 12, 0)) == 1
    assert rows(engine, db.sessions) == 1 and rows(engine, db.turns) == 1


def test_forget_me_removes_everything(engine, principals):
    store = SessionStore(engine)
    s = store.open(principals["G-101"])
    s.add_turn("guest", "hi")
    s.remember("x", "activities")
    s.set_state("y", 1, "bookings")
    s.forget()
    assert all(rows(engine, t) == 0 for t in (db.sessions, db.turns, db.facts, db.state))


def test_a_principal_for_a_stay_that_is_not_theirs_gets_nothing(engine, principals):
    forged = principals["G-101"].__class__(**{**principals["G-101"].__dict__, "stay_ref": "BR-4822"})
    with pytest.raises(Expired):
        SessionStore(engine).open(forged)


def test_ephemeral_session_keeps_nothing(principals):
    s = EphemeralSession(principals["G-101"])
    s.add_turn("guest", "hi")
    assert s.history() == []
    assert s.remember("card 4111 1111 1111 1111", "x") and not s.remember("card 4111 1111 1111 1111", "x")
    s.set_state("a", {"t": "555-0142"}, "x")
    assert s.get_state("a") == {"t": "[PHONE]"} and s.all_state() == {"a": {"t": "[PHONE]"}}
    assert s.facts() == ["card [CARD]"] and s.snapshot()["turns"] == 0 and s.get_state("zz") is None
    s.forget()
    assert s.facts() == [] and s.all_state() == {}
