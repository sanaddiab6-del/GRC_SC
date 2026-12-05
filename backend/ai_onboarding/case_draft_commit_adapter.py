"""SICO case drafts -> native records through the EXISTING engagement writers.

Not a writer. Maps the accepted case-plan drafts (quality_sico_drafts_v5 `draft` dicts)
onto the payloads of the existing reviewed commit services and runs them through the
existing engagement coordinator: dry-run receipt -> server-recorded approval of the
exact digest (engagement_approval_views) -> commit. The commit flags stay as configured
(off on the platform); nothing here turns them on.

Rules:
 * no new content: every text sent is the accepted draft's own text (labels and the
   provenance line only); ratings, priority and confidence are not invented;
 * a draft is committed only if it was accepted and every draft it links to is
   committable; otherwise it is skipped and reported;
 * safe states only: controls to_do, evidence draft, findings identified; a risk carries only
   an A6 proposed rating that passes the risk_rating gates again here (else it stays unrated);
 * native ids are resolved from the committed receipts of the earlier stages, so a later
   stage can only link to records this case actually created;
 * the payload is rebuilt deterministically at commit time: if a draft or an upstream
   record changed after approval, the digest differs and the coordinator refuses.

Scope (2026-12-03): A4 assets, A5+A6 risk scenarios, A7 applied controls, A9+A11
evidence requests and findings, A12 remediation. Other activities are reported as out
of scope.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Iterable

from . import risk_rating
from .engagement_rules import STAGES_BY_NAME, reviewed_payload_digest
from .engagement_service import authorized_engagement, execute_stage
from .models import EngagementExecution

BATCH_KEY = "sico-case-drafts-v1"

# Commit order: a stage links only to records committed by an earlier stage.
STAGE_ORDER = ("assets", "applied_controls", "risk_scenarios", "evidence_findings", "remediation")
STAGE_ACTIVITIES = {
    "assets": (4,),
    "applied_controls": (7,),
    "risk_scenarios": (5, 6),
    "evidence_findings": (9, 11),
    "remediation": (12,),
}
IN_SCOPE = frozenset(a for acts in STAGE_ACTIVITIES.values() for a in acts)
OUT_OF_SCOPE_REASON = "activity_out_of_scope"

# The quality contract's fixed title prefixes (quality_sico_drafts_v5.CONTRACTS); the name
# of a native record is the title without its activity label.
TITLE_PREFIXES = {
    4: "Asset:", 5: "Threat hypothesis:", 6: "Risk scenario:", 7: "Applied control:",
    9: "Evidence request:", 11: "Potential finding:", 12: "Remediation task:",
}


# ------------------------------------------------------------------------------- drafts

def activity_of(ref: str) -> int:
    return int(ref[6:8])


def attributes(draft: dict) -> dict[str, str]:
    return {a["field"]: a["proposed_value"] for a in draft.get("proposed_attributes") or []}


def native_name(draft: dict) -> str:
    title = draft["title"].strip()
    prefix = TITLE_PREFIXES.get(activity_of(draft["draft_reference"]))
    if prefix and title.lower().startswith(prefix.lower()):
        title = title[len(prefix):].strip()
    return title[:200]


def _canonical_hash(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def plan_case(drafts: Iterable[dict]) -> dict[str, Any]:
    """Which accepted drafts can be committed, and why every other draft is skipped.

    `drafts` items: the generator's `draft` dict plus `accepted` (bool) and, for rejected
    drafts, `rejection_reason`.
    """
    by_ref = {d["draft_reference"]: d for d in drafts}
    status: dict[str, str] = {}

    def resolve(ref: str, trail: tuple = ()) -> str:
        if ref in status:
            return status[ref]
        if ref in trail or ref not in by_ref:
            return "parent_missing"
        draft = by_ref[ref]
        if activity_of(ref) not in IN_SCOPE:
            result = OUT_OF_SCOPE_REASON
        elif not draft.get("accepted"):
            result = "not_accepted" + (f":{draft['rejection_reason']}" if draft.get("rejection_reason") else "")
        else:
            result = "ok"
            for parent in draft.get("related_draft_references") or []:
                parent_state = resolve(parent, trail + (ref,))
                # An out-of-scope parent (for example a requirement review) is context, not a gate.
                if parent_state not in ("ok", OUT_OF_SCOPE_REASON):
                    result = f"parent_not_committable:{parent}"
                    break
        status[ref] = result
        return result

    for ref in by_ref:
        resolve(ref)
    committable = {ref for ref, state in status.items() if state == "ok"}
    # A threat hypothesis is saved only as part of an accepted risk scenario built on it.
    for ref in sorted(committable):
        if activity_of(ref) == 5 and not any(
                activity_of(r) == 6 and ref in (by_ref[r].get("related_draft_references") or [])
                for r in committable):
            status[ref] = "no_committable_risk_scenario"
    committable = {ref for ref, state in status.items() if state == "ok"}
    skipped = [{"draft_reference": ref, "reason": state} for ref, state in sorted(status.items()) if state != "ok"]
    return {"committable": committable, "skipped": skipped, "by_ref": by_ref}


def _chain_asset(ref: str, by_ref: dict) -> str | None:
    """The A4 asset draft a draft is built on (walking its links upwards)."""
    seen = set()
    todo = [ref]
    while todo:
        current = todo.pop(0)
        if current in seen or current not in by_ref:
            continue
        seen.add(current)
        if activity_of(current) == 4:
            return current
        todo.extend(by_ref[current].get("related_draft_references") or [])
    return None


def _children(ref: str, activity: int, plan: dict) -> list[str]:
    return sorted(r for r in plan["committable"]
                  if activity_of(r) == activity and ref in (plan["by_ref"][r].get("related_draft_references") or []))


# ------------------------------------------------------------------------------- receipts

def _receipts(engagement, stage: str) -> list:
    """Every committed round of a stage, oldest first. The first round uses BATCH_KEY; drafts
    accepted after it are saved in later rounds (BATCH_KEY-<hash of their references>)."""
    return list(EngagementExecution.objects.filter(engagement=engagement, stage=stage,
                                                   batch_key__startswith=BATCH_KEY,
                                                   status=EngagementExecution.Status.COMMITTED)
                .order_by("created_at", "batch_key"))


def _receipt(engagement, stage: str):
    rounds = _receipts(engagement, stage)
    return rounds[0] if rounds else None


def batch_key_for(engagement, stage: str, refs: Iterable[str]) -> str:
    """The first round keeps BATCH_KEY (existing receipts stay valid); a later round is named by
    the drafts it saves, so the same new drafts always map to the same round (retry = replay)."""
    if not _receipts(engagement, stage):
        return BATCH_KEY
    return f"{BATCH_KEY}-{hashlib.sha256(','.join(sorted(refs)).encode()).hexdigest()[:12]}"


def _native_ids(value: Any, found: dict[str, str] | None = None) -> dict[str, str]:
    """source_temporary_id -> native id, from any committed service result."""
    found = {} if found is None else found
    if isinstance(value, dict):
        temporary_id = value.get("source_temporary_id")
        native = value.get("asset_id") or value.get("applied_control_id") or value.get("record_id")
        if temporary_id and native and value.get("action") in ("create", "reuse", None):
            found.setdefault(str(temporary_id), str(native))
        for item in value.values():
            _native_ids(item, found)
    elif isinstance(value, list):
        for item in value:
            _native_ids(item, found)
    return found


def committed_records(engagement) -> dict[str, str]:
    """draft_reference -> native id for everything this case committed."""
    found: dict[str, str] = {}
    for stage in STAGE_ORDER:
        for receipt in _receipts(engagement, stage):
            _native_ids(receipt.committed_result, found)
    return found


def _commit_hash(engagement, stage: str) -> str:
    rounds = _receipts(engagement, stage)
    if len(rounds) <= 1:  # unchanged for a single round
        return "sha256:" + (rounds[0].committed_digest if rounds else hashlib.sha256(b"").hexdigest())
    return "sha256:" + hashlib.sha256("|".join(r.committed_digest or "" for r in rounds).encode()).hexdigest()


def _provenance(engagement, ref: str) -> str:
    return (f"SICO case {engagement.pk}, draft {ref}: AI draft approved for saving by a reviewer; "
            "not verified by evidence.")


def _labelled(draft: dict, labels: dict[str, str]) -> str:
    values = attributes(draft)
    return "\n".join(f"{label}: {values[key]}" for key, label in labels.items() if values.get(key))


def _join(*parts: str) -> str:
    return "\n\n".join(p for p in parts if p)


# ------------------------------------------------------------------------------- payloads

def _case_setup_reference(engagement, perimeter_id=None) -> dict:
    return {"folder_id": str(engagement.folder_id),
            "perimeter_id": str(perimeter_id) if perimeter_id else None,
            "compliance_assessment_id": str(engagement.compliance_assessment_id) if engagement.compliance_assessment_id else None,
            "risk_assessment_id": str(engagement.risk_assessment_id) if engagement.risk_assessment_id else None,
            "selected_framework_id": str(engagement.framework_id) if engagement.framework_id else None}


def case_ref_id(engagement, ref: str) -> str:
    return f"SICO-{engagement.pk.hex[:8]}-{ref}"


def _assets_payload(engagement, plan, drafts):
    decisions = []
    for ref in drafts:
        draft = plan["by_ref"][ref]
        decisions.append({
            "temporary_id": ref, "action": "create", "human_approved": True,
            "approved_fields": {
                "name": native_name(draft), "description": draft["content"], "ref_id": case_ref_id(engagement, ref),
                "observation": _join(_labelled(draft, {"asset_type": "Asset type (draft)",
                                                       "business_purpose": "Business purpose",
                                                       "owner_role": "Owner role (proposed)",
                                                       "information_classification": "Information classification (proposed)"}),
                                     _provenance(engagement, ref))},
            "original_suggestion_summary": {"proposed_name": native_name(draft),
                                            "proposed_description": draft["content"], "ambiguity_flags": []},
            "reviewer_notes": None, "ambiguity_resolution": None, "duplicate_resolution": None})
    return {"approved_by_user": True, "idempotency_key": f"{engagement.pk}:{batch_key_for(engagement, 'assets', drafts)}:assets",
            "source_step1_draft_hash": _canonical_hash(sorted(plan["committable"])),
            "source_asset_draft_hash": _canonical_hash([plan["by_ref"][r] for r in drafts]),
            "case_setup_reference": _case_setup_reference(engagement),
            "asset_decisions": decisions}


def _asset_of(engagement, ref, plan, native) -> Any:
    from core.models import Asset

    asset_ref = _chain_asset(ref, plan["by_ref"])
    asset_id = native.get(asset_ref) if asset_ref else None
    return Asset.objects.filter(pk=asset_id, folder_id=engagement.folder_id).first() if asset_id else None


def _applied_controls_payload(engagement, plan, drafts, native):
    assets, decisions = {}, []
    for ref in drafts:
        draft = plan["by_ref"][ref]
        asset = _asset_of(engagement, ref, plan, native)
        linked = [str(asset.id)] if asset else []
        if asset:
            assets[str(asset.id)] = asset
        decisions.append({
            "temporary_id": ref, "selected": True, "action": "create", "human_approved": True,
            "approved_fields": {
                "name": native_name(draft),
                "description": _join(draft["content"],
                                     _labelled(draft, {"control_objective": "Control objective",
                                                       "implementation_steps": "Implementation steps",
                                                       "test_method": "Test method"}),
                                     _provenance(engagement, ref)),
                "ref_id": case_ref_id(engagement, ref), "category": None, "status": "to_do",
                "linked_asset_ids": linked},
            "selected_existing_applied_control_id": None,
            "original_suggestion_summary": {
                "proposed_name": native_name(draft), "proposed_description": draft["content"],
                "proposed_status": "to_do", "linked_asset_ids": linked,
                "linked_asset_temporary_ids": [f"asset-{a}" for a in linked], "related_weaknesses": [],
                "ambiguity_flags": []},
            "reviewer_notes": None, "ambiguity_resolution": None, "duplicate_resolution": None})
    return {"approved_by_user": True, "idempotency_key": f"{engagement.pk}:{batch_key_for(engagement, 'applied_controls', drafts)}:applied_controls",
            "source_step1_draft_hash": _canonical_hash(sorted(plan["committable"])),
            "source_asset_commit_hash": _commit_hash(engagement, "assets"),
            "source_applied_control_draft_hash": _canonical_hash([plan["by_ref"][r] for r in drafts]),
            "case_setup_reference": _case_setup_reference(engagement),
            "asset_references": [{"asset_id": str(a.id), "name": a.name, "ref_id": a.ref_id, "asset_class": None,
                                  "type": a.type, "source_temporary_id": f"asset-{a.id}"}
                                 for a in sorted(assets.values(), key=lambda a: str(a.id))],
            "applied_control_decisions": decisions}


def _assessment_matrix(engagement) -> dict | None:
    """The engagement's risk matrix when it is the selected methodology, else None (unrated)."""
    from core.models import RiskAssessment

    assessment = (RiskAssessment.objects.select_related("risk_matrix").filter(pk=engagement.risk_assessment_id).first()
                  if engagement.risk_assessment_id else None)
    matrix = assessment.risk_matrix if assessment else None
    if matrix is None or (matrix.urn or "").lower() != risk_rating.MATRIX_URN:
        return None
    definition = matrix.parse_json()
    return {"urn": risk_rating.MATRIX_URN, "name": matrix.name,
            **{k: definition[k] for k in ("probability", "impact", "risk", "grid") if k in definition}}


def _as_raw(rating: dict) -> dict:
    """A draft's cleaned proposal back in the model's shape, to run the same gates again."""
    raw = {"proposed_treatment": risk_rating.NOT_RATED}
    inherent = rating.get("inherent") if isinstance(rating, dict) else None
    for name in ("likelihood", "impact"):
        x = rating.get(name) if isinstance(rating, dict) else None  # each field, even if the other failed
        if not isinstance(x, dict) and isinstance(inherent, dict):
            x = inherent.get(name)
        x = x if isinstance(x, dict) else {}
        raw[name] = x.get("label", risk_rating.NOT_RATED)
        raw[f"{name}_objective_quote"], raw[f"{name}_reason"] = x.get("quote", ""), x.get("reason", "")
    treatment = rating.get("treatment") if isinstance(rating, dict) else None
    if isinstance(treatment, dict):
        raw["proposed_treatment"], raw["treatment_reason"] = treatment.get("strategy"), treatment.get("reason", "")
    target = rating.get("target") if isinstance(rating, dict) else None
    for name in ("likelihood", "impact"):
        x = target.get(name) if isinstance(target, dict) else None
        raw[f"target_{name}"] = x.get("label", risk_rating.NOT_RATED) if isinstance(x, dict) else risk_rating.NOT_RATED
    return raw


def proposed_rating_payload(engagement, risk: dict, by_ref: dict | None = None) -> dict | None:
    """The writer's proposed_rating for an A6 draft, re-gated on the case objective, the
    assessment's own matrix and the A4 asset draft it is built on. None when nothing is rated."""
    if not isinstance(risk.get("proposed_rating"), dict):
        return None
    matrix = _assessment_matrix(engagement)
    if matrix is None:
        return None
    by_ref = by_ref or {}
    asset_ref = _chain_asset(risk["draft_reference"], by_ref) if risk.get("draft_reference") in by_ref else None
    rating = risk_rating.validate_proposed_rating(_as_raw(risk["proposed_rating"]),
                                                  objective=engagement.objective or "", matrix=matrix,
                                                  asset=risk_rating.asset_profile(by_ref.get(asset_ref)))
    if not risk_rating.is_rated(rating) and rating["treatment"] == risk_rating.NOT_RATED:
        return None

    def label(part, name):
        return part[name]["label"] if isinstance(part, dict) else risk_rating.NOT_RATED

    treatment = rating["treatment"]
    return {"matrix_urn": matrix["urn"],
            "inherent_likelihood": label(rating["inherent"], "likelihood"),
            "inherent_impact": label(rating["inherent"], "impact"),
            "target_likelihood": label(rating["target"], "likelihood"),
            "target_impact": label(rating["target"], "impact"),
            "proposed_treatment": treatment["strategy"] if isinstance(treatment, dict) else risk_rating.NOT_RATED,
            "rationale": risk_rating.rationale_text(rating)}


def _risk_scenarios_payload(engagement, plan, drafts, native):
    from core.models import AppliedControl

    decisions = []
    for ref in drafts:  # A6 risk scenarios; each carries its A5 threat hypothesis
        risk = plan["by_ref"][ref]
        threat_ref = next((r for r in risk.get("related_draft_references") or [] if activity_of(r) == 5), None)
        threat = plan["by_ref"].get(threat_ref) if threat_ref in plan["committable"] else None
        asset = _asset_of(engagement, ref, plan, native)
        control_refs = _children(ref, 7, plan)
        control = (AppliedControl.objects.filter(pk=native.get(control_refs[0]), folder_id=engagement.folder_id).first()
                   if control_refs and native.get(control_refs[0]) else None)
        risk_attrs, threat_attrs = attributes(risk), attributes(threat or {})
        decisions.append({"temporary_id": ref, "selected": True, "decision": "create", "existing_record_reference": "",
                          "payload": {
                              "temporary_id": ref, "title": native_name(risk),
                              "description": _join(risk["content"],
                                                   _labelled(risk, {"threat_event": "Threat event"}),
                                                   _labelled(threat or {}, {"threat_source": "Threat source",
                                                                            "impact_if_realized": "Impact if realized"}),
                                                   _provenance(engagement, ref) +
                                                   (f" Threat hypothesis: draft {threat_ref}." if threat else "")),
                              "asset_reference": asset.ref_id if asset else "",
                              "asset_title": asset.name if asset else "",
                              "linked_applied_control_reference": control.ref_id if control else "",
                              "linked_applied_control_title": control.name if control else "",
                              "threat": native_name(threat) if threat else "",
                              "vulnerability": threat_attrs.get("weakness_hypothesis", "") if threat else "",
                              "impact_description": risk_attrs.get("business_impact", ""),
                              "likelihood": "not_rated", "impact": "not_rated", "risk_level": "not_rated",
                              "recommended_next_steps": ([f"Proposed treatment (draft): {risk_attrs['treatment_option']}"]
                                                         if risk_attrs.get("treatment_option") else []),
                              "confidence": None, "review_status": "pending_review",
                              "closing_note": "No risk acceptance or closure was performed.",
                              **({"proposed_rating": rated} if (rated := proposed_rating_payload(engagement, risk, plan["by_ref"]))
                                 else {})}})
    return {"approved": True, "folder_reference": str(engagement.folder_id),
            "assessment_reference": str(engagement.risk_assessment_id), "decisions": decisions}


def _evidence_findings_payload(engagement, plan, drafts, native):
    from core.models import AppliedControl, Asset

    evidence, findings, controls, assets = [], [], {}, {}
    for ref in drafts:
        draft = plan["by_ref"][ref]
        control_ids = [native[r] for r in draft.get("related_draft_references") or []
                       if activity_of(r) == 7 and r in native]
        for control in AppliedControl.objects.filter(pk__in=control_ids, folder_id=engagement.folder_id):
            controls[str(control.id)] = control
        if activity_of(ref) == 9:
            asset = _asset_of(engagement, ref, plan, native)
            if asset:
                assets[str(asset.id)] = asset
            evidence.append({
                "temporary_id": ref, "kind": "evidence_request", "selected": True, "action": "create",
                "human_approved": True,
                "approved_fields": {"name": native_name(draft), "description": _join(
                    draft["content"],
                    _labelled(draft, {"artifact_to_collect": "Artifact to collect", "request_purpose": "Purpose",
                                      "request_scope": "Scope", "request_owner_role": "Owner role (proposed)",
                                      "collection_period": "Collection period",
                                      "acceptance_criteria": "Acceptance criteria"}),
                    _provenance(engagement, ref))},
                "original_suggestion_summary": {"title": native_name(draft), "review_status": "pending_review",
                                                "linked_asset_ids": [str(asset.id)] if asset else [],
                                                "linked_applied_control_ids": control_ids}})
        else:
            findings.append({
                "temporary_id": ref, "kind": "preliminary_finding", "selected": True, "action": "create",
                "human_approved": True,
                "approved_fields": {"name": native_name(draft), "description": _join(
                    draft["content"],
                    _labelled(draft, {"observed_condition_pending": "Observed condition (pending)",
                                      "evaluation_criterion": "Evaluation criterion",
                                      "potential_impact": "Potential impact"}),
                    _provenance(engagement, ref))},
                "original_suggestion_summary": {"title": native_name(draft), "review_status": "pending_review",
                                                "rationale": _labelled(draft, {"substantiation_needed": "Substantiation needed"}),
                                                "linked_applied_control_ids": control_ids}})
    return {"approved_by_user": True, "idempotency_key": f"{engagement.pk}:{batch_key_for(engagement, 'evidence_findings', drafts)}:evidence_findings",
            "source_step1_draft_hash": _canonical_hash(sorted(plan["committable"])),
            "source_asset_commit_hash": _commit_hash(engagement, "assets"),
            "source_applied_control_commit_hash": _commit_hash(engagement, "applied_controls"),
            "source_evidence_finding_draft_hash": _canonical_hash([plan["by_ref"][r] for r in drafts]),
            "case_setup_reference": {"folder_id": str(engagement.folder_id)},
            "asset_references": [{"asset_id": str(a.id), "name": a.name, "ref_id": a.ref_id}
                                 for a in sorted(assets.values(), key=lambda a: str(a.id))],
            "applied_control_references": [{"applied_control_id": str(c.id), "name": c.name, "ref_id": c.ref_id,
                                            "category": c.category, "status": c.status}
                                           for c in sorted(controls.values(), key=lambda c: str(c.id))],
            "evidence_request_decisions": evidence, "audit_question_decisions": [],
            "preliminary_finding_decisions": findings}


def _remediation_payload(engagement, plan, drafts, native):
    from core.models import Finding

    decisions = []
    for ref in drafts:
        draft = plan["by_ref"][ref]
        values = attributes(draft)
        finding_ref = next((r for r in draft.get("related_draft_references") or [] if activity_of(r) == 11), None)
        finding = (Finding.objects.filter(pk=native.get(finding_ref), folder_id=engagement.folder_id).first()
                   if finding_ref and native.get(finding_ref) else None)
        decisions.append({"temporary_id": ref, "selected": True, "decision": "create", "existing_record_reference": "",
                          "payload": {
                              "temporary_id": ref, "title": native_name(draft),
                              "description": _join(draft["content"],
                                                   _labelled(draft, {"corrective_steps": "Corrective steps"}),
                                                   _provenance(engagement, ref)),
                              "linked_finding_reference": finding.name if finding else "",
                              "linked_finding_title": finding.name if finding else "",
                              "linked_asset_reference": "", "linked_asset_title": "",
                              "linked_control_reference": "", "linked_control_title": "",
                              "priority": "not_set", "suggested_owner": values.get("owner_role", ""),
                              "target_timeline": "", "success_criteria": [],
                              "required_follow_up_evidence": ([values["completion_evidence"]]
                                                              if values.get("completion_evidence") else []),
                              "rationale": "", "confidence": None, "review_status": "pending_review"}})
    return {"approved": True, "folder_reference": str(engagement.folder_id), "decisions": decisions}


BUILDERS = {
    "assets": lambda e, p, d, n: _assets_payload(e, p, d),
    "applied_controls": _applied_controls_payload,
    "risk_scenarios": _risk_scenarios_payload,
    "evidence_findings": _evidence_findings_payload,
    "remediation": _remediation_payload,
}


def stage_drafts(plan: dict, stage: str) -> list[str]:
    activities = (6,) if stage == "risk_scenarios" else STAGE_ACTIVITIES[stage]
    return sorted(r for r in plan["committable"] if activity_of(r) in activities)


def unsaved_stage_drafts(engagement, drafts: Iterable[dict], stage: str) -> list[str]:
    """The stage's committable drafts that no earlier round has saved (never saved twice)."""
    saved = committed_records(engagement)
    return [r for r in stage_drafts(plan_case(drafts), stage) if r not in saved]


def build_stage_payload(engagement, drafts: Iterable[dict], stage: str) -> dict | None:
    """The exact payload for the stage's next round (only drafts not saved yet), or None."""
    if stage not in STAGE_ORDER:
        raise ValueError(f"Unsupported stage: {stage}")
    drafts = list(drafts)
    plan = plan_case(drafts)
    native = committed_records(engagement)
    refs = [r for r in stage_drafts(plan, stage) if r not in native]
    if not refs or (stage == "risk_scenarios" and not engagement.risk_assessment_id):
        return None
    return BUILDERS[stage](engagement, plan, refs, native)


def stage_batch_key(engagement, drafts: Iterable[dict], stage: str) -> str:
    return batch_key_for(engagement, stage, unsaved_stage_drafts(engagement, drafts, stage))


# ------------------------------------------------------------------------------- run

def _with_mode(payload: dict, mode: str) -> dict:
    out = dict(payload)
    out["dry_run"] = mode == "dry_run"
    for flag in ("approved", "approved_by_user"):
        if flag in out:
            out[flag] = mode == "commit"
    return out


def prepare_stage(request, engagement_id, drafts: list[dict], stage: str) -> dict:
    """Dry-run receipt for human review. Returns the digest the reviewer must approve."""
    engagement = authorized_engagement(request.user, engagement_id)
    payload = build_stage_payload(engagement, drafts, stage)
    if payload is None:
        if _receipts(engagement, stage):
            from .engagement_service import EngagementBlocked

            raise EngagementBlocked("Every draft of this stage is already saved.")
        return {"stage": stage, "nothing_to_commit": True}
    batch_key = stage_batch_key(engagement, drafts, stage)
    result = execute_stage(request, engagement.pk, stage=stage, batch_key=batch_key, mode="dry_run",
                           payload=_with_mode(payload, "dry_run"))
    return {"stage": stage, "nothing_to_commit": False, "batch_key": batch_key,
            "prepared_digest": result["result"]["_sico_review"]["prepared_digest"], "result": result["result"],
            "reviewer_notes": reviewer_notes(payload, stage)}


def reviewer_notes(payload: dict, stage: str) -> list[str]:
    """Notes shown to the reviewer with the dry-run; not part of the payload nor of its digest."""
    if stage != "risk_scenarios":
        return []
    cells = []
    for decision in payload.get("decisions") or []:
        rating = (decision.get("payload") or {}).get("proposed_rating") or {}
        cell = (rating.get("inherent_likelihood"), rating.get("inherent_impact"))
        cells.append(cell if risk_rating.NOT_RATED not in cell and all(cell) else None)
    note = risk_rating.differentiation_note(cells)
    return [note] if note else []


def commit_stage(request, engagement_id, drafts: list[dict], stage: str) -> dict:
    """Commit exactly what was prepared and approved; anything changed since is refused."""
    engagement = authorized_engagement(request.user, engagement_id)
    payload = build_stage_payload(engagement, drafts, stage)
    if payload is None:
        # Everything already saved (a retry of a committed round): nothing is written again.
        return {"stage": stage, "nothing_to_commit": True, "replay": bool(_receipts(engagement, stage))}
    return execute_stage(request, engagement.pk, stage=stage, batch_key=stage_batch_key(engagement, drafts, stage),
                         mode="commit", payload=_with_mode(payload, "commit"), explicitly_approved=True)


def stage_digest(engagement, drafts: list[dict], stage: str) -> str | None:
    """Digest of the payload the stage would send now (for review screens and tests)."""
    payload = build_stage_payload(engagement, drafts, stage)
    if payload is None:
        return None
    from .engagement_service import _validate_payload

    return reviewed_payload_digest(_validate_payload(stage, _with_mode(payload, "dry_run")))


def skipped_report(drafts: Iterable[dict]) -> list[dict]:
    return plan_case(drafts)["skipped"]


assert set(STAGE_ORDER) <= set(STAGES_BY_NAME), "engagement stage registry changed; refuse to guess"
