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

    def inventory(self, case):
        with patch("ai_onboarding.pre_assessment_views.provider_selection", side_effect=AssertionError("no model")):
            return self.ok(action="controls_draft", case_id=str(case.pk))["draft"]


class HandbookControlInventoryTests(HandbookControlsBase):
    def test_step_16_needs_the_confirmed_scenarios_of_step_15(self):
        case = self.with_classification()
        res = self.call(action="controls_draft", case_id=str(case.pk))
        self.assertEqual((res.status_code, res.data["code"]), (409, "scenarios_required"))

    def test_the_inventory_reads_the_records_and_states_the_implementation_in_the_handbook_words(self):
        from core.models import Finding

        case, _t, _w = self.confirmed_step_15()
        before, records, findings = grc_state(), thr.risk_records(), Finding.objects.count()
        draft = self.inventory(case)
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
