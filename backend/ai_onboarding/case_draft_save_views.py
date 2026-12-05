"""Review & save a SICO case's accepted drafts as native records (case page panel).

Endpoint glue only. Every write goes through case_draft_commit_adapter and the existing
engagement coordinator: dry-run receipt -> approval of the exact digest by this user ->
commit through the existing writers. No new writer; the commit flags are read, never set.

 - scope:  the domains and assessments the user may save into (read-only);
 - review: action "plan"    which drafts each stage will save or skip, and why (no write);
           action "preview" dry-run of one stage (creates the case's engagement receipt);
           action "save"    approve that stage's exact digest, then commit it.
"""
from __future__ import annotations

import json
import re
from types import SimpleNamespace

from django.conf import settings
from django.db import transaction
from django.http import Http404
from rest_framework import permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from . import case_draft_commit_adapter as adapter
from . import risk_rating
from .engagement_approval_views import get_prepared_receipt
from .engagement_service import (
    EngagementBlocked, _folder_or_404, _scoped_assessment, authorized_engagement, create_engagement,
)
from .models import Engagement

DRAFT_REF = r"^draft-(?:0[1-9]|1[0-6])-(?:0[1-9]|1[0-2])$"
CODE = r"^[a-z][a-z0-9_]{1,63}$"
MAX_DRAFTS = 60

STAGE_LABELS = {
    "assets": "Assets",
    "applied_controls": "Controls",
    "risk_scenarios": "Risks",
    "evidence_findings": "Evidence & findings",
    "remediation": "Remediation",
}
# Native record of each saved activity and its page in SICO.
NATIVE = {
    4: ("Asset", "/assets/"),
    6: ("Risk scenario", "/risk-scenarios/"),
    7: ("Applied control", "/applied-controls/"),
    9: ("Evidence", "/evidences/"),
    11: ("Finding", "/findings/"),
    12: ("Applied control (remediation)", "/applied-controls/"),
}
RATINGS_OFF_MATRIX = ("The selected risk assessment does not use the 5x5 ISO-27005 matrix: the proposed "
                      "ratings are not saved and the risks are saved not rated.")
COMMITS_OFF = ("Saving to SICO is turned off on this platform (SICO_ENGAGEMENT_COMMITS_ENABLED). "
               "The preview stays available; nothing was saved.")


def commits_enabled(stage: str) -> bool:
    return (getattr(settings, "SICO_ENGAGEMENT_COMMITS_ENABLED", False) is True
            and stage in tuple(getattr(settings, "SICO_ENGAGEMENT_COMMIT_STAGE_ALLOWLIST", ()) or ()))


# ------------------------------------------------------------------------------- input

class DraftInput(serializers.Serializer):
    draft_reference = serializers.RegexField(regex=re.compile(DRAFT_REF))
    accepted = serializers.BooleanField()
    rejection_reason = serializers.RegexField(regex=re.compile(CODE), required=False, allow_blank=True)
    record_type = serializers.CharField(max_length=90, required=False, allow_blank=True, default="")
    title = serializers.CharField(max_length=110, required=False, allow_blank=True, default="")
    content = serializers.CharField(max_length=700, required=False, allow_blank=True, default="")
    proposed_attributes = serializers.ListField(child=serializers.DictField(), required=False, max_length=8,
                                                default=list)
    evidence_request = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    verification_question = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    related_draft_references = serializers.ListField(child=serializers.RegexField(regex=re.compile(DRAFT_REF)),
                                                     required=False, max_length=3, default=list)
    proposed_rating = serializers.DictField(required=False)

    def validate_proposed_attributes(self, rows):
        return [{"field": str(row.get("field") or "")[:60], "proposed_value": str(row.get("proposed_value") or "")[:300]}
                for row in rows if row.get("field")]

    def validate_proposed_rating(self, value):
        if len(json.dumps(value, default=str)) > 6000:
            raise serializers.ValidationError("Proposed rating too large.")
        return value

    def validate(self, attrs):
        if attrs["accepted"] and (len(attrs.get("title", "").strip()) < 5 or not attrs.get("content", "").strip()):
            raise serializers.ValidationError("An accepted draft needs its title and content.")
        return attrs


class ScopeInput(serializers.Serializer):
    organization_name = serializers.CharField(min_length=2, max_length=150)
    framework_id = serializers.UUIDField(required=False, allow_null=True)


class ReviewInput(serializers.Serializer):
    action = serializers.ChoiceField(choices=["plan", "preview", "save"])
    folder_id = serializers.UUIDField()
    risk_assessment_id = serializers.UUIDField(required=False, allow_null=True)
    compliance_assessment_id = serializers.UUIDField(required=False, allow_null=True)
    framework_id = serializers.UUIDField(required=False, allow_null=True)
    organization_name = serializers.CharField(min_length=2, max_length=150)
    objective = serializers.CharField(min_length=20, max_length=4000)
    drafts = DraftInput(many=True, max_length=MAX_DRAFTS)
    stage = serializers.ChoiceField(choices=list(adapter.STAGE_ORDER), required=False)
    prepared_digest = serializers.RegexField(regex=re.compile(r"^[a-f0-9]{64}$"), required=False)
    confirm_reviewed = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs):
        refs = [d["draft_reference"] for d in attrs["drafts"]]
        if len(refs) != len(set(refs)):
            raise serializers.ValidationError({"drafts": "Each draft reference must be unique."})
        if attrs["action"] == "save":
            if not attrs.get("stage") or not attrs.get("prepared_digest"):
                raise serializers.ValidationError("Saving needs the previewed stage and its digest.")
            if attrs.get("confirm_reviewed") is not True:
                raise serializers.ValidationError({"confirm_reviewed": "Explicit human review is required."})
        return attrs


# ------------------------------------------------------------------------------- helpers

def _title(values) -> str:
    return f"SICO case drafts: {values['organization_name'].strip()}"[:200]


def _scope_ids(values) -> dict:
    return {key: values.get(key) for key in ("framework_id", "compliance_assessment_id", "risk_assessment_id")}


def find_engagement(user, values):
    """The case's engagement for this exact scope and objective (created by this user), or None."""
    from core.models import ComplianceAssessment, RiskAssessment

    _folder_or_404(user, values["folder_id"])
    _scoped_assessment(user, ComplianceAssessment, values.get("compliance_assessment_id"), values["folder_id"])
    _scoped_assessment(user, RiskAssessment, values.get("risk_assessment_id"), values["folder_id"])
    match = Engagement.objects.filter(created_by_id=str(user.pk), folder_id=values["folder_id"],
                                      title=_title(values), objective=values["objective"],
                                      **_scope_ids(values)).order_by("created_at").first()
    return authorized_engagement(user, match.pk) if match else None


def _drafts(values) -> list[dict]:
    return [dict(d) for d in values["drafts"]]


def _reason_text(reason: str) -> str:
    code, _, detail = reason.partition(":")
    return {
        "not_accepted": f"Rejected by a gate ({detail})" if detail else "Not generated",
        "parent_not_committable": f"Its parent {detail} will not be saved",
        "parent_missing": "Its parent draft is missing",
        "activity_out_of_scope": "Not saved by this panel (activity out of scope)",
        "no_committable_risk_scenario": "A threat is saved only with an accepted risk scenario built on it",
        "no_risk_assessment_selected": "No risk assessment selected",
    }.get(code, code)


def _rating_view(draft, by_ref, objective, matrix, risk_assessment_id) -> dict:
    """What the panel shows for a risk: proposed values, Not rated per field, current never rated."""
    view = {"current": "not_rated", "likelihood": "not_rated", "impact": "not_rated", "inherent_level": None,
            "treatment": "not_rated", "target_likelihood": "not_rated", "target_impact": "not_rated",
            "target_level": None, "note": None}
    if not risk_assessment_id:
        view["note"] = "No risk assessment selected: the risk cannot be saved."
        return view
    if matrix is None:
        view["note"] = "The selected risk assessment does not use 5x5 ISO-27005: the risk is saved not rated."
        return view
    if not isinstance(draft.get("proposed_rating"), dict):
        view["note"] = "No proposed rating: the risk is saved not rated."
        return view
    asset_ref = adapter._chain_asset(draft["draft_reference"], by_ref)
    rating = risk_rating.validate_proposed_rating(adapter._as_raw(draft["proposed_rating"]), objective=objective,
                                                  matrix=matrix, asset=risk_rating.asset_profile(by_ref.get(asset_ref)))
    for name in ("likelihood", "impact"):
        if isinstance(rating[name], dict):
            view[name] = rating[name]["label"]
    if isinstance(rating["inherent"], dict):
        view["inherent_level"] = rating["inherent"]["level"]
    if isinstance(rating["treatment"], dict):
        view["treatment"] = rating["treatment"]["strategy"]
    if isinstance(rating["target"], dict):
        view["target_likelihood"] = rating["target"]["likelihood"]["label"]
        view["target_impact"] = rating["target"]["impact"]["label"]
        view["target_level"] = rating["target"]["level"]
    if rating["treatment"] != risk_rating.NOT_RATED and rating["treatment"]["strategy"] == "accept":
        view["note"] = "Accept is a proposal only: the treatment stays open and no risk acceptance is created."
    return view


def plan_view(user, values, engagement) -> dict:
    drafts = _drafts(values)
    plan = adapter.plan_case(drafts)
    by_ref = plan["by_ref"]
    native = adapter.committed_records(engagement) if engagement else {}
    rating_scope = SimpleNamespace(objective=values["objective"], risk_assessment_id=values.get("risk_assessment_id"))
    matrix = adapter._assessment_matrix(rating_scope)
    skipped = {s["draft_reference"]: s["reason"] for s in plan["skipped"]}
    # A threat hypothesis is saved with its risk scenario: saved when one of its risks is saved.
    threats_saved = {parent for ref in native if re.match(DRAFT_REF, ref) and adapter.activity_of(ref) == 6
                     and ref in by_ref
                     for parent in by_ref[ref].get("related_draft_references") or [] if adapter.activity_of(parent) == 5}
    stages, next_stage = [], None
    for stage in adapter.STAGE_ORDER:
        activities = adapter.STAGE_ACTIVITIES[stage]
        save, skip = [], []
        for ref in sorted(by_ref):
            if adapter.activity_of(ref) not in activities:
                continue
            draft = by_ref[ref]
            item = {"draft_reference": ref, "title": draft.get("title") or ref}
            if ref in skipped:
                skip.append({**item, "reason": skipped[ref], "reason_text": _reason_text(skipped[ref])})
                continue
            if stage == "risk_scenarios" and not values.get("risk_assessment_id"):
                skip.append({**item, "reason": "no_risk_assessment_selected",
                             "reason_text": _reason_text("no_risk_assessment_selected")})
                continue
            if adapter.activity_of(ref) == 6:
                item["rating"] = _rating_view(draft, by_ref, values["objective"], matrix,
                                              values.get("risk_assessment_id"))
            kind = NATIVE.get(adapter.activity_of(ref))
            if ref in native and kind:
                item["native"] = {"kind": kind[0], "id": native[ref], "url": f"{kind[1]}{native[ref]}"}
            if adapter.activity_of(ref) == 5:
                item["note"] = "Saved as the threat and weakness of its risk scenario"
            # Saved only with a receipt of this case: a draft accepted after an earlier save is not.
            item["saved"] = ref in native or ref in threats_saved
            save.append(item)
        unsaved = [i for i in save if not i["saved"]]
        # Saved only if EVERY draft of the stage has a receipt; new drafts make it pending again.
        state = "saved" if save and not unsaved else ("pending" if unsaved else "nothing_to_save")
        if state == "pending" and next_stage is None:
            next_stage = stage
        stages.append({"stage": stage, "label": STAGE_LABELS[stage], "state": state, "will_save": save,
                       "skipped": skip, "unsaved_count": len(unsaved), "saved_count": len(save) - len(unsaved),
                       "commits_enabled": commits_enabled(stage)})
    other = [{"draft_reference": ref, "title": by_ref[ref].get("title") or ref, "reason": reason,
              "reason_text": _reason_text(reason)}
             for ref, reason in sorted(skipped.items()) if reason == adapter.OUT_OF_SCOPE_REASON]
    return {"engagement_id": str(engagement.pk) if engagement else None, "stages": stages,
            "out_of_scope": other, "next_stage": next_stage,
            "commits_enabled": all(commits_enabled(s) for s in adapter.STAGE_ORDER),
            "commits_disabled_message": None if all(commits_enabled(s) for s in adapter.STAGE_ORDER) else COMMITS_OFF,
            "rating_matrix": "5x5 ISO-27005" if matrix else None,
            "business_records_written": False}


def _issues(result: dict, key: str) -> list[dict]:
    rows = result.get(key) if isinstance(result, dict) else None
    return [{"code": str(r.get("code") or "")[:80], "detail": str(r.get("detail") or "")[:300]}
            for r in (rows or [])[:20] if isinstance(r, dict)]


# ------------------------------------------------------------------------------- views

class CaseDraftSaveScopeView(APIView):
    """Read-only: domains, risk assessments and audits the user can read."""

    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["post", "options"]

    def post(self, request, format=None):
        from core.models import ComplianceAssessment, RiskAssessment
        from iam.models import Folder, RoleAssignment

        from .pre_assessment_service import name_key

        form = ScopeInput(data=request.data)
        form.is_valid(raise_exception=True)
        values = form.validated_data
        root = Folder.get_root_folder()

        def readable(model):
            return set(map(str, RoleAssignment.get_accessible_object_ids(root, request.user, model)[0]))

        folder_ids = readable(Folder)
        domains = [f for f in Folder.objects.filter(content_type=Folder.ContentType.DOMAIN).order_by("name")
                   if str(f.pk) in folder_ids][:50]
        risk_ids, audit_ids = readable(RiskAssessment), readable(ComplianceAssessment)
        rows = []
        for domain in domains:
            risks = [ra for ra in RiskAssessment.objects.filter(folder=domain).select_related("risk_matrix")
                     .order_by("-created_at")[:50] if str(ra.pk) in risk_ids]
            audits = ComplianceAssessment.objects.filter(folder=domain).order_by("-created_at")
            if values.get("framework_id"):
                audits = audits.filter(framework_id=values["framework_id"])
            rows.append({
                "id": str(domain.pk), "name": domain.name,
                "risk_assessments": [{"id": str(ra.pk), "name": f"{ra.name} {ra.version or ''}".strip(),
                                      "matrix": ra.risk_matrix.name if ra.risk_matrix_id else None,
                                      "rates_proposals": (ra.risk_matrix.urn or "").lower() == risk_rating.MATRIX_URN
                                      if ra.risk_matrix_id else False} for ra in risks],
                "audits": [{"id": str(a.pk), "name": f"{a.ref_id or ''} {a.name} {a.version or ''}".strip()}
                           for a in audits[:50] if str(a.pk) in audit_ids],
            })
        suggested = next((d["id"] for d in rows if name_key(d["name"]) == name_key(values["organization_name"])), None)
        return Response({"domains": rows, "suggested_domain_id": suggested,
                         "commits_enabled": all(commits_enabled(s) for s in adapter.STAGE_ORDER),
                         "commits_disabled_message": None if all(commits_enabled(s) for s in adapter.STAGE_ORDER)
                         else COMMITS_OFF})


class CaseDraftSaveReviewView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["post", "options"]

    def post(self, request, format=None):
        form = ReviewInput(data=request.data)
        form.is_valid(raise_exception=True)
        values = form.validated_data
        user = request.user
        try:
            engagement = find_engagement(user, values)
            if values["action"] == "plan":
                return Response(plan_view(user, values, engagement))
            if values["action"] == "preview":
                return self._preview(request, values, engagement)
            return self._save(request, values, engagement)
        except Http404:
            return Response({"detail": "This case or scope is not accessible."}, status=status.HTTP_404_NOT_FOUND)
        except EngagementBlocked as exc:
            return Response({"detail": str(exc)[:500]}, status=exc.http_status)

    def _preview(self, request, values, engagement):
        if engagement is None:
            engagement = create_engagement(request.user, folder_id=values["folder_id"], title=_title(values),
                                           objective=values["objective"], **_scope_ids(values))
        plan = plan_view(request.user, values, engagement)
        stage = values.get("stage") or plan["next_stage"]
        if stage is None:
            return Response({**plan, "preview": None})
        prepared = adapter.prepare_stage(request, engagement.pk, _drafts(values), stage)
        result = prepared.get("result") or {}
        warnings = _issues(result, "warnings")
        if stage == "risk_scenarios":
            # The writer's generic "ratings are not saved" warning is true only off 5x5 ISO-27005.
            warnings = [w for w in warnings if w["code"] != "advisory_rating_not_persisted"]
            if adapter._assessment_matrix(engagement) is None:
                warnings.insert(0, {"code": "ratings_not_saved_matrix", "detail": RATINGS_OFF_MATRIX})
        preview = {"stage": stage, "nothing_to_commit": prepared["nothing_to_commit"],
                   "prepared_digest": prepared.get("prepared_digest"),
                   "warnings": warnings, "blocking_errors": _issues(result, "blocking_errors"),
                   "reviewer_notes": prepared.get("reviewer_notes") or [],
                   "can_save": commits_enabled(stage) and not _issues(result, "blocking_errors"),
                   "save_disabled_message": None if commits_enabled(stage) else COMMITS_OFF}
        return Response({**plan_view(request.user, values, engagement), "preview": preview})

    def _save(self, request, values, engagement):
        stage = values["stage"]
        if not commits_enabled(stage):
            return Response({"detail": COMMITS_OFF, "code": "commits_disabled"}, status=status.HTTP_403_FORBIDDEN)
        if engagement is None:
            raise Http404("Preview the stage first.")
        # Approval of the exact digest this user previewed (same rule as the approval endpoint).
        drafts = _drafts(values)
        if not adapter.unsaved_stage_drafts(engagement, drafts, stage):
            # Already saved (for example a repeated click): nothing is written again.
            return Response({**plan_view(request.user, values, engagement), "saved_stage": stage,
                             "business_records_written": False})
        batch_key = adapter.stage_batch_key(engagement, drafts, stage)
        with transaction.atomic():
            receipt = get_prepared_receipt(request.user, engagement.pk, stage, batch_key, lock=True)
            if receipt.prepared_digest != values["prepared_digest"]:
                return Response({"detail": "The prepared stage has changed. Preview it again.",
                                 "code": "digest_changed"}, status=status.HTTP_409_CONFLICT)
            receipt.approved_by_id = str(request.user.pk)
            receipt.save(update_fields=["approved_by_id", "updated_at"])
        adapter.commit_stage(request, engagement.pk, drafts, stage)
        return Response({**plan_view(request.user, values, engagement), "saved_stage": stage,
                         "business_records_written": True})
