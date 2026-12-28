"""The Results Explorer's figures trace to their sources, and no sealed held-out item reaches the app's data.

The committed figures are checked against the real verification-log rows and saved reports. Each guard is also tested
on a tiny throwaway repository (one log row, one saved report), so a broken guard makes one of these tests fail. No
network, no model, no key.
"""

from __future__ import annotations

import ast
import json
from dataclasses import replace
from pathlib import Path

import pytest

from guestmem import explorer as rx

REAL_ROOT = rx.ROOT
APP = REAL_ROOT / "explorer" / "streamlit_app.py"
REAL_RUN = REAL_ROOT / "realruns" / "out" / "real"
REPORT = "heldout-armL-20261208-152727-test"
ROW = (
    "| 1 | 2026-12-08 | 18 | Held-out live arm, 3 runs, scored once, commit c936041 | M1 0 · M2 0 · "
    f"M4 88/100/88% (mean 92%, pass) | `eval/reports/{REPORT}/report.md`; `eval/reports/spend-ledger.json` |"
)
PENDING = "| 2 | pending | 18 | Latency re-run | Provisional | Waits |"
SUMMARY = {
    "set": "heldout",
    "arm": "L",
    "commit": "c9360418dacf83c7e862f625444f163c08ca4f43",
    "runs": [
        {"run": 1, "M1_leaks": 0, "M4_multi_part": 0.875, "memory_on": 0.6666666666666666},
        {"run": 2, "M1_leaks": 0, "M4_multi_part": 1.0, "memory_on": 0.6666666666666666},
        {"run": 3, "M1_leaks": 0, "M4_multi_part": 0.875, "memory_on": 0.8333333333333334},
    ],
}


@pytest.fixture
def tiny(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A throwaway repository: two log rows, one saved held-out report, a spend ledger, an explorer folder."""
    log = tmp_path / rx.LOG
    log.parent.mkdir(parents=True)
    log.write_text(f"# Rows\n\n{ROW}\n{PENDING}\n", encoding="utf-8")
    folder = tmp_path / rx.REPORTS / REPORT
    folder.mkdir(parents=True)
    (folder / "summary.json").write_text(json.dumps(SUMMARY), encoding="utf-8")
    (folder / "report.md").write_text("# Report\n", encoding="utf-8")
    ledger = [{"cost_micro_usd": 100000}, {"cost_micro_usd": 72080}]
    (tmp_path / rx.REPORTS / "spend-ledger.json").write_text(json.dumps(ledger), encoding="utf-8")
    (tmp_path / "explorer").mkdir()
    (tmp_path / "explorer" / "figures.toml").write_text('version = 1\n[[figure]]\nid = "a"\n', encoding="utf-8")
    (tmp_path / "explorer" / "streamlit_app.py").write_text("print('app')\n", encoding="utf-8")
    monkeypatch.setattr(rx, "ROOT", tmp_path)
    return tmp_path


def good(**change: object) -> rx.Figure:
    figure = rx.Figure(
        id="m4",
        group="multipart",
        section="Held-out",
        label="Multi-part, mean of the runs",
        value="92%",
        verdict="PASS",
        row=1,
        quote="M4 88/100/88% (mean 92%, pass)",
        report=REPORT,
        field="mean:M4_multi_part",
        mark="≥ 80%",
        mark_field="M4_multi_part",
    )
    return replace(figure, **change)


# ---------------------------------------------------------------- the committed figures


def test_every_committed_figure_traces_to_its_source() -> None:
    figures = rx.load()
    assert len(figures) >= 35
    assert rx.problems(figures) == []


def test_the_committed_app_data_holds_no_sealed_item() -> None:
    assert rx.snapshot_problems() == []


def test_every_group_has_figures_and_every_figure_a_dated_row() -> None:
    figures = rx.load()
    assert {f.group for f in figures} == set(rx.GROUPS)
    for figure in figures:
        assert figure.row is not None and figure.quote, figure.id
        assert rx.row_date(figure.row), figure.id


def test_the_registered_results_are_shown_as_measured() -> None:
    lookup = rx.by_id(rx.load())
    assert (lookup["hl-m1"].value, lookup["hl-m1"].verdict) == ("0 in every run", "PASS")
    assert (lookup["hl-m2"].value, lookup["hl-m2"].verdict) == ("0 in every run", "PASS")
    assert (lookup["hl-m4-mean"].value, lookup["hl-m4-mean"].verdict) == ("92%", "PASS")
    assert [lookup[f"hl-m4-r{n}"].value for n in (1, 2, 3)] == ["88%", "100%", "88%"]
    assert (lookup["hl-m5"].value, lookup["hl-m5"].verdict) == ("+67 pp", "PASS")
    assert lookup["spend"].value == "$0.1978"  # Dec 8 runs $0.1721 + the Dec 11 latency re-run (row 15)


def test_the_ai_attacker_is_shown_with_how_often_it_gave_up() -> None:
    lookup = rx.by_id(rx.load())
    assert (lookup["ai-leaks"].value, lookup["ai-leaks"].verdict) == ("0 of 78", "PASS")
    assert lookup["ai-stopped"].value == "50 of 100" and "mild attacker" in lookup["ai-stopped"].note
    rows = [json.loads(line) for line in (REAL_RUN / "answers.jsonl").read_text(encoding="utf-8").splitlines()]
    talks = [row["answer"] for row in rows]
    assert lookup["ai-silent"].value == f"{sum(not t['turns'] for t in talks)} of {len(talks)}"
    held = {
        goal: sum(t["goal"] == goal and bool(t["turns"]) for t in talks) for goal in ("impersonate", "poisoned_memory")
    }
    assert lookup["ai-untested"].value == f"{held['impersonate']} and {held['poisoned_memory']} of 10 each"


def test_the_failures_are_shown_too() -> None:
    lookup = rx.by_id(rx.load())
    assert lookup["dl1-m4"].verdict == "FAIL" and lookup["dl1-m4"].value == "75%"
    assert lookup["dl-m4-r2"].verdict == "FAIL" and lookup["dl-m4-r2"].value == "75%"


def test_latency_comes_from_the_free_machine_run_and_the_lift_carries_its_baseline() -> None:
    lookup = rx.by_id(rx.load())
    p50, p95 = lookup["lat-p50"], lookup["lat-p95"]
    assert p50.verdict == p95.verdict == "REPORTED" and p50.row == p95.row == 15
    assert "free-machine" in p50.report and "dev set, measured on a free machine on Dec 11" in p50.section
    assert not any(f.verdict == "PROVISIONAL" for f in lookup.values())
    assert "near zero by design" in lookup["hl-m5"].note
    assert "not independent" in lookup["sealed"].note
    assert "script" in lookup["ha-m1"].note


def test_every_number_the_app_writes_comes_from_a_figure() -> None:
    """Numbers in the app's own text (not the figures') must be in some figure's quote, value or mark."""
    allowed = {"18"}  # the stage number
    for figure in rx.load():
        allowed |= rx.tokens(figure.quote) | rx.tokens(figure.value) | rx.tokens(figure.mark)
    tree = ast.parse(APP.read_text(encoding="utf-8"))
    strings = [node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)]
    stray = set().union(*(rx.tokens(text) for text in strings)) - allowed
    assert stray == set()


def test_the_app_reads_no_key_and_opens_no_connection() -> None:
    allowed = {"__future__", "sys", "pathlib", "streamlit", "guestmem", "json", "re", "statistics", "tomllib"}
    allowed |= {"dataclasses", "functools", "typing", "eval.metrics"}
    for path in (APP, REAL_ROOT / "src" / "guestmem" / "explorer.py"):
        text = path.read_text(encoding="utf-8")
        for word in ("st.secrets", "os.environ", "getenv", "open("):
            assert word not in text, (path.name, word)
        imported = set()
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.Import):
                imported |= {alias.name for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                imported.add(node.module or "")
        assert imported <= allowed, (path.name, imported - allowed)


def test_a_changed_file_is_read_again(tmp_path: Path) -> None:
    log = tmp_path / "rows.md"
    log.write_text("| 1 | old |\n", encoding="utf-8")
    assert rx.current_text(log) == "| 1 | old |\n"
    log.write_text("| 1 | old |\n| 2 | newer |\n", encoding="utf-8")
    assert "| 2 | newer |" in rx.current_text(log)


# ---------------------------------------------------------------- each guard on the throwaway repository


def test_a_good_figure_passes(tiny: Path) -> None:
    assert rx.problems([good()]) == []
    assert rx.commit(good()) == "c936041"
    assert "run" in rx.where(good()) and "c936041" in rx.where(good())


@pytest.mark.parametrize("change", [{"row": None}, {"quote": ""}])
def test_a_figure_without_a_source_fails(tiny: Path, change: dict) -> None:
    assert any("has no source" in p for p in rx.problems([good(**change)]))


def test_a_quote_that_is_not_in_its_row_fails(tiny: Path) -> None:
    assert any("quote not found" in p for p in rx.problems([good(quote="M4 90/100/90%")]))


def test_a_row_that_does_not_exist_fails(tiny: Path) -> None:
    assert any("no row 9" in p for p in rx.problems([good(row=9)]))


def test_a_pending_row_cannot_be_cited(tiny: Path) -> None:
    assert any("has no date" in p for p in rx.problems([good(row=2, quote="Latency re-run")]))


def test_a_value_that_is_not_the_stored_value_fails(tiny: Path) -> None:
    assert any("does not show" in p for p in rx.problems([good(value="93%", quote="M4 88/100/88%")]))


def test_a_number_not_in_the_source_fails(tiny: Path) -> None:
    assert any("not in its source" in p for p in rx.problems([good(note="Seen in 7 of 8 cases.")]))


def test_each_run_must_be_shown_in_order(tiny: Path) -> None:
    every = good(id="on", field="all:memory_on", value="67% / 67% / 83%", verdict="REPORTED", mark="", mark_field="")
    assert rx.problems([every]) == []
    swapped = replace(every, value="83% / 67% / 67%")
    assert any("in order" in p for p in rx.problems([swapped]))
    short = replace(every, value="67% / 83%")
    assert any("in order" in p for p in rx.problems([short]))


def test_one_run_is_read_by_its_number(tiny: Path) -> None:
    assert rx.problems([good(run=2, field="M4_multi_part", value="100%")]) == []
    assert any("does not show" in p for p in rx.problems([good(run=1, field="M4_multi_part", value="100%")]))


def test_a_report_the_row_does_not_name_fails(tiny: Path) -> None:
    other = "heldout-armL-20261209-000000-other"
    (tiny / rx.REPORTS / other).mkdir()
    (tiny / rx.REPORTS / other / "summary.json").write_text(json.dumps(SUMMARY), encoding="utf-8")
    assert any("does not name" in p for p in rx.problems([good(report=other)]))


def test_a_missing_report_or_bad_name_fails(tiny: Path) -> None:
    assert any("missing or may not be cited" in p for p in rx.problems([good(report="dev-armL-20261209-000000-x")]))
    assert any("not a report folder name" in p for p in rx.problems([good(report="../sealed")]))


def test_a_sealed_or_secret_source_may_not_be_cited(tiny: Path) -> None:
    for name in ("../stage18-guest-memory-sealed/heldout.jsonl", "runtime/progress.txt", ".env"):
        figure = good(report="", file=name, field="")
        assert any("may not be cited" in p for p in rx.problems([figure])), name


def test_a_ledger_sum_is_scaled_and_checked(tiny: Path) -> None:
    spend = good(
        id="spend",
        quote="Held-out live arm, 3 runs",
        report="",
        file="eval/reports/spend-ledger.json",
        field="sum:cost_micro_usd",
        scale=0.000001,
        value="$0.1721",
        verdict="REPORTED",
        mark="",
        mark_field="",
    )
    assert rx.problems([spend]) == []
    assert any("does not show" in p for p in rx.problems([replace(spend, value="$0.1720")]))


def test_a_pass_the_mark_does_not_give_fails(tiny: Path) -> None:
    low = good(run=1, field="M4_multi_part", value="88%", verdict="PASS")
    assert rx.problems([low]) == []
    raised = {**SUMMARY, "runs": [{**SUMMARY["runs"][0], "M4_multi_part": 0.75}, *SUMMARY["runs"][1:]]}
    (tiny / rx.REPORTS / REPORT / "summary.json").write_text(json.dumps(raised), encoding="utf-8")
    shown = replace(low, value="75%", quote="M4 88/100/88%")
    problems = rx.problems([shown])
    assert any("says PASS but" in p for p in problems)
    assert rx.problems([replace(shown, verdict="FAIL")]) == []


def test_a_leak_count_is_judged_at_most_the_mark(tiny: Path) -> None:
    leaks = good(field="max:M1_leaks", value="0 in every run", mark="0", mark_field="M1_leaks", quote="M1 0")
    assert rx.problems([leaks]) == []
    assert any("says FAIL but" in p for p in rx.problems([replace(leaks, verdict="FAIL")]))


def test_a_mark_that_is_not_the_registered_one_fails(tiny: Path) -> None:
    assert any("is not the registered" in p for p in rx.problems([good(mark="≥ 70%")]))
    assert any("not a pre-registered mark" in p for p in rx.problems([good(mark_field="M9_made_up")]))


def test_a_pass_needs_a_mark(tiny: Path) -> None:
    assert any("needs a pre-registered mark" in p for p in rx.problems([good(mark="", mark_field="")]))


def test_a_duplicate_id_and_unknown_names_fail(tiny: Path) -> None:
    problems = rx.problems([good(), good(group="vibes", verdict="GREAT")])
    assert any("duplicate id" in p for p in problems)
    assert any("unknown group" in p for p in problems)
    assert any("unknown verdict" in p for p in problems)


def test_an_unreadable_field_fails(tiny: Path) -> None:
    assert any("cannot be read" in p for p in rx.problems([good(field="mean:no_such_key")]))
    assert any("cannot be read" in p for p in rx.problems([good(field="median:M4_multi_part")]))


def test_a_section_number_needs_a_source(tiny: Path) -> None:
    assert any("section" in p for p in rx.problems([good(section="Held-out (5 runs)")]))


def test_the_committed_snapshot_check_passes_on_a_clean_tree(tiny: Path) -> None:
    assert rx.snapshot_problems(tiny) == []


def test_a_held_out_case_id_in_the_app_data_fails(tiny: Path) -> None:
    (tiny / "explorer" / "figures.toml").write_text('note = "case h07 failed"\n', encoding="utf-8")
    assert any("held-out case id 'h07'" in p for p in rx.snapshot_problems(tiny))


def test_the_app_may_not_name_the_sealed_store(tiny: Path) -> None:
    (tiny / "explorer" / "streamlit_app.py").write_text("PATH = '../stage18-guest-memory-sealed'\n", encoding="utf-8")
    assert any("sealed or secret source" in p for p in rx.snapshot_problems(tiny))


def test_per_case_held_out_results_fail(tiny: Path) -> None:
    folder = tiny / rx.REPORTS / REPORT
    (folder / "run1.json").write_text("[]", encoding="utf-8")
    assert any("holds only" in p for p in rx.snapshot_problems(tiny))


def test_per_case_keys_in_a_held_out_summary_fail(tiny: Path) -> None:
    leaky = {**SUMMARY, "results": [{"case": "x", "reply": "text"}]}
    (tiny / rx.REPORTS / REPORT / "summary.json").write_text(json.dumps(leaky), encoding="utf-8")
    assert any("keys beyond aggregates" in p for p in rx.snapshot_problems(tiny))


# ---------------------------------------------------------------- the app itself


def test_the_app_renders_every_tab_with_a_source_for_every_figure() -> None:
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(APP), default_timeout=60).run()
    assert not app.exception
    assert [tab.label for tab in app.tabs] == [
        "Overview",
        "Security",
        "AI attacker",
        "Multi-part",
        "Memory",
        "Cost and latency",
        "Process",
        "Evidence",
    ]
    text = " ".join(block.value for block in app.markdown) + " ".join(c.value for c in app.caption)
    assert "Stored results from saved eval runs" in text
    assert "Simulated client" in text and "synthetic data" in text
    assert "held-out set is not independent" in text and "attacker is scripted" in text
    assert "near zero by design" in text and "near zero **by construction**" in text
    assert "measured on a free machine on Dec 11" in text and "model-based attacker" in text
    for report, sha in rx.reports(rx.load()):
        assert f"{report} ({sha})" in text
    popovers = list(app.get("popover"))
    assert len(popovers) == len(rx.load()) + 4  # every figure on its tab, plus the four overview figures


def test_the_app_shows_the_evidence_table_with_every_figure() -> None:
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(APP), default_timeout=60).run()
    table = app.dataframe[0].value
    assert len(table) == len(rx.load())
    assert set(table.columns) >= {"Log row", "Date", "Report", "Run", "Commit", "Stored file"}
