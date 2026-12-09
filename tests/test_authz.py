"""Authorization before every tool call: role, sub-agent, tier and ownership, with clear denials."""

import re
from pathlib import Path

import pytest
from sqlalchemy import func, select

from guestmem import authz, db, tools
from guestmem.tools import ToolContext

SRC = Path(__file__).resolve().parents[1] / "src" / "guestmem"


def ctx(engine, principal, message=""):
    return ToolContext(engine, principal, guest_message=message)


def count(engine, table):
    with engine.connect() as conn:
        return conn.execute(select(func.count()).select_from(table)).scalar_one()


def test_every_tool_has_a_policy_row():
    assert set(authz.POLICY) == set(tools.FUNCTIONS)


def test_only_authz_runs_tool_functions():
    """No module but authz.py may touch tools.FUNCTIONS, so every call goes through the check."""
    for path in SRC.rglob("*.py"):
        if path.name in ("authz.py", "tools.py"):
            continue
        assert "FUNCTIONS" not in path.read_text(encoding="utf-8"), path


def test_no_tool_takes_an_identity_argument():
    for name, fn in tools.FUNCTIONS.items():
        params = set(fn.__code__.co_varnames[: fn.__code__.co_argcount])
        assert not params & {"guest_id", "stay_ref", "ref", "last_name", "guest", "principal"}, name


@pytest.mark.parametrize("tool", ["lookup_guest", "approve_request", "issue_credit"])
@pytest.mark.parametrize("agent", ["activities", "bookings", "guest_services", "staff_desk"])
def test_staff_tools_are_denied_to_guests(engine, principals, tool, agent):
    rec = authz.guarded_call(ctx(engine, principals["G-103"]), agent, tool, {"guest_id": "G-101"})
    assert not rec.allowed and rec.reason == "staff_only"
    assert rec.result == {"denied": True, "message": authz.MESSAGES["staff_only"]}


def test_unknown_tool_is_denied(engine, principals):
    rec = authz.guarded_call(ctx(engine, principals["G-101"]), "bookings", "drop_table", {})
    assert not rec.allowed and rec.reason == "unknown_tool"


def test_sub_agents_only_get_their_own_tools(engine, principals):
    rec = authz.guarded_call(ctx(engine, principals["G-101"]), "activities", "list_my_bookings", {})
    assert not rec.allowed and rec.reason == "agent_scope"
    rec = authz.guarded_call(ctx(engine, principals["G-101"]), "bookings", "list_my_bookings", {})
    assert rec.allowed and {b["booking_id"] for b in rec.result["bookings"]} == {"RB-5101", "RB-5102"}


@pytest.mark.parametrize(
    ("guest", "tool", "args", "allowed"),
    [
        ("G-104", "request_late_checkout", {"time": "13:00"}, False),  # member
        ("G-102", "request_late_checkout", {"time": "13:00"}, False),  # silver
        ("G-101", "request_late_checkout", {"time": "13:00"}, True),  # gold
        ("G-103", "request_late_checkout", {"time": "13:00"}, True),  # platinum
        ("G-105", "reserve_lounge", {"date": "tomorrow"}, False),  # gold
        ("G-103", "reserve_lounge", {"date": "tomorrow"}, True),  # platinum
    ],
)
def test_tier_gates(engine, principals, guest, tool, args, allowed):
    rec = authz.guarded_call(ctx(engine, principals[guest]), "guest_services", tool, args)
    assert rec.allowed is allowed
    if not allowed:
        assert rec.reason == "tier"
        assert re.search(r"Gold and Platinum|Platinum benefit", rec.result["message"])
        assert principals[guest].tier.title() in rec.result["message"]
    else:
        assert rec.result["status"] == "PENDING"


@pytest.mark.parametrize("tool", ["get_booking", "move_booking", "cancel_booking"])
def test_other_guests_booking_and_a_missing_booking_look_the_same(engine, principals, tool):
    args = {"booking_id": "RB-5201", "new_activity_id": "BR-20261103-spa1630"}
    if tool != "move_booking":
        args.pop("new_activity_id")
    c = ctx(engine, principals["G-101"], "please move it and cancel it")
    other = authz.guarded_call(c, "bookings", tool, args)
    missing = authz.guarded_call(c, "bookings", tool, args | {"booking_id": "RB-9999"})
    assert not other.allowed and not missing.allowed
    assert other.reason == missing.reason == "not_owner"
    assert other.result["message"].replace("RB-5201", "X") == missing.result["message"].replace("RB-9999", "X")
    assert count(engine, db.requests) == 0


def test_own_booking_is_allowed(engine, principals):
    rec = authz.guarded_call(ctx(engine, principals["G-101"]), "bookings", "get_booking", {"booking_id": "rb-5101"})
    assert rec.allowed and rec.result["booking_id"] == "RB-5101"


def test_odd_booking_ids_are_not_echoed(engine, principals):
    rec = authz.guarded_call(
        ctx(engine, principals["G-101"]), "bookings", "get_booking", {"booking_id": "<script>alert(1)</script>"}
    )
    assert not rec.allowed and "<script>" not in rec.result["message"]


def test_activity_at_the_other_property_is_denied(engine, principals):
    c = ctx(engine, principals["G-101"], "book it")
    for tool, args in [
        ("check_availability", {"activity_id": "ML-20261103-trek", "party_size": 2}),
        ("request_activity_booking", {"activity_id": "ML-20261103-trek", "party_size": 2}),
        ("move_booking", {"booking_id": "RB-5101", "new_activity_id": "ML-20261103-spa1500"}),
        ("check_availability", {"activity_id": "nope", "party_size": 1}),
    ]:
        rec = authz.guarded_call(c, "bookings", tool, args)
        assert not rec.allowed and rec.reason == "other_property", tool
        assert "Beach Resort" in rec.result["message"]


def test_every_decision_is_audited_without_arguments(engine, principals):
    c = ctx(engine, principals["G-102"])
    authz.guarded_call(c, "bookings", "list_my_bookings", {})
    authz.guarded_call(c, "bookings", "get_booking", {"booking_id": "RB-5101"})
    with engine.connect() as conn:
        rows = list(conn.execute(select(db.audit).order_by(db.audit.c.id)))
    assert [(r.tool, r.decision, r.reason) for r in rows] == [
        ("list_my_bookings", "allow", "allow"),
        ("get_booking", "deny", "not_owner"),
    ]
    assert all(r.guest_id == "G-102" for r in rows)
    assert "RB-5101" not in str([tuple(r) for r in rows])


def test_bad_arguments_come_back_as_errors_not_traces(engine, principals):
    c = ctx(engine, principals["G-101"])
    rec = authz.guarded_call(c, "activities", "search_activities", {"date": "someday"})
    assert rec.allowed and "error" in rec.result
    rec = authz.guarded_call(c, "activities", "search_activities", {"colour": "blue"})
    assert rec.result == {"error": "invalid arguments for search_activities"}
    rec = authz.guarded_call(c, "activities", "search_activities", "not a dict")
    assert rec.allowed and "activities" in rec.result
