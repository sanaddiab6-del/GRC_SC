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
                         "expected_outputs": ["Gap register", "Zorblax gateway inventory"]})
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

    def mandate_output(self, **changes):
        output = {"sponsor": "The executive sponsor sponsors this assessment and acknowledges its objective.",
                  "authority": "The team requests records under the authority of the executive sponsor.",
                  "confidentiality": "Requested records and results stay with the assessment team and the sponsor.",
                  "access_in_scope": "Policies, registers and record exports needed for the assessment.",
                  "access_out_of_bounds": "Production changes and personal data not needed for the assessment.",
                  "tests_allowed": "Reading records, sampling and interviews.",
                  "tests_need_approval": "Technical or intrusive tests such as scanning.",
                  "escalation": "Refused access or serious issues are escalated to the executive sponsor."}
        output.update(changes)
        return output

    def draft_mandate_with(self, case, output):
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=selection(output)):
            response = self.case_call(action="draft_mandate", case_id=str(case.pk), approver_id=str(self.sponsor.pk))
        self.assertEqual(response.status_code, 200, response.data)
        return response.data

    def test_the_ai_mandate_draft_never_states_an_approval(self):
        case = start_case_with_objective(self.c.admin, self.domain, self.c.framework)
        data = self.draft_mandate_with(case, self.mandate_output(
            authority="The team requests records under the authority of the executive sponsor. "
                      "This mandate is hereby approved by the executive sponsor.",
            escalation="Refused access is escalated to the executive sponsor. The request was signed off by the board."))
        fields, removed = data["draft"]["fields"], data["draft"]["removed"]
        # Sentence level: only the claiming sentence goes; the rest of the field stays.
        self.assertEqual(fields["authority"], "The team requests records under the authority of the executive sponsor.")
        self.assertEqual(fields["escalation"], "Refused access is escalated to the executive sponsor.")
        self.assertEqual(sorted(r["reason"] for r in removed), ["approval_claimed", "approval_claimed"])
        self.assertIsNone(data["case"]["mandate"])
        claimed = self.case_call(action="submit_mandate", case_id=str(case.pk),
                                 fields={**FIELDS, "authority": "This mandate is approved by the sponsor."},
                                 approver_id=str(self.sponsor.pk),
                                 valid_until=str(timezone.localdate() + timedelta(days=30)))
        self.assertEqual((claimed.status_code, claimed.data["code"]), (400, "approval_claimed"))

    def test_an_approval_claim_is_kept_only_when_a_native_approval_record_matches_it(self):
        records = [{"subject": "objective", "names": ["approver@example.test", "Dana", "Ray"]}]
        sentence = "The objective was approved by Dana Ray and frames this request."
        self.assertFalse(hc.approval_claim(sentence, records))
        self.assertTrue(hc.approval_claim(sentence, []))  # no record: removed
        self.assertTrue(hc.approval_claim("The scope has been authorized by Dana Ray.", records))  # other subject
        for claim in ("The board has approved it.", "Signed off by the sponsor.", "The sponsor hereby grants access.",
                      "It was formally accepted."):
            self.assertTrue(hc.approval_claim(claim), claim)

    def test_only_a_claimed_approval_event_is_removed_not_ordinary_words(self):
        # Removed: the sentence says an approval has happened.
        for claim in ("The board has approved the plan.", "The plan was approved by the sponsor.",
                      "The sponsor has authorized access to the records.", "The scope was signed off last week.",
                      "Signed off by the sponsor.", "The sponsor has accepted the request.",
                      "This mandate is hereby approved.", "Access has been authorised by the CISO."):
            self.assertTrue(hc.approval_claim(claim), claim)
        # Kept: ordinary use of the same words.
        for ordinary in ("Only authorized staff may read the records.", "Authorized personnel only.",
                         "Records are shared with authorised personnel of the assessment team.",
                         "Staff who are authorized may export the register.",
                         "Technical tests require approval.", "Intrusive tests require written approval.",
                         "Scanning must be approved by the sponsor before it starts.",
                         "Interviews need to be authorized by the sponsor.",
                         "No test runs until signed off by the sponsor.",
                         "The sponsor is asked to approve the mandate.", "Unauthorized access is out of bounds."):
            self.assertFalse(hc.approval_claim(ordinary), ordinary)

    def test_a_mandate_using_authorized_as_an_ordinary_word_is_drafted_and_submitted_whole(self):
        case = start_case_with_objective(self.c.admin, self.domain, self.c.framework)
        authority = ("The team requests records under the authority of the executive sponsor. "
                     "Only authorized staff of the team handle the records.")
        tests = ("Allowed tests: reading records and interviews with authorized personnel.\n"
                 "Needs further approval: scanning must be approved by the sponsor.")
        data = self.draft_mandate_with(case, self.mandate_output(authority=authority))
        self.assertEqual(data["draft"]["fields"]["authority"], authority)
        self.assertEqual(data["draft"]["removed"], [])
        submitted = self.case_call(action="submit_mandate", case_id=str(case.pk),
                                   fields={**FIELDS, "authority": authority, "testing_permissions": tests},
                                   approver_id=str(self.sponsor.pk),
                                   valid_until=str(timezone.localdate() + timedelta(days=30)))
        self.assertEqual(submitted.status_code, 200, submitted.data)

    def test_the_mandate_draft_assumes_no_organization_fact_and_its_two_fields_are_concrete(self):
        case = start_case_with_objective(self.c.admin, self.domain, self.c.framework)
        data = self.draft_mandate_with(case, self.mandate_output(
            confidentiality="Requested records stay with the assessment team. Records are handled under the "
                            "existing data classification scheme.",
            escalation="Serious issues go to the security steering committee. Refused access is escalated to the "
                       "executive sponsor."))
        fields, removed = data["draft"]["fields"], data["draft"]["removed"]
        self.assertEqual(fields["confidentiality"], "Requested records stay with the assessment team.")
        self.assertEqual(fields["escalation"], "Refused access is escalated to the executive sponsor.")
        self.assertEqual([r["reason"] for r in removed], ["assumed_organization_fact"] * 2)
        self.assertEqual(fields["access_boundaries"],
                         "In scope: Policies, registers and record exports needed for the assessment.\n"
                         "Out of bounds: Production changes and personal data not needed for the assessment.")
        self.assertTrue(fields["testing_permissions"].startswith("Allowed tests: Reading records"))
        self.assertIn("\nNeeds further approval: Technical or intrusive tests", fields["testing_permissions"])
        vague = self.case_call(action="submit_mandate", case_id=str(case.pk),
                               fields={**FIELDS, "access_boundaries": "Read access to the records in scope only."},
                               approver_id=str(self.sponsor.pk),
                               valid_until=str(timezone.localdate() + timedelta(days=30)))
        self.assertEqual((vague.status_code, vague.data["code"]), (400, "mandate_parts"))
        self.assertIn("Out of bounds:", vague.data["detail"])

    def test_text_with_a_check_note_cannot_be_approved_or_submitted(self):
        started = hc.start_case(self.c.admin, domain_id=self.domain.pk, framework_id=self.c.framework.pk,
                                assessment_type="compliance_gap", assessment_type_label="Compliance gap assessment",
                                objective_text="")
        good = "Assess the organization against the framework to support the budget decision of management."
        for text, outputs in ((good + " (invented_number)", ["Gap register"]),
                              (good + " Removed from the AI draft by the checks: x", ["Gap register"]),
                              (good, ["Gap register (invented_name)"])):
            refused = self.case_call(action="approve_objective", case_id=str(started.pk), text=text,
                                     expected_outputs=outputs)
            self.assertEqual((refused.status_code, refused.data["code"]), (400, "internal_marker"), text)
        case = start_case_with_objective(self.c.admin, self.domain, self.c.framework)
        refused = self.case_call(action="submit_mandate", case_id=str(case.pk),
                                 fields={**FIELDS, "escalation": FIELDS["escalation"] + " assumed_organization_fact"},
                                 approver_id=str(self.sponsor.pk),
                                 valid_until=str(timezone.localdate() + timedelta(days=30)))
        self.assertEqual((refused.status_code, refused.data["code"]), (400, "internal_marker"))

    def test_the_objective_draft_removes_only_the_offending_sentence_and_allows_framework_numbers(self):
        case = hc.start_case(self.c.admin, domain_id=self.domain.pk, framework_id=self.c.framework.pk,
                             assessment_type="compliance_gap", assessment_type_label="Compliance gap assessment",
                             objective_text="Management decides the 2027 budget.")
        plan = case.plan  # the selected framework's metadata, as the case records it
        plan["handbook"]["inputs"]["framework"].update(ref_id="ISO/IEC 27001:2022", library_version=17,
                                                       publication_date="2026-01-10")
        case.plan = plan
        case.save(update_fields=["plan"])
        objective = ("Assess the organization against ISO/IEC 27001:2022, library version 17 published 2026-01-10. "
                     "Interview the Zorblax operations staff. "
                     "Support the 2027 budget decision of management. "
                     "Complete the work within 45 days.")
        sel = selection({"objective": objective, "expected_outputs": ["Gap register", "Board has approved the plan"]})
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=sel):
            response = self.case_call(action="draft_objective", case_id=str(case.pk))
        self.assertEqual(response.status_code, 200, response.data)
        draft = response.data["draft"]
        self.assertEqual(draft["objective"], "Assess the organization against ISO/IEC 27001:2022, library version 17 "
                                             "published 2026-01-10. Support the 2027 budget decision of management.")
        self.assertEqual(draft["expected_outputs"], ["Gap register"])
        self.assertEqual(sorted(r["reason"] for r in draft["removed"]),
                         ["approval_claimed", "invented_name", "invented_number"])

    def test_a_listed_type_starts_without_text_and_write_your_own_needs_it(self):
        base = {"action": "start", "domain_id": str(self.domain.pk), "framework_id": str(self.c.framework.pk)}
        listed = self.case_call(**base, assessment_type="certification_readiness")
        self.assertEqual(listed.status_code, 201, listed.data)
        self.assertEqual(listed.data["case"]["inputs"]["objective_text"], "")
        sel = selection({"objective": "Assess the organization against the framework for certification readiness "
                                      "so management can decide.", "expected_outputs": ["Readiness report"]})
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=sel):
            drafted = self.case_call(action="draft_objective", case_id=listed.data["case"]["id"])
        self.assertEqual(drafted.status_code, 200, drafted.data)
        self.assertEqual(sel.provider.calls[0]["user_payload"]["inputs"]["assessment_type"], "Certification readiness")
        custom = self.case_call(**base, assessment_type="custom", custom_type="Board review", objective_text="short")
        self.assertEqual((custom.status_code, custom.data["code"]), (400, "objective_text"))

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
