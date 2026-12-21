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

    def checked_case(self):
        case, _t, _w = self.confirmed_step_15()
        draft, _sel = self.inventory(case)
        self.lead_plans(case, draft)
        self.ok(action="run_checks", case_id=str(case.pk))
        return case

    def linked_case(self):
        """Step 16 confirmed: the platform links, R-01's effect set by the lead, RS-001 linked to C-09."""
        case = self.checked_case()

        def answer(p):
            key = p["scenario"]["key"]
            if key == "R-02":
                return {"links": [{"control": "C-04", "parts": ["C-04: restore test"], "effect": "impact",
                                   "reason": "Restore tests limit the outage."}]}
            if key == "RS-001":
                return {"links": [{"control": "C-09", "parts": [], "effect": "likelihood", "reason": "Suppliers."}]}
            return {"links": [{"control": c, "parts": [], "effect": "likelihood", "reason": "Recorded link."}
                              for c in p["already_linked_in_the_platform"]]}

        thr.run_all(self, "control_links", case, sel=thr.scripted(answer))
        self.ok(action="confirm_controls", case_id=str(case.pk), data={
            "links": {"R-01": [{"control": "C-03", "effect": "likelihood", "parts": []}]}})
        return case

    def lead_plans(self, case, draft):
        """The plan the lead sets for C-01..C-10 (Q4), on the dummy files; C-11 and C-12 have no file."""
        def part(words, name, check, criterion=None, where=None, **params):
            fid, oid = pick(draft, name, check, **params)
            return {"part": words, "file": fid, "option": oid, "assumption": criterion,
                    **({"where_column": where[0], "where_values": where[1]} if where else {})}

        cov = "control_coverage_min_percent"
        sup = next(f for f in draft["check_files"] if f["name"] == "supplier_register.xlsx")
        plans = {
            "C-01": [part("multi-factor authentication", "aws_iam_mfa_export.csv", "ratio_threshold", cov,
                          column="mfa_active")],
            "C-02": [part("laptops are encrypted", "laptop_encryption_report.csv", "ratio_threshold", cov,
                          column="encryption_status")],
            "C-03": [part("accounts are disabled", "hr_leavers_2026.xlsx", "cross_file_match", mode="found")],
            "C-04": [part("nightly backup", "backup_log_90_days.csv", "ratio_threshold", cov, column="status"),
                     part("restore test", "backup_log_90_days.csv", "empty_column", column="restore_test")],
            "C-05": [part("personal named account", "prod_db_access_log.csv", "shared_usage", "account_max_users",
                          key_column="db_user", actor_column="os_user")],
            "C-06": [part("logs are reviewed every month", "log_review_register.csv", "stale_date",
                          "log_review_max_age_days", date_column="review_date", mode="latest")],
            "C-07": [part("critical vulnerabilities fixed within 30 days", "vulnerability_scan_2026-11.csv",
                          "open_too_long", "critical_vulnerability_max_open_days", where_values=["Critical"]),
                     part("high vulnerabilities fixed within 90 days", "vulnerability_scan_2026-11.csv",
                          "open_too_long", "high_vulnerability_max_open_days", where_values=["High"])],
            "C-08": [part("staff complete the security awareness course", "security_training_records.xlsx",
                          "ratio_threshold", "training_completion_min_percent", column="Status")],
            "C-09": [part("suppliers assessed every year", "supplier_register.xlsx", "stale_date",
                          "record_review_max_age_days", where=("Data access", [v for v in sup["values"]["Data access"]
                                                                               if v != "None"]),
                          date_column="Last security assessment", mode="each")],
            "C-10": [part("every asset has a named owner", "asset_inventory.xlsx", "missing_field",
                          fields=["Owner"])],
            "C-11": [], "C-12": []}
        for key, parts in plans.items():
            self.ok(action="set_check_plan", case_id=str(case.pk), data={"control": key, "parts": parts})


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


def pick(draft, name, check, **params):
    """(file id, option id) of the check code lists for the named file with these parameters."""
    f = next(f for f in draft["check_files"] if f["name"] == name)
    return f["id"], next(o["id"] for o in f["options"] if o["check"] == check
                         and all(o["parameters"].get(k) == v for k, v in params.items()))


class HandbookControlChecksTests(HandbookControlsBase):
    def test_answer_key_the_checks_verify_c01_to_c13_once_with_no_finding(self):
        from core.models import Finding

        case, _t, _w = self.confirmed_step_15()
        draft, _sel = self.inventory(case)
        res = self.call(action="run_checks", case_id=str(case.pk))
        self.assertEqual(res.status_code, 200, res.data)  # every control has a plan (here: none fits)
        self.lead_plans(case, draft)
        before, records, findings = grc_state(), thr.risk_records(), Finding.objects.count()
        result = self.ok(action="run_checks", case_id=str(case.pk))["result"]
        v = result["verification"]
        verdicts = {k: [(p["part"], p["verdict"]) for p in x["parts"]] for k, x in v.items()}
        self.assertEqual({k: [x[1] for x in parts] for k, parts in verdicts.items()}, {
            "C-01": ["Supported"], "C-02": ["Supported"], "C-03": ["Contradicted"],
            "C-04": ["Supported", "Contradicted"], "C-05": ["Contradicted"], "C-06": ["Contradicted"],
            "C-07": ["Contradicted", "Supported"], "C-08": ["Contradicted"], "C-09": ["Contradicted"],
            "C-10": ["Contradicted"], "C-11": [], "C-12": []})
        part = lambda k, i=0: v[k]["parts"][i]  # noqa
        self.assertEqual((part("C-01")["coverage"]["covered"], part("C-01")["coverage"]["total"]), (14, 14))
        self.assertEqual(part("C-01")["coverage"]["text"], "coverage = 14 ÷ 14 × 100 = 100%")
        self.assertEqual((part("C-02")["coverage"]["covered"], part("C-02")["coverage"]["total"]), (95, 95))
        self.assertEqual((part("C-03")["counts"]["found"], part("C-03")["counts"]["keys_checked"]), (3, 12))
        self.assertEqual((part("C-04")["coverage"]["covered"], part("C-04", 1)["counts"]["empty"]), (90, 90))
        self.assertIn("db_admin: 3", part("C-05")["condition"])
        self.assertEqual((part("C-06")["counts"]["latest_date"], part("C-06")["counts"]["age_days"]),
                         ("2026-06-04", 180))
        self.assertEqual((part("C-07")["counts"]["too_long"], part("C-07")["counts"]["longest_days"]), (4, 190))
        self.assertEqual((part("C-07", 1)["counts"]["too_long"], part("C-07", 1)["counts"]["longest_days"]), (0, 56))
        self.assertEqual((part("C-08")["coverage"]["covered"], part("C-08")["coverage"]["total"]), (72, 120))
        self.assertEqual((part("C-09")["counts"]["rows"], part("C-09")["counts"]["older_than_limit"],
                          part("C-09")["counts"]["undated"]), (4, 0, 1))  # SecurePrint passes at 364 days
        self.assertEqual((part("C-10")["counts"]["missing"], part("C-10")["counts"]["rows"]), (5, 20))
        # Effectiveness is kept apart from the implementation status; the check result is its evidence (Q8).
        self.assertTrue(part("C-03")["effectiveness"].startswith("Operational weaknesses identified (HB p.16)"))
        self.assertIn("Partially implemented, coverage verified (HB p.16)", v["C-04"]["assessment"])
        self.assertIn("effectiveness under review (HB p.16)", v["C-11"]["assessment"])
        self.assertEqual([r["text"].split(":")[0] for r in result["requests"]],
                         ["Firewall rule review (DUMMY)", "Endpoint protection (DUMMY)"])  # C-13: no request
        self.assertTrue(all(i["state"].endswith("(S9)") for i in result["interviews"]))
        self.assertEqual((result["checks_run"]["new"], result["checks_run"]["reference_date"]), (12, "2026-12-01"))
        # Running again: every result is reused (R2), nothing new runs; no finding, no platform record.
        again = self.ok(action="run_checks", case_id=str(case.pk))["result"]
        self.assertEqual((again["checks_run"]["new"], again["checks_run"]["reused"]), (0, 12))
        self.assertEqual((grc_state(), thr.risk_records(), Finding.objects.count()), (before, records, findings))


class HandbookControlLinkTests(HandbookControlsBase):
    def test_controls_are_mapped_to_scenarios_with_their_effect_and_the_confirmed_version_is_never_undone(self):
        from django.utils import timezone

        from ai_onboarding import handbook_current as hcur

        case = self.checked_case()
        before, records = grc_state(), thr.risk_records()
        res = self.call(action="confirm_controls", case_id=str(case.pk), data={})
        self.assertEqual((res.status_code, res.data["code"]), (409, "links_pending"))
        tries = {}

        def answer(p):
            key = p["scenario"]["key"]
            tries[key] = tries.get(key, 0) + 1
            if key == "R-02" and tries[key] == 1:  # a part of another control: refused, asked again
                return {"links": [{"control": "C-04", "parts": ["C-07: high vulnerabilities fixed within 90 days"],
                                   "effect": "impact", "reason": "x"}]}
            if key == "R-02":
                return {"links": [{"control": "C-04", "parts": ["C-04: restore test"], "effect": "impact",
                                   "reason": "Restore tests limit the outage."}]}
            if key == "R-01":
                return {"links": []}  # the platform link stays, its effect is for the lead to set
            if key == "RS-001":
                return {"links": [{"control": "C-09", "parts": ["C-09: suppliers assessed every year"],
                                   "effect": "likelihood", "reason": "Supplier assessment."}]}
            return {"links": [{"control": c, "parts": [], "effect": "likelihood", "reason": "Recorded link."}
                              for c in p["already_linked_in_the_platform"]]}

        draft = thr.run_all(self, "control_links", case, sel=thr.scripted(answer))
        links = draft["links"]
        self.assertEqual(draft["progress"]["done"], 9)  # 8 prior scenarios + RS-001 (never the dropped one)
        self.assertEqual([(x["control"], x["parts"], x["effect"], x["source"]) for x in links["R-02"]],
                         [("C-04", ["restore test"], "impact", "linked in the platform")])
        self.assertEqual([(x["control"], x["effect"], x["planned"]) for x in links["R-06"]],
                         [("C-01", "likelihood", False), ("C-13", "likelihood", True)])
        self.assertEqual([(x["control"], x["effect"]) for x in links["R-01"]], [("C-03", None)])
        self.assertEqual([(x["control"], x["source"]) for x in links["RS-001"]],
                         [("C-09", "proposed by the AI: confirm")])
        res = self.call(action="confirm_controls", case_id=str(case.pk), data={})
        self.assertEqual((res.status_code, res.data["code"]), (400, "control_links"))  # R-01: effect not set
        refs = [r["ref_id"] for r in hcur.requirement_index(case).values()]
        res = self.call(action="confirm_controls", case_id=str(case.pk), data={
            "links": {"R-01": [{"control": "C-03", "effect": "likelihood", "parts": []}]},
            "overrides": {"C-10": {"part": 0, "verdict": "Supported", "reason": "short"}}})
        self.assertEqual((res.status_code, res.data["code"]), (400, "reason"))
        res = self.call(action="confirm_controls", case_id=str(case.pk), data={
            "links": {"R-01": [{"control": "C-03", "effect": "likelihood", "parts": []}]},
            "requirements": {"C-11": ["Z.99"]}})
        self.assertEqual((res.status_code, res.data["code"]), (400, "requirement_not_in_framework"))
        v1 = self.ok(action="confirm_controls", case_id=str(case.pk), data={
            "links": {"R-01": [{"control": "C-03", "effect": "likelihood", "parts": []}]},
            "requirements": {"C-11": [refs[0]]}})["result"]
        today = timezone.localdate().isoformat()
        rows = {c["key"]: c for c in v1["controls"]}
        self.assertEqual(v1["version"], 1)
        self.assertEqual(v1["links"]["R-01"][0]["source"], f"set by the assessment lead on {today}")
        self.assertEqual([(r["ref_id"], r["state"]) for r in rows["C-11"]["requirements_linked"]],
                         [(refs[0], f"linked by the assessment lead on {today}")])
        self.assertEqual((rows["C-12"]["requirements_state"], rows["C-04"]["scenarios"]), (thr.hr.TO_BE_LINKED, ["R-02"]))
        self.assertEqual(rows["C-09"]["assets"], ["Customer records (DUMMY)"])
        self.assertEqual(v1["findings"], [])
        # Confirming again with nothing sent keeps the lead's links and picks (never undone).
        v2 = self.ok(action="confirm_controls", case_id=str(case.pk), data={})["result"]
        self.assertEqual((v2["version"], v2["links"], [c["requirements_linked"] for c in v2["controls"]]),
                         (2, v1["links"], [c["requirements_linked"] for c in v1["controls"]]))
        self.assertEqual((grc_state(), thr.risk_records()), (before, records))


def labels(n_l, n_i):
    m = thr.hr.matrix_view()
    return m["likelihood"][n_l]["label"], m["impact"][n_i]["label"], m


class HandbookRatingTests(HandbookControlsBase):
    def test_inherent_ratings_one_scenario_at_a_time_with_the_level_from_the_matrix(self):
        case = self.checked_case()
        res = self.call(action="ratings_draft", case_id=str(case.pk))
        self.assertEqual((res.status_code, res.data["code"]), (409, "controls_required"))
        case = self.linked_case()
        before, records = grc_state(), thr.risk_records()
        lv, im, m = labels(3, 4)
        tries = {}

        def answer(p):
            key = p["scenario"]["key"]
            tries[key] = tries.get(key, 0) + 1
            why = f"{key} is exposed to the threat through the weakness."
            if key == "R-01" and tries[key] == 1:
                return {"inherent": {"likelihood": lv, "impact": im, "rationale": "too short"},
                        "current": {"likelihood": lv, "impact": im, "rationale": why}}
            return {"inherent": {"likelihood": lv, "impact": im, "rationale": why},
                    "current": {"likelihood": lv, "impact": im, "rationale": why}}

        sel = thr.scripted(answer)
        draft = thr.run_all(self, "ratings_draft", case, sel=sel)
        self.assertEqual((draft["progress"]["done"], len(sel.provider.calls)), (9, 10))  # one refusal, retried
        r = draft["ratings"]
        self.assertEqual(sorted(r), ["R-01", "R-02", "R-03", "R-05", "R-06", "R-07", "R-08", "R-09", "RS-001"])
        self.assertEqual((r["R-01"]["inherent"]["level"], r["R-01"]["inherent"]["source"]),
                         (m["grid"][3][4], "proposed by the AI: confirm"))
        self.assertEqual(r["RS-001"]["facts"]["assets"][0]["name"], "Customer records (DUMMY)")
        self.assertEqual(draft["methodology"]["version"], 1)
        sel2 = thr.scripted(answer)
        again = thr.run_all(self, "ratings_draft", case, sel=sel2)
        self.assertEqual((sel2.provider.calls, again["ratings"]), ([], r))  # stored results reused (R2)
        self.assertEqual((grc_state(), thr.risk_records()), (before, records))

    def test_answer_key_current_is_lower_only_where_a_linked_control_is_verified_and_stays_provisional_otherwise(self):
        """Q3 (HB p.17): credit only from a linked control verified Supported for the relevant part, on the axis
        of its confirmed effect; contradicted or not covered keeps current provisional (HB B5 p.53, B8 p.55);
        planned controls give no credit (C-13). Appetite and authority come from the methodology in force (Q5)."""
        case = self.linked_case()
        before, records = grc_state(), thr.risk_records()
        m = thr.hr.matrix_view()
        L, I = [x["label"] for x in m["likelihood"]], [x["label"] for x in m["impact"]]

        def answer(p):
            key = p["scenario"]["key"]
            high = (4, 4) if key == "R-09" else (0, 2)  # R-09: a current above inherent is set back by code
            return {"inherent": {"likelihood": L[3], "impact": I[3], "rationale": f"{key}: exposure, threat, weakness."},
                    "current": {"likelihood": L[high[0]], "impact": I[high[1]],
                                "rationale": f"{key}: after the existing controls."}}

        draft = thr.run_all(self, "ratings_draft", case, sel=thr.scripted(answer))
        r = draft["ratings"]
        pair = lambda k: (r[k]["current"]["likelihood"], r[k]["current"]["impact"])  # noqa
        # The count each check states in its own condition (decided 2026-12-21); C-06 states a date, no count.
        self.assertEqual({k: x["provisional"] for k, x in r.items()}, {
            "R-01": "provisional: linked control C-03 contradicted (3 of 12)",
            "R-02": "provisional: linked control C-04 contradicted (90 of 90)",
            "R-03": "provisional: linked control C-07 contradicted (4 of 4)",
            "R-05": "", "R-06": "",
            "R-07": "provisional: linked control C-05 contradicted (1 of 3)",
            "R-08": "provisional: linked control C-06 contradicted",
            "R-09": "provisional: linked control C-08 contradicted (72 of 120)",
            "RS-001": "provisional: linked control C-09 contradicted (0 of 4, 1 undated)"})
        for k in ("R-01", "R-02", "R-03", "R-07", "R-08", "RS-001"):
            self.assertEqual(pair(k), (L[3], I[3]), k)  # no credit: current = inherent
        self.assertEqual(r["R-01"]["current"]["code_notes"], [hctl.NO_CREDIT.format(axis="likelihood"),
                                                         hctl.NO_CREDIT.format(axis="impact")])
        self.assertEqual(r["R-09"]["current"]["code_notes"], [hctl.ABOVE.format(axis="likelihood"),
                                                         hctl.ABOVE.format(axis="impact")])
        # R-05: C-02 verified, lowers the likelihood only; the platform's 0/2 lowers the impact without credit.
        self.assertEqual((pair("R-05"), r["R-05"]["credit"]), ((L[0], I[3]), {"likelihood": ["C-02"], "impact": []}))
        self.assertTrue(r["R-05"]["platform"].startswith("re-rating proposal: the platform record says"))
        # R-06: C-01 verified (likelihood); C-13 planned gives no credit and does not make it provisional.
        self.assertEqual([(c["control"], c["state"]) for c in r["R-06"]["controls"]],
                         [("C-01", "verified"), ("C-13", "no credit: proposed or not in force (HB p.16)")])
        self.assertEqual((pair("R-06"), r["R-06"]["platform"]),
                         ((L[0], I[3]), "same as the platform record: no re-rating proposal"))
        self.assertEqual(r["R-06"]["current"]["level"], m["grid"][0][3])
        self.assertEqual(r["R-06"]["appetite"]["appetite"], f"Appetite written by the lead for {m['grid'][0][3]}")
        self.assertIsNone(r["RS-001"]["platform"])
        # Q5: a new methodology version is used only once the sponsor accepted it.
        _d, fields = self.methodology_fields(case)
        fields2 = {**fields, "levels": [{**x, "appetite": f"Real appetite for {x['level']}"} for x in fields["levels"]]}
        nxt = self.ok(action="submit_methodology", case_id=str(case.pk),
                      data={"fields": fields2, "new_version": True})["case"]["methodology_next"]
        same = thr.run_all(self, "ratings_draft", case, sel=thr.scripted(answer))
        self.assertEqual((same["methodology"]["version"], same["ratings"]), (1, r))
        self.ok(self.sponsor, action="decide", flow_id=nxt["flow_id"], decision="accept")
        v2 = thr.run_all(self, "ratings_draft", case, sel=thr.scripted(answer))
        self.assertEqual((v2["methodology"]["version"], v2["ratings"]["R-06"]["appetite"]["appetite"]),
                         (2, f"Real appetite for {m['grid'][0][3]}"))
        self.assertEqual((grc_state(), thr.risk_records()), (before, records))

    def test_the_lead_confirms_the_ratings_the_owner_validation_is_on_behalf_and_the_matrices_are_populated(self):
        from django.utils import timezone

        case = self.linked_case()
        before, records = grc_state(), thr.risk_records()
        m = thr.hr.matrix_view()
        L, I = [x["label"] for x in m["likelihood"]], [x["label"] for x in m["impact"]]
        answer = lambda p: {"inherent": {"likelihood": L[3], "impact": I[3], "rationale": "Exposure, threat, weakness."},  # noqa
                            "current": {"likelihood": L[0], "impact": I[2], "rationale": "After the existing controls."}}
        res = self.call(action="confirm_ratings", case_id=str(case.pk), data={})
        self.assertEqual((res.status_code, res.data["code"]), (409, "ratings_stale"))
        thr.run_all(self, "ratings_draft", case, sel=thr.scripted(answer))
        why = "Two incidents last year raise the likelihood."
        today = timezone.localdate().isoformat()
        bad = [({"R-05": {"current": {"likelihood": L[0], "impact": I[1]}, "reason": why}}, {}, "no_credit"),
               ({"R-01": {"current": {"likelihood": L[4], "impact": I[3]}, "reason": why}}, {}, "current_above_inherent"),
               ({"R-01": {"inherent": {"likelihood": L[4], "impact": I[3]}, "reason": "short"}}, {}, "reason"),
               # raising inherent leaves current below it without a verified control: refused (Q3)
               ({"R-01": {"inherent": {"likelihood": L[4], "impact": I[3]}, "reason": why}}, {}, "no_credit"),
               ({}, {"RS-001": {"owner": "Risk Owner", "method": "phone", "on": today}}, "owner_confirmation")]
        for r, o, code in bad:
            res = self.call(action="confirm_ratings", case_id=str(case.pk), data={"ratings": r, "owner_confirmations": o})
            self.assertEqual((res.status_code, res.data["code"]), (400, code))
        v1 = self.ok(action="confirm_ratings", case_id=str(case.pk), data={
            "ratings": {"R-01": {"inherent": {"likelihood": L[4], "impact": I[3]},
                                 "current": {"likelihood": L[4], "impact": I[3]}, "reason": why}},
            "owner_confirmations": {"R-06": {"owner": "Risk Owner (DUMMY)", "method": "meeting", "on": today}}})["result"]
        rows = {r["key"]: r for r in v1["rows"]}
        self.assertEqual((rows["R-01"]["inherent"]["level"], rows["R-01"]["inherent"]["source"]),
                         (m["grid"][4][3], f"set by the assessment lead on {today}: {why}"))
        self.assertEqual((rows["R-01"]["current"]["likelihood"], rows["R-01"]["current"]["impact"]), (L[4], I[3]))
        self.assertTrue(rows["R-06"]["owner_state"].startswith("confirmed on behalf of Risk Owner (DUMMY) by "))
        self.assertTrue(rows["R-06"]["owner_state"].endswith(f"(meeting, {today})"))
        self.assertEqual(rows["R-05"]["owner_state"], "awaiting the risk owner's validation")
        asked = sorted(k for q in v1["requests"] for k in q["risks"])
        self.assertEqual(asked, sorted(k for k in rows if k != "R-06"))
        self.assertTrue(all(q["key"].startswith("R17-") for q in v1["requests"]))
        self.assertIn({"key": "R-01", "provisional": True}, v1["current_matrix"][4][3])
        self.assertIn({"key": "R-02", "provisional": True}, v1["current_matrix"][3][3])
        self.assertIn({"key": "R-01", "provisional": False}, v1["inherent_matrix"][4][3])
        self.assertIn({"key": "R-06", "provisional": False}, v1["current_matrix"][0][3])
        self.assertEqual((v1["version"], v1["findings"], v1["methodology"]["version"]), (1, [], 1))
        # Confirming again with nothing sent keeps the lead's rating and the owner's confirmation (never undone).
        v2 = self.ok(action="confirm_ratings", case_id=str(case.pk), data={})["result"]
        rows2 = {r["key"]: r for r in v2["rows"]}
        self.assertEqual((v2["version"], rows2["R-01"]["inherent"], rows2["R-06"]["owner_state"]),
                         (2, rows["R-01"]["inherent"], rows["R-06"]["owner_state"]))
        # A new version of the control inventory makes the ratings stale until they are prepared again.
        self.ok(action="confirm_controls", case_id=str(case.pk), data={})
        res = self.call(action="confirm_ratings", case_id=str(case.pk), data={})
        self.assertEqual((res.status_code, res.data["code"]), (409, "ratings_stale"))
        self.assertEqual((grc_state(), thr.risk_records()), (before, records))

    def test_inherent_is_kept_when_only_the_control_evidence_changes_and_current_is_proposed_again(self):
        """Inherent = risk before the controls (HB p.17; rule decided by the project owner 2026-12-21): a change in the
        control evidence keeps the confirmed inherent rating and asks the AI for the current rating only; the inherent
        is proposed again only when the scenario changed or the lead asks. An owner's confirmation stays while the
        confirmed rating is unchanged."""
        from django.utils import timezone

        from ai_onboarding.models import Engagement

        case = self.linked_case()
        before, records = grc_state(), thr.risk_records()
        m = thr.hr.matrix_view()
        L, I = [x["label"] for x in m["likelihood"]], [x["label"] for x in m["impact"]]
        why = "Exposure, threat and weakness of the scenario."

        def first(p):
            return {"inherent": {"likelihood": L[3], "impact": I[3], "rationale": why},
                    "current": {"likelihood": L[0], "impact": I[2], "rationale": "After the existing controls."}}

        thr.run_all(self, "ratings_draft", case, sel=thr.scripted(first))
        today = timezone.localdate().isoformat()
        owner = {"owner": "Risk Owner (DUMMY)", "method": "meeting", "on": today}
        self.ok(action="confirm_ratings", case_id=str(case.pk), data={"owner_confirmations": {"R-06": owner, "R-01": owner}})
        # The control evidence changes: the lead sets C-02 Contradicted (R-05's only linked control).
        self.ok(action="confirm_controls", case_id=str(case.pk), data={
            "overrides": {"C-02": {"part": 0, "verdict": "Contradicted", "reason": "Five laptops found unencrypted on site."}}})

        def later(p):  # would change the inherent if it were asked
            if "inherent_confirmed" in p:
                return {"current": {"likelihood": L[1], "impact": I[3], "rationale": "C-02 no longer verified."}}
            return {"inherent": {"likelihood": L[4], "impact": I[4], "rationale": why},
                    "current": {"likelihood": L[4], "impact": I[4], "rationale": "No verified control."}}

        sel = thr.scripted(later)
        draft = thr.run_all(self, "ratings_draft", case, sel=sel)
        asked = [(c["user_payload"]["scenario"]["key"], "inherent_confirmed" in c["user_payload"],
                  c["json_schema"]["required"]) for c in sel.provider.calls]
        self.assertEqual(asked, [("R-05", True, ["current"])])  # only R-05, current only; the rest reused
        r = draft["ratings"]
        self.assertEqual(_pair(r["R-05"]["inherent"]), (L[3], I[3]))
        self.assertEqual(r["R-05"]["inherent"]["source"], hctl.INHERENT_KEPT.format(version=1))
        self.assertEqual(_pair(r["R-05"]["current"]), (L[3], I[3]))  # no credit any more: current = inherent
        self.assertEqual(r["R-05"]["provisional"], "provisional: linked control C-02 contradicted (95 of 95)")
        self.assertTrue(all(_pair(r[k]["inherent"]) == (L[3], I[3]) for k in r))
        v2 = self.ok(action="confirm_ratings", case_id=str(case.pk), data={})["result"]
        rows = {x["key"]: x for x in v2["rows"]}
        self.assertTrue(rows["R-06"]["owner_state"].startswith("confirmed on behalf of Risk Owner (DUMMY)"))
        self.assertTrue(rows["R-01"]["owner_state"].startswith("confirmed on behalf of Risk Owner (DUMMY)"))
        # The lead asks for a new inherent proposal for R-06: the AI rates both again; the owner must confirm again.
        sel = thr.scripted(later)
        draft = thr.run_all(self, "ratings_draft", case, sel=sel, data={"inherent_again": ["R-06"]})
        self.assertEqual([(c["user_payload"]["scenario"]["key"], "inherent_confirmed" in c["user_payload"])
                          for c in sel.provider.calls], [("R-06", False)])
        self.assertEqual((_pair(draft["ratings"]["R-06"]["inherent"]), draft["inherent_again"]), ((L[4], I[4]), ["R-06"]))
        v3 = self.ok(action="confirm_ratings", case_id=str(case.pk), data={})["result"]
        rows = {x["key"]: x for x in v3["rows"]}
        self.assertEqual(rows["R-06"]["owner_state"], "awaiting the risk owner's validation")
        self.assertTrue(rows["R-01"]["owner_state"].startswith("confirmed on behalf of"))
        # A changed scenario (here the criticality of R-09's asset) gets a new inherent proposal.
        case = Engagement.objects.get(pk=case.pk)
        hb = case.plan["handbook"]
        asset = next(s for s in hb["controls"]["scenarios"] if s["key"] == "R-09")["assets"][0]["id"]
        rows_ = hb["classification"]["rows"]
        row = next((x for x in rows_ if x["asset_id"] == asset), None)
        if row is None:
            rows_.append(row := {"asset_id": asset})
        row["criticality"] = "criticality changed in step 11"
        case.save(update_fields=["plan"])
        changed = sorted(s["key"] for s in hb["controls"]["scenarios"] if any(a["id"] == asset for a in s["assets"]))
        sel = thr.scripted(later)
        draft = thr.run_all(self, "ratings_draft", case, sel=sel)
        self.assertEqual(sorted((c["user_payload"]["scenario"]["key"], "inherent_confirmed" in c["user_payload"])
                                for c in sel.provider.calls), [(k, False) for k in changed])
        self.assertIn("R-09", changed)
        self.assertEqual((_pair(draft["ratings"]["R-09"]["inherent"]), draft["inherent_again"]), ((L[4], I[4]), []))
        self.assertEqual((grc_state(), thr.risk_records()), (before, records))


def _pair(rating):
    return rating["likelihood"], rating["impact"]
