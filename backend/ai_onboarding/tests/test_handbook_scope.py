"""S2 (handbook steps 3, 4, 5): organization profile, regulatory applicability register, scope approved by the
mandate's sponsor (native ValidationFlow), fixed reference date (R3), confirmed criteria (R4), results stored in
the case (fix A), mandate change note (fix B), mandate boundaries vs sources (fix C), assumed organization facts
(fix D). Test DB only; fake model."""
import io
import shutil
import tempfile
from datetime import date, datetime, timezone as dt_timezone
from types import SimpleNamespace
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIRequestFactory, force_authenticate

from ai_onboarding import discovery as dv
from ai_onboarding import discovery_checks as dc
from ai_onboarding import handbook_case as hc
from ai_onboarding import handbook_scope as hs
from ai_onboarding.discovery_views import DiscoverView
from ai_onboarding.fixtures.dummy_nawras import dataset as ds
from ai_onboarding.handbook_case_views import HandbookCaseView
from ai_onboarding.models import EngagementExecution
from ai_onboarding.scope_sources_views import ScopeSourcesView
from ai_onboarding.tests.handbook_fixtures import (FIELDS, approve_scope, grant_mandate, scope_fields,
                                                   start_case_with_objective, submit_mandate)
from ai_onboarding.tests.test_discovery import load_iso27001
from ai_onboarding.tests.test_native_capability_check import _Context, grc_state
from ai_onboarding.tests.test_risk_rating import iso_matrix
from ai_onboarding.understand_views import UnderstandView

MEDIA = tempfile.mkdtemp(prefix="handbook-scope-media-")
LIVE_AUTHORITY = ("The assessment team requests access and support under the authority of the Chief Executive Officer "
                  "and the organization's governance structure, as defined by the approved objective and scope of "
                  "this compliance gap assessment.")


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
class HandbookScopeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from iam.models import Folder, User

        cls.c = _Context.build()
        iso_matrix()
        call_command("seed_dummy_nawras", stdout=io.StringIO())
        cls.domain = Folder.objects.get(name=ds.DOMAIN)
        cls.sponsor = User.objects.get(email=ds.SPONSOR[3])
        cls.other = User.objects.get(email=ds.APPROVERS[0][3])
        cls.framework = load_iso27001()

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

    def mandated(self):
        case, _flow = grant_mandate(self.c.admin, self.domain, self.framework, self.sponsor)
        return case

    def view(self, case, user=None):
        return self.case_call(user=user, action="get", case_id=str(case.pk)).data["case"]

    def decide_all(self, case, decision="read"):
        for item in hs.boundary_items(self.c.admin, case):
            if item["held"]:
                hs.decide_boundary(self.c.admin, case.pk, key=item["key"], decision=decision,
                                   note="Decided by the assessor.")

    def stored_profile(self, case, statements=None, scope=None):
        hs.work_reset(self.c.admin, case, "understand", None)
        hs.work_put(self.c.admin, case, "understand", None, "profile", {"kind": "profile", "statements": statements or [
            {"text": "The payment processing service handles card transaction data.", "topic": "business",
             "source_key": "A7", "sources": []},
            {"text": "Customer records are owned by the Customer Service team.", "topic": "information",
             "source_key": "A2", "sources": []}]})
        hs.work_put(self.c.admin, case, "understand", None, "scope", scope or {
            "kind": "scope", "information_type_candidates": [{"type": "Customer data"}], "exclusions": [],
            "missing_information": [{"text": "Restore test records for the backups.", "by_code": False}]})

    # -- fix D: assumed organization facts ------------------------------------------------------

    def test_fix_d_the_organizations_governance_structure_is_an_assumed_fact(self):
        case = start_case_with_objective(self.c.admin, self.domain, self.framework)
        output = {key: f"The {key.replace('_', ' ')} part of this request is written for the sponsor."
                  for key in hc.DRAFT_KEYS}
        output["authority"] = LIVE_AUTHORITY
        output["escalation"] = "Refused access is escalated through Nawras Pay (DUMMY)'s governance structure."
        hc.draft_mandate(self.c.admin, case.pk, selection(output), approver_id=self.sponsor.pk)
        draft = hc._hb(case.__class__.objects.get(pk=case.pk))["mandate_draft"]
        reasons = {(r["field"], r["reason"]) for r in draft["removed"]}
        self.assertIn(("authority", "assumed_organization_fact"), reasons)
        self.assertIn(("escalation", "assumed_organization_fact"), reasons)
        self.assertEqual(draft["fields"]["authority"], "")
        self.assertTrue(draft["fields"]["sponsor"])  # the other fields stay
        for kept in ("The sponsor's office receives escalations.", "Only authorized staff may see the results."):
            self.assertIsNone(hc._ORG_FACT.search(kept), kept)

    # -- fix B: change request ------------------------------------------------------------------

    def test_fix_b_after_request_changes_the_form_has_the_previous_request_and_the_approvers_note(self):
        case = start_case_with_objective(self.c.admin, self.domain, self.framework)
        flow_id = submit_mandate(self.c.admin, case, self.sponsor)
        note = "Name the escalation deadline in business days."
        self.assertEqual(self.case_call(user=self.sponsor, action="decide", flow_id=flow_id,
                                        decision="request_change", notes=note).status_code, 200)
        mandate = self.view(case)["mandate"]
        self.assertEqual(mandate["status"], "change_requested")
        self.assertEqual(mandate["fields"], {k: v.strip() for k, v in FIELDS.items()})  # the form is prefilled
        self.assertTrue(mandate["valid_until"])
        self.assertEqual(mandate["change_note"]["notes"], note)
        self.assertIn("Azzam", mandate["change_note"]["by"])
        resubmitted = self.case_call(action="submit_mandate", case_id=str(case.pk), approver_id=str(self.sponsor.pk),
                                     fields={**FIELDS, "escalation": FIELDS["escalation"] + " Within two business days."},
                                     valid_until=mandate["valid_until"])
        self.assertEqual(resubmitted.status_code, 200, resubmitted.data)
        self.assertIsNone(resubmitted.data["case"]["mandate"]["change_note"])
        self.assertEqual(resubmitted.data["case"]["mandate"]["flow_id"], flow_id)

    # -- fix C: mandate boundaries vs sources -----------------------------------------------------

    def test_fix_c_sources_conflicting_with_out_of_bounds_are_flagged_held_and_decided_by_a_person(self):
        case = self.mandated()
        items = {i["key"]: i for i in self.view(case)["boundaries"]}
        files = [i for i in items.values() if i["kind"] == "file"]
        self.assertEqual(len(files), 13)
        self.assertEqual({i["key"].split(":")[1] for i in items.values() if i["kind"] == "category"},
                         {"assets", "suppliers", "teams", "departments"})
        flagged = {i["name"]: i["matched_words"] for i in items.values() if i["flagged"]}
        # FIELDS "Out of bounds: production changes and data not needed ..." -> "production"
        self.assertEqual(flagged, {"Assets (platform records)": ["production"], "prod_db_access_log.csv": ["production"]})
        self.assertTrue(all(i["decision"] is None for i in items.values()))  # code decides nothing
        log = next(i for i in files if i["name"] == "prod_db_access_log.csv")
        # held: not read until a person decides
        resolved = self.call(ScopeSourcesView, action="resolve", domain_id=str(self.domain.pk)).data
        held = next(f for f in resolved["files"] if f["file_name"] == "Production database access log, November 2026 (DUMMY)")
        self.assertEqual(held["status"], "not read — needs human review")
        self.assertIn("held until a person decides", held["reason"])
        self.assertEqual(resolved["counts"]["assets"], 0)
        refused = self.case_call(action="confirm_profile", case_id=str(case.pk), data={})
        self.assertEqual((refused.status_code, refused.data["code"]), (409, "boundary_undecided"))
        bad = self.case_call(action="decide_boundary", case_id=str(case.pk), data={"key": log["key"], "decision": "read"})
        self.assertEqual(bad.status_code, 400)  # a reason is required
        ok = self.case_call(action="decide_boundary", case_id=str(case.pk),
                            data={"key": log["key"], "decision": "read",
                                  "note": "Uploaded evidence file: reading it is within the mandate."})
        self.assertEqual(ok.status_code, 200, ok.data)
        self.case_call(action="decide_boundary", case_id=str(case.pk),
                       data={"key": "category:assets", "decision": "do_not_read", "note": "Not needed for this test."})
        resolved = self.call(ScopeSourcesView, action="resolve", domain_id=str(self.domain.pk)).data
        self.assertEqual(next(f for f in resolved["files"] if f["file_name"] == "prod_db_access_log.csv")["status"],
                         "read")
        self.assertEqual(resolved["counts"]["assets"], 0)  # excluded by the person
        decided = {i["key"]: i["decision"]["decision"] for i in self.view(case)["boundaries"] if i["decision"]}
        self.assertEqual(decided, {log["key"]: "read", "category:assets": "do_not_read"})

    # -- fix A: results stored in the case ------------------------------------------------------

    def test_fix_a_understand_and_discover_results_are_stored_in_the_case_and_never_cross_cases(self):
        from core.models import Perimeter

        case = self.mandated()
        self.decide_all(case)
        dom = str(self.domain.pk)
        output = {"statements": [{"text": "The IT team owns the payment gateway servers.", "topic": "business",
                                  "source_key": "A17"}]}
        context = self.call(UnderstandView, action="context", domain_id=dom, case_id=str(case.pk),
                            framework_id=str(self.c.framework.pk))  # another framework: the case's is used
        self.assertEqual(context.status_code, 200, context.data)
        self.assertEqual(context.data["context"]["framework"], self.framework.name)
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=selection(output)):
            whole = self.call(UnderstandView, action="draft", kind="profile", domain_id=dom, case_id=str(case.pk))
            it = Perimeter.objects.get(folder=self.domain, name="IT (DUMMY)")
            part = self.call(UnderstandView, action="draft", kind="profile", domain_id=dom, perimeter_id=str(it.pk))
        self.assertTrue(whole.data["stored_in_case"])
        self.assertFalse(part.data["stored_in_case"])  # a department part of the run is merged, not stored
        work = self.view(case)["work"]["understand"]
        self.assertEqual([d["kind"] for d in work["items"]], ["profile"])
        self.assertIsNone(work["perimeter_id"])
        files = self.call(DiscoverView, action="files", domain_id=dom)
        self.assertEqual(files.status_code, 200)
        self.assertEqual(self.view(case)["work"]["discovery"]["items"], [])
        # a new case of the same organization starts empty; the old case keeps its results
        newer = self.mandated()
        self.assertNotIn("understand", self.view(newer).get("work", {}))
        self.assertEqual(len(hc._hb(case.__class__.objects.get(pk=case.pk))["work"]["understand"]["order"]), 1)
        stale = self.call(UnderstandView, action="context", domain_id=dom, case_id=str(case.pk))
        self.assertEqual((stale.status_code, stale.data["code"]), (409, "other_case"))

    # -- step 3 ---------------------------------------------------------------------------------

    def test_step3_profile_keeps_facts_requests_and_assumptions_separate(self):
        case = self.mandated()
        self.decide_all(case)
        refused = self.case_call(action="confirm_profile", case_id=str(case.pk), data={})
        self.assertEqual((refused.status_code, refused.data["code"]), (409, "understand_required"))
        self.stored_profile(case)
        done = self.case_call(action="confirm_profile", case_id=str(case.pk),
                              data={"assumptions": ["Head office is the only location."], "drop": [1]})
        self.assertEqual(done.status_code, 200, done.data)
        profile = done.data["case"]["profile"]
        self.assertEqual([f["text"] for f in profile["facts"]],
                         ["The payment processing service handles card transaction data."])
        self.assertEqual(profile["assumptions"], ["Head office is the only location."])
        rows = profile["process_overview"]["rows"]
        self.assertEqual(len(rows), 8)  # the primary assets: processes and information
        self.assertIsNone(next(r for r in rows if r["process"] == "Card transaction data (DUMMY)")["owner_role"])
        texts = [r["text"] for r in profile["context_requests"]]
        self.assertTrue(any("which systems support" in t for t in texts))
        self.assertIn("Restore test records for the backups.", texts)
        execution = EngagementExecution.objects.get(engagement=case, stage=hs.PROFILE_STAGE)
        self.assertEqual(execution.approved_by_id, str(self.c.admin.pk))

    # -- step 4 ---------------------------------------------------------------------------------

    def test_step4_register_snapshots_the_edition_and_ai_obligations_are_for_review_only(self):
        case = self.mandated()
        early = self.case_call(action="confirm_register", case_id=str(case.pk),
                               data={"rationale": "Selected by management for this assessment.", "owner": "IT Team"})
        self.assertEqual((early.status_code, early.data["code"]), (409, "profile_required"))
        self.decide_all(case)
        self.stored_profile(case)
        hs.confirm_profile(self.c.admin, case.pk, assumptions=[], drop=[])
        output = {"proposals": [
            {"obligation": "Payment Card Industry Data Security Standard", "kind": "framework",
             "why": "The payment processing service handles card transaction data.", "source_key": "P1"},
            {"obligation": "Data protection law", "kind": "law",
             "why": "The service handles 2 million card records every month.", "source_key": "P1"},
            {"obligation": "Customer contract terms", "kind": "contract",
             "why": "Customer records are owned by the Customer Service team.", "source_key": "P9"},
            {"obligation": self.framework.name, "kind": "framework",
             "why": "The payment processing service handles card transaction data.", "source_key": "P1"}]}
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=selection(output)):
            drafted = self.case_call(action="propose_obligations", case_id=str(case.pk))
        self.assertEqual(drafted.status_code, 200, drafted.data)
        draft = drafted.data["draft"]
        self.assertEqual([p["obligation"] for p in draft["proposals"]], ["Payment Card Industry Data Security Standard"])
        self.assertEqual(draft["proposals"][0]["status"], "proposed_for_review_only")
        self.assertEqual(sorted(r["reason"] for r in draft["removed"]),
                         ["already_selected", "invented_number", "unknown_source"])
        base = {"rationale": "Selected by management for this assessment.", "owner": "IT Team",
                "questions": ["Is the organization subject to a sector regulator?"]}
        undecided = self.case_call(action="confirm_register", case_id=str(case.pk), data=base)
        self.assertEqual((undecided.status_code, undecided.data["code"]), (400, "decisions"))
        no_reason = self.case_call(action="confirm_register", case_id=str(case.pk),
                                   data={**base, "decisions": {"0": {"decision": "applicable"}}})
        self.assertEqual(no_reason.status_code, 400)
        done = self.case_call(action="confirm_register", case_id=str(case.pk),
                              data={**base, "decisions": {"0": {"decision": "needs_review"}}})
        self.assertEqual(done.status_code, 200, done.data)
        entries = done.data["case"]["register"]["entries"]
        edition = entries[0]["edition"]
        from core.models import RequirementNode
        self.assertEqual(edition["assessable_requirements"],
                         RequirementNode.objects.filter(framework=self.framework, assessable=True).count())
        self.assertEqual(len(edition["requirements_sha256"]), 64)
        self.assertEqual((entries[0]["status"], entries[1]["status"]),
                         ("selected", "pending_legal_or_regulatory_review"))
        self.assertTrue(EngagementExecution.objects.filter(engagement=case, stage=hs.REGISTER_STAGE).exists())

    # -- step 5 ---------------------------------------------------------------------------------

    def ready_for_scope(self):
        case = self.mandated()
        self.decide_all(case)
        self.stored_profile(case)
        hs.confirm_profile(self.c.admin, case.pk, assumptions=[], drop=[])
        hs.confirm_register(self.c.admin, case.pk, rationale="Selected by management for this assessment.",
                            owner="IT Team", questions=[], decisions={})
        return case

    def test_step5_proposal_lists_the_records_and_limitations_are_separate_from_exclusions(self):
        case = self.mandated()
        early = self.case_call(action="scope_draft", case_id=str(case.pk))
        self.assertEqual((early.status_code, early.data["code"]), (409, "register_required"))
        case = self.ready_for_scope()
        draft = self.case_call(action="scope_draft", case_id=str(case.pk)).data["result"]
        self.assertEqual(draft["locations"], [])
        self.assertEqual(sorted(draft["departments"]), ["Customer Service", "Finance", "HR", "IT"])
        self.assertEqual((len(draft["processes"]), len(draft["systems"]), len(draft["third_parties"])), (8, 12, 3))
        self.assertEqual(draft["information"], ["Customer data"])
        fields = scope_fields()
        missing = self.case_call(action="submit_scope", case_id=str(case.pk),
                                 data={"fields": {**fields, "limitations": [{"text": "No live production testing"}]}})
        self.assertEqual((missing.status_code, missing.data["code"]), (400, "limitations"))
        backwards = self.case_call(action="submit_scope", case_id=str(case.pk),
                                   data={"fields": {**fields, "reference_date": "2026-11-01"}})
        self.assertEqual((backwards.status_code, backwards.data["code"]), (400, "evidence_period"))
        done = self.case_call(action="submit_scope", case_id=str(case.pk), data={"fields": fields})
        self.assertEqual(done.status_code, 200, done.data)
        scope = done.data["case"]["scope"]
        self.assertEqual(scope["fields"]["limitations"], fields["limitations"])
        self.assertEqual(scope["fields"]["exclusions"], fields["exclusions"])
        text = scope["request_notes"]
        self.assertIn("\nLimitations: No live production testing (impact:", text)
        self.assertIn("\nExclusions: Office cleaning services (reason: No access to information;", text)
        self.assertIn("Reference date (every date-based check uses it): 2026-12-01", text)

    def test_step5_the_mandates_sponsor_approves_the_scope_through_the_native_flow(self):
        from core.models import ValidationFlow

        case = self.ready_for_scope()
        self.case_call(action="submit_scope", case_id=str(case.pk), data={"fields": scope_fields()})
        view = self.view(case)
        flow = ValidationFlow.objects.get(pk=view["scope"]["flow_id"])
        self.assertEqual((flow.requester, flow.approver, flow.status), (self.c.admin, self.sponsor, "submitted"))
        self.assertFalse(view["scope_in_force"])
        self.assertTrue(view["steps_3_4_locked"])
        self.assertEqual(self.case_call(action="decide", flow_id=str(flow.pk), decision="accept").status_code, 403)
        self.assertEqual(self.case_call(user=self.other, action="decide", flow_id=str(flow.pk),
                                        decision="accept").status_code, 403)
        approvals = self.case_call(user=self.sponsor, action="get").data["approvals"]
        self.assertEqual({(a["kind"], a["status"]) for a in approvals}, {("mandate", "accepted"), ("scope", "submitted")})
        accepted = self.case_call(user=self.sponsor, action="decide", flow_id=str(flow.pk), decision="accept")
        self.assertEqual((accepted.status_code, accepted.data["mandate"]["kind"]), (200, "scope"))
        view = self.view(case)
        self.assertTrue(view["scope_in_force"])
        self.assertEqual(view["reference_date"], "2026-12-01")
        self.assertEqual([e["type"] for e in view["scope"]["events"]], ["submitted", "accepted"])
        locked = self.case_call(action="confirm_profile", case_id=str(case.pk), data={})
        self.assertEqual((locked.status_code, locked.data["code"]), (409, "scope_open"))
        # the scope rests on the exact profile: a changed profile digest voids it
        case.refresh_from_db()
        plan = case.plan
        plan["handbook"]["profile"]["sha256"] = "0" * 64
        case.plan = plan
        case.save(update_fields=["plan"])
        self.assertFalse(hs.scope_state(case)["in_force"])

    def test_step5_change_request_prefills_the_scope_and_shows_the_note(self):
        case = self.ready_for_scope()
        self.case_call(action="submit_scope", case_id=str(case.pk), data={"fields": scope_fields()})
        flow_id = self.view(case)["scope"]["flow_id"]
        self.case_call(user=self.sponsor, action="decide", flow_id=flow_id, decision="request_change",
                       notes="Add the data center as a location.")
        scope = self.view(case)["scope"]
        self.assertEqual((scope["status"], scope["change_note"]["notes"]), ("change_requested", "Add the data center as a location."))
        self.assertEqual(scope["fields"]["locations"], ["Head office (test)"])
        again = self.case_call(action="submit_scope", case_id=str(case.pk), data={"fields": {
            **scope_fields(), "locations": ["Head office (test)", "Data center (test)"]}})
        self.assertEqual(again.status_code, 200, again.data)
        self.assertEqual((again.data["case"]["scope"]["flow_id"], again.data["case"]["scope"]["status"]),
                         (flow_id, "submitted"))

    # -- R4, approval before checks, R3 ---------------------------------------------------------

    def test_r4_criteria_are_confirmed_with_who_and_when_and_an_edit_is_a_new_confirmation(self):
        case = self.mandated()
        bad = self.case_call(action="confirm_criteria", case_id=str(case.pk),
                             data={"values": {"log_review_max_age_days": "0"}})
        self.assertEqual(bad.status_code, 400)
        first = self.case_call(action="confirm_criteria", case_id=str(case.pk), data={"values": {}}).data["case"]
        self.assertEqual(first["criteria"]["values"]["log_review_max_age_days"], 30)
        self.assertEqual(first["criteria"]["confirmed_by_email"], self.c.admin.email)
        self.assertTrue(first["criteria"]["confirmed_at"])
        second = self.case_call(action="confirm_criteria", case_id=str(case.pk),
                                data={"values": {"log_review_max_age_days": "45"}}).data["case"]
        self.assertEqual((second["criteria"]["values"]["log_review_max_age_days"], second["criteria"]["version"]), (45, 2))
        self.assertEqual(len(hc._hb(case.__class__.objects.get(pk=case.pk))["previous_criteria"]), 1)
        self.assertEqual(EngagementExecution.objects.filter(engagement=case, stage=hs.CRITERIA_STAGE).count(), 2)

    def test_checks_run_only_after_the_scope_is_approved_and_the_criteria_confirmed(self):
        case = self.ready_for_scope()
        dom = str(self.domain.pk)
        self.call(DiscoverView, action="files", domain_id=dom)
        refused = self.call(DiscoverView, action="run", domain_id=dom)
        self.assertEqual((refused.status_code, refused.data["code"]), (409, "scope_required"))
        self.case_call(action="submit_scope", case_id=str(case.pk), data={"fields": scope_fields()})
        self.assertEqual(self.call(DiscoverView, action="run", domain_id=dom).data["code"], "scope_required")
        self.case_call(user=self.sponsor, action="decide", flow_id=self.view(case)["scope"]["flow_id"],
                       decision="accept")
        self.assertEqual(self.call(DiscoverView, action="run", domain_id=dom).data["code"], "criteria_required")
        hs.confirm_criteria(self.c.admin, case.pk, values={"log_review_max_age_days": "45"})
        ok = self.call(DiscoverView, action="run", domain_id=dom, assumptions={"log_review_max_age_days": "45"})
        self.assertEqual((ok.status_code, ok.data["reference_date"]), (200, "2026-12-01"))
        other = self.call(DiscoverView, action="run", domain_id=dom, assumptions={"log_review_max_age_days": "60"})
        self.assertEqual((other.status_code, other.data["code"]), (409, "criteria_not_confirmed"))

    def test_r3_every_date_check_uses_the_case_reference_date_never_the_system_date(self):
        """SecurePrint (DUMMY), last assessed 2025-12-02: 364 days before the case date 2026-12-01 (within 365);
        370 days before the system date 2026-12-07 (would wrongly fail)."""
        clock = datetime(2026, 12, 7, 10, 0, tzinfo=dt_timezone.utc)
        dom = str(self.domain.pk)
        with patch("django.utils.timezone.now", return_value=clock):
            case = self.mandated()
            approve_scope(self.c.admin, case, self.sponsor, reference="2026-12-01")
            self.call(DiscoverView, action="files", domain_id=dom)
            sources = dv.load_sources(self.c.admin, dom, None)
            fid = {f.name: f.file_id for f in sources["files"].values()}
            plans = [
                {"file": fid["supplier_register.xlsx"], "requirement_ref": "A.5.22", "check_type": "stale_date",
                 "assumption": "record_review_max_age_days",
                 "parameters": {"date_column": "Last security assessment", "mode": "each"}},
                {"file": fid["vulnerability_scan_2026-11.csv"], "requirement_ref": "A.8.8", "check_type": "open_too_long",
                 "assumption": "critical_vulnerability_max_open_days",
                 "parameters": {"days_column": "days_open", "status_column": "status", "open_values": ["Open"],
                                "where_column": "severity", "where_values": ["Critical"]}},
                {"file": fid["information_security_policy.pdf"], "requirement_ref": "A.5.36",
                 "check_type": "document_field", "assumption": "policy_review_max_age_days",
                 "parameters": {"label": "Last review", "mode": "older_than"}}]
            for plan in plans:
                hs.work_put(self.c.admin, case, "discovery", None, plan["file"], {"file": plan["file"], "plans": [plan]})
            with patch.object(dc, "run_check", wraps=dc.run_check) as run_check:
                run = self.call(DiscoverView, action="run", domain_id=dom)
        self.assertEqual(run.status_code, 200, run.data)
        self.assertEqual(run.data["dropped"], [])
        self.assertEqual(sorted(c["plan"]["check_type"] for c in run.data["checks"]),
                         ["document_field", "open_too_long", "stale_date"])
        self.assertEqual({call.kwargs["reference_date"] for call in run_check.call_args_list}, {date(2026, 12, 1)})
        self.assertEqual({c["reference_date"] for c in run.data["checks"]}, {"2026-12-01"})
        supplier = next(c for c in run.data["checks"] if c["plan"]["check_type"] == "stale_date")
        failing_rows = {u["locator"]["row"] for u in supplier["result"]["failing_units"]}
        self.assertNotIn(7, failing_rows)  # SecurePrint row: 364 days, within 365
        self.assertEqual(failing_rows, {2, 5})  # Nile (never assessed) and Bright Office Cleaning (456 days)
        # the same check on the system date would wrongly fail SecurePrint
        with_clock = dv.run_plans(plans[:1], sources, dv.framework_refs(self.c.admin, self.framework)[1],
                                  dv.resolve_assumptions(), date(2026, 12, 7))
        self.assertIn(7, {u["locator"]["row"] for u in with_clock["checks"][0]["result"]["failing_units"]})
        stored = self.view(case)["work"]["discovery"]
        self.assertEqual(stored["result"]["reference_date"], "2026-12-01")

    def test_s2_writes_no_grc_business_record(self):
        before = grc_state()
        case = self.mandated()
        approve_scope(self.c.admin, case, self.sponsor)
        self.assertEqual(grc_state(), before)
