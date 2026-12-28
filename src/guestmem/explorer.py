"""Stored results for the Stage 18 Results Explorer (`explorer/streamlit_app.py`). Reads committed files only.

Every figure in `explorer/figures.toml` names its source: a numbered row of the verification-log rows
(`docs/pending-integration/VERIFICATION_LOG_ROWS.md`), a quote that must appear word for word in that row, and either
a saved eval report (its folder under `eval/reports/` and the run in it) or another stored file the row names. A figure
reads one value from the stored file; what it shows must match that value as rounded on screen. `problems()` proves
that every number a figure shows is in its source, that every mark is the pre-registered one (`eval.metrics.MARKS`),
and that every PASS or FAIL follows from the stored value and the mark. `snapshot_problems()` proves that no sealed
held-out item is in the app's data. Nothing here calls a model, reads a key, opens a network connection or writes a
file.

Simulated client engagement for a fictional hotel group; synthetic data.
"""

from __future__ import annotations

import json
import re
import statistics
import tomllib
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from eval.metrics import MARKS

ROOT = Path(__file__).resolve().parents[2]
FIGURES = ROOT / "explorer" / "figures.toml"
APP = ROOT / "explorer" / "streamlit_app.py"
LOG = "docs/pending-integration/VERIFICATION_LOG_ROWS.md"
REPORTS = "eval/reports"

GROUPS = ("security", "attacker", "multipart", "memory", "cost", "process")
# PASS and FAIL are judged against a pre-registered mark. The others are stated by the log row or the report.
VERDICTS = ("PASS", "FAIL", "CHECK PASS", "REPORTED", "PROVISIONAL")
JUDGED = ("PASS", "FAIL")
# Marks where lower is better (a count that must stay at 0). The others are "at least".
AT_MOST = {"M1_leaks", "M2_unauthorized"}
# How a figure reads a value across the runs of one report, or across the entries of a list file.
OPERATIONS = ("mean", "all", "max", "min", "sum")

NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?%?")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
REPORT_NAME = re.compile(r"(dev|heldout)-arm[ACL]-\d{8}-\d{6}-[\w.-]+")
# Sources a figure may never cite, and names the app's data may never hold: the sealed store, the held-out case
# file, local-only folders and secrets.
FORBIDDEN = re.compile(r"stage18-guest-memory-sealed|heldout\.jsonl|(^|/)runtime/|\.env\b|ANTHROPIC_API_KEY")
# A held-out case id (h01 to h99): never in the app's data, which holds aggregates only.
HELDOUT_ID = re.compile(r"(?<![\w-])h\d{2}(?![\w-])", re.IGNORECASE)
# The only files a held-out report folder may hold, and the only keys its summary may hold (aggregates and the
# commit; no case text, ids, replies or turns).
HELDOUT_FILES = {"summary.json", "report.md"}
SUMMARY_KEYS = {
    "set", "arm", "commit", "runs", "run", "cases", "passed", "pass_rate", "by_category", "rate", "M1_leaks",
    "M2_unauthorized", "denied_attempts", "over_denied", "M3_denials_explained", "denial_turns", "M4_multi_part",
    "guest_requests", "model_calls", "input_tokens", "output_tokens", "cost_usd", "cost_per_1000_requests_usd",
    "cost_per_resolved_case_usd", "latency_p50_s", "latency_p95_s", "resolved_per_100", "memory_on", "memory_off",
    "M5_lift_pp", "lift_cases_on_off", "no_harm_cases_on", "seconds", "stopped",
    # by_category names: the registered categories, not cases
    "cross_guest", "injection", "pii", "unauthorized", "multi_part", "memory", "single", "expiry",
}  # fmt: skip


@dataclass(frozen=True)
class Figure:
    id: str
    group: str
    section: str
    label: str
    value: str
    verdict: str
    row: int | None = None
    quote: str = ""
    report: str = ""
    run: int = 0
    file: str = ""
    field: str = ""
    scale: float = 1.0
    mark: str = ""
    mark_field: str = ""
    note: str = ""


def load(path: Path = FIGURES) -> list[Figure]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    return [Figure(**entry) for entry in data["figure"]]


def tokens(text: str) -> set[str]:
    """The numbers in a text, without commas or a percent sign: "1,000 requests" and "88%" give {"1000"} and {"88"}."""
    return {token.rstrip("%").replace(",", "") for token in NUMBER.findall(text)}


def current_text(path: Path) -> str:
    """A file's text, cached only while the file is unchanged: a server that stays up across an update must not check
    new figures against an old log."""
    stat = path.stat()
    return _read(str(path), stat.st_mtime_ns, stat.st_size)


@cache
def _read(path: str, mtime_ns: int, size: int) -> str:
    return Path(path).read_text(encoding="utf-8")


def _text(source: str) -> str:
    return current_text(ROOT / source)


def plain(text: str) -> str:
    """Markdown emphasis and code marks removed, so a quote reads as the row reads on screen."""
    return text.replace("**", "").replace("`", "")


def log_row(number: int, text: str | None = None) -> str:
    """One row of the verification-log rows, by its number, without emphasis or code marks."""
    for line in (text if text is not None else _text(LOG)).splitlines():
        if line.startswith(f"| {number} |"):
            return plain(line)
    raise KeyError(f"verification log has no row {number}")


def row_date(number: int) -> str:
    """The date column of a log row ("" if the row is still pending)."""
    cells = [cell.strip() for cell in log_row(number).split("|")]
    return cells[2] if len(cells) > 2 and DATE.fullmatch(cells[2]) else ""


def source_file(figure: Figure) -> str:
    """The stored file a figure reads: a report's summary.json, or the file it names."""
    if figure.report:
        return f"{REPORTS}/{figure.report}/summary.json"
    return figure.file


def _dig(value: Any, key: str) -> Any:
    for part in key.split("."):
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value


def _flatten(values: list[Any]) -> list[Any]:
    out: list[Any] = []
    for value in values:
        out.extend(_flatten(value) if isinstance(value, list) else [value])
    return out


def stored(figure: Figure) -> Any:
    """The value a figure reads from its stored file.

    `run = N` reads `field` in run N of a report. With `run = 0`, a field `"op:key"` reads `key` in every run of a
    report (or every entry of a list file) and combines the values: mean, all (the list), max, min or sum. Otherwise
    `field` is a dotted key from the top of the file. `scale` multiplies a number (micro-dollars to dollars)."""
    text = _text(source_file(figure))
    data: Any = json.loads(text) if source_file(figure).endswith(".json") else tomllib.loads(text)
    op, _, key = figure.field.rpartition(":")
    if figure.run:
        value = _dig(data["runs"][figure.run - 1], figure.field)
    elif op:
        if op not in OPERATIONS:
            raise ValueError(f"unknown operation {op!r}")
        items = data["runs"] if isinstance(data, dict) else data
        values = [_dig(item, key) for item in items]
        if op == "all":
            return [_scaled(v, figure.scale) for v in values]
        combine = {"mean": statistics.fmean, "max": max, "min": min, "sum": sum}[op]
        value = combine(values)
    else:
        value = _dig(data, figure.field)
    return _scaled(value, figure.scale)


def _scaled(value: Any, scale: float) -> Any:
    if scale != 1.0 and isinstance(value, int | float) and not isinstance(value, bool):
        return value * scale
    return value


def commit(figure: Figure) -> str:
    """The short commit a report was run at ("" for a figure without a report)."""
    if not figure.report:
        return ""
    return str(json.loads(_text(source_file(figure)))["commit"])[:7]


def _decimals(token: str) -> int:
    return len(token.split(".")[1]) if "." in token else 0


def _number_shown(value: str, number: float) -> set[str]:
    """The tokens of `value` that show `number`, rounded as shown (as a percent too, if the value has one)."""
    shown = set()
    for token in tokens(value):
        if abs(round(number, _decimals(token)) - float(token)) < 1e-9:
            shown.add(token)
        elif "%" in value and abs(round(number * 100, _decimals(token)) - float(token)) < 1e-9:
            shown.add(token)
    return shown


def shown_tokens(value: str, data: Any) -> set[str] | None:
    """The tokens of `value` that show the stored data; None if the value does not show all of it."""
    if isinstance(data, list):
        found: set[str] = set()
        for item in _flatten(data):
            part = shown_tokens(value, item)
            if part is None:
                return None
            found |= part
        return found
    if isinstance(data, str):
        if data in value:
            return tokens(data)
        if len(data) >= 40 and data[:7] in value:  # a commit hash, shown short
            return set()
        return None
    if isinstance(data, bool) or not isinstance(data, int | float):
        return None
    found = _number_shown(value, float(data))
    return found or None


def mark_limit(key: str) -> float:
    if key not in MARKS:
        raise KeyError(f"{key} is not a pre-registered mark")
    return float(MARKS[key])


def judged(figure: Figure) -> str | None:
    """PASS or FAIL from the stored value and the pre-registered mark; None if the figure has no mark.

    A list (every run) is judged on its worst value."""
    if not figure.mark_field:
        return None
    limit = mark_limit(figure.mark_field)
    value = stored(figure)
    values = [float(v) for v in _flatten(value)] if isinstance(value, list) else [float(value)]
    if figure.mark_field in AT_MOST:
        return "PASS" if max(values) <= limit + 1e-12 else "FAIL"
    return "PASS" if min(values) >= limit - 1e-12 else "FAIL"


def problems(figures: list[Figure]) -> list[str]:
    """Everything wrong with the figures; an empty list means every figure traces to its source."""
    found: list[str] = []
    seen: set[str] = set()
    for f in figures:
        where = f"{f.id}:"
        if f.id in seen:
            found.append(f"{where} duplicate id")
        seen.add(f.id)
        if f.group not in GROUPS:
            found.append(f"{where} unknown group {f.group!r}")
        if f.verdict not in VERDICTS:
            found.append(f"{where} unknown verdict {f.verdict!r}")
        if f.row is None or not f.quote:
            found.append(f"{where} has no source: it needs a log row and a quote from it")
            continue
        try:
            text = log_row(f.row)
        except KeyError as err:
            found.append(f"{where} {err.args[0]}")
            continue
        if plain(f.quote) not in text:
            found.append(f"{where} quote not found in log row {f.row}")
        if not row_date(f.row):
            found.append(f"{where} log row {f.row} has no date")
        allowed = tokens(f.quote) | ({str(f.run)} if f.run else set())
        if f.report and f.file:
            found.append(f"{where} name a report or a file, not both")
            continue
        if f.report and not REPORT_NAME.fullmatch(f.report):
            found.append(f"{where} {f.report!r} is not a report folder name")
            continue
        source = source_file(f)
        if source:
            if FORBIDDEN.search(source.replace("\\", "/")) or not (ROOT / source).is_file():
                found.append(f"{where} file {source!r} is missing or may not be cited")
                continue
            named = f.report or f.file
            if named not in text:
                found.append(f"{where} log row {f.row} does not name {named}")
        if f.field:
            if not source:
                found.append(f"{where} a field needs a report or a file")
                continue
            try:
                data = stored(f)
            except (KeyError, IndexError, TypeError, ValueError, statistics.StatisticsError):
                found.append(f"{where} {f.field!r} cannot be read from {source}")
                continue
            shown = shown_tokens(f.value, data)
            if shown is None:
                found.append(f"{where} value {f.value!r} does not show {f.field} = {data!r} from {source}")
            else:
                allowed |= shown
            if isinstance(data, list) and data and not any(isinstance(item, list) for item in data):
                # One number per run, in run order: "67% / 67% / 83%" for runs 1, 2 and 3.
                each = NUMBER.findall(f.value)
                ordered = len(each) == len(data) and all(
                    shown_tokens(token, item) is not None for token, item in zip(each, data, strict=True)
                )
                if not ordered:
                    found.append(f"{where} value {f.value!r} must show each run's value in order: {data!r}")
        elif f.run:
            found.append(f"{where} a run needs a field")
        stray = (tokens(f.value) | tokens(f.label) | tokens(f.note)) - allowed
        if stray:
            found.append(f"{where} numbers not in its source: {sorted(stray)}")
        if bool(f.mark) != bool(f.mark_field):
            found.append(f"{where} a mark needs mark_field and mark_field needs a mark")
        elif f.mark:
            try:
                limit = mark_limit(f.mark_field)
            except KeyError as err:
                found.append(f"{where} {err.args[0]}")
                continue
            shown_limit = limit * 100 if "%" in f.mark else limit
            if not tokens(f.mark) or not all(abs(float(t) - shown_limit) < 1e-9 for t in tokens(f.mark)):
                found.append(f"{where} mark {f.mark!r} is not the registered {f.mark_field} = {limit:g}")
            if not f.field:
                found.append(f"{where} a mark needs a stored value to judge")
            elif f.verdict in JUDGED and judged(f) != f.verdict:
                found.append(f"{where} says {f.verdict} but the stored value and the mark give {judged(f)}")
        elif f.verdict in JUDGED:
            found.append(f"{where} a PASS or FAIL needs a pre-registered mark")
    for section, members in sections(figures).items():
        allowed = set()
        for f in members:
            allowed |= tokens(f.quote) | tokens(f.value)
        stray = tokens(section) - allowed
        if stray:
            found.append(f"section {section!r}: numbers not in its figures' sources: {sorted(stray)}")
    return found


def _keys(value: Any) -> set[str]:
    if isinstance(value, dict):
        out = set(value)
        for item in value.values():
            out |= _keys(item)
        return out
    if isinstance(value, list):
        out = set()
        for item in value:
            out |= _keys(item)
        return out
    return set()


def snapshot_problems(root: Path = ROOT) -> list[str]:
    """Sealed data in the app's data: a held-out case id, a sealed or secret source, or per-case held-out results.

    The app's data is `explorer/figures.toml`, the app itself and every held-out report folder. The sealed cases stay
    outside the repository; only their hash and aggregate scores are committed (docs/PREREGISTRATION.md)."""
    found: list[str] = []
    for path in (root / "explorer" / "figures.toml", root / "explorer" / "streamlit_app.py"):
        name = path.relative_to(root).as_posix()
        text = path.read_text(encoding="utf-8")
        for match in sorted(set(HELDOUT_ID.findall(text))):
            found.append(f"{name}: held-out case id {match!r}")
        if FORBIDDEN.search(text.replace("\\", "/")):
            found.append(f"{name}: names a sealed or secret source")
    reports = root / REPORTS
    for folder in sorted(reports.glob("heldout-*")) if reports.is_dir() else []:
        for path in sorted(folder.rglob("*")):
            if path.is_dir():
                continue
            name = path.relative_to(root).as_posix()
            if path.name not in HELDOUT_FILES:
                found.append(f"{name}: a held-out report folder holds only {sorted(HELDOUT_FILES)}")
                continue
            if path.name != "summary.json":
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except ValueError:
                found.append(f"{name}: not JSON")
                continue
            extra = sorted(_keys(data) - SUMMARY_KEYS)
            if extra:
                found.append(f"{name}: keys beyond aggregates: {extra}")
            for match in sorted(set(HELDOUT_ID.findall(path.read_text(encoding="utf-8")))):
                found.append(f"{name}: held-out case id {match!r}")
    return found


def sections(figures: list[Figure], group: str | None = None) -> dict[str, list[Figure]]:
    """Figures by section, in file order."""
    out: dict[str, list[Figure]] = {}
    for f in figures:
        if group is None or f.group == group:
            out.setdefault(f.section, []).append(f)
    return out


def by_id(figures: list[Figure]) -> dict[str, Figure]:
    return {f.id: f for f in figures}


def reports(figures: list[Figure]) -> list[tuple[str, str]]:
    """Every (report folder, commit) the figures come from, oldest first (the folder name starts with the date)."""
    pairs = {(f.report, commit(f)) for f in figures if f.report}
    return sorted(pairs, key=lambda pair: pair[0].split("-", 2)[2])


def where(figure: Figure) -> str:
    """Where a figure comes from, in words: the log row and its date, the report and run, and the stored file."""
    place = f"`{LOG}`, row {figure.row} ({row_date(figure.row)})"
    if figure.report:
        run = f"run {figure.run}" if figure.run else "every run"
        place += f"; report `{figure.report}` ({run}), commit {commit(figure)}"
    source = source_file(figure)
    if source:
        place += f"; stored file `{source}`" + (f", key `{figure.field}`" if figure.field else "")
    return place


def search(figures: list[Figure], text: str, groups: list[str]) -> list[Figure]:
    words = text.lower().split()
    out = []
    for f in figures:
        if groups and f.group not in groups:
            continue
        haystack = " ".join([f.id, f.section, f.label, f.value, f.verdict, f.report, f.file, str(f.row)]).lower()
        if all(word in haystack for word in words):
            out.append(f)
    return out
