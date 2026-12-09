"""The projection is arithmetic on stated assumptions; check it by hand for the base case."""

from scripts import business_case as bc


def test_base_case_by_hand():
    r = bc.project(bc.SCENARIOS["base"])
    # 2 properties x 60 a day x 365 = 43,800 requests; 60% resolved = 26,280; 30% of those pending = 7,884
    assert r["requests_per_year"] == 43_800 and r["resolved_per_100"] == 60
    minutes = 26_280 * 4 - 7_884 * 1  # 97,236
    assert r["staff_hours_saved_per_year"] == round(minutes / 60)
    # AI cost per request: measured on the held-out live arm ($0.50 per 1,000 at most)
    assert r["net_value_per_year"] == round(minutes / 60 * 28 - 43_800 * 0.0005 - 12 * 150)
    assert r["ai_cost_per_1000_requests"] == 0.5
    assert r["cost_per_completed_workflow"] == round(0.0005 / 0.6 + 0.3 * (1 / 60 * 28), 3)


def test_scenarios_are_ordered():
    nets = [bc.project(bc.SCENARIOS[k])["net_value_per_year"] for k in ("pessimistic", "base", "optimistic")]
    assert nets == sorted(nets)


def test_cli(capsys):
    assert bc.main(["--scenarios"]) == 0
    out = capsys.readouterr().out
    assert "Estimates from stated assumptions" in out and "| Pessimistic | Base | Optimistic |" in out
    bc.main(["--cost-per-request", "0.01", "--resolved", "0.5"])
    assert "$10.00" in capsys.readouterr().out
