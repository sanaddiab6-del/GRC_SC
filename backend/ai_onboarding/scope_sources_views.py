"""Read-only "Scope & sources" endpoint for the case page (no model call, no write).

action "organizations": readable domains; their departments only under a mandate in force (rule R1);
action "resolve":       records in scope (assets, suppliers, teams, files) with each file's read status;
action "preview":       the first source units of one file in scope, with their locators.
resolve and preview are refused (403) until the case mandate is accepted (rule R1, handbook step 2).
File content is untrusted data: returned as plain strings, never interpreted.
"""
from __future__ import annotations

from rest_framework import permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from . import scope_sources as ss
from . import handbook_case as hc
from . import handbook_scope as hs
from .handbook_case import domains_in_force


def mandated_organizations(user) -> list[dict]:
    """Readable organizations; departments only where the user's case has a mandate in force (R1)."""
    from iam.models import Folder

    ids = [str(pk) for pk in Folder.objects.filter(content_type=Folder.ContentType.DOMAIN).values_list("pk", flat=True)]
    return ss.organizations(user, departments_for=domains_in_force(user, ids))


class ScopeSourcesInput(serializers.Serializer):
    action = serializers.ChoiceField(choices=["organizations", "resolve", "preview"])
    domain_id = serializers.UUIDField(required=False, allow_null=True)
    case_id = serializers.UUIDField(required=False, allow_null=True)
    perimeter_id = serializers.UUIDField(required=False, allow_null=True)
    evidence_id = serializers.UUIDField(required=False, allow_null=True)
    limit = serializers.IntegerField(required=False, min_value=1, max_value=50, default=20)

    def validate(self, attrs):
        if attrs["action"] != "organizations" and not attrs.get("domain_id"):
            raise serializers.ValidationError({"domain_id": "Choose an organization."})
        if attrs["action"] == "preview" and not attrs.get("evidence_id"):
            raise serializers.ValidationError({"evidence_id": "Choose a file."})
        return attrs


def _file_row(result: dict) -> dict:
    stats = result.get("stats") or {}
    return {key: result.get(key) for key in ("evidence_id", "evidence_name", "file_name", "file_type", "size", "sha256",
                                             "version", "labels", "status", "reason", "unit_count", "truncated")} | {
        "rows": stats.get("rows"), "pages": stats.get("pages"), "sheets": stats.get("sheets"),
        "paragraphs": stats.get("paragraphs"), "delimiter": stats.get("delimiter")}


class ScopeSourcesView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["post", "options"]

    def post(self, request, format=None):
        form = ScopeSourcesInput(data=request.data)
        form.is_valid(raise_exception=True)
        values = form.validated_data
        if values["action"] == "organizations":
            return Response({"organizations": mandated_organizations(request.user)})
        case, refused = hc.case_gate(request.user, values["domain_id"], values.get("case_id"))  # rule R1
        if refused is not None:
            return refused
        try:  # files held or excluded by the mandate boundaries (S2) are not read: listed with the reason
            scope = ss.resolve_scope(request.user, str(case.folder_id),
                                     str(values["perimeter_id"]) if values.get("perimeter_id") else None,
                                     exclude=hs.read_exclusions(request.user, case))
        except ss.ScopeError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        if values["action"] == "preview":
            evidence = next((e for e in scope["evidences"] if str(e.pk) == str(values["evidence_id"])), None)
            if evidence is None:
                return Response({"detail": "This file is not in the selected scope."}, status=status.HTTP_404_NOT_FOUND)
            result = ss.read_evidence(evidence)
            return Response({"file": _file_row(result), "units": result["units"][:values["limit"]],
                             "content_is_untrusted_data": True})
        files = [_file_row(ss.read_evidence(e, with_units=False)) for e in scope["evidences"]]
        files += [{"evidence_id": None, "evidence_name": name, "file_name": name, "status": ss.NOT_READ,
                   "reason": reason, "labels": []} for name, reason in sorted(scope["excluded"].items())]
        read = sum(1 for f in files if f["status"] == "read")
        return Response({
            "organization": {"id": str(scope["domain"].pk), "name": scope["domain"].name},
            "scope": ({"type": "department", "id": str(scope["perimeter"].pk), "name": scope["perimeter"].name}
                      if scope["perimeter"] else {"type": "organization"}),
            "counts": {"assets": len(scope["assets"]), "suppliers": len(scope["entities"]), "teams": len(scope["teams"]),
                       "files": len(files), "files_read": read, "files_not_read": len(files) - read},
            "assets": [{"id": str(a.pk), "name": a.name, "type": a.type,
                        "labels": sorted(l.label for l in a.filtering_labels.all()),
                        "owners": [str(o) for o in a.owner.all()]} for a in scope["assets"]],
            "suppliers": [{"id": str(e.pk), "name": e.name, "country": e.country,
                           "labels": sorted(l.label for l in e.filtering_labels.all())} for e in scope["entities"]],
            "teams": [{"id": str(t.pk), "name": t.name} for t in scope["teams"]],
            "files": files,
            "content_is_untrusted_data": True,
        })
