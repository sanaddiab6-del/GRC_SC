"""Step 2 check toolbox: deterministic, generic checks over the source units of in-scope files.

Pure Python (no database, no model). The model only chooses WHICH check fits a file and a
requirement and with which columns/values; the code here runs the check exactly and returns the
exact failing source units (file + locator). Nothing in this module knows any organization: file
names, column names and values only arrive as parameters at run time.

Every check returns:
    {"check_type", "outcome": "pass" | "fail" | "not_run", "counts": {...}, "condition": str,
     "failing_units": [{file_id, file, evidence_id, locator, text}], "failing_units_total": int}
"condition" is written by code from the counts only (numbers come from the result, never the model).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Callable

MAX_UNITS = 200  # failing units listed per result; the counts are always exact
PASS, FAIL, NOT_RUN = "pass", "fail", "not_run"


@dataclass
class SourceFile:
    """One in-scope file as read by the platform reader."""
    file_id: str                                  # stable key such as "F3"
    name: str                                     # the uploaded file name
    evidence_id: str = ""
    columns: list = field(default_factory=list)   # table columns (header names)
    rows: list = field(default_factory=list)      # [{"locator", "values", "text"}] table rows
    lines: list = field(default_factory=list)     # [{"locator", "text"}] document lines / paragraphs
    description: str = ""                         # the evidence record's name and description (metadata)

    @property
    def kind(self) -> str:
        return "table" if self.rows else "document"


# ------------------------------------------------------------------------------- values

def norm(value: Any) -> str:
    return " ".join(str(value if value is not None else "").casefold().split())


def is_empty(value: Any) -> bool:
    return norm(value) in ("", "-", "—")


_DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d %B %Y", "%d %b %Y",
                 "%B %d, %Y", "%b %d, %Y")
_ISO_PREFIX = re.compile(r"^(\d{4}-\d{2}-\d{2})(?:[T ][\d:.]+(?:Z|[+-]\d{2}:?\d{2})?)?$")
_DATE_IN_TEXT = re.compile(r"\b(\d{4}-\d{2}-\d{2}|\d{4}/\d{2}/\d{2}|\d{1,2}[/.-]\d{1,2}[/.-]\d{4})\b")


def parse_date(value: Any) -> date | None:
    """A date from a cell: ISO (optionally with a time), Y/M/D, or day-first D/M/Y (day first is an
    assumption shown in the method note); None if the cell is not a date."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or "").strip()
    if not text:
        return None
    match = _ISO_PREFIX.match(text)
    if match:
        text = match.group(1)
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def date_in_text(text: str) -> date | None:
    match = _DATE_IN_TEXT.search(text or "")
    return parse_date(match.group(1)) if match else None


def parse_number(value: Any) -> float | None:
    try:
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def find_column(columns: list[str], name: str | None) -> str | None:
    """The real column name for a requested one (case and spacing ignored)."""
    wanted = norm(name)
    return next((c for c in columns if norm(c) == wanted), None) if wanted else None


def column_values(source: SourceFile, column: str) -> list[str]:
    return [str(r["values"].get(column, "") or "") for r in source.rows]


# Values that state a negative state (a control not done, not agreed, not approved): generic words,
# not data of any organization. value_in may only look for these.
NEGATIVE_VALUES = frozenset("""no false n failed failure fail never draft pending missing expired overdue rejected
disabled inactive incomplete unapproved unsigned unassigned unknown absent not""".split())
NEGATIVE_PREFIXES = ("not ", "no ", "non-", "non ", "never ")


# Values that state a control is in place, and values that state an item is still open.
POSITIVE_VALUES = frozenset("""true yes y completed complete done encrypted enabled active approved signed passed pass
success successful compliant verified valid""".split())
OPEN_VALUES = frozenset(("open", "pending", "in progress", "new", "unresolved", "outstanding", "overdue"))


# States that REDUCE access (an account or key switched off): finding them is not a deficiency.
ACCESS_REDUCING = frozenset("disabled false inactive revoked locked expired terminated deactivated suspended".split())


def reduces_access(value: Any) -> bool:
    return norm(value) in ACCESS_REDUCING


def states_negative(value: Any) -> bool:
    text = norm(value)
    return text in NEGATIVE_VALUES or text.startswith(NEGATIVE_PREFIXES)


def states_positive(value: Any) -> bool:
    return norm(value) in POSITIVE_VALUES


def states_open(value: Any) -> bool:
    return norm(value) in OPEN_VALUES


def value_shape(value: Any) -> str:
    """'E0903' -> 'a9999', 'srv-01' -> 'aaa-99': compares the form of identifiers across files."""
    return re.sub(r"[0-9]", "9", re.sub(r"[^\W\d_]", "a", norm(value)))


def column_kind(source: SourceFile, column: str) -> str:
    """dates / numbers / text (or empty), from the non-empty cells (code, no model)."""
    filled = [v for v in column_values(source, column) if not is_empty(v)]
    if not filled:
        return "empty"
    if sum(parse_date(v) is not None for v in filled) >= 0.6 * len(filled):
        return "dates"
    if sum(parse_number(v) is not None for v in filled) >= 0.8 * len(filled):
        return "numbers"
    return "text"


def _unit(source: SourceFile, unit: dict) -> dict:
    return {"file_id": source.file_id, "file": source.name, "evidence_id": source.evidence_id,
            "locator": unit["locator"], "text": unit.get("text", "")}


def _filtered(source: SourceFile, column: str | None, values: list[str] | None) -> list[dict]:
    """Rows kept by an optional filter: column value in values (case ignored)."""
    if not column or not values:
        return list(source.rows)
    wanted = {norm(v) for v in values}
    return [r for r in source.rows if norm(r["values"].get(column)) in wanted]


def _quoted(values) -> str:
    return ", ".join(f"“{v}”" for v in values)


def _where_text(p: dict) -> str:
    if p.get("where_column") and p.get("where_values"):
        return f" where {p['where_column']} is {_quoted(p['where_values'])}"
    return ""


def _result(check_type: str, outcome: str, counts: dict, condition: str, units: list[dict] | None = None,
            **extra) -> dict:
    units = units or []
    return {"check_type": check_type, "outcome": outcome, "counts": counts, "condition": condition,
            "failing_units": units[:MAX_UNITS], "failing_units_total": len(units), **extra}


# ------------------------------------------------------------------------------- checks

def cross_file_match(files: dict, p: dict, **_) -> dict:
    """Keys of this file found (mode "found", the default) or not found (mode "not_found") in the
    other file, among the other file's rows that meet an optional condition."""
    a, b = files[p["file"]], files[p["other_file"]]
    ak, bk = p["key_column"], p["other_key_column"]
    b_rows = _filtered(b, p.get("other_where_column"), p.get("other_where_values"))
    index: dict[str, list[dict]] = {}
    for row in b_rows:
        if not is_empty(row["values"].get(bk)):
            index.setdefault(norm(row["values"].get(bk)), []).append(row)
    a_rows = [r for r in _filtered(a, p.get("where_column"), p.get("where_values")) if not is_empty(r["values"].get(ak))]
    found = [r for r in a_rows if norm(r["values"].get(ak)) in index]
    condition_b = (f" with {p['other_where_column']} {_quoted(p['other_where_values'])}"
                   if p.get("other_where_column") and p.get("other_where_values") else "")
    if p.get("mode", "found") == "not_found":
        missing = [r for r in a_rows if norm(r["values"].get(ak)) not in index]
        return _result("cross_file_match", FAIL if missing else PASS,
                       {"keys_checked": len(a_rows), "not_found": len(missing)},
                       f"{len(missing)} of {len(a_rows)} {ak} values in {a.name}{_where_text(p)} are not found in "
                       f"{b.name} ({bk}){condition_b}.", [_unit(a, r) for r in missing])
    units = []
    for r in found:
        units.append(_unit(a, r))
        units += [_unit(b, m) for m in index[norm(r["values"].get(ak))]]
    return _result("cross_file_match", FAIL if found else PASS, {"keys_checked": len(a_rows), "found": len(found)},
                   f"{len(found)} of {len(a_rows)} {ak} values in {a.name}{_where_text(p)} are found in {b.name} "
                   f"({bk}){condition_b}.", units)


def empty_column(files: dict, p: dict, **_) -> dict:
    """The column is never filled (empty in every row checked)."""
    source, column = files[p["file"]], p["column"]
    rows = _filtered(source, p.get("where_column"), p.get("where_values"))
    empty = [r for r in rows if is_empty(r["values"].get(column))]
    failed = bool(rows) and len(empty) == len(rows)
    return _result("empty_column", FAIL if failed else PASS, {"rows": len(rows), "empty": len(empty)},
                   f"{column} is empty in {len(empty)} of {len(rows)} rows of {source.name}{_where_text(p)}.",
                   [_unit(source, r) for r in empty] if failed else [])


def stale_date(files: dict, p: dict, *, threshold: float, reference_date: date, **_) -> dict:
    """Mode "latest": the most recent date is older than the threshold (days). Mode "each": every row
    must have a date within the threshold; rows without a date count as failing ("undated")."""
    source, column, limit = files[p["file"]], p["date_column"], int(threshold)
    rows = _filtered(source, p.get("where_column"), p.get("where_values"))
    dated = [(r, parse_date(r["values"].get(column))) for r in rows]
    dates = [(r, d) for r, d in dated if d is not None]
    if not dates:
        return _result("stale_date", NOT_RUN, {"rows": len(rows), "dated_rows": 0},
                       f"No date found in {column} of {source.name}.", reason="no_dates")
    if p.get("mode", "latest") == "each":
        old = [(r, d) for r, d in dates if (reference_date - d).days > limit]
        undated = [r for r, d in dated if d is None]
        failing = [_unit(source, r) for r, _ in old] + [_unit(source, r) for r in undated]
        return _result("stale_date", FAIL if failing else PASS,
                       {"rows": len(rows), "older_than_limit": len(old), "undated": len(undated)},
                       f"{len(old)} of {len(rows)} rows of {source.name}{_where_text(p)} have {column} more than "
                       f"{limit} days before {reference_date.isoformat()}, and {len(undated)} have no date.", failing)
    row, newest = max(dates, key=lambda x: x[1])
    age = (reference_date - newest).days
    return _result("stale_date", FAIL if age > limit else PASS,
                   {"rows": len(rows), "dated_rows": len(dates), "latest_date": newest.isoformat(), "age_days": age},
                   f"The most recent {column} in {source.name}{_where_text(p)} is {newest.isoformat()}, {age} days "
                   f"before {reference_date.isoformat()} (assumption: at most {limit} days).",
                   [_unit(source, row)] if age > limit else [])


def ratio_threshold(files: dict, p: dict, *, threshold: float, **_) -> dict:
    """The share of rows whose column is one of values is at least the threshold (0-1)."""
    source, column = files[p["file"]], p["column"]
    rows = _filtered(source, p.get("where_column"), p.get("where_values"))
    if not rows:
        return _result("ratio_threshold", NOT_RUN, {"rows": 0}, f"No rows to check in {source.name}.", reason="no_rows")
    wanted = {norm(v) for v in p["values"]}
    good = [r for r in rows if norm(r["values"].get(column)) in wanted]
    ratio = len(good) / len(rows)
    failed = ratio < threshold
    return _result("ratio_threshold", FAIL if failed else PASS,
                   {"rows": len(rows), "matching": len(good), "ratio": round(ratio, 4)},
                   f"{len(good)} of {len(rows)} rows ({ratio * 100:.1f}%) of {source.name}{_where_text(p)} have "
                   f"{column} {_quoted(p['values'])} (assumption: at least {threshold * 100:g}%).",
                   [_unit(source, r) for r in rows if r not in good] if failed else [])


def open_too_long(files: dict, p: dict, *, threshold: float, reference_date: date, **_) -> dict:
    """Open items older than the threshold (days): age from a days column, or from a date column to
    the reference date. Optional: only rows whose status column is one of the open values."""
    source, limit = files[p["file"]], int(threshold)
    rows = _filtered(source, p.get("where_column"), p.get("where_values"))
    if p.get("status_column") and p.get("open_values"):
        wanted = {norm(v) for v in p["open_values"]}
        rows = [r for r in rows if norm(r["values"].get(p["status_column"])) in wanted]
    aged, undated = [], 0
    for r in rows:
        if p.get("days_column"):
            age = parse_number(r["values"].get(p["days_column"]))
        else:
            opened = parse_date(r["values"].get(p["date_column"]))
            age = (reference_date - opened).days if opened else None
        if age is None:
            undated += 1
        else:
            aged.append((r, int(age)))
    too_long = [(r, a) for r, a in aged if a > limit]
    status_text = (f" with {p['status_column']} {_quoted(p['open_values'])}"
                   if p.get("status_column") and p.get("open_values") else "")
    longest = max((a for _, a in aged), default=0)
    return _result("open_too_long", FAIL if too_long else PASS,
                   {"open_rows": len(rows), "too_long": len(too_long), "longest_days": longest, "undated": undated},
                   f"{len(too_long)} of {len(rows)} rows of {source.name}{_where_text(p)}{status_text} are open "
                   f"longer than {limit} days (longest {longest} days, reference {reference_date.isoformat()}).",
                   [_unit(source, r) for r, _ in too_long])


def value_in(files: dict, p: dict, **_) -> dict:
    """Rows whose column is one of the given values (e.g. a status that should not occur)."""
    source, column = files[p["file"]], p["column"]
    rows = _filtered(source, p.get("where_column"), p.get("where_values"))
    wanted = {norm(v) for v in p["values"]}
    hits = [r for r in rows if norm(r["values"].get(column)) in wanted]
    return _result("value_in", FAIL if hits else PASS, {"rows": len(rows), "matching": len(hits)},
                   f"{len(hits)} of {len(rows)} rows of {source.name}{_where_text(p)} have {column} "
                   f"{_quoted(p['values'])}.", [_unit(source, r) for r in hits])


def shared_usage(files: dict, p: dict, *, threshold: float, **_) -> dict:
    """One key (an account, a credential) used by more distinct actors (people, hosts) than allowed."""
    source, key, actor, allowed = files[p["file"]], p["key_column"], p["actor_column"], int(threshold)
    rows = _filtered(source, p.get("where_column"), p.get("where_values"))
    actors: dict[str, set] = {}
    shown: dict[str, str] = {}
    for r in rows:
        k, a = r["values"].get(key), r["values"].get(actor)
        if is_empty(k) or is_empty(a):
            continue
        actors.setdefault(norm(k), set()).add(norm(a))
        shown.setdefault(norm(k), str(k))
    shared = {k: len(v) for k, v in actors.items() if len(v) > allowed}
    units = [_unit(source, r) for r in rows if norm(r["values"].get(key)) in shared]
    listed = ", ".join(f"{shown[k]}: {n}" for k, n in sorted(shared.items(), key=lambda x: -x[1])[:10])
    return _result("shared_usage", FAIL if shared else PASS,
                   {"keys": len(actors), "shared_keys": len(shared),
                    "actors_per_shared_key": {shown[k]: n for k, n in shared.items()}},
                   f"{len(shared)} of {len(actors)} {key} values in {source.name}{_where_text(p)} are used by more "
                   f"than {allowed} distinct {actor} values" + (f" ({listed})." if listed else "."), units)


def missing_field(files: dict, p: dict, **_) -> dict:
    """Mode "records" (default): rows where a required field is empty. Mode "columns": required
    columns absent from the file."""
    source, fields = files[p["file"]], list(p["fields"])
    if p.get("mode") == "columns":
        absent = [f for f in fields if find_column(source.columns, f) is None]
        return _result("missing_field", FAIL if absent else PASS, {"required_columns": len(fields), "absent": len(absent)},
                       f"{len(absent)} of {len(fields)} required columns are absent from {source.name}"
                       + (f": {_quoted(absent)}." if absent else "."), absent_columns=absent)
    rows = _filtered(source, p.get("where_column"), p.get("where_values"))
    per_field = {f: sum(is_empty(r["values"].get(f)) for r in rows) for f in fields}
    missing = [r for r in rows if any(is_empty(r["values"].get(f)) for f in fields)]
    return _result("missing_field", FAIL if missing else PASS, {"rows": len(rows), "missing": len(missing), "per_field": per_field},
                   f"{len(missing)} of {len(rows)} rows of {source.name}{_where_text(p)} have an empty "
                   f"{' or '.join(fields)}.", [_unit(source, r) for r in missing])


def find_label(source: SourceFile, label: str) -> tuple[dict | None, str]:
    """The first document line that starts with the label (case and spacing ignored), and its value:
    the rest of the line without separators (a label line with nothing after it -> value "")."""
    wanted = norm(label)
    for line in source.lines:
        text = norm(line.get("text"))
        if text.startswith(wanted) and (len(text) == len(wanted) or not text[len(wanted)].isalnum()):
            raw = " ".join(str(line.get("text") or "").split())
            return line, raw[len(wanted):].strip(" :-–—\t")
    return None, ""


def document_field(files: dict, p: dict, *, threshold: float | None = None, reference_date: date, **_) -> dict:
    """A "Label: value" line of a document: mode "empty" fails when the value is empty; mode
    "older_than" fails when the date in the value is older than the threshold (days)."""
    source, label = files[p["file"]], p["label"]
    line, value = find_label(source, label)
    if line is None:
        return _result("document_field", NOT_RUN, {"label_found": False},
                       f"No line starting with “{label}” in {source.name}.", reason="label_not_found")
    if p.get("mode", "empty") == "empty":
        failed = value == ""
        return _result("document_field", FAIL if failed else PASS, {"label_found": True, "value_empty": failed},
                       f"“{label}” in {source.name} " + ("has no value." if failed else f"has the value “{value}”."),
                       [_unit(source, line)] if failed else [])
    found = date_in_text(value)
    if found is None:
        return _result("document_field", FAIL if value == "" else NOT_RUN, {"label_found": True, "value_empty": value == ""},
                       f"“{label}” in {source.name} has no date" + ("." if value == "" else f" (value “{value}”)."),
                       [_unit(source, line)] if value == "" else [], **({} if value == "" else {"reason": "no_date_in_value"}))
    age, limit = (reference_date - found).days, int(threshold or 0)
    return _result("document_field", FAIL if age > limit else PASS,
                   {"label_found": True, "value_date": found.isoformat(), "age_days": age},
                   f"“{label}” in {source.name} is {found.isoformat()}, {age} days before "
                   f"{reference_date.isoformat()} (assumption: at most {limit} days).",
                   [_unit(source, line)] if age > limit else [])


# ------------------------------------------------------------------------------- registry

@dataclass(frozen=True)
class CheckSpec:
    run: Callable
    description: str
    required: tuple            # parameter names that must be given
    optional: tuple = ()
    columns: tuple = ()        # parameters naming a column of this file
    other_columns: tuple = ()  # parameters naming a column of the other file
    threshold: str | None = None  # "days" / "ratio" / "count" when an assumption is needed
    modes: tuple = ()


_WHERE = ("where_column", "where_values")
CHECKS: dict[str, CheckSpec] = {
    "cross_file_match": CheckSpec(
        cross_file_match, "A key of this file (e.g. an ID) is found in another in-scope file among rows meeting a "
        "condition (mode found: finding them is the issue), or must be found there (mode not_found).",
        ("key_column", "other_file", "other_key_column"),
        ("other_where_column", "other_where_values", "mode", *_WHERE),
        columns=("key_column", "where_column"), other_columns=("other_key_column", "other_where_column"),
        modes=("found", "not_found")),
    "empty_column": CheckSpec(empty_column, "A column that should record something is empty in every row.",
                              ("column",), _WHERE, columns=("column", "where_column")),
    "stale_date": CheckSpec(stale_date, "The most recent date (mode latest) or every row's date (mode each) is "
                            "older than an assumed maximum age.", ("date_column",), ("mode", *_WHERE),
                            columns=("date_column", "where_column"), threshold="days", modes=("latest", "each")),
    "ratio_threshold": CheckSpec(ratio_threshold, "The share of rows with one of the given values in a column is at "
                                 "least an assumed minimum.", ("column", "values"), _WHERE,
                                 columns=("column", "where_column"), threshold="ratio"),
    "open_too_long": CheckSpec(open_too_long, "Open items (optionally with a status in open_values) are open longer "
                               "than an assumed maximum, from date_column or days_column.", (),
                               ("date_column", "days_column", "status_column", "open_values", *_WHERE),
                               columns=("date_column", "days_column", "status_column", "where_column"),
                               threshold="days"),
    "value_in": CheckSpec(value_in, "Rows whose column has one of the given values that should not occur.",
                          ("column", "values"), _WHERE, columns=("column", "where_column")),
    "shared_usage": CheckSpec(shared_usage, "One key (account, credential) is used by more distinct actors (people, "
                              "hosts) than assumed allowed.", ("key_column", "actor_column"), _WHERE,
                              columns=("key_column", "actor_column", "where_column"), threshold="count"),
    "missing_field": CheckSpec(missing_field, "Rows with an empty required field (mode records), or required columns "
                               "absent from the file (mode columns).", ("fields",), ("mode", *_WHERE),
                               columns=("where_column",), modes=("records", "columns")),
    "document_field": CheckSpec(document_field, "A \"Label: value\" line of a document has an empty value (mode empty) "
                                "or a date older than an assumed maximum (mode older_than).", ("label",), ("mode",),
                                threshold="days", modes=("empty", "older_than")),
}


def needs_threshold(check_type: str, parameters: dict) -> str | None:
    spec = CHECKS[check_type]
    if check_type == "document_field" and parameters.get("mode", "empty") != "older_than":
        return None
    return spec.threshold


def run_check(check_type: str, files: dict, parameters: dict, *, threshold: float | None, reference_date: date) -> dict:
    return CHECKS[check_type].run(files, parameters, threshold=threshold, reference_date=reference_date)
