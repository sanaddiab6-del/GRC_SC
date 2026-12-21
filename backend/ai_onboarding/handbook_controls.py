"""Handbook steps 16-17 (stage S6): existing controls and risk evaluation, on the server-side case only.

Step 16 (HB p.16-17), "Identify existing security controls". Deliverable: "Existing control inventory, status,
evidence, effectiveness and mappings to assets, threats, risks and requirements". Code reads the organization's
control and policy records (read only, under the mandate, R1). The implementation status comes from the record
(HB wording: "Proposed controls do not count as currently implemented"); effectiveness is kept apart from it
(decision Q8): "Verify controls rather than take claims at face value".

Step 17 (HB p.17-18), "Calculate inherent, current residual and target risk": inherent and current only (the target
"is an estimate finalized during treatment planning": stage S7). "Do not credit controls with unknown effectiveness
as though verified" (HB p.17); current stays provisional when the controls are not verified (HB B5 p.53, B8 p.55).

Decisions of the S6 review (human, 2026-12-21): Q1 the prior register (platform) and the confirmed scenarios of
step 15 are rated together, never a dropped one; Q2 case JSON only, no platform record is written; Q3 current may
be lower than inherent only if a linked control is verified Supported for the relevant part; Q4 the lead reviews
and may edit the check plan before it runs; Q5 ratings use the latest approved methodology; Q6 owner validation
requests, and the lead may record a confirmation on behalf of the owner; Q7 control-requirement links from the
platform or the lead's picker, interviews recorded as requests; Q8 the handbook's own wording. This stage creates
no finding.
"""
from __future__ import annotations

from datetime import date

from django.db import transaction
from django.utils import timezone
from structlog import get_logger

from . import handbook_case as hc
from . import handbook_current as hcur
from . import handbook_plan as hp
from . import handbook_risk as hr
from . import handbook_scope as hs

logger = get_logger(__name__)

CONTROL_STAGE = "hb16_controls"
RATING_STAGE = "hb17_ratings"

# The implementation status of a record, in the handbook's words (HB p.16-17). Effectiveness is separate (Q8).
IMPLEMENTATION = {
    "reported": "Reported as implemented: to be verified, a claim is not taken at face value (HB p.16)",
    "planned": "Proposed, not implemented: proposed controls do not count as currently implemented (HB p.16)",
    "in_progress": "Being put in place, not in force: purchased but not installed protection receives no "
                   "operational credit (HB p.17)",
    "retired": "No longer in use: no credit",
}
_NATIVE = {"active": "reported", "": "reported", None: "reported", "to_do": "planned", "on_hold": "planned",
           "in_progress": "in_progress", "deprecated": "retired"}
DOCUMENT_KINDS = ("policy", "procedure")


def _now() -> str:
    return timezone.now().isoformat()


def _words(text) -> str:
    return " ".join(str(text or "").split())


def require_s6(case, hb) -> None:
    """Steps 16-17 follow the confirmed risk scenarios of step 15 (HB p.15-16)."""
    hr.require_s5(case, hb)
    if not hb.get("scenarios"):
        raise hc.CaseError("Confirm the risk scenarios first (step 15).", http_status=409, code="scenarios_required")


def _team_ids(actors) -> set[str]:
    return {str(a.team_id) for a in actors if getattr(a, "team_id", None)}


def control_records(user, case) -> list[dict]:
    """The organization's controls, policies and procedures recorded in the platform (read only), with their
    existing links to risk scenarios, requirements of the case framework and vulnerability records."""
    from core.models import AppliedControl, RequirementAssessment, RiskScenario, Vulnerability

    readable = hcur._readable(user, AppliedControl)
    records = [c for c in (AppliedControl.objects.filter(folder_id=case.folder_id)
                           .prefetch_related("owner", "evidences").order_by("ref_id", "name"))
               if str(c.pk) in readable]
    ids = [c.pk for c in records]
    existing, planned, reqs, vulns = {}, {}, {}, {}
    for rs in RiskScenario.objects.filter(existing_applied_controls__in=ids).prefetch_related("existing_applied_controls"):
        for c in rs.existing_applied_controls.all():
            existing.setdefault(c.pk, set()).add(rs.ref_id or rs.name)
    for rs in RiskScenario.objects.filter(applied_controls__in=ids).prefetch_related("applied_controls"):
        for c in rs.applied_controls.all():
            planned.setdefault(c.pk, set()).add(rs.ref_id or rs.name)
    for ra in (RequirementAssessment.objects.filter(applied_controls__in=ids, requirement__framework_id=case.framework_id)
               .select_related("requirement").prefetch_related("applied_controls").distinct()):
        for c in ra.applied_controls.all():
            reqs.setdefault(c.pk, set()).add(ra.requirement.ref_id or ra.requirement.name)
    for v in Vulnerability.objects.filter(applied_controls__in=ids).prefetch_related("applied_controls").distinct():
        for c in v.applied_controls.all():
            vulns.setdefault(c.pk, set()).add(v.ref_id or v.name)
    out = []
    for n, c in enumerate(records, 1):
        state = _NATIVE.get(c.status, "reported")
        out.append({"key": c.ref_id or f"AC-{n:02d}", "record_id": str(c.pk), "ref_id": c.ref_id or "",
                    "name": c.name, "kind": c.category or "", "claim": _words(c.description)[:600],
                    "native_status": c.status or "", "eta": c.eta.isoformat() if c.eta else None,
                    "implementation": state, "implementation_text": IMPLEMENTATION[state],
                    "document": (c.category or "") in DOCUMENT_KINDS,
                    "owner_teams": sorted(_team_ids(c.owner.all())), "evidences": c.evidences.count(),
                    "risks": sorted(existing.get(c.pk, ())), "planned_for": sorted(planned.get(c.pk, ())),
                    "requirements": sorted(reqs.get(c.pk, ())), "vulnerabilities": sorted(vulns.get(c.pk, ()))})
    return out


def _label(axis: list[dict], index) -> str | None:
    return axis[index]["label"] if isinstance(index, int) and 0 <= index < len(axis) else None


def prior_scenarios(user, case, matrix: dict) -> list[dict]:
    """The organization's existing risk register (platform, read only): its scenarios with their stored ratings,
    which this stage never changes (Q2)."""
    from core.models import RiskAssessment, RiskScenario

    registers = {r["id"]: r for r in hr.existing_registers(user, case)}
    out = []
    for rs in (RiskScenario.objects.filter(risk_assessment_id__in=list(registers))
               .prefetch_related("assets", "threats", "vulnerabilities", "owner", "existing_applied_controls",
                                 "applied_controls").order_by("ref_id", "name")):
        ra = registers[str(rs.risk_assessment_id)]

        def rating(proba, impact):
            lv, im = _label(matrix["likelihood"], proba), _label(matrix["impact"], impact)
            return {"likelihood": lv, "impact": im,
                    "level": hr_level(matrix, lv, im) if lv and im else None} if lv and im else None

        out.append({"key": rs.ref_id or rs.name, "record_id": str(rs.pk), "origin": "register",
                    "register": ra["name"], "name": rs.name, "description": _words(rs.description)[:400],
                    "assets": [{"id": str(a.pk), "name": a.name} for a in rs.assets.all()],
                    "threats": [t.name for t in rs.threats.all()],
                    "weaknesses": [v.ref_id or v.name for v in rs.vulnerabilities.all()],
                    "owner_teams": sorted(_team_ids(rs.owner.all())),
                    "owner_names": [str(o) for o in rs.owner.all()],
                    "controls": [c.ref_id or c.name for c in rs.existing_applied_controls.all()],
                    "planned_controls": [c.ref_id or c.name for c in rs.applied_controls.all()],
                    "stored_inherent": rating(rs.inherent_proba, rs.inherent_impact),
                    "stored_current": rating(rs.current_proba, rs.current_impact),
                    "treatment": rs.treatment or ""})
    return out


def hr_level(matrix: dict, likelihood: str, impact: str) -> str:
    """The matrix cell of a likelihood and an impact label (code, never the model)."""
    p = [x["label"] for x in matrix["likelihood"]].index(likelihood)
    i = [x["label"] for x in matrix["impact"]].index(impact)
    return matrix["grid"][p][i]


def case_scenarios(hb) -> list[dict]:
    """The scenarios of step 15 confirmed as active in the last version (never a dropped one, Q1)."""
    out = []
    for s in (hb.get("scenarios") or {}).get("scenarios", []):
        out.append({"key": s["id"], "origin": "case", "name": s["summary"], "description": s.get("statement", ""),
                    "assets": [{"id": s["asset_id"], "name": s["asset"]}],
                    "threats": [s["threat"]["name"]] if s.get("threat") else [],
                    "threat_key": (s.get("threat") or {}).get("key"),
                    "weaknesses": [s["weakness"]["id"]] if s.get("weakness") else [],
                    "weakness": (s.get("weakness") or {}).get("description", ""),
                    "consequence": s.get("consequence", ""), "owner": s.get("owner"),
                    "owner_name": s.get("owner_name"), "criticality": s.get("criticality"),
                    "controls": [], "planned_controls": [], "stored_inherent": None, "stored_current": None,
                    "requirements": [r.get("ref_id") for r in s.get("requirements") or []]})
    return out


# ------------------------------------------------------------------------------- step 16: inventory

def controls_draft(user, case_id, *, selection=None, restart: bool = False) -> dict:
    """Step 16, first part (code, no AI): the control inventory from the platform records, with the implementation
    status of each record in the handbook's words, and the risk scenarios this stage evaluates (Q1)."""
    case = hc._owned_case(user, case_id)
    hb = hc._hb(case)
    require_s6(case, hb)
    matrix = hr.matrix_view()
    inventory = control_records(user, case)
    teams_of = {c["record_id"]: set(c["owner_teams"]) for c in inventory}
    for c in inventory:
        owner, note = hp.drl_owner(hb, [{"kind": "control", "id": c["record_id"], "name": c["name"]}], teams_of)
        stakeholders = {s["key"]: s for s in hb["raci"]["stakeholders"]}
        c.update(owner=owner, owner_name=(stakeholders.get(owner) or {}).get("person") or owner, owner_note=note)
    prior = prior_scenarios(user, case, matrix)
    draft = {"inventory": inventory, "scenarios": [*prior, *case_scenarios(hb)],
             "scenarios_version": hb["scenarios"]["version"],
             "counts": {"controls": sum(not c["document"] for c in inventory),
                        "documents": sum(c["document"] for c in inventory),
                        "reported": sum(c["implementation"] == "reported" for c in inventory),
                        "planned": sum(c["implementation"] == "planned" for c in inventory),
                        "in_progress": sum(c["implementation"] == "in_progress" for c in inventory)},
             "note": ("Code read the organization's control, policy and procedure records (no AI). A record's status "
                      "is a claim: it is verified against the supplied files before any credit (HB p.16). Policies "
                      "and procedures are listed with their step 9 document inventory; they are not tested here."),
             "progress": {"done": 0, "total": 0, "current": []}, "drafted_at": _now()}
    with transaction.atomic():
        case, hb = hs._locked(user, case_id)
        hb["controls_draft"] = draft
        hc._save_hb(case, hb)
    return draft


# ------------------------------------------------------------------------------- view

def controls_view(user, case, hb) -> dict:
    return {"controls_draft": hb.get("controls_draft"), "controls": hb.get("controls"),
            "previous_controls": len(hb.get("previous_controls", []))}
