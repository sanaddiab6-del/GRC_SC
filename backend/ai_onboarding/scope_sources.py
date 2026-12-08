"""Scope resolver and evidence reader for the data-driven input (no model call).

Plan steps 3, 5, 9, 24: every source unit carries its source (evidence id, file name), the
file's SHA-256, its version and an exact locator (row / sheet+row / paragraph / table+row /
page+line). Plan p8: file content is untrusted data. It is copied as plain strings and never
interpreted or followed; nothing in a file can change what this code does.

Scope: an organization is a domain (folder). A department is one of its perimeters. Assets,
files (evidence) and suppliers (entities) have no perimeter field in this platform, so a
record belongs to a department through the department's native label (a label whose words
end with the department name, e.g. "TEST-dept-Customer-Service") or through the
department's team as owner (a team named "<department> Team ..."). Whole organization =
every record in the domain. Only records the user may read are returned.
"""
from __future__ import annotations

import csv
import hashlib
import io
import os
import re
from datetime import date, datetime
from typing import Any

MAX_FILE_BYTES = 25 * 1024 * 1024
MAX_UNITS = 20000
READ_TYPES = ("csv", "xlsx", "docx", "pdf")
NOT_READ = "not read — needs human review"


# ------------------------------------------------------------------------------- scope

def _key(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", (text or "").casefold()))


def department_name(perimeter_name: str) -> str:
    """'Customer Service (TEST)' -> 'Customer Service'."""
    return re.sub(r"\s*\([^)]*\)\s*$", "", perimeter_name or "").strip()


def label_matches(label: str, department: str) -> bool:
    lab, dep = _key(label), _key(department)
    return bool(dep) and (lab == dep or lab.endswith(" " + dep))


def team_matches(team_name: str, department: str) -> bool:
    return bool(_key(department)) and _key(team_name).startswith(_key(department) + " team")


def _readable_ids(user, model) -> set[str]:
    from iam.models import Folder, RoleAssignment

    return set(map(str, RoleAssignment.get_accessible_object_ids(Folder.get_root_folder(), user, model)[0]))


def organizations(user, departments_for=None) -> list[dict]:
    """Readable domains with their readable department perimeters. With departments_for (a set of domain
    ids), departments are read only for those domains (rule R1: the others have no mandate in force)."""
    from core.models import Perimeter
    from iam.models import Folder

    folders, perimeters = _readable_ids(user, Folder), None
    rows = []
    for domain in Folder.objects.filter(content_type=Folder.ContentType.DOMAIN).order_by("name"):
        if str(domain.pk) not in folders:
            continue
        allowed = departments_for is None or str(domain.pk) in departments_for
        if allowed and perimeters is None:
            perimeters = _readable_ids(user, Perimeter)
        depts = [{"id": str(p.pk), "name": p.name, "department": department_name(p.name)}
                 for p in Perimeter.objects.filter(folder=domain).order_by("name")
                 if str(p.pk) in perimeters] if allowed else []
        rows.append({"id": str(domain.pk), "name": domain.name, "departments": depts,
                     **({} if departments_for is None else {"mandate_in_force": allowed})})
    return rows


class ScopeError(Exception):
    pass


def resolve_scope(user, domain_id: str, perimeter_id: str | None = None, exclude: dict | None = None) -> dict:
    """The native records in scope, filtered by what the user may read. `exclude` (handbook S2, the case's
    mandate boundaries): {"evidence_ids": set, "categories": set of assets/suppliers/teams, "reasons": {...}};
    excluded items are left out and listed in "excluded" (files, {name: reason}) and "excluded_categories"."""
    from core.models import Actor, Asset, Evidence, FilteringLabel, Perimeter, Team
    from iam.models import Folder
    from tprm.models import Entity

    domain = Folder.objects.filter(pk=domain_id, content_type=Folder.ContentType.DOMAIN).first()
    if domain is None or str(domain.pk) not in _readable_ids(user, Folder):
        raise ScopeError("Organization not found or not readable.")
    perimeter = None
    if perimeter_id:
        perimeter = Perimeter.objects.filter(pk=perimeter_id, folder=domain).first()
        if perimeter is None or str(perimeter.pk) not in _readable_ids(user, Perimeter):
            raise ScopeError("Department not found in this organization or not readable.")

    teams = list(Team.objects.filter(folder=domain).order_by("name"))
    assets = list(Asset.objects.filter(folder=domain).prefetch_related("filtering_labels", "owner").order_by("name"))
    entities = list(Entity.objects.filter(folder=domain).prefetch_related("filtering_labels").order_by("name"))
    evidences = list(Evidence.objects.filter(folder=domain).prefetch_related("filtering_labels", "owner")
                     .order_by("name"))
    if perimeter is not None:
        dept = department_name(perimeter.name)
        dept_labels = {l.pk for l in FilteringLabel.objects.filter(folder=domain) if label_matches(l.label, dept)}
        teams = [t for t in teams if team_matches(t.name, dept)]
        dept_actors = set(Actor.objects.filter(team__in=teams).values_list("pk", flat=True))

        def in_dept(obj, owners=True):
            if any(l.pk in dept_labels for l in obj.filtering_labels.all()):
                return True
            return owners and any(o.pk in dept_actors for o in obj.owner.all())

        assets = [a for a in assets if in_dept(a)]
        evidences = [e for e in evidences if in_dept(e)]
        entities = [e for e in entities if in_dept(e, owners=False)]

    readable = {m: _readable_ids(user, m) for m in (Asset, Entity, Team, Evidence)}
    pick = lambda items, model: [x for x in items if str(x.pk) in readable[model]]  # noqa: E731
    out = {"domain": domain, "perimeter": perimeter, "assets": pick(assets, Asset),
           "entities": pick(entities, Entity), "teams": pick(teams, Team), "evidences": pick(evidences, Evidence),
           "excluded": {}, "excluded_categories": {}}
    if exclude:
        reasons = exclude.get("reasons") or {}
        for category, key in (("assets", "assets"), ("suppliers", "entities"), ("teams", "teams")):
            if category in exclude.get("categories", ()):
                if out[key]:
                    out["excluded_categories"][f"{category.capitalize()} ({len(out[key])} records)"] =                         reasons.get(category, "")
                out[key] = []
        kept = []
        for evidence in out["evidences"]:
            if str(evidence.pk) in exclude.get("evidence_ids", ()):
                out["excluded"][evidence.name] = reasons.get(str(evidence.pk), "")
            else:
                kept.append(evidence)
        out["evidences"] = kept
    return out


# ------------------------------------------------------------------------------- reader

def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.isoformat(sep=" ") if (value.hour or value.minute or value.second) else value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _unit(unit_type: str, locator: dict, values: dict | None = None, text: str | None = None) -> dict:
    if text is None:
        text = " | ".join(f"{k}: {v}" for k, v in (values or {}).items() if v != "")
    return {"unit_type": unit_type, "locator": locator, "values": values or {}, "text": text}


def _header_names(cells: list[str]) -> list[str]:
    names, seen = [], {}
    for n, raw in enumerate(cells, start=1):
        name = raw.strip() or f"column_{n}"
        seen[name] = seen.get(name, 0) + 1
        names.append(name if seen[name] == 1 else f"{name}_{seen[name]}")
    return names


def _looks_like_header(cells: list[str]) -> bool:
    filled = [c.strip() for c in cells]
    return all(filled) and not any(re.fullmatch(r"[-+]?\d+([.,]\d+)?", c) for c in filled)


def read_csv(data: bytes) -> tuple[list[dict], dict]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("the CSV file is not UTF-8 text")
    sample = text[:20000]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ","
    rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    if not rows:
        return [], {}
    has_header = _looks_like_header(rows[0])
    header = _header_names(rows[0]) if has_header else [f"column_{i}" for i in range(1, len(rows[0]) + 1)]
    units = []
    for number, row in enumerate(rows, start=1):
        if (has_header and number == 1) or not any(c.strip() for c in row):
            continue
        names = header + [f"column_{i}" for i in range(len(header) + 1, len(row) + 1)]
        units.append(_unit("csv_row", {"row": number}, dict(zip(names, (c.strip() for c in row)))))
    delimiter_name = {"\t": "tab"}.get(delimiter, delimiter)
    return units, {"rows": len(units), "columns": header, "header_row": 1 if has_header else None,
                   "delimiter": delimiter_name}


def read_xlsx(data: bytes) -> tuple[list[dict], dict]:
    from openpyxl import load_workbook

    # Not read_only: exact row numbers even around empty rows (files are at most 25 MB).
    workbook = load_workbook(io.BytesIO(data), data_only=True)
    units, sheets = [], []
    try:
        for sheet in workbook.worksheets:
            header, header_row, count = None, None, 0
            for row in sheet.iter_rows(min_row=1):
                number = row[0].row if row else 0
                cells = [_cell(c.value).strip() for c in row]
                if not any(cells):
                    continue
                if header is None:
                    header, header_row = _header_names(cells), number
                    continue
                names = header + [f"column_{i}" for i in range(len(header) + 1, len(cells) + 1)]
                units.append(_unit("xlsx_row", {"sheet": sheet.title, "row": number}, dict(zip(names, cells))))
                count += 1
            sheets.append({"sheet": sheet.title, "header_row": header_row, "rows": count, "columns": header or []})
    finally:
        workbook.close()
    return units, {"rows": len(units), "sheets": sheets}


def read_docx(data: bytes) -> tuple[list[dict], dict]:
    from docx import Document

    document = Document(io.BytesIO(data))
    units = []
    for number, paragraph in enumerate(document.paragraphs, start=1):
        if paragraph.text.strip():
            units.append(_unit("docx_paragraph", {"paragraph": number}, text=paragraph.text.strip()))
    tables = []
    for t_number, table in enumerate(document.tables, start=1):
        rows = [[cell.text.strip() for cell in row.cells] for row in table.rows]
        has_header = bool(rows) and _looks_like_header(rows[0])
        header = _header_names(rows[0]) if has_header else []
        for r_number, cells in enumerate(rows, start=1):
            if (has_header and r_number == 1) or not any(cells):
                continue
            names = header + [f"column_{i}" for i in range(len(header) + 1, len(cells) + 1)]
            units.append(_unit("docx_table_row", {"table": t_number, "row": r_number}, dict(zip(names, cells))))
        tables.append({"table": t_number, "rows": len(rows) - (1 if has_header else 0), "columns": header})
    paragraphs = sum(1 for u in units if u["unit_type"] == "docx_paragraph")
    return units, {"paragraphs": paragraphs, "tables": tables, "rows": len(units) - paragraphs}


def read_pdf(data: bytes) -> tuple[list[dict], dict]:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        raise ValueError("the PDF is encrypted")
    units = []
    for page_number, page in enumerate(reader.pages, start=1):
        lines = [line.strip() for line in (page.extract_text() or "").splitlines() if line.strip()]
        for line_number, line in enumerate(lines, start=1):
            units.append(_unit("pdf_line", {"page": page_number, "line": line_number}, text=line))
    if not units:
        raise ValueError("the PDF has no text layer (scanned image?)")
    return units, {"pages": len(reader.pages), "lines": len(units)}


READERS = {"csv": read_csv, "xlsx": read_xlsx, "docx": read_docx, "pdf": read_pdf}


def was_read(result: dict) -> bool:
    """True when read_evidence could read the file."""
    return result.get("status") == "read"


def read_evidence(evidence, *, with_units: bool = True) -> dict:
    """Source units of one evidence's latest file, or a clear "not read" status. Never guesses."""
    revision = evidence.last_revision
    labels = sorted(l.label for l in evidence.filtering_labels.all())
    base = {"evidence_id": str(evidence.pk), "evidence_name": evidence.name, "labels": labels,
            "version": revision.version if revision else None, "content_is_untrusted_data": True}
    if revision is None or not revision.attachment:
        return {**base, "file_name": None, "status": NOT_READ, "reason": "no file attached", "units": []}
    file_name = os.path.basename(revision.attachment.name)
    file_type = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
    base.update(file_name=file_name, file_type=file_type)
    try:
        size = revision.attachment.size
    except Exception:  # noqa: BLE001 - a missing file in storage is reported, not hidden
        return {**base, "status": NOT_READ, "reason": "the file is missing from storage", "units": []}
    base["size"] = size
    if size > MAX_FILE_BYTES:
        return {**base, "status": NOT_READ, "reason": f"file larger than {MAX_FILE_BYTES // 1048576} MB", "units": []}
    with revision.attachment.open("rb") as handle:
        data = handle.read()
    base["sha256"] = hashlib.sha256(data).hexdigest()
    if file_type not in READERS:
        return {**base, "status": NOT_READ,
                "reason": f"file type .{file_type or '?'} is not read (phase 1 reads CSV, XLSX, DOCX and text PDF)",
                "units": []}
    try:
        units, stats = READERS[file_type](data)
    except Exception as exc:  # noqa: BLE001 - any parser failure is a clear status, never guessed content
        detail = str(exc) if isinstance(exc, ValueError) and str(exc) else type(exc).__name__
        return {**base, "status": NOT_READ, "reason": f"could not be read: {detail}", "units": []}
    if not units:
        return {**base, "status": NOT_READ, "reason": "no readable content (empty file)", "units": []}
    truncated = len(units) > MAX_UNITS
    units = units[:MAX_UNITS]
    for unit in units:
        unit.update(evidence_id=base["evidence_id"], file_name=file_name, sha256=base["sha256"], labels=labels)
    return {**base, "status": "read", "reason": None, "stats": stats, "unit_count": len(units),
            "truncated": truncated, "units": units if with_units else []}
