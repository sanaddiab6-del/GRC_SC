"""Handbook steps 6 and 7 (stage S3) on the server-side case, under a mandate and a scope in force.

Step 6 (HB p.5-6): stakeholder register and RACI. Code proposes them from the platform records: the sponsor who
accepted the mandate, the case owner (assessment lead) and each Team of the organization with its leader,
deputies and members. A person is always a platform user; the name shown is read from the user record, never
from text the page sends ("confirm actual named owners rather than inventing individuals"). A person on a team
row must belong to that team (leader, deputy or member). Code checks exactly ONE accountable role per activity,
and the accountable role must name a person. The RACI's sponsor is the mandate's approver (Q20).

Q20 (decided 2026-12-08): the first mandate and scope keep the S1/S2 rule; once the case has a confirmed RACI,
every new or resubmitted mandate or scope request of the case goes only to the RACI's sponsor.

Step 7 (HB p.6-7, Plan p.10): assessment project plan (tasks with owners, dates, dependencies and milestones),
initial data request list, kickoff agenda and a minutes template. The proposal is code only: the handbook's
illustrative schedule and texts taken from the approved case (objective, scope, mandate, register, RACI). The 8
tasks are the assessment lead's. A data request goes to the stakeholder with A/R on "Provide the records and
evidence of <team>" for the Team that owns the records it names (by id); with no record, no owner or several
teams it stays with the lead, "owner to be agreed at kickoff". A confirmed plan never changes by itself. A
meeting is never marked as held: the kickoff is "planned" and the minutes stay a template; actual minutes are
recorded later from what the participants confirm.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from django.db import transaction
from django.utils import timezone

from . import handbook_case as hc
from . import handbook_scope as hs
from .models import EngagementExecution

RACI_STAGE = "hb06_raci"
PLAN_STAGE = "hb07_plan"
RACI_CODES = ("R", "A", "C", "I", "A/R")
KINDS = ("sponsor", "lead", "team", "other")
MAX_ROWS = 40
_KEY = re.compile(r"^[A-Z]\d{1,3}$")
# Words that would claim a meeting took place or minutes were agreed (Plan p.10: never falsely marked held).
_HELD_KEYS = ("held", "held_at", "held_on", "actual_attendees", "minutes", "decisions", "confirmed_minutes")

# HB p.6, illustrative 8-week engagement: (activity, output). Tasks may overlap; the person sets real dates.
SCHEDULE = (
    ("Authorization, scope, kickoff and requests", "Agreed engagement and initial DRL"),
    ("Governance and policy review", "Document inventory and observations"),
    ("Asset identification and classification", "Classified asset register"),
    ("Risk identification and evaluation", "Risk register and treatment proposals"),
    ("Compliance interviews and evidence", "Requirement assessments and evidence register"),
    ("Testing and gap analysis", "Findings and root causes"),
    ("Controls, policies and remediation planning", "Draft improvements and action register"),
    ("Reporting and management meeting", "Final report and decisions"),
)
# HB p.6-7: the minutes record decisions and actions; these are the fields of the template.
MINUTES_FIELDS = ("Date / duration", "Attendees", "Objective", "Agreed scope", "Evidence", "Testing limitation",
                  "Responsibilities", "Deadlines", "Decisions", "Actions (owner, date)", "Unresolved matters")
# Safety limit for one kickoff agenda line: room for the approved objective (the page takes up to 2000
# characters) and its label. A longer line is cut after its last full sentence, never mid-word.
AGENDA_LINE_MAX = 2400
_SENTENCE_END = re.compile(r"[.!?](?=\s)")


def _now() -> str:
    return timezone.now().isoformat()


def _name(user_obj) -> str:
    return " ".join(p for p in (user_obj.first_name, user_obj.last_name) if p) or user_obj.email


def _user(user_id):
    from iam.models import User

    if not user_id:
        return None
    try:
        return User.objects.filter(pk=user_id, is_active=True).first()
    except (ValueError, Exception):  # noqa: BLE001 - a malformed id is "no such user"
        return None


def _date(value, label: str) -> date:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise hc.CaseError(f"{label}: choose a date.", code="dates")


def _short(value, label: str, minimum: int, maximum: int = 300) -> str:
    text = " ".join(str(value or "").split())[:maximum]
    if len(text) < minimum:
        raise hc.CaseError(f"{label}: at least {minimum} characters.", code="text")
    marker = hc.contains_marker(text)
    if marker:
        raise hc.CaseError(f"{label}: remove the check note \"{marker}\" (it is a review note).", code="internal_marker")
    return text


def fit_line(value, limit: int = AGENDA_LINE_MAX) -> str:
    """One agenda line, whitespace collapsed. Over the limit it ends after its last full sentence that fits
    (or, with no sentence end, its last whole word) followed by " …": text is never cut mid-word."""
    text = " ".join(str(value or "").split())
    if len(text) <= limit:
        return text
    room = text[:limit - 2]  # keeps space for " …"
    ends = [m.end() for m in _SENTENCE_END.finditer(room + " ")]
    if ends:
        cut = room[:ends[-1]]
    else:
        cut = room[:room.rfind(" ")] if " " in room else room
    return cut.rstrip() + " …"


def _require_scope(case) -> None:
    state = hs.scope_state(case)
    if not state["in_force"]:
        raise hc.CaseError("Steps 6 and 7 follow the approved scope (step 5): " + state["reason"], http_status=409,
                           code="scope_required")


def _teams(user, case) -> list:
    from . import scope_sources as ss

    return ss.resolve_scope(user, str(case.folder_id), None)["teams"]


def _team_people(team) -> list:
    people = ([team.leader] if team.leader_id else []) + list(team.deputies.all()) + list(team.members.all())
    seen, out = set(), []
    for p in people:
        if p.pk not in seen and p.is_active:
            seen.add(p.pk)
            out.append(p)
    return out


# ------------------------------------------------------------------------------- Q20

def raci_sponsor_id(hb) -> str | None:
    """The sponsor named in the case's confirmed RACI, or None before step 6 is confirmed."""
    raci = hb.get("raci")
    if not raci:
        return None
    row = next((s for s in raci["stakeholders"] if s["kind"] == "sponsor"), None)
    return row["user_id"] if row else None


def check_approver(hb, approver_id, what: str) -> None:
    """Q20: once the RACI is confirmed, a mandate or scope request goes only to the RACI's sponsor."""
    sponsor = raci_sponsor_id(hb)
    if sponsor and str(approver_id) != str(sponsor):
        row = next(s for s in hb["raci"]["stakeholders"] if s["kind"] == "sponsor")
        raise hc.CaseError(f"The {what} goes to the sponsor named in the case's RACI ({row['person']}); any other "
                           "approver is refused.", http_status=409, code="approver_not_raci_sponsor")


# ------------------------------------------------------------------------------- step 6

def raci_proposal(user, case_id) -> dict:
    """Code proposal from the platform records (no model call): stakeholders and default activities."""
    case = hc._owned_case(user, case_id)
    hb = hc._hb(case)
    _require_scope(case)
    sponsor = _user(hb["mandate"]["approver_id"])
    stakeholders = [
        {"key": "S1", "kind": "sponsor", "role": "Executive sponsor (approves the mandate and the scope)",
         "user_id": str(sponsor.pk) if sponsor else None, "person": _name(sponsor) if sponsor else None,
         "needs": "Authorization, risk appetite, decisions and resources", "source": "the mandate's approver"},
        {"key": "S2", "kind": "lead", "role": "Assessment lead (performs the assessment)", "user_id": str(user.pk),
         "person": _name(user), "needs": "Coordinates the assessment and the evidence requests",
         "source": "the case owner"},
    ]
    for n, team in enumerate(_teams(user, case), start=3):
        people = _team_people(team)
        stakeholders.append({
            "key": f"S{n}", "kind": "team", "role": team.name, "team_id": str(team.pk),
            "user_id": str(team.leader_id) if team.leader_id else None,
            "person": _name(team.leader) if team.leader_id else None,
            "candidates": [{"id": str(p.pk), "name": _name(p)} for p in people],
            "needs": f"Records, evidence and process owners of {team.name}",
            "source": "team leader in the platform" if team.leader_id else "no leader recorded: name a team member"})
    teams = [s for s in stakeholders if s["kind"] == "team"]
    activities = [{"activity": "Approve the assessment mandate and scope", "cells": {"S1": "A", "S2": "R"}},
                  {"activity": "Coordinate the assessment and the evidence requests",
                   "cells": {"S2": "A/R", "S1": "I", **{t["key"]: "C" for t in teams}}}]
    for t in teams:
        activities.append({"activity": f"Provide the records and evidence of {t['role']}",
                           "cells": {t["key"]: "A/R", "S2": "C", "S1": "I"}})
    activities.append({"activity": "Approve executive remediation resources",
                       "cells": {"S1": "A", "S2": "R", **{t["key"]: "C" for t in teams}}})
    draft = {"stakeholders": stakeholders, "activities": activities, "drafted_at": _now(),
             "source": "code (platform users, Teams and the mandate); no AI. People are platform users only."}
    with transaction.atomic():
        case, hb = hs._locked(user, case_id)
        hb["raci_draft"] = draft
        hc._save_hb(case, hb)
    return draft


def clean_raci(user, case, hb, stakeholders, activities) -> dict:
    if not isinstance(stakeholders, list) or not 2 <= len(stakeholders) <= MAX_ROWS:
        raise hc.CaseError(f"Stakeholders: between 2 and {MAX_ROWS} rows.", code="stakeholders")
    teams = {str(t.pk): t for t in _teams(user, case)}
    rows, keys = [], set()
    for raw in stakeholders:
        raw = raw if isinstance(raw, dict) else {}
        key, kind = str(raw.get("key") or ""), raw.get("kind")
        if not _KEY.match(key) or key in keys:
            raise hc.CaseError(f"Stakeholder key \"{key}\" is not valid or repeated.", code="stakeholders")
        if kind not in KINDS:
            raise hc.CaseError(f"Stakeholder {key}: unknown kind.", code="stakeholders")
        keys.add(key)
        person = _user(raw.get("user_id")) if raw.get("user_id") else None
        if raw.get("user_id") and person is None:
            raise hc.CaseError(f"Stakeholder {key}: the person is not an active platform user.", code="person")
        row = {"key": key, "kind": kind, "role": _short(raw.get("role"), f"Stakeholder {key} role", 3, 200),
               "needs": " ".join(str(raw.get("needs") or "").split())[:300],
               "user_id": str(person.pk) if person else None, "person": _name(person) if person else None}
        if kind == "team":
            team = teams.get(str(raw.get("team_id") or ""))
            if team is None:
                raise hc.CaseError(f"Stakeholder {key}: not a team of this organization.", code="stakeholders")
            if person is not None and person.pk not in {p.pk for p in _team_people(team)}:
                raise hc.CaseError(f"Stakeholder {key}: {row['person']} is not the leader, a deputy or a member of "
                                   f"{team.name}.", code="membership")
            row.update(team_id=str(team.pk), role=team.name)
        elif kind in ("sponsor", "lead", "other") and person is None:
            raise hc.CaseError(f"Stakeholder {key} ({row['role']}): choose the person (a platform user).",
                               code="person")
        rows.append(row)
    sponsors = [r for r in rows if r["kind"] == "sponsor"]
    if len(sponsors) != 1:
        raise hc.CaseError("Name exactly one executive sponsor.", code="sponsor")
    if sponsors[0]["user_id"] != str(hb["mandate"]["approver_id"]):
        raise hc.CaseError("The RACI's sponsor is the person who accepted the mandate.", code="sponsor")
    if not isinstance(activities, list) or not 1 <= len(activities) <= MAX_ROWS:
        raise hc.CaseError(f"Activities: between 1 and {MAX_ROWS}.", code="activities")
    by_key = {r["key"]: r for r in rows}
    out, problems = [], []
    for n, raw in enumerate(activities, start=1):
        raw = raw if isinstance(raw, dict) else {}
        name = _short(raw.get("activity"), f"Activity {n}", 5, 200)
        cells = {}
        for key, code in (raw.get("cells") or {}).items():
            if code in ("", None):
                continue
            if key not in by_key:
                raise hc.CaseError(f"\"{name}\": unknown stakeholder {key}.", code="activities")
            if code not in RACI_CODES:
                raise hc.CaseError(f"\"{name}\": use R, A, C, I or A/R.", code="activities")
            cells[key] = code
        accountable = [k for k, c in cells.items() if c in ("A", "A/R")]
        if len(accountable) != 1:  # HB p.5: one accountable role per activity (checked by code, Plan p.34)
            problems.append(f"\"{name}\" has {len(accountable)} accountable roles")
        elif not by_key[accountable[0]]["user_id"]:
            problems.append(f"\"{name}\": the accountable role {by_key[accountable[0]]['role']} names no person")
        out.append({"activity": name, "cells": cells})
    if problems:
        raise hc.CaseError("Exactly one accountable role, with a named person, per activity: " + "; ".join(problems)
                           + ".", code="accountable")
    return {"stakeholders": rows, "activities": out}


def confirm_raci(user, case_id, *, stakeholders, activities) -> dict:
    with transaction.atomic():
        case, hb = hs._locked(user, case_id)
        _require_scope(case)
        body = clean_raci(user, case, hb, stakeholders, activities)
        digest = hs._digest(body)
        version = len(hb.get("previous_racis", [])) + 1 + (1 if hb.get("raci") else 0)
        if hb.get("raci"):
            hb["previous_racis"] = [*hb.get("previous_racis", []), hb["raci"]]
        EngagementExecution.objects.create(
            engagement=case, stage=RACI_STAGE, batch_key=f"v{version}", status=EngagementExecution.Status.COMMITTED,
            prepared_digest=digest, committed_digest=digest,
            prepared_result={"stakeholders": len(body["stakeholders"]), "activities": len(body["activities"])},
            committed_result={"confirmed_at": _now()}, approved_by_id=str(user.pk))
        hb["raci"] = {**body, "sha256": digest, "version": version, "confirmed_by": str(user.pk),
                      "confirmed_by_email": user.email, "confirmed_at": _now()}
        hc._save_hb(case, hb)
    return hb["raci"]


# ------------------------------------------------------------------------------- step 7

def _agenda(hb) -> list[str]:
    fields = (hb.get("mandate") or {}).get("fields", {})
    scope = (hb.get("scope") or {}).get("fields", {})
    framework = hb["register"]["entries"][0]["edition"]["edition"] if hb.get("register") else ""
    outputs = ", ".join((hb.get("objective") or {}).get("expected_outputs", []))
    lines = [
        "Why the assessment is happening: " + (hb.get("objective") or {}).get("text", ""),
        "Scope: " + "; ".join(f"{k.replace('_', ' ')}: {', '.join(scope.get(k, []))}"
                              for k in ("locations", "departments", "processes", "systems") if scope.get(k))
        + (f"; evidence period {scope['evidence_from']} to {scope['evidence_to']}" if scope.get("evidence_from") else ""),
        "Framework: " + framework,
        "How the work is performed: the project plan, interviews, record reviews and tests within the mandate",
        "Evidence needed: the initial data request list and the secure channel for records",
        "Who is responsible: the RACI (step 6)",
        "Confidentiality: " + " ".join(str(fields.get("confidentiality", "")).split()),
        "Communication and escalation: " + " ".join(str(fields.get("escalation", "")).split()),
        "Testing limits: " + " ".join(str(fields.get("testing_permissions", "")).split()),
        "Deadlines and milestones: the project plan",
        "Expected deliverables: " + outputs,
        "This assessment is not a certification.",
    ]
    return [fit_line(line) for line in lines]


OWNER_TBD = "owner to be agreed at kickoff"
OWNER_SET = "set by the assessment lead"
_RECORD_ID = re.compile(r"^[0-9a-fA-F-]{32,36}$")


def _lead_key(hb) -> str:
    rows = hb["raci"]["stakeholders"]
    return next((s["key"] for s in rows if s["kind"] == "lead"), rows[0]["key"])


def clean_records(value) -> list[dict]:
    """The platform records a data request is about (asset ids only, at most 50)."""
    out = []
    for r in value if isinstance(value, list) else []:
        if isinstance(r, dict) and r.get("kind") == "asset" and _RECORD_ID.match(str(r.get("id") or "")):
            out.append({"kind": "asset", "id": str(r["id"]), "name": " ".join(str(r.get("name") or "").split())[:200]})
    return out[:50]


def record_teams(user, case, records) -> dict[str, set[str]]:
    """asset id -> ids of the Teams recorded as its owner, for the assets of the case's organization that the
    user may read. An asset that is not found is absent from the result."""
    from . import scope_sources as ss

    wanted = {r["id"] for r in records}
    if not wanted:
        return {}
    assets = ss.resolve_scope(user, str(case.folder_id), None)["assets"]
    return {str(a.pk): {str(o.team_id) for o in a.owner.all() if o.team_id} for a in assets if str(a.pk) in wanted}


def drl_owner(hb, records: list[dict], teams_of: dict[str, set[str]]) -> tuple[str, str]:
    """(owner key, note) of one data request. HB p.6: "RACI tells you who supplies, verifies, implements and
    receives the result"; HB p.7: "owners provide evidence", "GRC coordinates". The records' owning team leads to
    the RACI activity "Provide the records and evidence of <team>"; the stakeholder with A/R on it owns the
    request. Anything else stays with the assessment lead, to be agreed at the kickoff."""
    lead = _lead_key(hb)
    if not records:
        return lead, f"{OWNER_TBD}: no platform record is linked to this request"
    teams: set[str] = set()
    for r in records:
        if r["id"] not in teams_of:
            return lead, f"{OWNER_TBD}: {r['name'] or r['id']} is not a record of this organization"
        if not teams_of[r["id"]]:
            return lead, f"{OWNER_TBD}: no owning team is recorded for {r['name'] or r['id']}"
        teams |= teams_of[r["id"]]
    if len(teams) != 1:
        return lead, f"{OWNER_TBD}: the records belong to {len(teams)} teams"
    team_id = teams.pop()
    rows = {s["key"]: s for s in hb["raci"]["stakeholders"]}
    row = next((s for s in rows.values() if s["kind"] == "team" and s.get("team_id") == team_id), None)
    if row is None:
        return lead, f"{OWNER_TBD}: the owning team is not in the RACI"
    activity = f"Provide the records and evidence of {row['role']}"
    cells = next((a["cells"] for a in hb["raci"]["activities"] if a["activity"] == activity), {})
    holders = [k for k, c in cells.items() if c == "A/R" and (rows.get(k) or {}).get("user_id")]
    if len(holders) != 1:
        return lead, f"{OWNER_TBD}: no single A/R with a named person on \"{activity}\" in the RACI"
    return holders[0], f"from the RACI: A/R on \"{activity}\""


def plan_proposal(user, case_id, *, start_date) -> dict:
    case = hc._owned_case(user, case_id)
    hb = hc._hb(case)
    _require_scope(case)
    if not hb.get("raci"):
        raise hc.CaseError("Confirm the stakeholders and the RACI first (step 6).", http_status=409,
                           code="raci_required")
    start = _date(start_date, "Start date")
    lead = _lead_key(hb)
    tasks = []
    for n, (activity, output) in enumerate(SCHEDULE, start=1):
        begin = start + timedelta(weeks=n - 1)
        tasks.append({"key": f"T{n}", "name": activity, "output": output, "owner": lead,
                      "start": begin.isoformat(), "end": (begin + timedelta(days=4)).isoformat(),
                      "depends_on": [f"T{n - 1}"] if n > 1 else [], "milestone": n in (1, len(SCHEDULE))})
    requests = (hb.get("profile") or {}).get("context_requests", [])
    records = [clean_records(r.get("records")) for r in requests]  # an older profile has none: the lead keeps them
    teams_of = record_teams(user, case, [x for rs in records for x in rs])
    drl = []
    for n, (r, recs) in enumerate(zip(requests, records), start=1):
        owner, note = drl_owner(hb, recs, teams_of)
        drl.append({"key": f"D{n}", "request": r["text"], "owner": owner, "owner_note": note, "records": recs,
                    "due": (start + timedelta(days=7)).isoformat(), "source": "step 3 context request"})
    attendees = [s["key"] for s in hb["raci"]["stakeholders"] if s["user_id"]]
    draft = {"start_date": start.isoformat(), "tasks": tasks, "drl": drl,
             "kickoff": {"status": "planned", "planned_date": start.isoformat(), "duration_minutes": 60,
                         "attendees": attendees, "agenda": _agenda(hb)},
             "drafted_at": _now(),
             "source": "code: the handbook's illustrative schedule (HB p.6, not a mandatory duration), the step 3 "
                       "context requests and the approved case texts; no AI"}
    with transaction.atomic():
        case, hb = hs._locked(user, case_id)
        hb["plan_draft"] = draft
        hc._save_hb(case, hb)
    return draft


def _agreed_scope(hb, scope_fields: dict, scope_state: dict | None) -> str:
    departments = ", ".join(scope_fields.get("departments", []))
    if not (scope_state or {}).get("in_force"):
        return "proposed: " + departments
    sponsor = next((s["person"] for s in hb["raci"]["stakeholders"] if s["kind"] == "sponsor"), None) \
        or "the sponsor"
    return (f"agreed: scope {scope_state['ref_id']} accepted by {sponsor} on {scope_state['accepted_at'][:10]}: "
            + departments)


def minutes_template(hb, kickoff: dict, tasks: list[dict], scope_state: dict | None = None) -> dict:
    """The kickoff minutes TEMPLATE (HB p.7): proposed content only. It is never a record of a held meeting.
    The scope is "agreed" when its approval is in force (scope_state from handbook_scope.scope_state)."""
    people = {s["key"]: s for s in hb["raci"]["stakeholders"]}
    scope = (hb.get("scope") or {}).get("fields", {})
    milestones = [f"{t['name']} by {t['end']}" for t in tasks if t["milestone"]]
    proposed = {
        "Date / duration": f"planned {kickoff['planned_date']} / {kickoff['duration_minutes']} minutes (to be "
                           "confirmed when the meeting takes place)",
        "Attendees": "invited: " + ", ".join(f"{people[k]['person']} ({people[k]['role']})" for k in kickoff["attendees"]),
        "Objective": (hb.get("objective") or {}).get("text", ""),
        "Agreed scope": _agreed_scope(hb, scope, scope_state),
        "Evidence": "owners provide records through the agreed secure channel (initial data request list)",
        "Testing limitation": " ".join(str(hb["mandate"]["fields"].get("testing_permissions", "")).split()),
        "Responsibilities": "as in the RACI (step 6)",
        "Deadlines": "; ".join(milestones),
        "Decisions": "", "Actions (owner, date)": "", "Unresolved matters": "",
    }
    return {"status": "template", "fields": [{"field": f, "proposed": proposed.get(f, "")} for f in MINUTES_FIELDS],
            "note": "Template only: the meeting has not been held. Actual minutes (decisions, actions, owners, dates) "
                    "are recorded after the meeting and confirmed by the participants."}


def clean_plan(hb, plan: dict, teams_of: dict[str, set[str]] | None = None, scope_state: dict | None = None) -> dict:
    """teams_of: asset id -> owning Team ids (record_teams) for the records the data requests name."""
    plan = plan if isinstance(plan, dict) else {}
    kickoff = plan.get("kickoff") if isinstance(plan.get("kickoff"), dict) else {}
    held = [k for k in _HELD_KEYS if k in kickoff or k in plan]
    if kickoff.get("status") != "planned" or held or (plan.get("minutes_template") or {}).get("status") not in (None, "template"):
        raise hc.CaseError("A meeting is never marked as held here: the kickoff is planned and the minutes stay a "
                           "template until the participants confirm the actual minutes.", code="meeting_not_held")
    start = _date(plan.get("start_date"), "Start date")
    stakeholders = {s["key"] for s in hb["raci"]["stakeholders"]}
    raw_tasks = plan.get("tasks") if isinstance(plan.get("tasks"), list) else []
    if not 1 <= len(raw_tasks) <= MAX_ROWS:
        raise hc.CaseError(f"Project plan: between 1 and {MAX_ROWS} tasks.", code="tasks")
    tasks, keys = [], set()
    for raw in raw_tasks:
        raw = raw if isinstance(raw, dict) else {}
        key = str(raw.get("key") or "")
        if not _KEY.match(key) or key in keys:
            raise hc.CaseError(f"Task key \"{key}\" is not valid or repeated.", code="tasks")
        keys.add(key)
        name = _short(raw.get("name"), f"Task {key}", 5, 200)
        begin, end = _date(raw.get("start"), f"{name} start"), _date(raw.get("end"), f"{name} end")
        if begin < start or end < begin:
            raise hc.CaseError(f"\"{name}\": it starts on or after the plan start and ends on or after it starts.",
                               code="dates")
        if raw.get("owner") not in stakeholders:
            raise hc.CaseError(f"\"{name}\": the owner is a stakeholder of the RACI.", code="owner")
        tasks.append({"key": key, "name": name, "output": _short(raw.get("output"), f"\"{name}\" output", 3, 200),
                      "owner": raw["owner"], "start": begin.isoformat(), "end": end.isoformat(),
                      "depends_on": [str(d) for d in raw.get("depends_on") or []], "milestone": bool(raw.get("milestone"))})
    by_key = {t["key"]: t for t in tasks}
    for t in tasks:
        for d in t["depends_on"]:
            if d not in by_key or d == t["key"]:
                raise hc.CaseError(f"\"{t['name']}\": unknown dependency {d}.", code="dependencies")
            if t["start"] < by_key[d]["start"] or t["end"] < by_key[d]["end"]:
                raise hc.CaseError(f"\"{t['name']}\" cannot start or end before {by_key[d]['name']}.",
                                   code="dependencies")
    _no_cycle(by_key)
    if not any(t["milestone"] for t in tasks):
        raise hc.CaseError("Mark at least one milestone.", code="milestones")
    raw_drl = plan.get("drl") if isinstance(plan.get("drl"), list) else []
    if not 1 <= len(raw_drl) <= 100:
        raise hc.CaseError("Initial data request list: between 1 and 100 requests.", code="drl")
    drl = []
    for n, raw in enumerate(raw_drl, start=1):
        raw = raw if isinstance(raw, dict) else {}
        text = _short(raw.get("request"), f"Request {n}", 10, 600)
        due = _date(raw.get("due"), f"Request {n} due date")
        if raw.get("owner") not in stakeholders:
            raise hc.CaseError(f"Request {n}: the owner is a stakeholder of the RACI.", code="owner")
        if due < start:
            raise hc.CaseError(f"Request {n}: the due date is on or after the plan start.", code="dates")
        # The note is recomputed here (never taken from the page): the RACI rule, or "set by the assessment lead"
        # when the person chose another owner than the rule gives.
        records = clean_records(raw.get("records"))
        expected, note = drl_owner(hb, records, teams_of or {})
        drl.append({"key": f"D{n}", "request": text, "owner": raw["owner"],
                    "owner_note": note if raw["owner"] == expected else OWNER_SET, "records": records,
                    "due": due.isoformat(), "status": "open",
                    "source": " ".join(str(raw.get("source") or "added by the assessment lead").split())[:100]})
    planned = _date(kickoff.get("planned_date"), "Kickoff date")
    if planned < start:
        raise hc.CaseError("The kickoff is planned on or after the plan start.", code="dates")
    try:
        minutes = int(kickoff.get("duration_minutes") or 0)
    except (TypeError, ValueError):
        minutes = 0
    if not 15 <= minutes <= 480:
        raise hc.CaseError("Kickoff duration: 15 to 480 minutes.", code="kickoff")
    attendees = [k for k in kickoff.get("attendees") or [] if k in stakeholders]
    if not attendees:
        raise hc.CaseError("Invite at least one stakeholder to the kickoff.", code="kickoff")
    agenda = [_short(fit_line(a), "Agenda item", 3, AGENDA_LINE_MAX) for a in kickoff.get("agenda") or []
              if str(a or "").strip()]
    if len(agenda) < 3:
        raise hc.CaseError("Kickoff agenda: at least 3 items.", code="kickoff")
    kick = {"status": "planned", "planned_date": planned.isoformat(), "duration_minutes": minutes,
            "attendees": attendees, "agenda": agenda}
    return {"start_date": start.isoformat(), "tasks": tasks, "drl": drl, "kickoff": kick,
            "minutes_template": minutes_template(hb, kick, tasks, scope_state)}


def _no_cycle(by_key: dict) -> None:
    state: dict[str, int] = {}

    def visit(k):
        if state.get(k) == 1:
            raise hc.CaseError("The task dependencies form a cycle.", code="dependencies")
        if state.get(k) == 2:
            return
        state[k] = 1
        for d in by_key[k]["depends_on"]:
            visit(d)
        state[k] = 2

    for k in by_key:
        visit(k)


def confirm_plan(user, case_id, *, plan: dict) -> dict:
    with transaction.atomic():
        case, hb = hs._locked(user, case_id)
        _require_scope(case)
        if not hb.get("raci"):
            raise hc.CaseError("Confirm the stakeholders and the RACI first (step 6).", http_status=409,
                               code="raci_required")
        raw_drl = plan.get("drl") if isinstance(plan, dict) and isinstance(plan.get("drl"), list) else []
        named = [r for d in raw_drl if isinstance(d, dict) for r in clean_records(d.get("records"))]
        body = clean_plan(hb, plan, record_teams(user, case, named), hs.scope_state(case))
        digest = hs._digest(body)
        version = len(hb.get("previous_plans", [])) + 1 + (1 if hb.get("project_plan") else 0)
        if hb.get("project_plan"):
            hb["previous_plans"] = [*hb.get("previous_plans", []), hb["project_plan"]]
        EngagementExecution.objects.create(
            engagement=case, stage=PLAN_STAGE, batch_key=f"v{version}", status=EngagementExecution.Status.COMMITTED,
            prepared_digest=digest, committed_digest=digest,
            prepared_result={"tasks": len(body["tasks"]), "drl": len(body["drl"]), "kickoff": "planned"},
            committed_result={"confirmed_at": _now()}, approved_by_id=str(user.pk))
        hb["project_plan"] = {**body, "raci_sha256": hb["raci"]["sha256"], "sha256": digest, "version": version,
                              "confirmed_by": str(user.pk), "confirmed_by_email": user.email, "confirmed_at": _now()}
        hc._save_hb(case, hb)
    return hb["project_plan"]


# ------------------------------------------------------------------------------- view

def plan_view(hb) -> dict:
    plan, raci = hb.get("project_plan"), hb.get("raci")
    mandate_end = (hb.get("mandate") or {}).get("valid_until")
    end = max((t["end"] for t in plan["tasks"]), default=None) if plan else None
    return {"raci": raci, "raci_draft": hb.get("raci_draft"), "raci_sponsor_id": raci_sponsor_id(hb),
            "project_plan": plan, "plan_draft": hb.get("plan_draft"),
            "plan_current": bool(plan and raci and plan["raci_sha256"] == raci["sha256"]),
            "plan_ends_after_mandate": bool(end and mandate_end and end > mandate_end)}
