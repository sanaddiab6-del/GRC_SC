"""Step 2 endpoint: "Discover issues from the data" (drafts only; no write).

action "assumptions": the assessment assumptions (code defaults, editable by the reviewer);
action "files":       the in-scope files with their profile size;
action "plan":        check plans for one file = one model call, validated by code;
action "run":         the code runs the (re-validated) plans with the reviewer's assumptions and
                      returns the checks and the finding / observation drafts. No model call.
Every action but "assumptions" is refused (403) until the case mandate is accepted (rule R1).
"""
from __future__ import annotations

import re

from django.utils import timezone
from rest_framework import permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from . import discovery as dv
from . import scope_sources as ss
from .handbook_case import mandate_gate
from .llm_errors import AiProviderError


class DiscoverInput(serializers.Serializer):
    action = serializers.ChoiceField(choices=["assumptions", "files", "plan", "run"])
    domain_id = serializers.UUIDField(required=False, allow_null=True)
    perimeter_id = serializers.UUIDField(required=False, allow_null=True)
    framework_id = serializers.UUIDField(required=False, allow_null=True)
    file_id = serializers.RegexField(regex=re.compile(r"^F\d{1,4}$"), required=False)
    plans = serializers.ListField(child=serializers.DictField(), required=False, max_length=200, default=list)
    assumptions = serializers.DictField(child=serializers.CharField(allow_blank=True, max_length=12), required=False,
                                        default=dict)

    def validate(self, attrs):
        if attrs["action"] != "assumptions" and (not attrs.get("domain_id") or not attrs.get("framework_id")):
            raise serializers.ValidationError("Choose an organization and a framework.")
        if attrs["action"] == "plan" and not attrs.get("file_id"):
            raise serializers.ValidationError({"file_id": "Choose the file."})
        return attrs


def _errors_text(errors) -> str:
    parts = []
    for field, messages in errors.items():
        text = " ".join(str(m) for m in (messages if isinstance(messages, list) else [messages]))
        parts.append(text if field == "non_field_errors" else f"{field}: {text}")
    return "; ".join(parts)[:300]


class DiscoverView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["post", "options"]

    def post(self, request, format=None):
        form = DiscoverInput(data=request.data)
        if not form.is_valid():
            return Response({"detail": "The checks could not run: " + _errors_text(form.errors), "errors": form.errors},
                            status=status.HTTP_400_BAD_REQUEST)
        values = form.validated_data
        assumptions = dv.resolve_assumptions(values["assumptions"])
        if values["action"] == "assumptions":
            return Response({"assumptions": list(assumptions.values()), "business_records_written": False})
        refused = mandate_gate(request.user, values["domain_id"])  # rule R1, before any read or model call
        if refused is not None:
            return refused
        from .pre_assessment_views import provider_selection, readable_framework

        framework = readable_framework(request.user, values["framework_id"])
        if framework is None:
            return Response({"detail": "The framework is not available to this user."}, status=status.HTTP_404_NOT_FOUND)
        try:
            sources = dv.load_sources(request.user, str(values["domain_id"]),
                                      str(values["perimeter_id"]) if values.get("perimeter_id") else None)
        except ss.ScopeError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        files = sources["files"]
        if values["action"] == "files":
            return Response({"organization": sources["organization"], "scope_name": sources["scope_name"],
                             "files": [{"id": f.file_id, "name": f.name, "kind": f.kind, "rows": len(f.rows),
                                        "lines": len(f.lines), "columns": len(f.columns)} for f in files.values()],
                             "files_not_read": sources["not_read"], "business_records_written": False})
        candidates, refs = dv.framework_refs(request.user, framework)
        if values["action"] == "plan":
            if values["file_id"] not in files:
                return Response({"detail": "The file is not in this scope."}, status=status.HTTP_404_NOT_FOUND)
            try:
                planned = dv.plan_file(provider_selection(), sources, values["file_id"], candidates, refs, assumptions)
            except (AiProviderError, TimeoutError) as exc:
                return Response({"detail": "The AI model did not answer; try again.",
                                 "failure_reason": getattr(exc, "error_code", "provider_timeout") or "provider_failure"},
                                status=status.HTTP_503_SERVICE_UNAVAILABLE)
            return Response({"planned": planned, "business_records_written": False})
        result = dv.run_plans(values["plans"], sources, refs, assumptions, timezone.localdate(),
                              dv.vocabulary_of(files, candidates), candidates)
        return Response({**result, "assumptions": list(assumptions.values()), "scope_name": sources["scope_name"],
                         "business_records_written": False})
