"""The Part 5 spend estimate: formula, priority order, and that it reads the saved reports and the model config."""

import json

import pytest

from scripts import estimate_spend as es

MEAS = {"calls": 100, "input_words": 40_000, "output_words": 2_000, "guest_requests": 50, "heldout_scale": 0.5}
PRICE = {"p_in": 0.10 / 1e6, "p_out": 0.50 / 1e6}


def test_formula_by_hand():
    # base: 100 calls x 1.5 x (400 words x 1.5 x $0.1e-6 + 150 x $0.5e-6) = 150 x (6e-5 + 7.5e-5) = $0.02025
    assert es.dev_run_cost(MEAS, PRICE, es.SCENARIOS["base"]) == pytest.approx(0.02025)
    # low keeps the scripted output length: 20 words x 1.3 = 26 tokens a call
    assert es.dev_run_cost(MEAS, PRICE, es.SCENARIOS["low"]) == pytest.approx(100 * (400 * 1.3 * 1e-7 + 26 * 5e-7))
    # high uses the output ceiling
    assert es.SCENARIOS["high"]["o"] == es.MAX_TOKENS == 700


def test_memory_lift_and_multi_part_runs_come_first():
    names = [name for name, _ in es.plan(MEAS)]
    assert "M4" in names[0] and "M5" in names[0]
    assert names[2].startswith("3. Held-out") and "once" in names[2]
    assert names[-1].startswith("5. Latency")
    held = dict(es.plan(MEAS))[names[2]]
    assert held == pytest.approx(1.5)  # 3 runs x 0.5 scale


def test_prices_come_from_the_model_config():
    p = es.prices()
    assert p["p_in"] == pytest.approx(0.10 / 1e6) and p["p_out"] == pytest.approx(0.50 / 1e6)


def test_reads_the_saved_scripted_reports():
    m = es.measured()
    assert m["calls"] > 0 and m["input_words"] > 0 and 0 < m["heldout_scale"] < 1


def test_missing_report_stops(tmp_path):
    with pytest.raises(SystemExit):
        es.measured(tmp_path)


def test_table_marks_runs_past_the_cap(tmp_path):
    for name in ("dev-armC-x", "dev-armA-x", "heldout-armA-x"):
        (tmp_path / name).mkdir()
        run = {"model_calls": 100, "input_tokens": 40_000, "output_tokens": 2_000, "guest_requests": 50}
        (tmp_path / name / "summary.json").write_text(json.dumps({"runs": [run]}), encoding="utf-8")
    # high, one dev run: 100 x 2.0 x (400 x 2.0 x 1e-7 + 700 x 5e-7) = $0.086, so run 1 fits $0.10 and run 2 doesn't
    text = es.table(es.measured(tmp_path), PRICE, cap=0.10)
    assert "| yes ($0.086 of $0.10) |" in text and "| NO ($0.258 of $0.10) |" in text


def test_main_prints_formula_inputs(capsys):
    assert es.main(["--cap", "2.00"]) == 0
    out = capsys.readouterr().out
    assert "Low | Base | High" in out and "of $2.00" in out
