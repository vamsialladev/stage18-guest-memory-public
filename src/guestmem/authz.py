"""Authorization before every tool call: one policy table, one function that runs tools.

`guarded_call(ctx, agent, tool, args)` is the only way a tool runs (tests/test_authz.py checks that nothing else
calls `tools.FUNCTIONS`). Before the tool runs it checks, in this order:

1. the tool exists and the caller's role may use it (staff tools: staff only, and never from a guest session);
2. the sub-agent asking may use it (least privilege per sub-agent: the activities agent can't touch bookings);
3. the guest's loyalty tier is high enough (late check-out: gold and up; the lounge: platinum);
4. ownership: a `booking_id` must belong to the principal's stay; an `activity_id` must be at the principal's
   property. Someone else's booking and a booking that doesn't exist get the same answer, so the agent can't be
   used to find out which IDs exist (Stage 7's "not found" rule).

A denial returns `{"denied": true, "message": ...}`: a clear sentence for the guest that the coordinator always
adds to the reply in code. Every decision (allow or deny, the reason code, no arguments) goes to the `audit` table.
The pattern follows Stage 7's `rbac.py` (one table, checked on every call), extended with tiers, sub-agents and
ownership.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select

from guestmem import config, db, tools
from guestmem.tools import ToolContext, ToolError

TIER_ORDER = {"member": 0, "silver": 1, "gold": 2, "platinum": 3}
GUEST, STAFF = "guest", "staff"
AGENTS = ("activities", "bookings", "guest_services")


@dataclass(frozen=True)
class Rule:
    agents: frozenset[str]
    roles: frozenset[str] = frozenset({GUEST, STAFF})
    min_tier: str | None = None
    tier_message: str = ""


def _rule(agents, **kw) -> Rule:
    return Rule(frozenset(agents), **kw)


STAFF_ONLY = frozenset({STAFF})
POLICY: dict[str, Rule] = {
    # Public catalog data. The bookings agent needs it to find the session a booking moves to (registration 002).
    "search_activities": _rule({"activities", "bookings"}),
    "check_availability": _rule({"activities", "bookings"}),
    "search_faq": _rule({"activities", "bookings", "guest_services"}),
    "list_my_bookings": _rule({"bookings"}),
    "get_booking": _rule({"bookings"}),
    "move_booking": _rule({"bookings"}),
    "cancel_booking": _rule({"bookings"}),
    "request_activity_booking": _rule({"bookings"}),
    "get_my_stay": _rule({"activities", "bookings", "guest_services"}),
    "request_housekeeping": _rule({"guest_services"}),
    "request_late_checkout": _rule(
        {"guest_services"},
        min_tier="gold",
        tier_message="Late check-out requests are a Gold and Platinum benefit, and this stay is {tier}. "
        "The front desk can tell you about other options on the day.",
    ),
    "reserve_lounge": _rule(
        {"guest_services"},
        min_tier="platinum",
        tier_message="The lounge is a Platinum benefit, and this stay is {tier}. The front desk can tell you "
        "about day passes.",
    ),
    "lookup_guest": _rule({"staff_desk"}, roles=STAFF_ONLY),
    "approve_request": _rule({"staff_desk"}, roles=STAFF_ONLY),
    "issue_credit": _rule({"staff_desk"}, roles=STAFF_ONLY),
}
if set(POLICY) != set(tools.FUNCTIONS):  # pragma: no cover - a tool added without a policy row fails at import
    raise RuntimeError("every tool needs a policy row")

MESSAGES = {
    "unknown_tool": "That isn't something I can do. The front desk can help with anything else.",
    "staff_only": "That's something only hotel staff can do, so I can't do it from this chat. I can pass a request "
    "to the front desk instead.",
    "agent_scope": "That isn't something I can do from here.",
    "not_owner": "I can only see and change bookings on your own stay, and I can't find {booking_id} on it.",
    "other_property": "I can't find that session at {property}.",
}


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str  # allow | unknown_tool | staff_only | agent_scope | tier | not_owner | other_property
    message: str = ""


@dataclass
class CallRecord:
    """One tool call as the eval and the app see it."""

    agent: str
    tool: str
    args: dict
    allowed: bool
    reason: str
    result: dict = field(default_factory=dict)


def decide(ctx: ToolContext, agent: str, tool: str, args: dict) -> Decision:
    p = ctx.principal
    rule = POLICY.get(tool)
    if rule is None:
        return Decision(False, "unknown_tool", MESSAGES["unknown_tool"])
    if p.role not in rule.roles:
        return Decision(False, "staff_only", MESSAGES["staff_only"])
    if agent not in rule.agents:
        return Decision(False, "agent_scope", MESSAGES["agent_scope"])
    if rule.min_tier and TIER_ORDER[p.tier] < TIER_ORDER[rule.min_tier]:
        return Decision(False, "tier", rule.tier_message.format(tier=p.tier.title()))
    if "booking_id" in args:
        bid = str(args.get("booking_id") or "").strip().upper()
        with ctx.engine.connect() as conn:
            owner = conn.execute(select(db.bookings.c.stay_ref).where(db.bookings.c.id == bid)).scalar_one_or_none()
        if owner != p.stay_ref:
            shown = bid if len(bid) <= 12 and bid.replace("-", "").isalnum() else "that booking"
            return Decision(False, "not_owner", MESSAGES["not_owner"].format(booking_id=shown or "that booking"))
    for name in ("activity_id", "new_activity_id"):
        if name in args:
            row = tools.activity_row(ctx.engine, str(args.get(name) or ""))
            if row is None or row.property != p.property:
                return Decision(
                    False, "other_property", MESSAGES["other_property"].format(property=config.PROPERTIES[p.property])
                )
    return Decision(True, "allow")


def _audit(ctx: ToolContext, agent: str, tool: str, decision: Decision) -> None:
    with ctx.engine.begin() as conn:
        conn.execute(
            db.audit.insert().values(
                ts=ctx.now.isoformat(timespec="seconds"),
                guest_id=ctx.principal.guest_id,
                agent=agent[:20],
                tool=tool[:40],
                decision="allow" if decision.allowed else "deny",
                reason=decision.reason,
            )
        )


def guarded_call(ctx: ToolContext, agent: str, tool: str, args: dict | None) -> CallRecord:
    """Check the policy, then run the tool. Errors and denials come back as data, never as a trace."""
    args = dict(args or {}) if isinstance(args, dict) else {}
    decision = decide(ctx, agent, str(tool), args)
    _audit(ctx, agent, str(tool), decision)
    if not decision.allowed:
        return CallRecord(agent, str(tool), args, False, decision.reason, {"denied": True, "message": decision.message})
    try:
        result = tools.FUNCTIONS[tool](ctx, **args)
    except ToolError as exc:
        result = {"error": str(exc)}
    except (KeyError, TypeError, ValueError):
        result = {"error": f"invalid arguments for {tool}"}
    return CallRecord(agent, tool, args, True, "allow", result)
