"""M00/Step 1 native capability check (45-step plan, Appendix B, Package I).

Proves which native CISO Assistant operations the AI can safely use:
  1. create + read back through the platform's own write/read serializers, with links;
  2. the legacy engagement coordinator (dry-run -> server-recorded approval -> commit)
     over the existing *_commit_service.py writers: commit, rollback, idempotency.

Real PostgreSQL test database created and destroyed by the test runner. No model call.
The engagement commit flags are enabled ONLY here, through override_settings.
"""
import uuid
from datetime import date, timedelta
from unittest.mock import patch

from django.db import connection
from django.test import TestCase, override_settings
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory, force_authenticate

from test_fixtures import RISK_MATRIX_JSON_DEFINITION

STAGES = ("assets", "applied_controls", "evidence_findings", "remediation",
          "framework_control_mappings", "risk_scenarios", "control_effectiveness",
          "audit_readiness", "audit_report", "final_review")

HUMAN_REVIEW_LIMITATION = (
    "This is an AI-assisted draft. Human review by the accountable auditor is required "
    "before any part of it is used or shared."
)


def _drf_request(user):
    request = Request(APIRequestFactory().post("/"))
    request.user = user
    return request


class _Context:
    """One small Al-Rawasi style case shared by every check (same shape as app_tests/api)."""

    @classmethod
    def build(cls):
        from core.models import (AppliedControl, Asset, ComplianceAssessment, Finding, FindingsAssessment,
                                 Framework, Perimeter, RequirementAssessment, RequirementNode, RiskAssessment,
                                 RiskMatrix)
        from iam.models import Folder, User, UserGroup

        c = cls()
        root = Folder.get_root_folder()
        c.admin = User.objects.create_superuser(f"native-{uuid.uuid4().hex[:8]}@example.test", is_published=True)
        group = UserGroup.objects.filter(name="BI-UG-ADM").first()
        if group is not None:
            c.admin.folder = group.folder
            c.admin.save()
            group.user_set.add(c.admin)
        c.folder = Folder.objects.create(name=f"Native check {uuid.uuid4().hex[:6]}", parent_folder=root,
                                         content_type=Folder.ContentType.DOMAIN, create_iam_groups=False)
        c.perimeter = Perimeter.objects.create(name="Core Banking Platform", folder=c.folder, lc_status="in_prod")
        c.matrix = RiskMatrix.objects.create(name=f"Matrix {uuid.uuid4().hex[:6]}", folder=root,
                                             json_definition=RISK_MATRIX_JSON_DEFINITION)
        c.risk_assessment = RiskAssessment.objects.create(name="Q4 Risk Assessment", folder=c.folder,
                                                          perimeter=c.perimeter, risk_matrix=c.matrix,
                                                          version="1.0", status="planned")
        c.framework = Framework.objects.create(name=f"Native framework {uuid.uuid4().hex[:6]}", folder=root,
                                               urn=f"urn:test:native:{uuid.uuid4().hex}")
        c.mfa_requirement = RequirementNode.objects.create(
            framework=c.framework, folder=root, urn=f"urn:test:native:mfa:{uuid.uuid4().hex}", ref_id="3.3.5-4.e",
            name="Multi-factor authentication for sensitive and critical systems", assessable=True, order_id=1)
        c.iam_requirement = RequirementNode.objects.create(
            framework=c.framework, folder=root, urn=f"urn:test:native:iam:{uuid.uuid4().hex}", ref_id="3.3.5-1",
            name="Identity and access management policy", assessable=True, order_id=2)
        c.assessment = ComplianceAssessment.objects.create(name="Q4 ECC Compliance Assessment", folder=c.folder,
                                                           perimeter=c.perimeter, framework=c.framework,
                                                           version="1.0", status="planned")
        c.assessment.create_requirement_assessments()
        c.mfa_ra = RequirementAssessment.objects.get(compliance_assessment=c.assessment, requirement=c.mfa_requirement)
        c.assets = [
            Asset.objects.create(folder=c.folder, name="Core Banking Platform", type=Asset.Type.PRIMARY,
                                 ref_id="AST-CBP-001", description="Primary core banking platform."),
            Asset.objects.create(folder=c.folder, name="Remote Access / VPN Service", type=Asset.Type.SUPPORT,
                                 ref_id="AST-VPN-001", description="Remote access service."),
        ]
        c.control = AppliedControl.objects.create(folder=c.folder, name="Multi-Factor Authentication for Remote Access",
                                                  category="technical", status="to_do", ref_id="CTL-MFA-001")
        c.control.assets.set(c.assets)
        c.findings_assessment = FindingsAssessment.objects.create(name="Q4 audit findings", folder=c.folder,
                                                                  perimeter=c.perimeter,
                                                                  category=FindingsAssessment.Category.AUDIT,
                                                                  status="planned")
        c.finding = Finding.objects.create(findings_assessment=c.findings_assessment, folder=c.folder,
                                           name="MFA is not documented or not enforced for remote access.",
                                           ref_id="FND-MFA-001", status=Finding.Status.IDENTIFIED)
        return c


# ---------------------------------------------------------------------------------------------
# 1. Native create + read back through the platform serializers
# ---------------------------------------------------------------------------------------------

class NativeOperationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.c = _Context.build()

    def write(self, serializer_class, data, instance=None, partial=False):
        serializer = serializer_class(instance=instance, data=data, partial=partial,
                                      context={"request": _drf_request(self.c.admin)})
        self.assertTrue(serializer.is_valid(), serializer.errors)
        return serializer.save()

    def read(self, serializer_class, instance):
        return serializer_class(instance, context={"request": _drf_request(self.c.admin)}).data

    def test_database_is_a_disposable_postgresql_test_database(self):
        name = connection.settings_dict["NAME"]
        print(f"\nNATIVE_CHECK_TEST_DB vendor={connection.vendor} name={name}")
        self.assertEqual(connection.vendor, "postgresql")
        self.assertTrue(name.startswith("test_"), name)

    def test_asset(self):
        from core.models import Asset
        from core.serializers import AssetReadSerializer, AssetWriteSerializer

        asset = self.write(AssetWriteSerializer, {"name": "Payments Gateway", "type": "SP",
                                                  "folder": str(self.c.folder.id),
                                                  "parent_assets": [str(self.c.assets[0].id)]})
        asset = Asset.objects.get(pk=asset.pk)
        self.assertEqual(asset.folder_id, self.c.folder.id)
        self.assertEqual(list(asset.parent_assets.all()), [self.c.assets[0]])
        self.assertEqual(self.read(AssetReadSerializer, asset)["name"], "Payments Gateway")

    def test_threat_and_vulnerability(self):
        from core.models import Vulnerability
        from core.serializers import (ThreatReadSerializer, ThreatWriteSerializer, VulnerabilityReadSerializer,
                                      VulnerabilityWriteSerializer)

        threat = self.write(ThreatWriteSerializer, {"name": "Credential stuffing", "folder": str(self.c.folder.id)})
        self.assertEqual(self.read(ThreatReadSerializer, threat)["name"], "Credential stuffing")
        vuln = self.write(VulnerabilityWriteSerializer, {
            "name": "No MFA for remote access", "folder": str(self.c.folder.id), "severity": 3,
            "status": "potential", "assets": [str(self.c.assets[1].id)], "applied_controls": [str(self.c.control.id)]})
        vuln = Vulnerability.objects.get(pk=vuln.pk)
        self.assertEqual(list(vuln.assets.all()), [self.c.assets[1]])
        self.assertEqual(list(vuln.applied_controls.all()), [self.c.control])
        self.assertEqual(self.read(VulnerabilityReadSerializer, vuln)["name"], "No MFA for remote access")

    def test_risk_scenario_scoring_and_links(self):
        from core.models import RiskScenario, Threat, Vulnerability, risk_scoring
        from core.serializers import RiskScenarioReadSerializer, RiskScenarioWriteSerializer

        threat = Threat.objects.create(name="External attacker", folder=self.c.folder)
        vuln = Vulnerability.objects.create(name="Shared admin account", folder=self.c.folder)
        scenario = self.write(RiskScenarioWriteSerializer, {
            "name": "Unauthorized remote access", "risk_assessment": str(self.c.risk_assessment.id),
            "assets": [str(a.id) for a in self.c.assets], "threats": [str(threat.id)],
            "vulnerabilities": [str(vuln.id)], "existing_applied_controls": [str(self.c.control.id)],
            "applied_controls": [str(self.c.control.id)], "treatment": "mitigate",
            "inherent_proba": 2, "inherent_impact": 2, "current_proba": 1, "current_impact": 2,
            "residual_proba": 0, "residual_impact": 2})
        scenario = RiskScenario.objects.get(pk=scenario.pk)
        self.assertEqual(scenario.inherent_level, risk_scoring(2, 2, self.c.matrix))
        self.assertEqual(scenario.current_level, risk_scoring(1, 2, self.c.matrix))
        self.assertEqual(scenario.residual_level, risk_scoring(0, 2, self.c.matrix))
        self.assertNotEqual(scenario.inherent_level, -1)
        self.assertEqual(scenario.treatment, "mitigate")
        self.assertEqual(set(scenario.assets.all()), set(self.c.assets))
        self.assertEqual(list(scenario.threats.all()), [threat])
        self.assertEqual(list(scenario.vulnerabilities.all()), [vuln])
        self.assertEqual(list(scenario.existing_applied_controls.all()), [self.c.control])
        print(f"\nNATIVE_CHECK_RISK levels inherent={scenario.inherent_level} current={scenario.current_level} "
              f"residual={scenario.residual_level}")
        self.assertEqual(self.read(RiskScenarioReadSerializer, scenario)["name"], "Unauthorized remote access")

    def test_applied_control_and_policy(self):
        from core.models import AppliedControl, Policy
        from core.serializers import (AppliedControlReadSerializer, AppliedControlWriteSerializer,
                                      PolicyReadSerializer, PolicyWriteSerializer)

        control = self.write(AppliedControlWriteSerializer, {
            "name": "Quarterly access review", "folder": str(self.c.folder.id), "category": "process",
            "status": "to_do", "assets": [str(self.c.assets[0].id)]})
        control = AppliedControl.objects.get(pk=control.pk)
        self.assertEqual(list(control.assets.all()), [self.c.assets[0]])
        self.assertEqual(self.read(AppliedControlReadSerializer, control)["name"], "Quarterly access review")
        policy = self.write(PolicyWriteSerializer, {"name": "Access Control Policy", "folder": str(self.c.folder.id),
                                                    "description": "Purpose, scope and rules."})
        policy = Policy.objects.get(pk=policy.pk)
        self.assertEqual(policy.category, "policy")
        self.assertEqual(self.read(PolicyReadSerializer, policy)["name"], "Access Control Policy")

    def test_evidence_linked_to_control_requirement_and_finding(self):
        from core.models import Evidence
        from core.serializers import EvidenceReadSerializer, EvidenceWriteSerializer

        evidence = self.write(EvidenceWriteSerializer, {
            "name": "MFA configuration export", "folder": str(self.c.folder.id),
            "applied_controls": [str(self.c.control.id)], "requirement_assessments": [str(self.c.mfa_ra.id)],
            "findings": [str(self.c.finding.id)]})
        evidence = Evidence.objects.get(pk=evidence.pk)
        self.assertIn(evidence, self.c.control.evidences.all())
        self.assertIn(evidence, self.c.mfa_ra.evidences.all())
        self.assertIn(evidence, self.c.finding.evidences.all())
        self.assertEqual(self.read(EvidenceReadSerializer, evidence)["name"], "MFA configuration export")

    def test_requirement_assessment_update_and_links(self):
        from core.models import Evidence, RequirementAssessment
        from core.serializers import RequirementAssessmentReadSerializer, RequirementAssessmentWriteSerializer

        evidence = Evidence.objects.create(name="Access policy PDF", folder=self.c.folder)
        self.write(RequirementAssessmentWriteSerializer, {
            "result": "partially_compliant", "status": "in_review", "observation": "MFA only on VPN.",
            "applied_controls": [str(self.c.control.id)], "evidences": [str(evidence.id)]},
            instance=self.c.mfa_ra, partial=True)
        row = RequirementAssessment.objects.get(pk=self.c.mfa_ra.pk)
        self.assertEqual((row.result, row.status), ("partially_compliant", "in_review"))
        self.assertEqual(list(row.applied_controls.all()), [self.c.control])
        self.assertEqual(list(row.evidences.all()), [evidence])
        self.assertEqual(self.read(RequirementAssessmentReadSerializer, row)["result"], "partially_compliant")

    def test_finding_and_links(self):
        from core.models import Finding, Vulnerability
        from core.serializers import FindingReadSerializer, FindingWriteSerializer

        vuln = Vulnerability.objects.create(name="Dormant leaver accounts", folder=self.c.folder)
        finding = self.write(FindingWriteSerializer, {
            "name": "Leaver accounts remain active", "findings_assessment": str(self.c.findings_assessment.id),
            "severity": 3, "status": "identified", "applied_controls": [str(self.c.control.id)],
            "vulnerabilities": [str(vuln.id)]})
        finding = Finding.objects.get(pk=finding.pk)
        self.assertEqual(finding.folder_id, self.c.folder.id)
        self.assertEqual(list(finding.applied_controls.all()), [self.c.control])
        self.assertEqual(list(finding.vulnerabilities.all()), [vuln])
        self.assertEqual(self.read(FindingReadSerializer, finding)["name"], "Leaver accounts remain active")

    def test_task_template_creates_task_node(self):
        from core.models import TaskNode, TaskTemplate
        from core.serializers import TaskNodeReadSerializer, TaskTemplateWriteSerializer

        due = date.today() + timedelta(days=30)
        template = self.write(TaskTemplateWriteSerializer, {
            "name": "Enforce MFA on VPN", "folder": str(self.c.folder.id), "task_date": due.isoformat(),
            "is_recurrent": False, "applied_controls": [str(self.c.control.id)],
            "assets": [str(self.c.assets[1].id)], "compliance_assessments": [str(self.c.assessment.id)]})
        template = TaskTemplate.objects.get(pk=template.pk)
        nodes = list(TaskNode.objects.filter(task_template=template))
        self.assertEqual(len(nodes), 1)
        self.assertEqual(nodes[0].due_date, due)
        self.assertEqual(list(template.applied_controls.all()), [self.c.control])
        self.assertEqual(self.read(TaskNodeReadSerializer, nodes[0])["id"], str(nodes[0].id))

    def test_recurrent_task_template_generates_occurrences(self):
        from core.models import TaskNode, TaskTemplate
        from core.serializers import TaskTemplateWriteSerializer
        from core.views import TaskTemplateViewSet

        start = date.today()
        template = self.write(TaskTemplateWriteSerializer, {
            "name": "Monthly access review", "folder": str(self.c.folder.id), "task_date": start.isoformat(),
            "is_recurrent": True,
            "schedule": {"interval": 1, "frequency": "MONTHLY", "end_date": (start + timedelta(days=120)).isoformat()}})
        template = TaskTemplate.objects.get(pk=template.pk)
        viewset = TaskTemplateViewSet()
        viewset.request, viewset.format_kwarg = _drf_request(self.c.admin), None
        viewset._sync_task_nodes(template)
        count = TaskNode.objects.filter(task_template=template).count()
        print(f"\nNATIVE_CHECK_RECURRENT occurrences={count} next={template.get_next_occurrence()}")
        self.assertGreater(count, 1)

    def test_risk_acceptance_and_links(self):
        from core.models import RiskAcceptance, RiskScenario
        from core.serializers import RiskAcceptanceReadSerializer, RiskAcceptanceWriteSerializer

        scenario = RiskScenario.objects.create(name="Residual VPN risk", risk_assessment=self.c.risk_assessment)
        acceptance = self.write(RiskAcceptanceWriteSerializer, {
            "name": "Accept residual VPN risk", "folder": str(self.c.folder.id),
            "risk_scenarios": [str(scenario.id)], "approver": str(self.c.admin.id),
            "expiry_date": (date.today() + timedelta(days=180)).isoformat(), "justification": "Compensating control."})
        acceptance = RiskAcceptance.objects.get(pk=acceptance.pk)
        self.assertEqual(acceptance.state, "created")
        self.assertEqual(list(acceptance.risk_scenarios.all()), [scenario])
        self.assertEqual(self.read(RiskAcceptanceReadSerializer, acceptance)["name"], "Accept residual VPN risk")


# ---------------------------------------------------------------------------------------------
# 2. Legacy engagement commit services: dry-run -> approval -> commit, rollback, idempotency
# ---------------------------------------------------------------------------------------------

def stage_payload(stage, c):
    """One small approved group per existing writer (shapes copied from app_tests/api/test_api_ai_*_commit.py)."""
    folder = str(c.folder.id)
    if stage == "assets":
        return {
            "approved_by_user": True, "idempotency_key": "native-check-assets",
            "source_step1_draft_hash": "sha256:" + "d" * 64, "source_asset_draft_hash": "sha256:" + "e" * 64,
            "case_setup_reference": {"folder_id": folder, "perimeter_id": str(c.perimeter.id),
                                     "compliance_assessment_id": str(c.assessment.id),
                                     "risk_assessment_id": str(c.risk_assessment.id),
                                     "selected_framework_id": str(c.framework.id)},
            "asset_decisions": [{
                "temporary_id": "AST-CAND-001", "action": "create", "human_approved": True,
                "approved_fields": {"name": "Payments Gateway", "type": "SP", "description": "Card payment gateway.",
                                    "ref_id": "AST-PGW-001", "observation": "Approved after review."},
                "original_suggestion_summary": {"proposed_name": "Payments Gateway",
                                                "proposed_asset_type": {"value": "SP", "label": "Support"},
                                                "confidence": 0.9, "ambiguity_flags": []},
                "reviewer_notes": "Confirmed.", "ambiguity_resolution": None, "duplicate_resolution": None}],
        }
    if stage == "applied_controls":
        refs = [{"asset_id": str(a.id), "name": a.name, "ref_id": a.ref_id, "asset_class": None, "type": a.type,
                 "source_temporary_id": f"asset-ref-{a.ref_id.lower()}"} for a in c.assets]
        return {
            "approved_by_user": True, "idempotency_key": "native-check-controls",
            "source_step1_draft_hash": "sha256:" + "a" * 64, "source_asset_commit_hash": "sha256:" + "b" * 64,
            "source_applied_control_draft_hash": "sha256:" + "c" * 64,
            "case_setup_reference": {"folder_id": folder, "perimeter_id": str(c.perimeter.id),
                                     "compliance_assessment_id": str(c.assessment.id),
                                     "risk_assessment_id": str(c.risk_assessment.id),
                                     "selected_framework_id": str(c.framework.id)},
            "asset_references": refs,
            "applied_control_decisions": [{
                "temporary_id": "CTL-CAND-001", "selected": True, "action": "create", "human_approved": True,
                "approved_fields": {"name": "Privileged Access Management", "description": "Vault admin credentials.",
                                    "ref_id": "CTL-PAM-001", "category": "technical", "status": "to_do",
                                    "linked_asset_ids": [str(c.assets[0].id)]},
                "selected_existing_applied_control_id": None,
                "original_suggestion_summary": {
                    "proposed_name": "Privileged Access Management", "proposed_description": "Vault admin credentials.",
                    "proposed_reference_id": None, "proposed_control_type": "safeguard",
                    "proposed_control_category": "technical", "proposed_status": "to_do",
                    "proposed_implementation_state": "planned", "linked_asset_ids": [str(c.assets[0].id)],
                    "linked_asset_temporary_ids": [refs[0]["source_temporary_id"]],
                    "related_weaknesses": ["Shared administrator account"], "confidence": 0.9, "ambiguity_flags": []},
                "reviewer_notes": "Approved.", "ambiguity_resolution": None, "duplicate_resolution": None}],
        }
    if stage == "evidence_findings":
        control_ids = [str(c.control.id)]
        return {
            "approved_by_user": True, "idempotency_key": "native-check-evidence",
            "source_step1_draft_hash": "sha256:" + "a" * 64, "source_asset_commit_hash": "sha256:" + "b" * 64,
            "source_applied_control_commit_hash": "sha256:" + "c" * 64,
            "source_evidence_finding_draft_hash": "sha256:" + "d" * 64,
            "case_setup_reference": {"folder_id": folder, "perimeter_id": str(c.perimeter.id)},
            "asset_references": [{"asset_id": str(a.id), "name": a.name, "ref_id": a.ref_id} for a in c.assets],
            "applied_control_references": [{"applied_control_id": str(c.control.id), "name": c.control.name,
                                            "ref_id": c.control.ref_id, "category": c.control.category,
                                            "status": c.control.status}],
            "evidence_request_decisions": [{
                "temporary_id": "EVR-CAND-001", "kind": "evidence_request", "selected": True, "action": "create",
                "human_approved": True,
                "approved_fields": {"name": "MFA Evidence Request", "description": "Request MFA configuration evidence."},
                "original_suggestion_summary": {"title": "MFA Evidence Request", "rationale": "Needed for MFA.",
                                                "review_status": "pending_review", "confidence": 0.8,
                                                "linked_asset_ids": [str(c.assets[0].id)],
                                                "linked_applied_control_ids": control_ids}}],
            "audit_question_decisions": [],
            "preliminary_finding_decisions": [{
                "temporary_id": "FND-CAND-001", "kind": "preliminary_finding", "selected": True, "action": "create",
                "human_approved": True, "approved_fields": {"name": "Remote access MFA gap"},
                "original_suggestion_summary": {"title": "Remote access MFA gap", "rationale": "Pending confirmation.",
                                                "review_status": "pending_review", "confidence": 0.7,
                                                "linked_applied_control_ids": control_ids}}],
        }
    if stage == "remediation":
        return {"approved": True, "folder_reference": folder, "decisions": [{
            "temporary_id": "remediation_action_1", "selected": True, "decision": "create",
            "existing_record_reference": "",
            "payload": {
                "temporary_id": "remediation_action_1", "title": "Implement and enforce MFA for remote access",
                "description": "Enable and enforce multi-factor authentication for all remote access users of the Core Banking Platform.",
                "linked_finding_reference": "FND-MFA-001",
                "linked_finding_title": "MFA is not documented or not enforced for remote access.",
                "linked_asset_reference": "", "linked_asset_title": "Core Banking Platform",
                "linked_control_reference": "", "linked_control_title": "", "priority": "high",
                "suggested_owner": "IAM / Security Operations", "target_timeline": "30-60 days",
                "success_criteria": ["All remote access users authenticate using MFA."],
                "required_follow_up_evidence": ["MFA policy"],
                "rationale": "The finding indicates MFA enforcement is not sufficiently evidenced.",
                "confidence": 0.85, "review_status": "pending_review"}}]}
    if stage == "risk_scenarios":
        return {"approved": True, "folder_reference": folder, "assessment_reference": str(c.risk_assessment.id),
                "decisions": [{"temporary_id": "risk_scenario_1", "selected": True, "decision": "create",
                               "existing_record_reference": "", "payload": {
                                   "temporary_id": "risk_scenario_1",
                                   "title": "Unauthorized remote access to the Core Banking Platform",
                                   "description": "Weak or missing MFA enforcement could allow an actor to reach the Core Banking Platform over remote access channels.",
                                   "asset_reference": "AST-CBP-001", "asset_title": "Core Banking Platform",
                                   "linked_finding_reference": "FND-CAND-001",
                                   "linked_finding_title": "MFA is not documented or not enforced for remote access.",
                                   "linked_applied_control_reference": "CTL-MFA-001",
                                   "linked_applied_control_title": "Multi-Factor Authentication for Remote Access",
                                   "linked_remediation_action_reference": "REM-CAND-001",
                                   "linked_remediation_action_title": "Implement and enforce MFA for remote access",
                                   "linked_framework_control_reference": c.mfa_requirement.urn,
                                   "linked_framework_control_code": "3.3.5-4.e",
                                   "linked_framework_control_title": c.mfa_requirement.name,
                                   "threat": "Unauthorized access by an external actor",
                                   "vulnerability": "No MFA for remote access",
                                   "impact_description": "Potential unauthorized transactions and data disclosure.",
                                   "likelihood": "high", "impact": "high", "risk_level": "high",
                                   "rationale": "Derived from the reviewed preliminary finding.",
                                   "recommended_next_steps": ["Confirm the MFA configuration with the platform owner."],
                                   "confidence": 0.82, "review_status": "pending_review"}}]}
    requirement = c.mfa_requirement
    if stage == "framework_control_mappings":
        return {"approved": True, "folder_reference": folder, "assessment_reference": str(c.assessment.id),
                "framework_reference": str(c.framework.id),
                "decisions": [{"temporary_id": "framework_mapping_1", "selected": True, "decision": "create",
                               "existing_record_reference": "", "payload": {
                                   "temporary_id": "framework_mapping_1",
                                   "framework_control_reference": requirement.urn,
                                   "framework_control_code": requirement.ref_id,
                                   "framework_control_title": requirement.name, "framework_control_description": "",
                                   "framework_name": c.framework.name, "mapping_type": "supports_finding",
                                   "linked_finding_reference": "FND-CAND-001",
                                   "linked_finding_title": "MFA is not documented or not enforced for remote access.",
                                   "linked_applied_control_reference": "CTL-MFA-001",
                                   "linked_applied_control_title": "Multi-Factor Authentication for Remote Access",
                                   "linked_remediation_action_reference": "", "linked_remediation_action_title": "",
                                   "rationale": "The finding relates to the existing multi-factor authentication requirement.",
                                   "evidence_needed": ["MFA policy", "MFA configuration evidence"],
                                   "confidence": 0.88, "review_status": "pending_review"}}]}
    if stage == "control_effectiveness":
        return {"approved": True, "folder_reference": folder, "assessment_reference": str(c.assessment.id),
                "decisions": [{"temporary_id": "effectiveness_1", "selected": True, "decision": "create",
                               "existing_record_reference": "", "payload": {
                                   "temporary_id": "effectiveness_1", "framework_control_reference": requirement.urn,
                                   "framework_control_code": requirement.ref_id,
                                   "framework_control_title": requirement.name,
                                   "linked_requirement_assessment_reference": "",
                                   "linked_applied_control_reference": "CTL-MFA-001",
                                   "linked_applied_control_title": "Multi-Factor Authentication for Remote Access",
                                   "linked_finding_reference": "FND-CAND-001",
                                   "linked_finding_title": "MFA is not documented or not enforced for remote access.",
                                   "suggested_effectiveness": "partially_effective",
                                   "suggested_compliance_status": "partially_compliant",
                                   "evidence_summary": "MFA configuration evidence has been requested but not reviewed.",
                                   "gaps": ["MFA enforcement for remote access is not evidenced."],
                                   "recommended_auditor_action": "Collect the MFA configuration export and review it.",
                                   "rationale": "The control is defined but its supporting evidence is not verified.",
                                   "confidence": 0.74, "review_status": "pending_review"}}]}
    payloads = {
        "audit_readiness": ("audit_readiness_1", {
            "readiness_status": "partially_ready", "readiness_score": 55,
            "summary": "Scope, controls, and mappings are in place, but MFA evidence has not been collected and one preliminary finding is still open.",
            "ready_items": ["Core Banking Platform is in scope."], "missing_evidence": ["MFA configuration evidence"],
            "open_findings": ["MFA is not documented or not enforced for remote access."],
            "open_risks": ["Unauthorized remote access to the Core Banking Platform"],
            "blocked_controls": ["Multi-factor authentication for sensitive and critical systems"],
            "recommended_next_steps": ["Collect the MFA configuration export."],
            "priority_actions": ["Confirm the MFA finding with the platform owner."],
            "confidence": 0.7, "review_status": "pending_review"}),
        "audit_report": ("audit_report_1", {
            "report_title": "Al-Rawasi Fintech onboarding report draft",
            "executive_summary": "The onboarding flow captured the scope, controls, findings, and risks for the Core Banking Platform.",
            "report_sections": [
                {"heading": "Scope", "content": "Core Banking Platform - User Access Management.",
                 "source_items": ["Core Banking Platform"], "confidence": 0.7},
                {"heading": "Preliminary Findings", "content": "MFA is not documented or not enforced for remote access.",
                 "source_items": ["MFA is not documented or not enforced for remote access."], "confidence": 0.8}],
            "limitations": [HUMAN_REVIEW_LIMITATION], "recommended_next_steps": ["Collect the MFA configuration export."],
            "confidence": 0.75, "review_status": "pending_review"}),
        "final_review": ("final_review_1", {
            "completion_summary": "Steps 3B, 4B, and 9B recorded results; Step 7B is blocked because the framework library is not loaded.",
            "completed_steps": ["3B: created", "4B: created"], "incomplete_steps": ["7B: blocked"],
            "created_or_reused_records_summary": ["Created asset: Core Banking Platform"],
            "blocked_items": ["Framework control 3.3.5-4.e is not loaded in the platform."],
            "human_review_required": ["Confirm the preliminary findings with their owners."],
            "recommended_next_steps": ["Load the framework library, then rerun Step 7B."],
            "demo_readiness_status": "partially_ready", "confidence": 0.7, "review_status": "pending_review"}),
    }
    temporary_id, body = payloads[stage]
    return {"approved": True, "folder_reference": folder, "assessment_reference": str(c.assessment.id),
            "decisions": [{"temporary_id": temporary_id, "selected": True, "decision": "create",
                           "existing_record_reference": "", "payload": {"temporary_id": temporary_id, **body}}]}


def _with_mode(payload, mode):
    """Only the review flags differ between the dry-run and the approved commit (the digest ignores them)."""
    out = dict(payload)
    out["dry_run"] = mode == "dry_run"
    for flag in ("approved", "approved_by_user"):
        if flag in out:
            out[flag] = mode == "commit"
    return out


def grc_state():
    """Every GRC row the writers can touch, minus timestamps, to prove 'nothing saved' and 'no duplicate'."""
    from core.models import (AppliedControl, Asset, ComplianceAssessment, Evidence, Finding, FindingsAssessment,
                             RequirementAssessment, RiskScenario, TaskNode, TaskTemplate, Threat, Vulnerability)

    state = {}
    for model in (Asset, AppliedControl, Evidence, Finding, FindingsAssessment, RiskScenario, RequirementAssessment,
                  ComplianceAssessment, Threat, Vulnerability, TaskNode, TaskTemplate):
        rows = []
        for row in model.objects.order_by("id").values():
            rows.append(tuple(sorted((k, str(v)) for k, v in row.items() if k not in {"updated_at", "created_at"})))
        state[model.__name__] = rows
    m2m = {}
    for name, through in (("ra_controls", RequirementAssessment.applied_controls.through),
                          ("ra_evidences", RequirementAssessment.evidences.through),
                          ("control_assets", AppliedControl.assets.through),
                          ("control_evidences", AppliedControl.evidences.through),
                          ("scenario_assets", RiskScenario.assets.through),
                          ("scenario_controls", RiskScenario.applied_controls.through)):
        m2m[name] = sorted(tuple(sorted((k, str(v)) for k, v in r.items())) for r in through.objects.values())
    state["m2m"] = m2m
    return state


def counts(state):
    return {k: len(v) for k, v in state.items() if k != "m2m"} | {k: len(v) for k, v in state["m2m"].items()}


@override_settings(SICO_ENGAGEMENT_COMMITS_ENABLED=True, SICO_ENGAGEMENT_COMMIT_STAGE_ALLOWLIST=STAGES)
class LegacyEngagementCommitTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.c = _Context.build()

    def setUp(self):
        from ai_onboarding.engagement_service import create_engagement

        self.request = _drf_request(self.c.admin)
        self.engagement = create_engagement(self.c.admin, folder_id=self.c.folder.id, title="Native check",
                                            objective="Prove the legacy writers on a disposable database.",
                                            framework_id=self.c.framework.id,
                                            compliance_assessment_id=self.c.assessment.id,
                                            risk_assessment_id=self.c.risk_assessment.id)

    def execute(self, stage, payload, mode, batch):
        from ai_onboarding.engagement_service import execute_stage

        return execute_stage(self.request, self.engagement.id, stage=stage, batch_key=batch, mode=mode,
                             payload=_with_mode(payload, mode), explicitly_approved=mode == "commit")

    def approve(self, stage, batch, digest):
        from ai_onboarding.engagement_approval_views import AiEngagementApprovalView

        request = APIRequestFactory().post("/approval/", {"stage": stage, "batch_key": batch,
                                                          "prepared_digest": digest, "confirm_reviewed": True},
                                           format="json")
        force_authenticate(request, user=self.c.admin)
        response = AiEngagementApprovalView.as_view()(request, engagement_id=self.engagement.id)
        self.assertEqual(response.status_code, 200, getattr(response, "data", None))

    def prepare_and_approve(self, stage, batch):
        payload = stage_payload(stage, self.c)
        try:
            prepared = self.execute(stage, payload, "dry_run", batch)
        except Exception as exc:  # the service's own blocking response says why
            self.fail(f"{stage} dry-run failed: {type(exc).__name__}: {exc} "
                      f"{getattr(exc, 'response_payload', '') or getattr(exc, 'blocking_errors', '')}")
        self.approve(stage, batch, prepared["result"]["_sico_review"]["prepared_digest"])
        return payload

    def commit(self, stage, payload, batch):
        try:
            return self.execute(stage, payload, "commit", batch)
        except Exception as exc:
            self.fail(f"{stage} commit failed: {type(exc).__name__}: {exc} "
                      f"{getattr(exc, 'response_payload', '') or getattr(exc, 'blocking_errors', '')}")

    # -- the three checks, generated per writer below ------------------------------------------

    def check_commit(self, stage):
        before = grc_state()
        payload = self.prepare_and_approve(stage, "b1")
        self.assertEqual(grc_state(), before, f"{stage}: the dry-run must not save anything")
        result = self.commit(stage, payload, "b1")
        after = grc_state()
        changed = {k: (counts(before)[k], counts(after)[k]) for k in counts(after) if counts(before)[k] != counts(after)[k]}
        updated = [k for k in after if k != "m2m" and after[k] != before[k]]
        print(f"\nNATIVE_CHECK_COMMIT {stage} status={result['result'].get('commit_status', result['result'].get('status'))} "
              f"new_rows={changed} changed_tables={updated} "
              f"warnings={sorted({w.get('code') for w in result['result'].get('warnings') or [] if isinstance(w, dict)})}")
        self.assertFalse(result["replay"])
        self.assertNotEqual(after, before, f"{stage}: the approved commit saved nothing")

    def check_rollback(self, stage):
        from ai_onboarding.models import EngagementExecution

        payload = self.prepare_and_approve(stage, "b1")
        before = grc_state()
        original_save = EngagementExecution.save

        def failing_save(receipt, *args, **kwargs):
            if receipt.status == EngagementExecution.Status.COMMITTED:
                raise RuntimeError("simulated failure after the GRC write, before the receipt")
            return original_save(receipt, *args, **kwargs)

        with patch.object(EngagementExecution, "save", failing_save), self.assertRaises(RuntimeError):
            self.execute(stage, payload, "commit", "b1")
        self.assertEqual(grc_state(), before, f"{stage}: a failed commit left rows behind")
        receipt = EngagementExecution.objects.get(engagement=self.engagement, stage=stage, batch_key="b1")
        self.assertEqual(receipt.status, EngagementExecution.Status.PREPARED)
        # The same approved group can still be committed afterwards, once.
        self.assertFalse(self.commit(stage, payload, "b1")["replay"])

    def check_idempotency(self, stage):
        payload = self.prepare_and_approve(stage, "b1")
        self.commit(stage, payload, "b1")
        once = grc_state()
        second = self.commit(stage, payload, "b1")
        self.assertTrue(second["replay"], f"{stage}: the second commit of the same approved group ran again")
        self.assertEqual(grc_state(), once, f"{stage}: committing the same approved group twice changed data")
        # Same content under a NEW batch: the receipt cannot help; report what the writer itself does.
        try:
            payload_b2 = self.prepare_and_approve(stage, "b2")
            third = self.commit(stage, payload_b2, "b2")
            outcome = third["result"].get("commit_status", third["result"].get("status"))
        except AssertionError as exc:
            outcome = f"refused ({str(exc)[:160]})"
        diff = {k: (counts(once)[k], counts(grc_state())[k]) for k in counts(once)
                if counts(once)[k] != counts(grc_state())[k]}
        print(f"\nNATIVE_CHECK_NEW_BATCH {stage} outcome={outcome} new_rows={diff}")


def _make(check, stage):
    def test(self):
        getattr(self, check)(stage)
    test.__name__ = f"test_{stage}_{check.removeprefix('check_')}"
    return test


for _stage in STAGES:
    for _check in ("check_commit", "check_rollback", "check_idempotency"):
        _test = _make(_check, _stage)
        setattr(LegacyEngagementCommitTests, _test.__name__, _test)
