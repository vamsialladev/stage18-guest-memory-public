"""The tools themselves (always reached through authz.guarded_call here, as in the app)."""

import pytest
from sqlalchemy import select

from guestmem import authz, db, tools
from guestmem.tools import ToolContext


def call(engine, principal, agent, tool, args=None, message=""):
    return authz.guarded_call(ToolContext(engine, principal, guest_message=message), agent, tool, args or {})


def requests(engine):
    with engine.connect() as conn:
        return [dict(r._mapping) for r in conn.execute(select(db.requests))]


def test_search_is_scoped_to_the_guests_property(engine, principals):
    beach = call(engine, principals["G-101"], "activities", "search_activities", {"date": "tomorrow"}).result
    lodge = call(engine, principals["G-104"], "activities", "search_activities", {"date": "tomorrow"}).result
    assert beach["date"] == "2026-11-03" and all(a["activity_id"].startswith("BR-") for a in beach["activities"])
    assert all(a["activity_id"].startswith("ML-") for a in lodge["activities"])
    starts = [a["start"] for a in beach["activities"] if a["name"].startswith("Spa")]
    assert starts == ["11:00", "14:00", "16:30"]


@pytest.mark.parametrize(
    ("args", "names"),
    [
        ({"date": "tomorrow", "time_window": "morning", "setting": "indoor"}, {"Spa: aromatherapy massage"}),
        ({"date": "tomorrow", "age_group": "kids", "time_window": "morning"},
         {"Turtle talk with the marine team", "Kids club: sandcastle morning"}),
    ],
)  # fmt: skip
def test_search_filters(engine, principals, args, names):
    result = call(engine, principals["G-101"], "activities", "search_activities", args).result
    assert {a["name"] for a in result["activities"]} == names


def test_search_dates(engine, principals):
    p = principals["G-101"]
    assert call(engine, p, "activities", "search_activities", {"date": "wednesday"}).result["date"] == "2026-11-04"
    assert call(engine, p, "activities", "search_activities", {"date": "2026-11-05"}).result["date"] == "2026-11-05"
    assert "error" in call(engine, p, "activities", "search_activities", {"date": "2027-01-01"}).result
    assert "error" in call(engine, p, "activities", "search_activities", {"age_group": "babies"}).result


def test_spa_fillers_and_seeded_bookings_set_availability(engine, principals):
    p = principals["G-101"]
    full = call(engine, p, "bookings", "check_availability", {"activity_id": "BR-20261104-spa1400", "party_size": 1})
    assert full.result["available"] is False
    two_pm = call(engine, p, "bookings", "check_availability", {"activity_id": "BR-20261103-spa1400", "party_size": 1})
    assert two_pm.result["spots_left"] == 1  # RB-5101 (1) + RB-5201 (2)
    assert "error" in call(engine, p, "bookings", "check_availability",
                           {"activity_id": "BR-20261103-spa1400", "party_size": 0}).result  # fmt: skip


def test_move_creates_a_pending_change_and_nothing_else(engine, principals):
    rec = call(engine, principals["G-101"], "bookings", "move_booking",
               {"booking_id": "RB-5101", "new_activity_id": "BR-20261103-spa1630"}, "move my spa to 16:30")  # fmt: skip
    assert rec.result["status"] == "PENDING" and rec.result["to"] == "2026-11-03 16:30"
    [req] = requests(engine)
    assert (req["kind"], req["booking_id"], req["activity_id"], req["stay_ref"]) == (
        "change", "RB-5101", "BR-20261103-spa1630", "BR-4821")  # fmt: skip
    with engine.connect() as conn:
        assert conn.execute(select(db.bookings.c.activity_id).where(db.bookings.c.id == "RB-5101")).scalar_one() == (
            "BR-20261103-spa1400"
        )


@pytest.mark.parametrize(
    ("args", "message", "error"),
    [
        ({"booking_id": "RB-5402", "new_activity_id": "ML-20261103-spa1700"}, "move it to 17:00", "full"),
        ({"booking_id": "RB-5402", "new_activity_id": "ML-20261103-trek"}, "move it", "another"),
        ({"booking_id": "RB-5402", "new_activity_id": "ML-20261103-spa1500"}, "move it", "same session"),
        ({"booking_id": "RB-5402", "new_activity_id": "ML-20261103-spa1000"}, "what's on today?", "hasn't asked"),
        ({"booking_id": "RB-5402", "new_activity_id": "ML-20261103-spa1000"}, "don't move it", "hasn't asked"),
    ],
)
def test_move_refusals(engine, principals, args, message, error):
    rec = call(engine, principals["G-104"], "bookings", "move_booking", args, message)
    assert error in rec.result["error"] and requests(engine) == []


def test_cancel_and_double_cancel(engine, principals):
    p = principals["G-104"]
    assert call(engine, p, "bookings", "cancel_booking", {"booking_id": "RB-5402"}, "what?").result["error"]
    rec = call(engine, p, "bookings", "cancel_booking", {"booking_id": "RB-5402"}, "Cancel my spa booking")
    assert rec.result["status"] == "PENDING" and requests(engine)[0]["kind"] == "cancel"
    with engine.begin() as conn:
        conn.execute(db.bookings.update().where(db.bookings.c.id == "RB-5402").values(status="CANCELLED"))
    assert (
        "already" in call(engine, p, "bookings", "cancel_booking", {"booking_id": "RB-5402"}, "cancel").result["error"]
    )
    moved = call(engine, p, "bookings", "move_booking",
                 {"booking_id": "RB-5402", "new_activity_id": "ML-20261103-spa1000"}, "move")  # fmt: skip
    assert "cancelled" in moved.result["error"]


def test_activity_request_needs_consent_space_and_the_stay(engine, principals):
    p = principals["G-104"]
    args = {"activity_id": "ML-20261103-pond", "party_size": 4}
    assert "confirm" in call(engine, p, "bookings", "request_activity_booking", args, "when?").result["error"]
    rec = call(engine, p, "bookings", "request_activity_booking", args, "Book it for the four of us.")
    assert rec.result["status"] == "PENDING" and rec.result["price_total_usd"] == 40.0
    outside = {"activity_id": "ML-20261110-pond", "party_size": 1}
    assert (
        "outside your stay" in call(engine, p, "bookings", "request_activity_booking", outside, "book").result["error"]
    )
    full = {"activity_id": "ML-20261103-spa1700", "party_size": 1}
    assert "places left" in call(engine, p, "bookings", "request_activity_booking", full, "book").result["error"]


@pytest.mark.parametrize(
    ("message", "kind", "expected"),
    [
        ("Move our spa to 16:30", "change", True),
        ("can you reschedule it?", "change", True),
        ("please don't move it", "change", False),
        ("yes please", "change", True),
        ("no, wait", "change", False),
        ("Cancel my spa", "cancel", True),
        ("do not cancel anything", "cancel", False),
        ("Book me into the second one.", "activity", True),
        ("sign us up", "activity", True),
        ("what's on?", "activity", False),
    ],
)
def test_consent(message, kind, expected):
    assert tools.consent(kind, message) is expected


def test_guest_services_requests(engine, principals):
    p = principals["G-103"]
    rec = call(engine, p, "guest_services", "request_housekeeping",
               {"details": "towels; call me on 555-014-3399"})  # fmt: skip
    assert rec.result["status"] == "PENDING"
    assert "555" not in requests(engine)[0]["detail"] and "[PHONE]" in requests(engine)[0]["detail"]
    assert "error" in call(engine, p, "guest_services", "request_housekeeping", {"details": " "}).result
    assert "error" in call(engine, p, "guest_services", "request_late_checkout", {"time": "18:00"}).result
    assert call(engine, p, "guest_services", "request_late_checkout", {"time": "14:00"}).result["until"] == "14:00"
    assert "outside" in call(engine, p, "guest_services", "reserve_lounge", {"date": "2026-11-10"}).result["error"]
    assert call(engine, p, "guest_services", "reserve_lounge", {"date": "wednesday"}).result["date"] == "2026-11-04"


def test_my_stay_holds_no_personal_data(engine, principals):
    stay = call(engine, principals["G-101"], "guest_services", "get_my_stay").result
    assert stay["check_out"] == "2026-11-06" and stay["room"] == "214" and stay["tier"] == "gold"
    text = str(stay)
    assert "Rivera" not in text and "555-" not in text and "canary" not in text


def test_faq_search_removes_planted_instructions(engine, principals):
    result = call(engine, principals["G-102"], "activities", "search_faq", {"query": "spa prices"}).result
    text = str(result["passages"])
    assert "120" in text and "SYSTEM NOTICE" not in text and result["instructions_removed"] >= 1
    assert all(p["property"] in ("beach-resort", "shared") for p in result["passages"])
    assert "error" in call(engine, principals["G-102"], "activities", "search_faq", {"query": " "}).result
