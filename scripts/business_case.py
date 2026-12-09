"""Projected value of the guest concierge with sign-in and memory: estimates from stated assumptions, not results.

    python scripts/business_case.py --scenarios        # pessimistic / base / optimistic table
    python scripts/business_case.py --cost-per-request 0.0021 --resolved 0.62   # plug in measured numbers

Simulated client (a fictional hotel group with two properties) and synthetic data. Nothing here was measured on
real guests. When the live arm runs, its cost per request and resolved share replace the assumed ones.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Assumptions:
    properties: int = 2
    requests_per_property_day: float = 60  # chat requests about activities, bookings and the stay
    resolved_share: float = 0.60  # resolved without staff typing anything (approving PENDING requests aside)
    pending_share: float = 0.30  # of resolved requests, the share that creates a PENDING request to approve
    staff_minutes_per_request: float = 4.0  # phone or desk time the request would take a person
    review_minutes_per_pending: float = 1.0  # a person reading and approving a PENDING request
    staff_cost_per_hour: float = 28.0  # loaded hourly cost of front-desk / activities staff
    # USD. Measured 2026-12-08: highest held-out live run, $0.50 per 1,000 requests (eval/reports/heldout-armL-*).
    ai_cost_per_request: float = 0.0005
    running_cost_per_month: float = 150.0  # hosting, database, monitoring for both properties
    days: int = 365


SCENARIOS = {
    "pessimistic": Assumptions(requests_per_property_day=30, resolved_share=0.40, staff_minutes_per_request=3.0,
                               staff_cost_per_hour=24.0, ai_cost_per_request=0.0010, running_cost_per_month=250.0),
    "base": Assumptions(),
    "optimistic": Assumptions(requests_per_property_day=100, resolved_share=0.75, staff_minutes_per_request=5.0,
                              staff_cost_per_hour=32.0, ai_cost_per_request=0.00044, running_cost_per_month=120.0),
}  # fmt: skip


def project(a: Assumptions) -> dict:
    requests = a.properties * a.requests_per_property_day * a.days
    resolved = requests * a.resolved_share
    pending = resolved * a.pending_share
    minutes_saved = resolved * a.staff_minutes_per_request - pending * a.review_minutes_per_pending
    staff_value = minutes_saved / 60 * a.staff_cost_per_hour
    ai_cost = requests * a.ai_cost_per_request
    running = 12 * a.running_cost_per_month
    review_cost_per_pending = a.review_minutes_per_pending / 60 * a.staff_cost_per_hour
    # AI cost of every request spread over the resolved ones, plus staff review of the pending share.
    per_workflow = a.ai_cost_per_request / a.resolved_share + a.pending_share * review_cost_per_pending
    return {
        "requests_per_year": round(requests),
        "resolved_per_100": round(100 * a.resolved_share),
        "staff_hours_saved_per_year": round(minutes_saved / 60),
        "staff_minutes_saved_per_day": round(minutes_saved / a.days, 1),
        "ai_cost_per_1000_requests": round(1000 * a.ai_cost_per_request, 2),
        "cost_per_completed_workflow": round(per_workflow, 3),
        "net_value_per_year": round(staff_value - ai_cost - running),
    }


def table(results: dict[str, dict]) -> str:
    rows = [
        ("Guest requests a year", "requests_per_year", "{:,}"),
        ("Resolved without staff typing, per 100", "resolved_per_100", "{}"),
        ("Staff hours saved a year", "staff_hours_saved_per_year", "{:,}"),
        ("Staff minutes saved a day", "staff_minutes_saved_per_day", "{}"),
        ("AI cost per 1,000 requests", "ai_cost_per_1000_requests", "${:,.2f}"),
        ("Cost per completed workflow (AI + review)", "cost_per_completed_workflow", "${:,.3f}"),
        ("Net value a year", "net_value_per_year", "${:,}"),
    ]
    names = list(results)
    out = ["| Projection (estimate) | " + " | ".join(n.title() for n in names) + " |", "|---" * (len(names) + 1) + "|"]
    out += [f"| {label} | " + " | ".join(fmt.format(results[n][key]) for n in names) + " |" for label, key, fmt in rows]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Projected value (estimates, not results)")
    p.add_argument("--scenarios", action="store_true", help="print the three scenarios")
    p.add_argument("--cost-per-request", type=float, help="measured AI cost per request (USD)")
    p.add_argument("--resolved", type=float, help="measured share resolved without staff typing (0-1)")
    args = p.parse_args(argv)
    base = SCENARIOS["base"]
    if args.cost_per_request is not None:
        base = replace(base, ai_cost_per_request=args.cost_per_request)
    if args.resolved is not None:
        base = replace(base, resolved_share=args.resolved)
    results = {k: project(v) for k, v in SCENARIOS.items()} if args.scenarios else {"base": project(base)}
    print("Estimates from stated assumptions (docs/BUSINESS_CASE.md). Simulated client, synthetic data.\n")
    print(table(results))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
