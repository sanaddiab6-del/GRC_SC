"""Handbook steps 12-15 (stage S5): risk methodology and risk identification, on the server-side case only.

Everything runs under a mandate and an approved scope (rules R1, R3) and after the confirmed RACI (step 6).
Nothing is written to platform risk records here (decided 2026-12-19): no Threat, Vulnerability, RiskScenario or
RiskAssessment row is created or changed. Each step stores a draft and a confirmed version in the case
(plan.handbook); a confirmation is a new version (EngagementExecution row). The only platform record is the
native ValidationFlow of the methodology approval (step 12). No finding is created in this stage.

Step 12 (HB p.11-12): "If none, develop and obtain approval before relying on formal ratings." Code shows the
platform's loaded risk matrix (the approved ISO 27005 5x5, decision Q6) and the organization's existing risk
registers (HB p.11: "If adequate, reuse them"). The assessment lead writes what the handbook says a methodology
defines that the matrix does not: the assessment period, the review frequency, the treatment options, how
uncertainties and controls are evaluated, and for every risk level the appetite and the acceptance authority.
Appetite and authority have NO default value (decided 2026-12-19): the lead enters them and the sponsor approves
them with the methodology. The request is a native ValidationFlow to the sponsor named in the case's RACI (Q1),
handled like the mandate and the scope (accept / request changes / reject / revoke; every change a FlowEvent).
"""
from __future__ import annotations

from datetime import date

from django.db import transaction
from django.utils import timezone

from . import handbook_case as hc
from . import handbook_current as hcur
from . import handbook_plan as hp
from . import handbook_scope as hs
from .models import EngagementExecution

METHOD_STAGE = hc.FLOW_KINDS["methodology"]
# HB p.19 (step 18): the four treatment strategies, the options a methodology defines (HB p.11).
TREATMENT_OPTIONS = (("mitigate", "Mitigate (reduce)"), ("transfer", "Transfer / share"), ("avoid", "Avoid"),
                     ("accept", "Accept (by an authorized owner only)"))
# HB p.17-18 and B5 (p.53): the handbook's own rule for controls of unknown effectiveness (an editable default).
UNCERTAINTY_DEFAULT = ("Controls are credited only when their effectiveness is verified (step 16). A control with "
                       "unknown effectiveness is not credited as though verified, and the current rating stays "
                       "provisional until it is verified (HB p.17-18).")
OBLIGATIONS_LINE = "Risk acceptance cannot override mandatory legal and regulatory obligations (HB p.12)."
MAX_TEXT = 600


def _now() -> str:
    return timezone.now().isoformat()


def _words(text) -> str:
    return " ".join(str(text or "").split())


def require_s5(case, hb) -> None:
    """Steps 12-15 follow the approved scope (step 5) and the confirmed RACI (step 6), like steps 8-11."""
    hcur._require_s4(case, hb)


# ------------------------------------------------------------------------------- step 12: methodology

def matrix_view() -> dict:
    """The platform's approved matrix (decision Q6), as loaded; never a hard-coded one."""
    from . import risk_rating as rr

    try:
        m = rr.selected_matrix()
    except rr.MatrixUnavailable as exc:
        raise hc.CaseError("The approved risk matrix is not loaded in the platform.", http_status=409,
                           code="matrix_unavailable") from exc

    def axis(name):
        return [{"label": str(x["name"]), "description": _words(x.get("description"))} for x in m[name]]

    risk = axis("risk")
    grid = [[risk[cell]["label"] for cell in row] for row in m["grid"]]
    return {"urn": m["urn"], "name": m["name"], "likelihood": axis("probability"), "impact": axis("impact"),
            "levels": risk, "grid": grid, "sha256": hs._digest({k: m[k] for k in ("probability", "impact", "risk",
                                                                                   "grid")})}


def existing_registers(user, case) -> list[dict]:
    """The organization's risk registers recorded in the platform (read under the mandate, R1)."""
    from core.models import RiskAssessment

    readable = hcur._readable(user, RiskAssessment)
    out = []
    for ra in (RiskAssessment.objects.filter(folder_id=case.folder_id).select_related("risk_matrix")
               .order_by("name")):
        if str(ra.pk) not in readable:
            continue
        out.append({"id": str(ra.pk), "ref_id": ra.ref_id or "", "name": ra.name, "version": ra.version or "",
                    "state": ra.status or "", "description": _words(ra.description)[:300],
                    "matrix": ra.risk_matrix.name if ra.risk_matrix_id else None,
                    "matrix_urn": (ra.risk_matrix.urn or None) if ra.risk_matrix_id else None,
                    "scenarios": ra.risk_scenarios.count()})
    return out


def methodology_draft(user, case_id) -> dict:
    """Code proposal (no model call): the loaded matrix, the existing registers and the fields the lead writes.
    The assessment period is taken from the approved scope; appetite and authority are left empty."""
    case = hc._owned_case(user, case_id)
    hb = hc._hb(case)
    require_s5(case, hb)
    matrix = matrix_view()
    scope = hs.scope_state(case)
    registers = existing_registers(user, case)
    same = [r for r in registers if r["matrix_urn"] == matrix["urn"]]
    draft = {"matrix": matrix, "registers": registers,
             "reuse_note": (f"{len(same)} existing register(s) of the organization use this matrix: reuse it if "
                            "adequate (HB p.11)." if same else
                            "No existing register of the organization uses this matrix."),
             "fields": {"period_from": scope.get("evidence_from"), "period_to": scope.get("evidence_to"),
                        "review_frequency": "", "treatment_options": [k for k, _l in TREATMENT_OPTIONS],
                        "uncertainty_rule": UNCERTAINTY_DEFAULT, "impact_criteria": "", "reuse": "",
                        "levels": [{"level": lv["label"], "appetite": "", "authority": ""}
                                   for lv in matrix["levels"]]},
             "treatment_choices": [{"key": k, "label": label} for k, label in TREATMENT_OPTIONS],
             "sponsor": next((s for s in hb["raci"]["stakeholders"] if s["kind"] == "sponsor"), None),
             "note": "Appetite and acceptance authority have no default: write them for this organization; the "
                     "sponsor approves them with the methodology (HB p.11-12).",
             "drafted_at": _now()}
    with transaction.atomic():
        case, hb = hs._locked(user, case_id)
        hb["methodology_draft"] = draft
        hc._save_hb(case, hb)
    return draft


def clean_methodology(fields: dict, matrix: dict, scope: dict) -> dict:
    if not isinstance(fields, dict):
        raise hc.CaseError("The methodology fields are not readable.", code="methodology_fields")
    start = hp._date(fields.get("period_from"), "Assessment period start")
    end = hp._date(fields.get("period_to"), "Assessment period end")
    if start >= end:
        raise hc.CaseError("The assessment period must start before it ends.", code="period")
    reference = scope.get("reference_date")
    if reference and end > date.fromisoformat(reference):
        raise hc.CaseError(f"The assessment period may not end after the reference date {reference}.",
                           code="period")
    options = fields.get("treatment_options")
    keys = [k for k, _l in TREATMENT_OPTIONS]
    if not isinstance(options, list) or not options or any(o not in keys for o in options):
        raise hc.CaseError("Choose the treatment options (mitigate, transfer, avoid, accept).",
                           code="treatment_options")
    levels = fields.get("levels")
    labels = [lv["label"] for lv in matrix["levels"]]
    if not isinstance(levels, list):
        raise hc.CaseError("Write the appetite and the acceptance authority of every risk level.", code="levels")
    by_level = {str((row or {}).get("level")): row for row in levels if isinstance(row, dict)}
    clean_levels = []
    for label in labels:
        row = by_level.get(label) or {}
        clean_levels.append({"level": label,
                             "appetite": hp._short(row.get("appetite"), f"Appetite of {label}", 3, MAX_TEXT),
                             "authority": hp._short(row.get("authority"), f"Acceptance authority of {label}", 3,
                                                    MAX_TEXT)})
    optional = {}
    for name, label in (("impact_criteria", "Impact criteria"), ("reuse", "Reuse of the existing methodology")):
        text = _words(fields.get(name))[:MAX_TEXT]
        optional[name] = hp._short(text, label, 10, MAX_TEXT) if text else ""
    return {"period_from": start.isoformat(), "period_to": end.isoformat(),
            "review_frequency": hp._short(fields.get("review_frequency"), "Review frequency", 5, 200),
            "treatment_options": [k for k in keys if k in options],
            "uncertainty_rule": hp._short(fields.get("uncertainty_rule"), "Uncertainties and controls", 20, MAX_TEXT),
            "levels": clean_levels, **optional}


def methodology_text(hb, fields: dict, matrix: dict, *, approver, case_id) -> str:
    options = dict(TREATMENT_OPTIONS)
    lines = [f"Risk assessment methodology request (SICO case {case_id}; handbook step 12)",
             f"Organization: {hb['inputs']['organization']['name']}",
             f"Approved objective: {hb['objective']['text']}",
             f"Scope: {hb['scope']['ref_id']} · RACI v{hb['raci']['version']}",
             f"Approver (the sponsor named in the RACI): {hc._person(approver)}",
             f"Risk matrix: {matrix['name']} ({matrix['urn']}; definition SHA-256 {matrix['sha256'][:16]})",
             "Likelihood: " + "; ".join(f"{x['label']} ({x['description']})" for x in matrix["likelihood"]),
             "Impact: " + "; ".join(f"{x['label']} ({x['description']})" for x in matrix["impact"]),
             "Risk level = the matrix cell of likelihood and impact.",
             f"Assessment period: {fields['period_from']} to {fields['period_to']}",
             f"Review frequency: {fields['review_frequency']}",
             "Treatment options: " + "; ".join(options[k] for k in fields["treatment_options"]),
             f"Uncertainties and controls: {fields['uncertainty_rule']}"]
    if fields.get("impact_criteria"):
        lines.append(f"Impact criteria: {fields['impact_criteria']}")
    if fields.get("reuse"):
        lines.append(f"Reuse of the existing methodology: {fields['reuse']}")
    lines.append("Risk appetite and acceptance authority by level:")
    lines += [f"- {row['level']}: appetite: {row['appetite']}; acceptance authority: {row['authority']}"
              for row in fields["levels"]]
    lines.append(OBLIGATIONS_LINE)
    return "\n".join(lines)


def submit_methodology(user, case_id, *, fields: dict, notes: str = "") -> dict:
    """The methodology request: a native ValidationFlow to the RACI's sponsor (Q1), or the resubmission of the
    flow the sponsor sent back for changes. Same rules as the mandate and the scope."""
    from core.models import FlowEvent, ValidationFlow
    from iam.models import User

    matrix = matrix_view()
    with transaction.atomic():
        case, hb = hs._locked(user, case_id)
        require_s5(case, hb)
        scope = hs.scope_state(case)
        clean = clean_methodology(fields, matrix, scope)
        sponsor_id = hp.raci_sponsor_id(hb)
        approver = User.objects.filter(pk=sponsor_id, is_active=True).first() if sponsor_id else None
        if approver is None or approver.pk == user.pk:
            raise hc.CaseError("The sponsor named in the RACI approves the methodology; that account is not "
                               "available.", http_status=409, code="approver")
        current = hb.get("methodology")
        flow = ValidationFlow.objects.filter(pk=current["flow_id"]).first() if current else None
        if flow is not None:
            hc.refresh_expiry(flow, current)
            if flow.status in ("submitted", "accepted"):
                raise hc.CaseError(f"The methodology request {flow.ref_id} is already {flow.status}.",
                                   http_status=409, code="methodology_open")
        text = methodology_text(hb, clean, matrix, approver=approver, case_id=case.pk)
        digest = hc.sha256(text)
        valid_until = date.fromisoformat(hb["mandate"]["valid_until"])  # never outlives the mandate
        domain = hc.readable_domain(user, case.folder_id)
        if flow is not None and flow.status == "change_requested" and flow.approver_id == approver.pk:
            flow.request_notes = text
            flow.validation_deadline = valid_until
            flow.status = ValidationFlow.Status.SUBMITTED
            flow.save()
            event_notes = "Methodology resubmitted after a change request."
        else:
            if flow is not None:
                if flow.status in hc.OPEN_STATUSES:
                    flow.status = ValidationFlow.Status.DROPPED
                    flow.save()
                    FlowEvent.objects.create(validation_flow=flow, event_type=flow.status, event_actor=user,
                                             event_notes="Replaced by a new methodology request.", folder=flow.folder)
                hb["previous_methodologies"] = [*hb.get("previous_methodologies", []), current]
            flow = ValidationFlow.objects.create(folder=domain, requester=user, approver=approver,
                                                 status=ValidationFlow.Status.SUBMITTED, request_notes=text,
                                                 validation_deadline=valid_until)
            event_notes = "Methodology request submitted from the SICO case."
        if notes.strip():
            event_notes += f" {notes.strip()}"
        FlowEvent.objects.create(validation_flow=flow, event_type=flow.status, event_actor=user,
                                 event_notes=event_notes, folder=flow.folder)
        EngagementExecution.objects.update_or_create(
            engagement=case, stage=METHOD_STAGE, batch_key=flow.ref_id,
            defaults=dict(status=EngagementExecution.Status.PREPARED, prepared_digest=digest,
                          prepared_result={"flow_id": str(flow.pk), "fields": clean}, committed_digest="",
                          committed_result={}, approved_by_id=""))
        hb["methodology"] = {"flow_id": str(flow.pk), "ref_id": flow.ref_id, "requester_id": str(user.pk),
                             "approver_id": str(approver.pk), "fields": clean, "matrix": matrix,
                             "valid_from": timezone.localdate().isoformat(), "valid_until": valid_until.isoformat(),
                             "sha256": digest, "raci_sha256": hb["raci"]["sha256"], "submitted_at": _now()}
        hc._save_hb(case, hb)
    return hb["methodology"]


def methodology_state(case) -> dict:
    """{"in_force": bool, "reason": str}: ratings rely on the methodology only once it is in force (HB p.11)."""
    from core.models import ValidationFlow

    hb = hc._hb(case)
    record = hb.get("methodology")
    scope = hs.scope_state(case)
    if not scope["in_force"]:
        return {"in_force": False, "reason": "The scope is not in force: " + scope["reason"]}
    if not record:
        return {"in_force": False, "reason": "No methodology has been submitted for approval yet (step 12)."}
    flow = ValidationFlow.objects.filter(pk=record["flow_id"]).first()
    if flow is None:
        return {"in_force": False, "reason": "The methodology approval record no longer exists."}
    hc.refresh_expiry(flow, record)
    if flow.status != "accepted":
        return {"in_force": False, "flow_status": flow.status, "reason": f"The methodology {flow.ref_id} is {flow.status}."}
    if str(flow.approver_id) != record["approver_id"] or record["approver_id"] != str(hp.raci_sponsor_id(hb)):
        return {"in_force": False, "flow_status": flow.status,
                "reason": "The methodology's approver is not the sponsor named in the RACI."}
    if str(flow.requester_id) != record["requester_id"] or flow.approver_id == flow.requester_id:
        return {"in_force": False, "flow_status": flow.status, "reason": "The methodology's requester was changed."}
    if hc.sha256(flow.request_notes or "") != record["sha256"]:
        return {"in_force": False, "flow_status": flow.status,
                "reason": "The methodology text changed after it was submitted."}
    if (hb.get("raci") or {}).get("sha256") != record["raci_sha256"]:
        return {"in_force": False, "flow_status": flow.status,
                "reason": "The RACI changed after the methodology was submitted: submit it again."}
    accepted = flow.events.filter(event_type="accepted").order_by("-created_at").first()
    if accepted is None or accepted.event_actor_id != flow.approver_id:
        return {"in_force": False, "flow_status": flow.status, "reason": "No acceptance by the approver is recorded."}
    return {"in_force": True, "flow_status": flow.status, "reason": f"Methodology {flow.ref_id} approved.",
            "ref_id": flow.ref_id, "accepted_at": accepted.created_at.isoformat()}


# ------------------------------------------------------------------------------- view

def risk_view(user, case, hb) -> dict:
    from core.models import ValidationFlow

    record = hb.get("methodology")
    flow = ValidationFlow.objects.select_related("approver", "requester").filter(
        pk=record["flow_id"]).first() if record else None
    state = methodology_state(case)
    return {"methodology": ({**hc.mandate_view(flow, record), "matrix": record.get("matrix")} if flow else None),
            "methodology_draft": hb.get("methodology_draft"), "methodology_in_force": state["in_force"],
            "methodology_reason": state["reason"],
            "previous_methodologies": len(hb.get("previous_methodologies", []))}
