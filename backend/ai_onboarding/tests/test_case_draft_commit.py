"""Case drafts -> native records through the EXISTING engagement writers (adapter only).

Fixture: the real accepted Nawras Pay case-plan drafts (sanitized, see fixtures/). Real
PostgreSQL test database; the commit flags are enabled only through override_settings.
"""
import copy
import json
from pathlib import Path
from unittest.mock import patch

from django.db import connection
from django.http import Http404
from django.test import TestCase, override_settings
from rest_framework.test import APIRequestFactory, force_authenticate

from ai_onboarding import case_draft_commit_adapter as adapter
from ai_onboarding.engagement_service import EngagementBlocked
from ai_onboarding.tests.test_native_capability_check import _Context, _drf_request, grc_state

FIXTURE = Path(__file__).parent / "fixtures" / "nawras_case_drafts.json"
STAGES = adapter.STAGE_ORDER


def nawras_drafts():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["drafts"]


@override_settings(SICO_ENGAGEMENT_COMMITS_ENABLED=True, SICO_ENGAGEMENT_COMMIT_STAGE_ALLOWLIST=STAGES)
class CaseDraftCommitTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.c = _Context.build()

    def setUp(self):
        from ai_onboarding.engagement_service import create_engagement

        self.request = _drf_request(self.c.admin)
        self.engagement = create_engagement(self.c.admin, folder_id=self.c.folder.id, title="Nawras Pay case",
                                            objective="Fictional Nawras Pay objective (gold scenario).",
                                            framework_id=self.c.framework.id,
                                            compliance_assessment_id=self.c.assessment.id,
                                            risk_assessment_id=self.c.risk_assessment.id)
        self.drafts = nawras_drafts()

    # -- helpers ----------------------------------------------------------------------------

    def approve(self, stage, digest):
        from ai_onboarding.engagement_approval_views import AiEngagementApprovalView

        request = APIRequestFactory().post("/approval/", {"stage": stage, "batch_key": adapter.BATCH_KEY,
                                                          "prepared_digest": digest, "confirm_reviewed": True},
                                           format="json")
        force_authenticate(request, user=self.c.admin)
        response = AiEngagementApprovalView.as_view()(request, engagement_id=self.engagement.id)
        self.assertEqual(response.status_code, 200, getattr(response, "data", None))

    def prepare_approve(self, stage, drafts=None):
        prepared = adapter.prepare_stage(self.request, self.engagement.id, drafts or self.drafts, stage)
        self.assertFalse(prepared["nothing_to_commit"], stage)
        self.approve(stage, prepared["prepared_digest"])
        return prepared

    def run_case(self, drafts=None):
        results = {}
        for stage in STAGES:
            self.prepare_approve(stage, drafts)
            results[stage] = adapter.commit_stage(self.request, self.engagement.id, drafts or self.drafts, stage)
            self.assertFalse(results[stage]["replay"], stage)
        return results

    def native(self):
        return adapter.committed_records(self.engagement)

    # -- proofs -----------------------------------------------------------------------------

    def test_runs_on_the_disposable_postgresql_test_database(self):
        self.assertEqual(connection.vendor, "postgresql")
        self.assertTrue(connection.settings_dict["NAME"].startswith("test_"))

    def test_plan_reports_rejected_parents_and_out_of_scope_activities(self):
        plan = adapter.plan_case(self.drafts)
        skipped = {s["draft_reference"]: s["reason"] for s in plan["skipped"]}
        self.assertEqual(sorted(plan["committable"]), sorted(
            [f"draft-04-0{i}" for i in range(1, 7)] + ["draft-05-01", "draft-05-03", "draft-06-01", "draft-06-03",
                                                       "draft-07-01", "draft-07-03", "draft-09-01", "draft-09-03"]
            + [f"draft-11-0{i}" for i in range(1, 6)] + [f"draft-12-0{i}" for i in range(1, 6)]))
        self.assertEqual(skipped["draft-05-02"], "not_accepted:unstated_weakness_as_fact")
        self.assertEqual(skipped["draft-06-02"], "not_accepted:parent_not_accepted")
        for ref in ("draft-08-01", "draft-10-01", "draft-13-01", "draft-14-01", "draft-15-01", "draft-16-01"):
            self.assertEqual(skipped[ref], "activity_out_of_scope")
        print("\nCASE_DRAFT_SKIPPED " + json.dumps(skipped))

    def test_full_chain_commit_in_safe_states(self):
        from core.models import AppliedControl, Asset, Evidence, Finding, RiskScenario, Threat, Vulnerability

        before = {m.__name__: m.objects.count() for m in (Asset, AppliedControl, Evidence, Finding, RiskScenario,
                                                          Threat, Vulnerability)}
        self.run_case()
        after = {m.__name__: m.objects.count() for m in (Asset, AppliedControl, Evidence, Finding, RiskScenario,
                                                         Threat, Vulnerability)}
        created = {k: after[k] - before[k] for k in after}
        print("\nCASE_DRAFT_CREATED " + json.dumps(created))
        # 6 assets; 2 controls (A7) + 5 remediation actions (A12, saved as AppliedControl by the writer);
        # 2 risks each with its threat and weakness; 2 evidence requests; 5 findings.
        self.assertEqual(created, {"Asset": 6, "AppliedControl": 7, "Evidence": 2, "Finding": 5, "RiskScenario": 2,
                                   "Threat": 2, "Vulnerability": 2})
        native = self.native()
        tag = adapter.case_ref_id(self.engagement, "")
        for ref in ("draft-07-01", "draft-07-03", *(f"draft-12-0{i}" for i in range(1, 6))):
            control = AppliedControl.objects.get(pk=native[ref])
            self.assertEqual(control.status, "to_do", ref)
            self.assertIn(f"draft {ref}", control.description)
        self.assertTrue(AppliedControl.objects.get(pk=native["draft-07-01"]).ref_id.startswith(tag))
        for ref in (f"draft-12-0{i}" for i in range(1, 6)):
            self.assertIsNone(AppliedControl.objects.get(pk=native[ref]).priority, ref)
        for ref in ("draft-09-01", "draft-09-03"):
            evidence = Evidence.objects.get(pk=native[ref])
            self.assertEqual(evidence.status, Evidence.Status.DRAFT)
            self.assertIn(f"draft {ref}", evidence.description)
        for ref in (f"draft-11-0{i}" for i in range(1, 6)):
            finding = Finding.objects.get(pk=native[ref])
            self.assertEqual(finding.status, Finding.Status.IDENTIFIED)
            self.assertIn(f"draft {ref}", finding.description)
        for ref in ("draft-06-01", "draft-06-03"):
            risk = RiskScenario.objects.get(pk=native[ref])
            self.assertEqual((risk.inherent_level, risk.current_level, risk.residual_level), (-1, -1, -1))
            self.assertEqual(risk.treatment, "open")
            self.assertIn(f"draft {ref}", risk.description)
            self.assertNotIn("Advisory pre-rating", risk.description)
            self.assertNotIn("not_rated", risk.description)
        for asset in Asset.objects.filter(pk__in=[native[f"draft-04-0{i}"] for i in range(1, 7)]):
            self.assertTrue(asset.ref_id.startswith(tag))

    def test_links_resolve_to_the_created_native_records(self):
        from core.models import AppliedControl, Evidence, Finding, RiskScenario

        self.run_case()
        n = self.native()
        db_asset, log_asset = n["draft-04-03"], n["draft-04-05"]
        mfa = AppliedControl.objects.get(pk=n["draft-07-01"])
        self.assertEqual([str(a) for a in mfa.assets.values_list("id", flat=True)], [db_asset])
        self.assertEqual([str(a) for a in AppliedControl.objects.get(pk=n["draft-07-03"]).assets.values_list("id", flat=True)],
                         [log_asset])
        risk = RiskScenario.objects.get(pk=n["draft-06-01"])
        self.assertEqual([str(a) for a in risk.assets.values_list("id", flat=True)], [db_asset])
        self.assertEqual(list(risk.applied_controls.all()), [mfa])
        self.assertEqual(risk.threats.count(), 1)
        self.assertEqual(risk.vulnerabilities.count(), 1)
        self.assertEqual(risk.risk_assessment_id, self.c.risk_assessment.id)
        self.assertIn(Evidence.objects.get(pk=n["draft-09-01"]), mfa.evidences.all())
        for i in range(1, 6):
            remediation = AppliedControl.objects.get(pk=n[f"draft-12-0{i}"])
            finding = Finding.objects.get(pk=n[f"draft-11-0{i}"])
            self.assertIn(remediation, finding.applied_controls.all(), i)

    def test_children_of_a_rejected_parent_are_skipped_not_committed(self):
        from core.models import AppliedControl, Evidence, RiskScenario

        drafts = copy.deepcopy(self.drafts)
        risk = next(d for d in drafts if d["draft_reference"] == "draft-06-01")
        risk["accepted"], risk["rejection_reason"] = False, "reviewer_rejected"
        skipped = {s["draft_reference"]: s["reason"] for s in adapter.skipped_report(drafts)}
        for ref in ("draft-07-01", "draft-09-01", "draft-11-04", "draft-12-04"):
            self.assertTrue(skipped[ref].startswith("parent_not_committable:"), (ref, skipped[ref]))
        self.assertEqual(skipped["draft-05-01"], "no_committable_risk_scenario")
        self.run_case(drafts)
        n = self.native()
        for ref in ("draft-05-01", "draft-06-01", "draft-07-01", "draft-09-01", "draft-11-04", "draft-12-04"):
            self.assertNotIn(ref, n)
        self.assertEqual(RiskScenario.objects.filter(risk_assessment=self.c.risk_assessment).count(), 1)
        self.assertFalse(AppliedControl.objects.filter(ref_id=adapter.case_ref_id(self.engagement, "draft-07-01")).exists())
        self.assertEqual(Evidence.objects.filter(folder=self.c.folder).count(), 1)
        self.assertIn("draft-04-03", n)  # the asset itself was accepted and stays

    def test_failure_in_the_middle_of_a_stage_saves_nothing_of_that_stage(self):
        from ai_onboarding import risk_scenario_commit_service as risk_service
        from core.models import RiskScenario, Threat, Vulnerability

        for stage in ("assets", "applied_controls"):
            self.prepare_approve(stage)
            adapter.commit_stage(self.request, self.engagement.id, self.drafts, stage)
        self.prepare_approve("risk_scenarios")
        before = grc_state()
        real = risk_service.apply_full_fields
        calls = []

        def fail_on_second(*args, **kwargs):
            calls.append(1)
            if len(calls) == 2:  # the first risk, its threat and weakness are already written
                raise RuntimeError("simulated failure in the middle of the stage")
            return real(*args, **kwargs)

        with patch.object(risk_service, "apply_full_fields", fail_on_second), self.assertRaises(Exception):
            adapter.commit_stage(self.request, self.engagement.id, self.drafts, "risk_scenarios")
        self.assertEqual(len(calls), 2)
        self.assertEqual(grc_state(), before)
        self.assertEqual(RiskScenario.objects.count() + Threat.objects.count() + Vulnerability.objects.count(), 0)
        # The approved stage can still be committed once afterwards.
        self.assertFalse(adapter.commit_stage(self.request, self.engagement.id, self.drafts, "risk_scenarios")["replay"])
        self.assertEqual(RiskScenario.objects.count(), 2)

    def test_failure_after_the_write_before_the_receipt_rolls_back(self):
        from ai_onboarding.models import EngagementExecution

        self.prepare_approve("assets")
        before = grc_state()
        original = EngagementExecution.save

        def failing(receipt, *args, **kwargs):
            if receipt.status == EngagementExecution.Status.COMMITTED:
                raise RuntimeError("simulated failure before the receipt")
            return original(receipt, *args, **kwargs)

        with patch.object(EngagementExecution, "save", failing), self.assertRaises(RuntimeError):
            adapter.commit_stage(self.request, self.engagement.id, self.drafts, "assets")
        self.assertEqual(grc_state(), before)

    def test_retry_creates_no_duplicates(self):
        self.run_case()
        once = grc_state()
        for stage in STAGES:
            again = adapter.commit_stage(self.request, self.engagement.id, self.drafts, stage)
            self.assertTrue(again["replay"], stage)
        self.assertEqual(grc_state(), once)
        for stage in STAGES:  # a new preparation of a committed stage is refused
            with self.assertRaises(EngagementBlocked):
                adapter.prepare_stage(self.request, self.engagement.id, self.drafts, stage)
        self.assertEqual(grc_state(), once)

    def test_content_changed_after_approval_is_refused(self):
        self.prepare_approve("assets")
        before = grc_state()
        changed = copy.deepcopy(self.drafts)
        next(d for d in changed if d["draft_reference"] == "draft-04-01")["content"] += " Edited after approval."
        with self.assertRaises(EngagementBlocked) as caught:
            adapter.commit_stage(self.request, self.engagement.id, changed, "assets")
        self.assertIn("EXACTLY", str(caught.exception))
        self.assertEqual(grc_state(), before)
        # A new preparation of the changed content clears the earlier approval: still refused.
        adapter.prepare_stage(self.request, self.engagement.id, changed, "assets")
        with self.assertRaises(EngagementBlocked):
            adapter.commit_stage(self.request, self.engagement.id, changed, "assets")
        self.assertEqual(grc_state(), before)

    def test_another_user_cannot_use_the_case(self):
        from iam.models import User

        other = User.objects.create_user("case-other@example.test", is_published=True)
        with self.assertRaises(Http404):
            adapter.prepare_stage(_drf_request(other), self.engagement.id, self.drafts, "assets")


@override_settings(SICO_ENGAGEMENT_COMMITS_ENABLED=False, SICO_ENGAGEMENT_COMMIT_STAGE_ALLOWLIST=())
class CaseDraftCommitFlagsOffTests(TestCase):
    """Flags off (platform default; pinned here since compose can turn them on): the writers stay
    closed even with an approved dry-run."""

    @classmethod
    def setUpTestData(cls):
        cls.c = _Context.build()

    def test_commit_is_refused_while_the_flags_are_off(self):
        from ai_onboarding.engagement_service import create_engagement

        request = _drf_request(self.c.admin)
        engagement = create_engagement(self.c.admin, folder_id=self.c.folder.id, title="Flags off", objective="x",
                                       risk_assessment_id=self.c.risk_assessment.id)
        before = grc_state()
        with self.assertRaises(EngagementBlocked) as caught:
            adapter.commit_stage(request, engagement.id, nawras_drafts(), "assets")
        self.assertEqual(caught.exception.http_status, 403)
        self.assertEqual(grc_state(), before)
