"""Handbook steps 1-2 endpoint: the case, its objective and its mandate (see handbook_case.py).

action "get":               the user's current case (or none), the Step 1 choices and the mandates this user
                            must decide. Organization NAMES only: no organization record or file is read.
action "start":             a new case from the three initial inputs.
action "draft_objective":   AI draft of the objective and expected outputs from the typed inputs only.
action "approve_objective": a person approves the objective (as drafted or edited).
action "draft_mandate":     AI draft of the mandate request text (never an approval).
action "submit_mandate":    the native ValidationFlow request (requester = user, approver = sponsor).
action "decide":            the approver accepts / rejects / requests changes / revokes; the requester may drop
                            (mandate and scope requests alike).
S2 (handbook steps 3-5, see handbook_scope.py), all under a mandate in force:
action "confirm_profile":   the person confirms the organization profile (step 3).
action "propose_obligations": AI proposals of other obligations, for review only (step 4).
action "confirm_register":  the person confirms the regulatory applicability register (step 4).
action "scope_draft":       code proposal of the scope lists (step 5).
action "confirm_criteria":  the person confirms the assessment criteria (rule R4).
action "submit_scope":      the scope request: native ValidationFlow to the mandate's sponsor (step 5).
S3 (handbook steps 6-7, see handbook_plan.py), after the scope is approved:
action "raci_draft":        code proposal of the stakeholder register and RACI from Teams / users (step 6).
action "confirm_raci":      the person confirms them; one accountable role per activity is checked by code.
action "plan_draft":        code proposal of the project plan, initial DRL and kickoff agenda (step 7).
action "confirm_plan":      the person confirms them; the kickoff stays planned and the minutes a template.
S4 (handbook steps 8-11, see handbook_current.py), after the RACI; nothing is written to platform records:
action "governance_draft":  code checklist and requests (step 8); AI summaries of the supplied documents chosen.
action "confirm_governance": the person confirms observations, unknowns and preliminary gaps.
action "documents_draft":   code inventory of policies and procedures, the approval-date question, requests (step 9).
action "map_clauses":       AI preliminary clause mapping of the supplied document texts (quotes checked by code).
action "confirm_documents": the person confirms the inventory, the mapping rows kept and observations.
action "assets_draft":      code reconciliation of the supplied inventory with the platform's assets (step 10).
action "propose_assets":    AI candidates of other assets named in the files the person picks (candidates only).
action "confirm_assets":    the person confirms the register (each match by name accepted or rejected).
action "confirm_criticality_rule": the person confirms the criticality rule (handbook default, editable; step 11).
action "classification_draft": C/I/A from the stored Understand reviews, criticality by the confirmed rule.
action "confirm_classification": the lead confirms; owner validation recorded on behalf of the owner.
S5 (handbook steps 12-15, see handbook_risk.py), after the RACI; no platform risk record is written:
action "methodology_draft": code proposal of the methodology from the loaded matrix and existing registers (step 12).
action "submit_methodology": the methodology request: native ValidationFlow to the RACI's sponsor (Q1).
action "threats_draft":     AI picks catalogue threats for one asset per call, one call per request (step 13, R5).
action "confirm_threats":   the person confirms the threat catalogue (drops, relevance, candidates kept, catalogue
                    threats added by the lead).
action "weaknesses_draft":  code part of the weakness register: report vs records, departures vs accounts (step 14).
action "confirm_weaknesses": the person confirms the register (statuses, drops, the asset of a weakness that has
                    none); proposals stay proposals.
action "propose_weaknesses": AI weakness hypotheses from the files the person picks and the S4 observations.
action "scenarios_draft":   AI links confirmed threats and weaknesses into risk scenarios (step 15), checked by code.
action "confirm_scenarios": the person confirms the initial risk register, accepts links to existing scenarios and
                    may link requirements (picker; not in the handbook) and add a scenario by hand (no AI).
"""
from __future__ import annotations

from jsonschema import ValidationError as JsonSchemaError
from rest_framework import permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from . import handbook_case as hc
from . import handbook_current as hcur
from . import handbook_plan as hp
from . import handbook_controls as hctl
from . import handbook_risk as hr
from . import handbook_scope as hs
from . import handbook_treatment as htr
from . import org_understanding as ou
from .llm_errors import AiProviderError

TYPE_LABELS = dict(ou.ASSESSMENT_TYPES)
ACTIONS = ["get", "start", "draft_objective", "approve_objective", "draft_mandate", "submit_mandate", "decide",
           "confirm_profile", "propose_obligations", "confirm_register", "scope_draft",
           "confirm_criteria", "submit_scope", "raci_draft", "confirm_raci", "plan_draft", "confirm_plan",
           "governance_draft", "confirm_governance", "documents_draft", "map_clauses", "confirm_documents",
           "assets_draft", "propose_assets", "confirm_assets", "confirm_criticality_rule", "classification_draft",
           "confirm_classification", "methodology_draft", "submit_methodology",
           "threats_draft", "confirm_threats", "weaknesses_draft", "confirm_weaknesses",
           "propose_weaknesses", "scenarios_draft", "confirm_scenarios", "controls_draft",
           "set_check_plan", "run_checks", "control_links", "confirm_controls", "ratings_draft",
           "confirm_ratings", "treatment_draft", "confirm_treatment",
           "request_acceptance"]
CASE_ACTIONS = ["draft_objective", "approve_objective", "draft_mandate", "confirm_profile",
                "propose_obligations", "confirm_register", "scope_draft", "confirm_criteria", "submit_scope",
                "raci_draft", "confirm_raci", "plan_draft", "confirm_plan", "governance_draft", "confirm_governance",
                "documents_draft", "map_clauses", "confirm_documents", "assets_draft", "propose_assets", "confirm_assets",
                "confirm_criticality_rule", "classification_draft", "confirm_classification", "methodology_draft",
                "submit_methodology", "threats_draft", "confirm_threats", "weaknesses_draft", "confirm_weaknesses",
                "propose_weaknesses", "scenarios_draft", "confirm_scenarios", "controls_draft",
                "set_check_plan", "run_checks", "control_links", "confirm_controls", "ratings_draft",
                "confirm_ratings", "treatment_draft", "confirm_treatment",
           "request_acceptance"]
AI_ACTIONS = ("draft_objective", "draft_mandate", "propose_obligations", "governance_draft", "map_clauses",
              "propose_assets", "threats_draft", "propose_weaknesses",
              "scenarios_draft", "controls_draft", "control_links", "ratings_draft", "treatment_draft")


class HandbookCaseInput(serializers.Serializer):
    action = serializers.ChoiceField(choices=ACTIONS)
    case_id = serializers.UUIDField(required=False, allow_null=True)
    flow_id = serializers.UUIDField(required=False, allow_null=True)
    domain_id = serializers.UUIDField(required=False, allow_null=True)
    framework_id = serializers.UUIDField(required=False, allow_null=True)
    assessment_type = serializers.ChoiceField(choices=[*TYPE_LABELS, "custom"], required=False,
                                              default="compliance_gap")
    custom_type = serializers.CharField(required=False, allow_blank=True, max_length=120, default="")
    objective_text = serializers.CharField(required=False, allow_blank=True, max_length=2000, default="")
    text = serializers.CharField(required=False, allow_blank=True, max_length=2000, default="")
    expected_outputs = serializers.ListField(child=serializers.CharField(max_length=200, allow_blank=True),
                                             required=False, max_length=12, default=list)
    approver_id = serializers.UUIDField(required=False, allow_null=True)
    sponsor_role = serializers.CharField(required=False, allow_blank=True, max_length=120, default="")
    fields = serializers.DictField(child=serializers.CharField(allow_blank=True, max_length=800), required=False,
                                   default=dict)
    valid_until = serializers.DateField(required=False, allow_null=True)
    decision = serializers.ChoiceField(choices=["accept", "reject", "request_change", "revoke", "drop"],
                                       required=False)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=1000, default="")
    # S2 actions: their fields, validated by handbook_scope (lists, dates, decisions).
    data = serializers.DictField(required=False, default=dict)

    def validate(self, attrs):
        action = attrs["action"]
        need = {"start": ["domain_id", "framework_id"], "submit_mandate": ["case_id", "approver_id", "valid_until"],
                "decide": ["flow_id", "decision"], **{a: ["case_id"] for a in CASE_ACTIONS}}
        missing = [name for name in need.get(action, []) if not attrs.get(name)]
        if missing:
            raise serializers.ValidationError({name: "This field is required." for name in missing})
        if action == "start" and attrs["assessment_type"] == "custom" and len(attrs["custom_type"].strip()) < 3:
            raise serializers.ValidationError({"custom_type": "Write the assessment type."})
        return attrs


def readable_editions(user) -> list[dict]:
    from core.models import Framework
    from iam.models import Folder, RoleAssignment

    ids = set(map(str, RoleAssignment.get_accessible_object_ids(Folder.get_root_folder(), user, Framework)[0]))
    return [{**hc.framework_edition(f), "edition": hc.edition_text(hc.framework_edition(f))}
            for f in Framework.objects.select_related("library").order_by("name") if str(f.pk) in ids]


def readable_organizations(user) -> list[dict]:
    """Domain names only (needed to choose one); departments are organization records (read after R1)."""
    from iam.models import Folder, RoleAssignment

    ids = set(map(str, RoleAssignment.get_accessible_object_ids(Folder.get_root_folder(), user, Folder)[0]))
    return [{"id": str(d.pk), "name": d.name}
            for d in Folder.objects.filter(content_type=Folder.ContentType.DOMAIN).order_by("name") if str(d.pk) in ids]


class HandbookCaseView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["post", "options"]

    def post(self, request, format=None):
        form = HandbookCaseInput(data=request.data)
        form.is_valid(raise_exception=True)
        values = form.validated_data
        user, action = request.user, values["action"]
        try:
            if action == "get":
                case = (hc._owned_case(user, values["case_id"]) if values.get("case_id") else hc.current_case(user))
                return Response({
                    "case": hc.case_view(user, case) if case else None,
                    "flow_b_enabled": hc.flow_b_enabled(),
                    "organizations": readable_organizations(user),
                    "frameworks": readable_editions(user),
                    "assessment_types": [{"id": k, "name": v} for k, v in ou.ASSESSMENT_TYPES]
                    + [{"id": "custom", "name": "Write your own…"}],
                    "approvers": hc.approver_choices(user),
                    "mandate_fields": [{"name": n, "label": l, "help": h} for n, l, h in hc.MANDATE_FIELDS],
                    "approvals": hc.approvals_for(user),
                    "organization_records_read": False})
            if action == "start":
                label = (values["custom_type"].strip() if values["assessment_type"] == "custom"
                         else TYPE_LABELS[values["assessment_type"]])
                case = hc.start_case(user, domain_id=values["domain_id"], framework_id=values["framework_id"],
                                     assessment_type=values["assessment_type"], assessment_type_label=label,
                                     objective_text=values["objective_text"])
                return Response({"case": hc.case_view(user, case)}, status=status.HTTP_201_CREATED)
            if action == "approve_objective":
                hc.approve_objective(user, values["case_id"], text=values["text"],
                                     expected_outputs=values["expected_outputs"])
                return Response({"case": hc.case_view(user, hc._owned_case(user, values["case_id"]))})
            if action == "submit_mandate":
                hc.submit_mandate(user, values["case_id"], fields=values["fields"], approver_id=values["approver_id"],
                                  valid_until=values["valid_until"], notes=values["notes"])
                return Response({"case": hc.case_view(user, hc._owned_case(user, values["case_id"]))})
            if action == "decide":
                mandate = hc.decide_mandate(user, values["flow_id"], decision=values["decision"],
                                            notes=values["notes"])
                return Response({"mandate": mandate, "approvals": hc.approvals_for(user)})
            data, case_id = values["data"], values.get("case_id")
            done = None
            if action == "confirm_profile":
                done = hs.confirm_profile(user, case_id, assumptions=data.get("assumptions"), drop=data.get("drop"))
            elif action == "confirm_register":
                decisions = data.get("decisions") if isinstance(data.get("decisions"), dict) else {}
                done = hs.confirm_register(user, case_id, rationale=data.get("rationale"), owner=data.get("owner"),
                                           questions=data.get("questions"), decisions=decisions)
            elif action == "scope_draft":
                done = hs.scope_proposal(user, case_id)
            elif action == "confirm_criteria":
                done = hs.confirm_criteria(user, case_id, values=data.get("values") if isinstance(
                    data.get("values"), dict) else {})
            elif action == "submit_scope":
                done = hs.submit_scope(user, case_id, fields=data.get("fields") if isinstance(
                    data.get("fields"), dict) else {}, notes=values["notes"])
            elif action == "raci_draft":
                done = hp.raci_proposal(user, case_id)
            elif action == "confirm_raci":
                done = hp.confirm_raci(user, case_id, stakeholders=data.get("stakeholders"),
                                       activities=data.get("activities"))
            elif action == "plan_draft":
                done = hp.plan_proposal(user, case_id, start_date=data.get("start_date"))
            elif action == "confirm_plan":
                done = hp.confirm_plan(user, case_id, plan=data.get("plan") if isinstance(data.get("plan"), dict) else {})
            elif action == "confirm_governance":
                done = hcur.confirm_governance(user, case_id, observations=data.get("observations"),
                                               unknowns=data.get("unknowns"),
                                               preliminary_gaps=data.get("preliminary_gaps"), drop=data.get("drop"))
            elif action == "documents_draft":
                done = hcur.documents_draft(user, case_id)
            elif action == "confirm_documents":
                done = hcur.confirm_documents(user, case_id, observations=data.get("observations"),
                                              drop_mappings=data.get("drop_mappings"))
            elif action == "assets_draft":
                done = hcur.assets_draft(user, case_id)
            elif action == "confirm_assets":
                done = hcur.confirm_assets(user, case_id, name_matches=data.get("name_matches"),
                                           keep_candidates=data.get("keep_candidates"),
                                           observations=data.get("observations"))
            elif action == "confirm_criticality_rule":
                done = hcur.confirm_criticality_rule(user, case_id, mapping=data.get("map"), basis=data.get("basis"))
            elif action == "classification_draft":
                done = hcur.classification_draft(user, case_id)
            elif action == "confirm_classification":
                done = hcur.confirm_classification(user, case_id, rows=data.get("rows"))
            elif action == "methodology_draft":
                done = hr.methodology_draft(user, case_id)
            elif action == "submit_methodology":
                done = hr.submit_methodology(user, case_id, fields=data.get("fields") if isinstance(
                    data.get("fields"), dict) else {}, notes=values["notes"],
                    new_version=data.get("new_version") is True)
            elif action == "confirm_threats":
                done = hr.confirm_threats(user, case_id, drop=data.get("drop"), relevance=data.get("relevance"),
                                          keep_candidates=data.get("keep_candidates"), add=data.get("add"))
            elif action == "weaknesses_draft":
                done = hr.weaknesses_draft(user, case_id)
            elif action == "confirm_weaknesses":
                done = hr.confirm_weaknesses(user, case_id, drop=data.get("drop"), states=data.get("states"),
                                             notes=data.get("notes"), assets=data.get("assets"))
            elif action == "confirm_scenarios":
                done = hr.confirm_scenarios(user, case_id, drop=data.get("drop"),
                                            accept_links=data.get("accept_links"),
                                            requirements=data.get("requirements"), add=data.get("add"),
                                            restore=data.get("restore"), unlink=data.get("unlink"))
            elif action == "set_check_plan":
                done = hctl.set_check_plan(user, case_id, control=data.get("control"), parts=data.get("parts"))
            elif action == "run_checks":
                done = hctl.run_checks(user, case_id)
            elif action == "confirm_controls":
                done = hctl.confirm_controls(user, case_id, links=data.get("links"),
                                             requirements=data.get("requirements"), overrides=data.get("overrides"))
            elif action == "confirm_ratings":
                done = hctl.confirm_ratings(user, case_id, ratings=data.get("ratings"),
                                            owner_confirmations=data.get("owner_confirmations"))
            elif action == "confirm_treatment":
                done = htr.confirm_treatment(user, case_id, decisions=data.get("decisions"),
                                             assign=data.get("assign"), basis=data.get("basis"),
                                             owner_confirmations=data.get("owner_confirmations"))
            elif action == "request_acceptance":
                done = htr.request_acceptance(user, case_id, risk=data.get("risk"), fields=data.get("fields"),
                                              approver_id=data.get("approver_id"), notes=values["notes"])
            if action not in AI_ACTIONS:
                return Response({"result": done, "case": hc.case_view(user, hc._owned_case(user, case_id))})
            from .pre_assessment_views import provider_selection

            if action == "governance_draft":  # the model is called only for chosen documents not yet summarized
                draft = hcur.governance_draft(user, case_id, evidence_ids=data.get("evidence_ids"),
                                              selection=provider_selection)
            elif action == "map_clauses":
                draft = hcur.map_clauses(user, case_id, selection=provider_selection)
            elif action == "propose_assets":
                draft = hcur.propose_assets(user, case_id, evidence_ids=data.get("evidence_ids"),
                                            selection=provider_selection)
            elif action == "threats_draft":  # one batch of assets; the model is called only for assets not done
                draft = hr.threats_draft(user, case_id, selection=provider_selection,
                                         restart=bool(data.get("restart")))
            elif action == "propose_weaknesses":
                draft = hr.propose_weaknesses(user, case_id, evidence_ids=data.get("evidence_ids"),
                                              selection=provider_selection, restart=bool(data.get("restart")))
            elif action == "scenarios_draft":
                draft = hr.scenarios_draft(user, case_id, selection=provider_selection,
                                           restart=bool(data.get("restart")))
            elif action == "controls_draft":  # step 16: the inventory by code; the check plan one control per call
                draft = hctl.controls_draft(user, case_id, selection=provider_selection,
                                            restart=bool(data.get("restart")))
            elif action == "control_links":  # step 16: one scenario per call
                draft = hctl.control_links(user, case_id, selection=provider_selection,
                                           restart=bool(data.get("restart")))
            elif action == "ratings_draft":  # step 17: one scenario per call
                draft = hctl.ratings_draft(user, case_id, selection=provider_selection,
                                           restart=bool(data.get("restart")),
                                           inherent_again=data.get("inherent_again"))
            elif action == "treatment_draft":  # step 18: one risk per call
                draft = htr.treatment_draft(user, case_id, selection=provider_selection,
                                            restart=bool(data.get("restart")))
            elif action == "draft_objective":
                draft = hc.draft_objective(user, values["case_id"], provider_selection())
            elif action == "propose_obligations":
                draft = hs.propose_obligations(user, values["case_id"], provider_selection())
            else:
                draft = hc.draft_mandate(user, values["case_id"], provider_selection(),
                                         approver_id=values.get("approver_id"), sponsor_role=values["sponsor_role"])
            return Response({"draft": draft, "case": hc.case_view(user, hc._owned_case(user, values["case_id"])),
                             "organization_records_read": action in ("governance_draft", "map_clauses",
                                                                     "propose_assets", "threats_draft",
                                                                     "propose_weaknesses", "scenarios_draft",
                                                                     "controls_draft", "control_links")})
        except hc.CaseError as exc:
            return Response({"detail": str(exc), "code": exc.code}, status=exc.http_status)
        except (AiProviderError, TimeoutError) as exc:
            return Response({"detail": "The AI model did not answer; try again or write the text yourself.",
                             "failure_reason": getattr(exc, "error_code", "provider_timeout") or "provider_failure"},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)
        except JsonSchemaError:
            return Response({"detail": "The AI answer did not match the draft format; try again or write the text "
                                       "yourself.", "failure_reason": "invalid_schema"},
                            status=status.HTTP_422_UNPROCESSABLE_ENTITY)
