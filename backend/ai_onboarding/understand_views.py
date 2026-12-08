"""Step 1 endpoint: "Understand the organization" (drafts only; no write).

action "inputs":  readable organizations (departments only under a mandate in force), frameworks, types;
Every other action is refused (403) until the case mandate is accepted (rule R1, handbook step 2).
action "context": the deterministic context the model would receive (size and contents);
action "draft":   one draft (objective / profile / scope / asset) = at most one model call.
Handbook S2: organization, framework, assessment type and the user's text come from the approved case (never
asked again); "context" starts a stored run of the case for the chosen scope, and every draft of that run is
stored in the case (server side) and shown from there. Sources held or excluded by the mandate boundaries are
not read.
"""
from __future__ import annotations

import json
import re

from django.http import Http404
from jsonschema import ValidationError as JsonSchemaError
from rest_framework import permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from . import org_understanding as ou
from . import scope_sources as ss
from . import handbook_case as hc
from . import handbook_scope as hs
from .llm_errors import AiProviderError
from .scope_sources_views import mandated_organizations

TYPE_LABELS = dict(ou.ASSESSMENT_TYPES)


class UnderstandInput(serializers.Serializer):
    action = serializers.ChoiceField(choices=["inputs", "context", "draft", "merge_profile"])
    domain_id = serializers.UUIDField(required=False, allow_null=True)
    case_id = serializers.UUIDField(required=False, allow_null=True)
    perimeter_id = serializers.UUIDField(required=False, allow_null=True)
    framework_id = serializers.UUIDField(required=False, allow_null=True)
    assessment_type = serializers.ChoiceField(choices=[*TYPE_LABELS, "custom"], required=False,
                                              default="compliance_gap")
    custom_type = serializers.CharField(required=False, allow_blank=True, max_length=120, default="")
    purpose = serializers.CharField(required=False, allow_blank=True, max_length=2000, default="")
    kind = serializers.ChoiceField(choices=list(ou.DRAFT_KINDS), required=False)
    asset_cite = serializers.RegexField(regex=re.compile(r"^A\d{1,3}$"), required=False)
    # merge_profile: the department profile statements, checked again by code (no model call).
    statements = serializers.ListField(child=serializers.DictField(), required=False, max_length=80, default=list)
    # asset draft: the accepted profile statements; code re-checks them and keeps those about the asset.
    profile_statements = serializers.ListField(child=serializers.DictField(), required=False, max_length=80,
                                               default=list)

    def validate(self, attrs):
        if attrs["action"] != "inputs":
            if not attrs.get("domain_id"):
                raise serializers.ValidationError("Choose an organization.")
        if attrs["action"] == "draft":
            if not attrs.get("kind"):
                raise serializers.ValidationError({"kind": "Choose the draft."})
            if attrs["kind"] == "asset" and not attrs.get("asset_cite"):
                raise serializers.ValidationError({"asset_cite": "Choose the asset."})
        return attrs


def readable_frameworks(user) -> list[dict]:
    from core.models import Framework
    from iam.models import Folder, RoleAssignment

    ids = set(map(str, RoleAssignment.get_accessible_object_ids(Folder.get_root_folder(), user, Framework)[0]))
    return [{"id": str(f.pk), "name": f.name} for f in Framework.objects.order_by("name") if str(f.pk) in ids]


class UnderstandView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["post", "options"]

    def post(self, request, format=None):
        form = UnderstandInput(data=request.data)
        form.is_valid(raise_exception=True)
        values = form.validated_data
        if values["action"] == "inputs":
            return Response({"organizations": mandated_organizations(request.user),
                             "frameworks": readable_frameworks(request.user),
                             "assessment_types": [{"id": k, "name": v} for k, v in ou.ASSESSMENT_TYPES]
                             + [{"id": "custom", "name": "Write your own…"}]})
        # rule R1, before any read or model call; the inputs are the approved case's (S2)
        case, refused = hc.case_gate(request.user, values["domain_id"], values.get("case_id"))
        if refused is not None:
            return refused
        from .pre_assessment_views import readable_framework

        framework = readable_framework(request.user, case.framework_id)
        if framework is None:
            return Response({"detail": "The case's framework is not available to this user."},
                            status=status.HTTP_404_NOT_FOUND)
        inputs = hc._hb(case)["inputs"]
        perimeter = str(values["perimeter_id"]) if values.get("perimeter_id") else None
        try:
            ctx = ou.build_context(request.user, domain_id=str(case.folder_id), perimeter_id=perimeter,
                                   framework=framework, assessment_type=inputs["assessment_type"]["label"],
                                   purpose=inputs["objective_text"] if inputs["assessment_type"]["id"] == "custom" else "",
                                   exclude=hs.read_exclusions(request.user, case))
        except ss.ScopeError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        size = len(json.dumps(ctx.view, ensure_ascii=False))
        if values["action"] == "merge_profile":
            items = [{"text": str(i.get("text") or "")[:300], "source_key": str(i.get("source_key") or "")[:60],
                      "topic": str(i.get("topic") or "")[:20], "department": str(i.get("department") or "")[:80]}
                     for i in values["statements"]]
            draft = ou.merge_profiles(ctx, items)
            stored = hs.work_put(request.user, case, "understand", perimeter, "profile", draft)
            return Response({"draft": draft, "stored_in_case": stored, "business_records_written": False})
        if values["action"] == "context":
            hs.work_reset(request.user, case, "understand", perimeter)  # a new run of this case and scope
            return Response({"context": ctx.view, "context_chars": size, "approx_tokens": size // 4,
                             "departments": [{"id": d["id"], "department": d["department"]} for d in next(
                                 (o["departments"] for o in mandated_organizations(request.user)
                                  if o["id"] == str(values["domain_id"])), [])] if not values.get("perimeter_id") else [],
                             "assets": [{"cite": a["cite"], "name": a["name"]} for a in ctx.assets],
                             "citable_sources": len(ctx.citable), "business_records_written": False})
        asset = None
        if values["kind"] == "asset":
            asset = next((a for a in ctx.assets if a["cite"] == values["asset_cite"]), None)
            if asset is None:
                raise Http404("Asset not in scope.")
        from .pre_assessment_views import provider_selection

        try:
            profile = [{"text": str(i.get("text") or "")[:300], "source_key": str(i.get("source_key") or "")[:60]}
                       for i in values["profile_statements"]]
            draft = ou.generate_draft(provider_selection(), ctx, values["kind"], asset=asset,
                                      profile_statements=profile)
        except (AiProviderError, TimeoutError) as exc:
            return Response({"detail": "The AI model did not answer; try again.",
                             "failure_reason": getattr(exc, "error_code", "provider_timeout") or "provider_failure"},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)
        except JsonSchemaError:
            return Response({"detail": "The AI answer did not match the draft format.",
                             "failure_reason": "invalid_schema"}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
        key = f"asset:{asset['cite']}" if asset else values["kind"]
        stored = hs.work_put(request.user, case, "understand", perimeter, key, draft)  # department parts: not stored
        return Response({"draft": draft, "context_chars": size, "stored_in_case": stored,
                         "business_records_written": False})
