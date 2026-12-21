"""S6 (handbook steps 16-17): existing controls and risk evaluation on the server-side case. Nothing is written to a
platform record (Q2) and no finding is created. Test DB only; the model is a fake."""
from unittest.mock import patch

from django.test import override_settings

from ai_onboarding import handbook_controls as hctl
from ai_onboarding.tests import test_handbook_risk as thr
from ai_onboarding.tests.test_native_capability_check import grc_state

REASON = "threat does not match the supplier weakness"


@override_settings(MEDIA_ROOT=thr.MEDIA)
class HandbookControlsBase(thr.HandbookRiskBase):
    draft = thr.HandbookWeaknessTests.draft
    confirmed_steps_13_14 = thr.HandbookScenarioTests.confirmed_steps_13_14

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        thr.load_catalogue()

    def confirmed_step_15(self):
        """Steps 12-15 confirmed through the real service: two scenarios on the customer records, the second one
        dropped by the lead (a dropped scenario is never evaluated, Q1)."""
        case, t, w = self.confirmed_steps_13_14()
        _draft, fields = self.methodology_fields(case)
        flow_id = self.ok(action="submit_methodology", case_id=str(case.pk), data={"fields": fields})["case"][
            "methodology"]["flow_id"]
        self.ok(self.sponsor, action="decide", flow_id=flow_id, decision="accept")
        cr = "Customer records (DUMMY)"

        def scen(ref, summary):
            return {"threat": t[(cr, ref)], "weakness": w["supplier"], "summary": summary,
                    "consequence": "exposure of customer data", "existing": "new", "why": "Remote access."}

        answer = lambda p: ({"scenarios": [scen("ICT-003", "Customer data exposure via the call center"),  # noqa
                                           scen("ICT-001", "Ransomware on the customer records")]}
                            if p["asset"]["name"] == cr else {"scenarios": []})
        d1, d2 = (x["key"] for x in thr.run_all(self, "scenarios_draft", case, sel=thr.scripted(answer))["items"])
        self.ok(action="confirm_scenarios", case_id=str(case.pk), data={"drop": {d2: REASON}})
        case.refresh_from_db()
        return case, t, w

    def inventory(self, case, answer=None):
        """Step 16 until every control is planned; by default the AI finds no check (parts empty)."""
        sel = thr.scripted(answer or (lambda p: {"parts": [], "why": "No listed check tests this claim."}))
        return thr.run_all(self, "controls_draft", case, sel=sel), sel

    @staticmethod
    def option(p, check, words):
        """The id of a listed check of the payload whose description holds all the words."""
        return next(c["id"] for f in p["files"] for c in f["checks"]
                    if c["check"] == check and all(w in c["on"] for w in words))


class HandbookControlInventoryTests(HandbookControlsBase):
    def test_step_16_needs_the_confirmed_scenarios_of_step_15(self):
        case = self.with_classification()
        res = self.call(action="controls_draft", case_id=str(case.pk))
        self.assertEqual((res.status_code, res.data["code"]), (409, "scenarios_required"))

    def test_the_inventory_reads_the_records_and_states_the_implementation_in_the_handbook_words(self):
        from core.models import Finding

        case, _t, _w = self.confirmed_step_15()
        before, records, findings = grc_state(), thr.risk_records(), Finding.objects.count()
        draft, _sel = self.inventory(case)
        inv = {c["key"]: c for c in draft["inventory"]}
        self.assertEqual(draft["counts"], {"controls": 13, "documents": 8, "reported": 19, "planned": 1,
                                           "in_progress": 1})
        self.assertEqual((inv["C-01"]["implementation"], inv["C-01"]["risks"]), ("reported", ["R-06"]))
        self.assertIn("not taken at face value (HB p.16)", inv["C-01"]["implementation_text"])
        self.assertEqual((inv["C-13"]["implementation"], inv["C-13"]["eta"], inv["C-13"]["planned_for"]),
                         ("planned", "2027-03-31", ["R-06"]))
        self.assertEqual(inv["C-13"]["implementation_text"], hctl.IMPLEMENTATION["planned"])
        self.assertIn("do not count as currently implemented", inv["C-13"]["implementation_text"])
        self.assertEqual((inv["P-04"]["implementation"], inv["P-04"]["document"]), ("in_progress", True))
        self.assertEqual(inv["C-03"]["risks"], ["R-01"])
        self.assertIn(next(c[6] for c in thr.ds.CONTROLS if c[0] == "C-03"), inv["C-03"]["claim"])
        # The scenarios evaluated: the prior register (platform, read only) and the active scenarios of step 15.
        sc = {s["key"]: s for s in draft["scenarios"]}
        self.assertEqual(sorted(k for k in sc if k.startswith("R-")),
                         ["R-01", "R-02", "R-03", "R-05", "R-06", "R-07", "R-08", "R-09"])
        self.assertEqual([k for k in sc if k.startswith("RS-")], ["RS-001"])  # the dropped one is not evaluated
        self.assertEqual((sc["R-06"]["controls"], sc["R-06"]["planned_controls"]), (["C-01"], ["C-13"]))
        m = thr.hr.matrix_view()
        # R-01 is 2 x 3 in the register (positions 1-5): the stored rating is read, never changed.
        self.assertEqual(sc["R-01"]["stored_current"],
                         {"likelihood": m["likelihood"][1]["label"], "impact": m["impact"][2]["label"],
                          "level": m["grid"][1][2]})
        self.assertIsNone(sc["R-01"]["stored_inherent"])
        self.assertEqual((sc["RS-001"]["origin"], sc["RS-001"]["assets"][0]["name"]),
                         ("case", "Customer records (DUMMY)"))
        self.assertEqual((grc_state(), thr.risk_records(), Finding.objects.count()), (before, records, findings))


class HandbookCheckPlanTests(HandbookControlsBase):
    def test_the_ai_picks_listed_checks_code_refuses_a_bad_pick_and_the_lead_edits_the_plan(self):
        case, _t, _w = self.confirmed_step_15()
        before, records = grc_state(), thr.risk_records()
        tries = {}

        def answer(p):
            key = p["control"]["key"]
            tries[key] = tries.get(key, 0) + 1
            if key == "C-01":
                return {"parts": [{"part": "multi-factor authentication", "assumption": "control_coverage_min_percent",
                                   "option": self.option(p, "ratio_threshold", ["mfa_active"])}], "why": "MFA column."}
            if key == "C-02" and tries[key] == 1:  # words that are not in the claim: refused, asked again
                return {"parts": [{"part": "endpoint protection agents", "assumption": "control_coverage_min_percent",
                                   "option": self.option(p, "ratio_threshold", ["encryption_status"])}], "why": "x"}
            if key == "C-02":
                assert "use only words of the control's claim" in p["previous_answer_refused"]
                return {"parts": [{"part": "laptops are encrypted", "assumption": "control_coverage_min_percent",
                                   "option": self.option(p, "ratio_threshold", ["encryption_status"])}], "why": "y"}
            return {"parts": [], "why": "No listed check tests this claim."}

        draft, sel = self.inventory(case, answer)
        checked = [c["key"] for c in draft["inventory"] if c["implementation"] == "reported" and not c["document"]]
        self.assertEqual(checked, [f"C-{n:02d}" for n in range(1, 13)])  # C-13 planned, policies not tested
        self.assertEqual((len(sel.provider.calls), draft["progress"]["done"], draft["progress"]["total"]), (13, 12, 12))
        plan = draft["plan"]
        files = {f["id"]: f["name"] for f in draft["check_files"]}
        [mfa] = plan["C-01"]["parts"]
        self.assertEqual((files[mfa["file"]], mfa["check"], mfa["assumption"]),
                         ("aws_iam_mfa_export.csv", "ratio_threshold", "control_coverage_min_percent"))
        self.assertEqual(plan["C-02"]["parts"][0]["part"], "laptops are encrypted")
        self.assertEqual(plan["C-11"]["parts"], [])
        self.assertIn("review it before the checks run", plan["C-01"]["source"])
        self.assertNotIn("C-13", plan)
        # Running again calls no model (stored results, R2).
        again, sel2 = self.inventory(case, answer)
        self.assertEqual((sel2.provider.calls, again["plan"]["C-01"]["parts"]), ([], plan["C-01"]["parts"]))
        # Q4: the lead replaces the plan of C-09 with the supplier check on the rows with data access only.
        sup = next(f for f in draft["check_files"] if f["name"] == "supplier_register.xlsx")
        stale = next(o for o in sup["options"] if o["check"] == "stale_date"
                     and o["parameters"]["date_column"] == "Last security assessment")
        access = [v for v in sup["values"]["Data access"] if v != "None"]
        bad = [({"file": "F999", "option": stale["id"], "part": "suppliers assessed"}, "check_plan"),
               ({"file": sup["id"], "option": stale["id"], "part": "suppliers assessed"}, "check_plan"),
               ({"file": sup["id"], "option": stale["id"], "part": "suppliers assessed",
                 "assumption": "record_review_max_age_days", "where_column": "Data access",
                 "where_values": ["Not a value"]}, "check_plan")]
        for part, code in bad:
            res = self.call(action="set_check_plan", case_id=str(case.pk), data={"control": "C-09", "parts": [part]})
            self.assertEqual((res.status_code, res.data["code"]), (400, code))
        res = self.call(action="set_check_plan", case_id=str(case.pk), data={"control": "C-13", "parts": []})
        self.assertEqual((res.status_code, res.data["code"]), (400, "check_plan"))  # planned: never tested
        entry = self.ok(action="set_check_plan", case_id=str(case.pk), data={"control": "C-09", "parts": [
            {"file": sup["id"], "option": stale["id"], "part": "suppliers assessed every year",
             "assumption": "record_review_max_age_days", "where_column": "Data access", "where_values": access}]})[
            "result"]
        self.assertEqual(entry["parts"][0]["parameters"]["where_values"], access)
        self.assertTrue(entry["source"].startswith("set by the assessment lead on "))
        kept, _sel = self.inventory(case, answer)
        self.assertEqual(kept["plan"]["C-09"], entry)  # the lead's plan is never replaced by the AI
        self.assertEqual((grc_state(), thr.risk_records()), (before, records))
