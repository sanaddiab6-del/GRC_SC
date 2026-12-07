"""S1 (handbook steps 1-2): the server-side case, the objective, the mandate (native ValidationFlow) and
rule R1 (no organization file or record is read before the mandate is accepted). Test DB only."""
import io
import shutil
import tempfile
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIRequestFactory, force_authenticate

from ai_onboarding import handbook_case as hc
from ai_onboarding.discovery_views import DiscoverView
from ai_onboarding.fixtures.dummy_nawras import dataset as ds
from ai_onboarding.handbook_case_views import HandbookCaseView
from ai_onboarding.scope_sources_views import ScopeSourcesView
from ai_onboarding.tests.handbook_fixtures import FIELDS, start_case_with_objective, submit_mandate
from ai_onboarding.tests.test_native_capability_check import _Context
from ai_onboarding.tests.test_risk_rating import iso_matrix
from ai_onboarding.understand_views import UnderstandView

MEDIA = tempfile.mkdtemp(prefix="handbook-case-media-")


class FakeProvider:
    def __init__(self, output):
        self.output, self.calls = output, []

    def generate_structured(self, **kw):
        self.calls.append(kw)
        return self.output


def selection(output):
    return SimpleNamespace(provider=FakeProvider(output),
                           config=SimpleNamespace(model="fake", timeout_seconds=60, max_output_tokens=1200))


@override_settings(MEDIA_ROOT=MEDIA)
class HandbookCaseTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from core.models import Evidence
        from iam.models import Folder, User

        cls.c = _Context.build()
        iso_matrix()
        call_command("seed_dummy_nawras", stdout=io.StringIO())
        cls.domain = Folder.objects.get(name=ds.DOMAIN)
        cls.sponsor = User.objects.get(email=ds.SPONSOR[3])
        cls.evidence = Evidence.objects.filter(folder=cls.domain).order_by("name").first()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    # -- helpers --------------------------------------------------------------------------------

    def call(self, view, user=None, **data):
        request = APIRequestFactory().post("/", data, format="json")
        force_authenticate(request, user=user or self.c.admin)
        return view.as_view()(request)

    def case_call(self, user=None, **data):
        return self.call(HandbookCaseView, user=user, **data)

    def reads(self):
        """One request per organization-reading action; returns {name: status}."""
        dom, fw = str(self.domain.pk), str(self.c.framework.pk)
        return {
            "scope-sources resolve": self.call(ScopeSourcesView, action="resolve", domain_id=dom).status_code,
            "scope-sources preview": self.call(ScopeSourcesView, action="preview", domain_id=dom,
                                               evidence_id=str(self.evidence.pk)).status_code,
            "understand context": self.call(UnderstandView, action="context", domain_id=dom,
                                            framework_id=fw).status_code,
            "understand draft profile": self.call(UnderstandView, action="draft", kind="profile", domain_id=dom,
                                                  framework_id=fw).status_code,
            "understand merge_profile": self.call(UnderstandView, action="merge_profile", domain_id=dom,
                                                  framework_id=fw).status_code,
            "discover files": self.call(DiscoverView, action="files", domain_id=dom, framework_id=fw).status_code,
            "discover run": self.call(DiscoverView, action="run", domain_id=dom, framework_id=fw,
                                      plans=[], assumptions={}).status_code,
        }

    def departments(self, view, action):
        orgs = self.call(view, action=action).data["organizations"]
        return next(o for o in orgs if o["id"] == str(self.domain.pk))["departments"]

    def assert_refused(self):
        statuses = self.reads()
        self.assertEqual(statuses, {k: 403 for k in statuses})
        self.assertEqual(self.departments(ScopeSourcesView, "organizations"), [])
        self.assertEqual(self.departments(UnderstandView, "inputs"), [])

    def assert_allowed(self):
        statuses = self.reads()
        self.assertNotIn(403, statuses.values(), statuses)
        self.assertEqual(len(self.departments(ScopeSourcesView, "organizations")), 4)

    def accept(self, case):
        flow_id = submit_mandate(self.c.admin, case, self.sponsor)
        response = self.case_call(user=self.sponsor, action="decide", flow_id=flow_id, decision="accept")
        self.assertEqual(response.status_code, 200, response.data)
        return flow_id

    # -- R1 -------------------------------------------------------------------------------------

    def test_every_organization_read_is_refused_by_the_backend_before_an_accepted_mandate(self):
        from core.models import Perimeter
        from ai_onboarding import scope_sources as ss

        with patch.object(ss, "resolve_scope", wraps=ss.resolve_scope) as resolve, \
                patch.object(ss, "read_evidence", wraps=ss.read_evidence) as read, \
                patch.object(Perimeter.objects, "filter", wraps=Perimeter.objects.filter) as perimeters:
            self.assert_refused()  # no case at all
            case = start_case_with_objective(self.c.admin, self.domain, self.c.framework)
            self.assert_refused()  # objective approved, no mandate
            flow_id = submit_mandate(self.c.admin, case, self.sponsor)
            self.assert_refused()  # submitted, not accepted
            self.assertEqual((resolve.call_count, read.call_count, perimeters.call_count), (0, 0, 0))
        self.case_call(user=self.sponsor, action="decide", flow_id=flow_id, decision="accept")
        self.assert_allowed()

    def test_rejected_revoked_and_expired_mandates_block_reading_again(self):
        from core.models import ValidationFlow

        case = start_case_with_objective(self.c.admin, self.domain, self.c.framework)
        flow_id = submit_mandate(self.c.admin, case, self.sponsor)
        rejected = self.case_call(user=self.sponsor, action="decide", flow_id=flow_id, decision="reject",
                                  notes="Scope too wide.")
        self.assertEqual(rejected.data["mandate"]["status"], "rejected")
        self.assert_refused()

        flow_id = self.accept(case)  # a new request after a rejection
        self.assert_allowed()
        revoke = self.case_call(user=self.sponsor, action="decide", flow_id=flow_id, decision="revoke",
                                notes="Assessment postponed.")
        self.assertEqual(revoke.data["mandate"]["status"], "revoked")
        self.assert_refused()

        flow_id = self.accept(case)
        self.assert_allowed()
        later = timezone.localdate() + timedelta(days=91)  # after the 90-day period
        with patch("ai_onboarding.handbook_case.timezone.localdate", return_value=later):
            self.assert_refused()
        flow = ValidationFlow.objects.get(pk=flow_id)
        self.assertEqual(flow.status, "expired")
        expired = flow.events.get(event_type="expired")
        self.assertIsNone(expired.event_actor)
        self.assertEqual(flow.validation_deadline, later - timedelta(days=1))  # the period end, native field
        case.refresh_from_db()
        self.assertEqual(len(case.plan["handbook"]["previous_mandates"]), 2)

    def test_the_requester_can_never_approve_their_own_mandate(self):
        from core.models import FlowEvent, ValidationFlow

        case = start_case_with_objective(self.c.admin, self.domain, self.c.framework)
        own = self.case_call(action="submit_mandate", case_id=str(case.pk), fields=FIELDS,
                             approver_id=str(self.c.admin.pk),
                             valid_until=str(timezone.localdate() + timedelta(days=30)))
        self.assertEqual((own.status_code, own.data["code"]), (400, "self_approval"))
        self.assertFalse(ValidationFlow.objects.filter(requester=self.c.admin).exists())
        self.assertNotIn(str(self.c.admin.pk), [a["id"] for a in self.case_call(action="get").data["approvers"]])

        flow_id = submit_mandate(self.c.admin, case, self.sponsor)
        by_requester = self.case_call(action="decide", flow_id=flow_id, decision="accept")
        self.assertEqual((by_requester.status_code, by_requester.data["code"]), (403, "self_approval"))
        self.assertEqual(ValidationFlow.objects.get(pk=flow_id).status, "submitted")
        self.assert_refused()

        # The native record edited behind the case (approver switched to the requester, then accepted): void.
        flow = ValidationFlow.objects.get(pk=flow_id)
        flow.approver = self.c.admin
        flow.status = "accepted"
        flow.save()
        FlowEvent.objects.create(validation_flow=flow, event_type="accepted", event_actor=self.c.admin,
                                 folder=flow.folder)
        self.assert_refused()
        self.assertIn("approver was changed", hc.mandate_state(case)["reason"])

    def test_a_third_user_cannot_decide_and_a_changed_mandate_text_is_void(self):
        from core.models import ValidationFlow
        from iam.models import User

        case = start_case_with_objective(self.c.admin, self.domain, self.c.framework)
        flow_id = submit_mandate(self.c.admin, case, self.sponsor)
        other = User.objects.get(email=ds.APPROVERS[0][3])
        refused = self.case_call(user=other, action="decide", flow_id=flow_id, decision="accept")
        self.assertEqual(refused.status_code, 403)
        self.case_call(user=self.sponsor, action="decide", flow_id=flow_id, decision="accept")
        self.assert_allowed()
        ValidationFlow.objects.filter(pk=flow_id).update(request_notes="Full access to everything.")
        self.assert_refused()

    def test_an_extended_validation_deadline_does_not_extend_the_mandate(self):
        from core.models import ValidationFlow

        case = start_case_with_objective(self.c.admin, self.domain, self.c.framework)
        flow_id = self.accept(case)
        self.assert_allowed()
        flow = ValidationFlow.objects.get(pk=flow_id)
        ValidationFlow.objects.filter(pk=flow_id).update(validation_deadline=flow.validation_deadline + timedelta(days=300))
        self.assert_refused()
        self.assertIn("validation deadline", hc.mandate_state(case)["reason"])

    def test_change_request_then_resubmission_keeps_one_native_flow_with_its_history(self):
        from core.models import ValidationFlow

        case = start_case_with_objective(self.c.admin, self.domain, self.c.framework)
        flow_id = submit_mandate(self.c.admin, case, self.sponsor)
        self.case_call(user=self.sponsor, action="decide", flow_id=flow_id, decision="request_change",
                       notes="Name the testing limits.")
        again = submit_mandate(self.c.admin, case, self.sponsor)
        self.assertEqual(again, flow_id)
        self.case_call(user=self.sponsor, action="decide", flow_id=flow_id, decision="accept")
        flow = ValidationFlow.objects.get(pk=flow_id)
        self.assertEqual([(e.event_type, e.event_actor) for e in flow.events.order_by("created_at")],
                         [("submitted", self.c.admin), ("change_requested", self.sponsor),
                          ("submitted", self.c.admin), ("accepted", self.sponsor)])
        self.assertEqual((flow.requester, flow.approver, flow.folder), (self.c.admin, self.sponsor, self.domain))
        self.assert_allowed()

    # -- step 1 before step 2 -------------------------------------------------------------------

    def test_the_objective_must_be_approved_before_the_mandate_step(self):
        started = self.case_call(action="start", domain_id=str(self.domain.pk), framework_id=str(self.c.framework.pk),
                                 assessment_type="custom", custom_type="Board readiness review",
                                 objective_text="The board needs to decide whether to fund the security programme.")
        self.assertEqual(started.status_code, 201, started.data)
        case_id = started.data["case"]["id"]
        self.assertEqual(started.data["case"]["inputs"]["assessment_type"]["label"], "Board readiness review")
        for action in ("draft_mandate", "submit_mandate"):
            refused = self.case_call(action=action, case_id=case_id, fields=FIELDS, approver_id=str(self.sponsor.pk),
                                     valid_until=str(timezone.localdate() + timedelta(days=30)))
            self.assertEqual((refused.status_code, refused.data["code"]), (409, "objective_required"), action)
        short = self.case_call(action="approve_objective", case_id=case_id, text="Too short.",
                               expected_outputs=["Gap register"])
        self.assertEqual(short.status_code, 400)
        approved = self.case_call(action="approve_objective", case_id=case_id,
                                  text="Assess the security programme against the framework so the board can "
                                       "decide on its funding.", expected_outputs=["Gap register", "Roadmap"])
        self.assertEqual(approved.status_code, 200, approved.data)
        objective = approved.data["case"]["objective"]
        self.assertEqual(objective["approved_by"], str(self.c.admin.pk))
        self.assertEqual(approved.data["case"]["inputs"]["objective_text"],
                         "The board needs to decide whether to fund the security programme.")  # original kept
        from ai_onboarding.models import EngagementExecution

        row = EngagementExecution.objects.get(engagement_id=case_id, stage=hc.OBJECTIVE_STAGE)
        self.assertEqual((row.status, row.approved_by_id, row.committed_digest),
                         ("committed", str(self.c.admin.pk), objective["sha256"]))
        again = self.case_call(action="approve_objective", case_id=case_id, text="x" * 50, expected_outputs=["y"])
        self.assertEqual(again.status_code, 409)

    def test_the_objective_draft_reads_no_organization_record_or_file(self):
        from core.models import Asset, Evidence, Perimeter, Team
        from ai_onboarding import org_understanding as ou
        from ai_onboarding import scope_sources as ss

        case = hc.start_case(self.c.admin, domain_id=self.domain.pk, framework_id=self.c.framework.pk,
                             assessment_type="compliance_gap", assessment_type_label="Compliance gap assessment",
                             objective_text="Management must decide the security budget for next year.")
        sel = selection({"objective": f"Assess {ds.DOMAIN} against the framework to support the security budget "
                                      "decision of management.",
                         "expected_outputs": ["Gap register", "Payment gateway servers inventory"]})
        managers = [patch.object(m.objects, "filter", wraps=m.objects.filter) for m in (Asset, Evidence, Perimeter, Team)]
        with patch.object(ss, "resolve_scope") as resolve, patch.object(ss, "read_evidence") as read, \
                patch.object(ou, "build_context") as build, \
                patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=sel):
            mocks = [m.start() for m in managers]
            try:
                response = self.case_call(action="draft_objective", case_id=str(case.pk))
            finally:
                for m in managers:
                    m.stop()
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual((resolve.call_count, read.call_count, build.call_count), (0, 0, 0))
        self.assertEqual([m.call_count for m in mocks], [0, 0, 0, 0])
        payload = sel.provider.calls[0]["user_payload"]["inputs"]
        self.assertEqual(set(payload), {"organization", "scope", "framework", "framework_edition",
                                        "framework_provider", "assessment_type", "user_objective_text_NOT_EVIDENCE"})
        draft = response.data["draft"]
        self.assertTrue(draft["objective"].startswith("Assess"))
        self.assertEqual(draft["expected_outputs"], ["Gap register"])  # an asset name not in the inputs is removed
        self.assertIsNone(response.data["case"]["objective"])  # a draft is never an approval

    def test_the_ai_mandate_draft_never_states_an_approval(self):
        case = start_case_with_objective(self.c.admin, self.domain, self.c.framework)
        output = {name: text for name, text in FIELDS.items()}
        output["authority"] = "This mandate is hereby approved by the executive sponsor."
        sel = selection(output)
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=sel):
            response = self.case_call(action="draft_mandate", case_id=str(case.pk), approver_id=str(self.sponsor.pk))
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["draft"]["fields"]["authority"], "")
        self.assertEqual(response.data["draft"]["removed"][0]["reason"], "approval_claimed_by_ai")
        self.assertIsNone(response.data["case"]["mandate"])
        claimed = self.case_call(action="submit_mandate", case_id=str(case.pk), fields=output,
                                 approver_id=str(self.sponsor.pk),
                                 valid_until=str(timezone.localdate() + timedelta(days=30)))
        self.assertEqual((claimed.status_code, claimed.data["code"]), (400, "approval_claimed"))

    # -- persistence ----------------------------------------------------------------------------

    def test_the_case_survives_a_reload(self):
        case = start_case_with_objective(self.c.admin, self.domain, self.c.framework)
        flow_id = self.accept(case)
        reloaded = self.case_call(action="get").data  # a new request: no browser state
        self.assertEqual(reloaded["case"]["id"], str(case.pk))
        self.assertTrue(reloaded["case"]["objective"]["text"].startswith("Assess the organization"))
        self.assertEqual(reloaded["case"]["mandate"]["flow_id"], flow_id)
        self.assertEqual(reloaded["case"]["mandate"]["status"], "accepted")
        self.assertTrue(reloaded["case"]["mandate_in_force"])
        self.assertEqual([e["type"] for e in reloaded["case"]["mandate"]["events"]], ["submitted", "accepted"])
        self.assertFalse(reloaded["flow_b_enabled"])
        self.assertFalse(any("departments" in o for o in reloaded["organizations"]))
        sponsor_view = self.case_call(user=self.sponsor, action="get").data
        self.assertIsNone(sponsor_view["case"])  # the sponsor has no case of their own
        self.assertEqual([a["flow_id"] for a in sponsor_view["approvals"]], [flow_id])
