"""SICO AI case plan endpoint: assets from the objective, and the draft count per activity.

One model call (the asset list); everything else is code: quotes are verified against the
objective, stated deficiencies are found with the Pre-Assessment cue lists, and the counts
and slots come from case_plan_service. Nothing is written to the database. The
Pre-Assessment modules are imported, never changed, and its feature flag does not apply.
"""
from __future__ import annotations

from rest_framework import permissions, serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from .case_plan_llm import extract_case_facts
from .case_plan_service import assign_requirements, plan_case, stated_deficiencies, verify_assets, verify_weaknesses
from .llm_errors import AiProviderError
from .pre_assessment_views import _failure_reason, load_authorized_candidates, provider_selection, readable_framework


class CasePlanInput(serializers.Serializer):
    framework_id = serializers.UUIDField()
    organization_name = serializers.CharField(min_length=2, max_length=150)
    objective = serializers.CharField(min_length=20, max_length=4000)


def _refused(detail: str, reason: str, status: int) -> Response:
    return Response({"detail": detail, "failure_reason": reason, "business_records_written": False},
                    status=status)


class CasePlanAssetsView(APIView):
    """One model call that lists assets with quotes; code verifies and counts."""

    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["post", "options"]

    def post(self, request, format=None):
        if not request.user.is_active:
            return _refused("Account inactive.", "account_inactive", 403)
        form = CasePlanInput(data=request.data)
        form.is_valid(raise_exception=True)
        values = form.validated_data
        framework = readable_framework(request.user, values["framework_id"])
        if framework is None:
            return _refused("The selected framework is unavailable to this user.", "framework_unavailable", 403)
        try:
            selection = provider_selection()
            raw_assets, raw_weaknesses = extract_case_facts(
                selection,
                organization=values["organization_name"],
                framework_name=str(framework.name),
                objective=values["objective"],
            )
        except (AiProviderError, ValueError, TimeoutError, TypeError, KeyError) as exc:
            return _refused("The AI model could not read the objective. Nothing was saved.",
                            _failure_reason(exc), 503)
        assets, dropped = verify_assets(raw_assets, values["objective"])
        # Weaknesses the model reads (also without a negative word), checked by code; the page
        # sends them back with each draft request, where they are checked again.
        weaknesses = verify_weaknesses(raw_weaknesses, values["objective"])
        deficiencies = stated_deficiencies(values["objective"], weaknesses)
        plan = plan_case(assets, deficiencies)
        # Requirement reviews and finding criteria: the requirement each weakness is about,
        # from the requirements this user may read (code only, no model call).
        assign_requirements(plan["slots"], load_authorized_candidates(request.user, framework))
        return Response({
            "framework_id": str(framework.id),
            "assets": [
                {"index": a.index, "name": a.name, "asset_type": a.asset_type,
                 "quote": a.quote, "sentence": a.sentence}
                for a in assets
            ],
            "dropped": dropped,
            "stated_deficiencies": deficiencies,
            "weaknesses": weaknesses,
            **plan,
            "model": getattr(selection.config, "model", ""),
            "business_records_written": False,
        })
