"""S3 (handbook steps 6, 7): stakeholder register and RACI from the platform's users and Teams (one accountable
role per activity, real names only), project plan, initial DRL, kickoff agenda and minutes template (a meeting is
never marked as held), and Q20 (from a confirmed RACI on, a mandate or scope request goes only to its sponsor).
Test DB only; no model call."""
import copy
import io
import shutil
import tempfile
from datetime import timedelta

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIRequestFactory, force_authenticate

from ai_onboarding import handbook_case as hc
from ai_onboarding import handbook_plan as hp
from ai_onboarding.fixtures.dummy_nawras import dataset as ds
from ai_onboarding.handbook_case_views import HandbookCaseView
from ai_onboarding.models import EngagementExecution
from ai_onboarding.tests.handbook_fixtures import FIELDS, approve_scope, grant_mandate
from ai_onboarding.tests.test_discovery import load_iso27001
from ai_onboarding.tests.test_native_capability_check import _Context, grc_state
from ai_onboarding.tests.test_risk_rating import iso_matrix

MEDIA = tempfile.mkdtemp(prefix="handbook-plan-media-")


@override_settings(MEDIA_ROOT=MEDIA)
class HandbookPlanTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from iam.models import Folder, User

        cls.c = _Context.build()
        iso_matrix()
        call_command("seed_dummy_nawras", stdout=io.StringIO())
        cls.domain = Folder.objects.get(name=ds.DOMAIN)
        cls.sponsor = User.objects.get(email=ds.SPONSOR[3])
        cls.other = User.objects.get(email=ds.APPROVERS[0][3])  # U-01, IT Team leader
        cls.framework = load_iso27001()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    # -- helpers --------------------------------------------------------------------------------

    def call(self, user=None, **data):
        request = APIRequestFactory().post("/", data, format="json")
        force_authenticate(request, user=user or self.c.admin)
        return HandbookCaseView.as_view()(request)

    def scoped(self):
        case, _flow = grant_mandate(self.c.admin, self.domain, self.framework, self.sponsor)
        approve_scope(self.c.admin, case, self.sponsor)
        return case

    def draft(self, case):
        res = self.call(action="raci_draft", case_id=str(case.pk))
        self.assertEqual(res.status_code, 200, res.data)
        return res.data["result"]

    def confirm(self, case, draft, **change):
        body = {"stakeholders": draft["stakeholders"], "activities": draft["activities"], **change}
        return self.call(action="confirm_raci", case_id=str(case.pk), data=body)

    def with_raci(self):
        case = self.scoped()
        res = self.confirm(case, self.draft(case))
        self.assertEqual(res.status_code, 200, res.data)
        return case

    def plan_draft(self, case, start="2027-01-04"):
        res = self.call(action="plan_draft", case_id=str(case.pk), data={"start_date": start})
        self.assertEqual(res.status_code, 200, res.data)
        plan = res.data["result"]
        if not plan["drl"]:
            plan["drl"] = [{"request": "Access review records for the evidence period.", "owner": "S2",
                            "due": "2027-01-11"}]
        return plan

    def confirm_plan(self, case, plan):
        return self.call(action="confirm_plan", case_id=str(case.pk), data={"plan": plan})

    # -- step 6 ---------------------------------------------------------------------------------

    def test_step6_needs_the_approved_scope(self):
        case, _flow = grant_mandate(self.c.admin, self.domain, self.framework, self.sponsor)
        res = self.call(action="raci_draft", case_id=str(case.pk))
        self.assertEqual((res.status_code, res.data["code"]), (409, "scope_required"))

    def test_raci_proposal_comes_from_platform_users_and_teams_with_real_names_only(self):
        from iam.models import User

        draft = self.draft(self.scoped())
        rows = draft["stakeholders"]
        self.assertEqual([r["kind"] for r in rows[:2]], ["sponsor", "lead"])
        self.assertEqual(rows[0]["user_id"], str(self.sponsor.pk))
        teams = [r for r in rows if r["kind"] == "team"]
        self.assertEqual(len(teams), 4)
        leaders = {f"{a[1]} {a[2]}" for a in ds.APPROVERS}
        self.assertEqual({t["person"] for t in teams}, leaders)  # the team leaders set in S0
        names = {" ".join(p for p in (u.first_name, u.last_name) if p) or u.email for u in User.objects.all()}
        self.assertTrue(all(r["person"] in names for r in rows if r["person"]))  # no invented person
        for activity in draft["activities"]:  # the proposal itself passes the one-accountable check
            self.assertEqual(sum(1 for c in activity["cells"].values() if c in ("A", "A/R")), 1, activity)

    def test_a_raci_with_two_accountable_roles_is_refused(self):
        case = self.scoped()
        draft = self.draft(case)
        two = copy.deepcopy(draft["activities"])
        two[0]["cells"]["S2"] = "A"  # sponsor A and lead A on the same activity
        res = self.confirm(case, draft, activities=two)
        self.assertEqual((res.status_code, res.data["code"]), (400, "accountable"))
        self.assertIn("2 accountable roles", res.data["detail"])
        none = copy.deepcopy(draft["activities"])
        none[0]["cells"] = {"S2": "R"}
        res = self.confirm(case, draft, activities=none)
        self.assertEqual((res.status_code, res.data["code"]), (400, "accountable"))
        nobody = copy.deepcopy(draft["stakeholders"])
        team = next(s for s in nobody if s["kind"] == "team")
        team["user_id"] = None  # an accountable role with no named person
        res = self.confirm(case, draft, stakeholders=nobody)
        self.assertEqual((res.status_code, res.data["code"]), (400, "accountable"))
        self.assertFalse(EngagementExecution.objects.filter(engagement=case, stage=hp.RACI_STAGE).exists())

    def test_raci_people_are_platform_users_and_team_members_and_the_sponsor_is_the_mandates(self):
        case = self.scoped()
        draft = self.draft(case)
        outsider = copy.deepcopy(draft["stakeholders"])
        next(s for s in outsider if s["kind"] == "team")["user_id"] = str(self.sponsor.pk)  # not a team member
        res = self.confirm(case, draft, stakeholders=outsider)
        self.assertEqual((res.status_code, res.data["code"]), (400, "membership"))
        wrong = copy.deepcopy(draft["stakeholders"])
        wrong[0]["user_id"] = str(self.other.pk)
        res = self.confirm(case, draft, stakeholders=wrong)
        self.assertEqual((res.status_code, res.data["code"]), (400, "sponsor"))
        typed = copy.deepcopy(draft["stakeholders"])
        typed[0]["person"] = "Somebody Invented"  # a name typed by the page is never stored
        res = self.confirm(case, draft, stakeholders=typed)
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["result"]["stakeholders"][0]["person"], f"{ds.SPONSOR[1]} {ds.SPONSOR[2]}")
        self.assertEqual(res.data["case"]["raci_sponsor_id"], str(self.sponsor.pk))

    # -- Q20 ------------------------------------------------------------------------------------

    def test_after_the_raci_a_mandate_to_anyone_but_the_raci_sponsor_is_refused(self):
        case = self.with_raci()
        hc.decide_mandate(self.sponsor, case.plan["handbook"]["mandate"]["flow_id"], decision="revoke",
                          notes="Test: a new mandate is needed.")
        until = (timezone.localdate() + timedelta(days=60)).isoformat()
        refused = self.call(action="submit_mandate", case_id=str(case.pk), fields=FIELDS,
                            approver_id=str(self.other.pk), valid_until=until)
        self.assertEqual((refused.status_code, refused.data["code"]), (409, "approver_not_raci_sponsor"))
        ok = self.call(action="submit_mandate", case_id=str(case.pk), fields=FIELDS,
                       approver_id=str(self.sponsor.pk), valid_until=until)
        self.assertEqual(ok.status_code, 200, ok.data)
        case.refresh_from_db()
        with self.assertRaises(hc.CaseError) as scope:  # the scope request follows the same rule
            hp.check_approver(case.plan["handbook"], self.other.pk, "scope request")
        self.assertEqual(scope.exception.code, "approver_not_raci_sponsor")

    def test_before_the_raci_the_first_mandate_keeps_the_s1_rule(self):
        case, _flow = grant_mandate(self.c.admin, self.domain, self.framework, self.other)  # not the sponsor
        self.assertTrue(hc.mandate_state(case)["in_force"])
        self.assertIsNone(hp.raci_sponsor_id(case.plan["handbook"]))

    # -- step 7 ---------------------------------------------------------------------------------

    def test_step7_needs_the_raci(self):
        case = self.scoped()
        res = self.call(action="plan_draft", case_id=str(case.pk), data={"start_date": "2027-01-04"})
        self.assertEqual((res.status_code, res.data["code"]), (409, "raci_required"))

    def test_step7_proposal_has_owners_dates_dependencies_milestones_and_a_planned_kickoff(self):
        plan = self.plan_draft(self.with_raci())
        tasks = plan["tasks"]
        self.assertEqual(len(tasks), 8)
        self.assertEqual(tasks[0]["name"], "Authorization, scope, kickoff and requests")
        self.assertEqual([t["depends_on"] for t in tasks[1:3]], [["T1"], ["T2"]])
        self.assertEqual([t["key"] for t in tasks if t["milestone"]], ["T1", "T8"])
        self.assertTrue(all(t["owner"] for t in tasks))
        self.assertEqual(plan["kickoff"]["status"], "planned")
        agenda = " ".join(plan["kickoff"]["agenda"])
        self.assertIn("not a certification", agenda)
        self.assertIn("Confidentiality: " + FIELDS["confidentiality"], agenda)

    def test_a_meeting_is_never_marked_as_held(self):
        case = self.with_raci()
        plan = self.plan_draft(case)
        for change in ({"status": "held"}, {"held_at": "2027-01-04"}, {"minutes": "Agreed."},
                       {"decisions": ["Scope agreed"]}):
            bad = copy.deepcopy(plan)
            bad["kickoff"].update(change)
            res = self.confirm_plan(case, bad)
            self.assertEqual((res.status_code, res.data["code"]), (400, "meeting_not_held"), change)
        bad = copy.deepcopy(plan)
        bad["minutes_template"] = {"status": "confirmed"}
        res = self.confirm_plan(case, bad)
        self.assertEqual((res.status_code, res.data["code"]), (400, "meeting_not_held"))
        before = grc_state()
        res = self.confirm_plan(case, plan)
        self.assertEqual(res.status_code, 200, res.data)
        saved = res.data["result"]
        self.assertEqual(saved["kickoff"]["status"], "planned")
        self.assertEqual(saved["minutes_template"]["status"], "template")
        self.assertIn("has not been held", saved["minutes_template"]["note"])
        self.assertEqual([f["field"] for f in saved["minutes_template"]["fields"]], list(hp.MINUTES_FIELDS))
        self.assertTrue(res.data["case"]["plan_current"])
        self.assertEqual(grc_state(), before)  # no native task, meeting or other GRC record is written

    def test_step7_checks_owners_dependencies_and_dates(self):
        case = self.with_raci()
        plan = self.plan_draft(case)
        for mutate, code in (
                (lambda p: p["tasks"][1].update(owner="S99"), "owner"),
                (lambda p: p["tasks"][0].update(depends_on=["T8"]), "dependencies"),
                (lambda p: p["tasks"][2].update(start=p["tasks"][0]["start"]), "dependencies"),
                (lambda p: p["tasks"][0].update(end="2026-12-01"), "dates"),
                (lambda p: [t.update(milestone=False) for t in p["tasks"]], "milestones"),
                (lambda p: p.update(drl=[]), "drl")):
            bad = copy.deepcopy(plan)
            mutate(bad)
            res = self.confirm_plan(case, bad)
            self.assertEqual((res.status_code, res.data["code"]), (400, code), code)

    def test_a_new_raci_version_marks_the_plan_as_not_current(self):
        case = self.with_raci()
        self.assertEqual(self.confirm_plan(case, self.plan_draft(case)).status_code, 200)
        draft = self.call(action="get", case_id=str(case.pk)).data["case"]["raci"]
        activities = draft["activities"] + [{"activity": "Receive the final report", "cells": {"S1": "A", "S2": "R"}}]
        res = self.confirm(case, draft, activities=activities)
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["result"]["version"], 2)
        self.assertFalse(res.data["case"]["plan_current"])

    # -- kickoff agenda lines (no mid-word cut) ---------------------------------------------------

    def test_a_short_agenda_line_is_kept_whole(self):
        self.assertEqual(hp.fit_line("  Why the   assessment is happening: to decide.  "),
                         "Why the assessment is happening: to decide.")

    def test_a_long_agenda_line_is_cut_after_its_last_full_sentence(self):
        sentence = "The assessment supports the budget decision of management. "
        fit = hp.fit_line(sentence * 60, limit=200)
        self.assertTrue(fit.endswith("management. …"), fit)
        self.assertLessEqual(len(fit), 200)
        self.assertTrue(fit[:-2].rstrip().endswith("."))
        no_end = hp.fit_line("word " * 100, limit=53)
        self.assertEqual(no_end, " ".join(["word"] * 10) + " …")  # last whole word, never a part of one

    def test_the_approved_objective_stays_whole_in_the_agenda_and_after_confirm(self):
        case = self.with_raci()
        objective = " ".join(f"Sentence {n} explains why management needs this assessment to maintain specific "
                             "controls." for n in range(1, 16))  # about 1,300 characters (the old cut was 600)
        case.refresh_from_db()
        case.plan["handbook"]["objective"]["text"] = objective
        case.save(update_fields=["plan"])
        plan = self.plan_draft(case)
        self.assertEqual(plan["kickoff"]["agenda"][0], "Why the assessment is happening: " + objective)
        long_item = "Extra item. " * 300  # 3,600 characters: over the safety limit
        plan["kickoff"]["agenda"].append(long_item)
        res = self.confirm_plan(case, plan)
        self.assertEqual(res.status_code, 200, res.data)
        agenda = res.data["result"]["kickoff"]["agenda"]
        self.assertEqual(agenda[0], "Why the assessment is happening: " + objective)
        self.assertTrue(agenda[-1].endswith("Extra item. …"), agenda[-1][-40:])
        self.assertLessEqual(len(agenda[-1]), hp.AGENDA_LINE_MAX)

    # -- initial DRL owners follow the RACI (HB p.6-7) ---------------------------------------------

    def record(self, name):
        from core.models import Asset

        asset = Asset.objects.get(name=f"{name} (DUMMY)", folder=self.domain)
        return {"kind": "asset", "id": str(asset.pk), "name": asset.name}

    def with_requests(self, case, requests):
        case.refresh_from_db()
        case.plan["handbook"]["profile"]["context_requests"] = requests
        case.save(update_fields=["plan"])

    def raci_rows(self, case):
        case.refresh_from_db()
        rows = case.plan["handbook"]["raci"]["stakeholders"]
        return {s["role"]: s["key"] for s in rows}, next(s["key"] for s in rows if s["kind"] == "lead")

    def test_a_data_request_goes_to_the_raci_a_r_of_the_team_that_owns_its_record(self):
        case = self.with_raci()
        wallet = self.record("Production wallet database")  # owned by the IT Team in the dummy data
        self.with_requests(case, [{"text": "Encryption status of the production wallet database.", "by_code": False,
                                   "records": [wallet]}])
        plan = self.plan_draft(case)
        keys, lead = self.raci_rows(case)
        item = plan["drl"][0]
        self.assertEqual(item["owner"], keys["IT Team (DUMMY)"])
        self.assertEqual(item["owner_note"], 'from the RACI: A/R on "Provide the records and evidence of IT Team (DUMMY)"')
        self.assertEqual({t["owner"] for t in plan["tasks"]}, {lead})  # the 8 tasks stay with the lead
        res = self.confirm_plan(case, plan)
        self.assertEqual(res.status_code, 200, res.data)
        saved = res.data["result"]["drl"][0]
        self.assertEqual((saved["owner"], saved["owner_note"], saved["records"]),
                         (keys["IT Team (DUMMY)"], item["owner_note"], [wallet]))
        changed = copy.deepcopy(plan)
        changed["drl"][0].update(owner=lead, owner_note="from the RACI: forged by the page")
        res = self.confirm_plan(case, changed)
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["result"]["drl"][0]["owner_note"], hp.OWNER_SET)  # recomputed, never taken

    def test_a_data_request_stays_with_the_lead_when_the_rule_gives_no_single_owner(self):
        case = self.with_raci()
        wallet, payroll = self.record("Production wallet database"), self.record("Payroll data")
        backup = self.record("Backup server")  # no owner recorded in the dummy data
        self.with_requests(case, [
            {"text": "Who owns the backup server and its restore tests?", "by_code": True, "records": [backup]},
            {"text": "Which systems support the wallet and the payroll?", "by_code": True, "records": [wallet, payroll]},
            {"text": "Records of a deleted asset in the evidence period.", "by_code": True,
             "records": [{"kind": "asset", "id": "00000000-0000-0000-0000-000000000000", "name": "Gone"}]}])
        plan = self.plan_draft(case)
        _keys, lead = self.raci_rows(case)
        self.assertEqual([d["owner"] for d in plan["drl"]], [lead, lead, lead])
        notes = [d["owner_note"] for d in plan["drl"]]
        self.assertTrue(all(n.startswith(hp.OWNER_TBD + ":") for n in notes), notes)
        self.assertIn("no owning team is recorded for Backup server (DUMMY)", notes[0])
        self.assertIn("2 teams", notes[1])
        self.assertIn("not a record of this organization", notes[2])
        res = self.confirm_plan(case, plan)
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual([d["owner_note"] for d in res.data["result"]["drl"]], notes)

    def test_old_requests_without_record_ids_go_to_the_lead_and_a_confirmed_plan_never_changes_by_itself(self):
        case = self.with_raci()
        self.with_requests(case, [{"text": "Owner not recorded for an asset (A3).", "by_code": True}])  # S3 shape
        plan = self.plan_draft(case)
        _keys, lead = self.raci_rows(case)
        self.assertEqual((plan["drl"][0]["owner"], plan["drl"][0]["records"]), (lead, []))
        self.assertTrue(plan["drl"][0]["owner_note"].startswith(hp.OWNER_TBD))
        old = copy.deepcopy(plan)
        for d in old["drl"]:  # a plan confirmed before this change: no note and no records
            d.pop("owner_note"), d.pop("records")
        self.assertEqual(self.confirm_plan(case, old).status_code, 200)
        case.refresh_from_db()
        confirmed = copy.deepcopy(case.plan["handbook"]["project_plan"])
        self.with_requests(case, [{"text": "Encryption status of the production wallet database.", "by_code": False,
                                   "records": [self.record("Production wallet database")]}])
        new = self.plan_draft(case)  # the new owner appears in the draft only
        keys, _lead = self.raci_rows(case)
        self.assertEqual(new["drl"][0]["owner"], keys["IT Team (DUMMY)"])
        case.refresh_from_db()
        self.assertEqual(case.plan["handbook"]["project_plan"], confirmed)
        self.assertEqual(self.call(action="get", case_id=str(case.pk)).data["case"]["project_plan"]["version"], 1)

    def test_step3_requests_carry_the_record_ids_of_the_stored_run(self):
        from ai_onboarding import handbook_scope as hs

        case = self.scoped()
        backup = self.record("Backup server")
        hs.work_put(self.c.admin, case, "understand", None, "scope", {"kind": "scope", "missing_information": [
            {"text": "Owner not recorded for Backup server (DUMMY) (A3).", "by_code": True,
             "sources": [{"id": backup["id"], "cite": "A3", "kind": "asset", "name": backup["name"]},
                         {"id": "F2:row2", "cite": "F2", "kind": "file", "name": "asset_inventory.xlsx"}]},
            {"text": "The retention policy is not defined.", "by_code": False}]})
        case.refresh_from_db()
        requests = hs.profile_preview(self.c.admin, case)["context_requests"]
        by_text = {r["text"]: r for r in requests}
        self.assertEqual(by_text["Owner not recorded for Backup server (DUMMY) (A3)."]["records"], [backup])
        self.assertEqual(by_text["The retention policy is not defined."]["records"], [])
        overview = [r for r in requests if r.get("about")]
        self.assertTrue(overview)
        for r in overview:  # the process overview questions name their assets by id too
            self.assertEqual([x["name"] for x in r["records"]], r["about"])

    # -- kickoff minutes: the scope is agreed once its approval is in force (7f) -------------------

    def test_the_minutes_say_the_scope_is_agreed_when_it_is_accepted(self):
        case = self.with_raci()
        res = self.confirm_plan(case, self.plan_draft(case))
        self.assertEqual(res.status_code, 200, res.data)
        fields = {f["field"]: f["proposed"] for f in res.data["result"]["minutes_template"]["fields"]}
        case.refresh_from_db()
        ref = case.plan["handbook"]["scope"]["ref_id"]
        sponsor = next(s["person"] for s in case.plan["handbook"]["raci"]["stakeholders"] if s["kind"] == "sponsor")
        self.assertTrue(fields["Agreed scope"].startswith(f"agreed: scope {ref} accepted by {sponsor} on "),
                        fields["Agreed scope"])
        self.assertNotIn("proposed", fields["Agreed scope"])
        hb = case.plan["handbook"]  # without an approval in force the template keeps "proposed"
        self.assertTrue(hp.minutes_template(hb, hb["project_plan"]["kickoff"], hb["project_plan"]["tasks"])
                        ["fields"][3]["proposed"].startswith("proposed: "))
