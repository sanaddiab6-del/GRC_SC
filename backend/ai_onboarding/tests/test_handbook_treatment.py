"""S7 (handbook step 18): risk treatment on the server-side case. The current rating is never changed, no finding is
created and no platform record is written (Q4): the only platform rows are acceptance ValidationFlows. Test DB only;
the model is a fake."""
from django.test import override_settings
from django.utils import timezone

from unittest.mock import patch

from ai_onboarding import handbook_treatment as htr
from ai_onboarding import llm_provider as lp
from ai_onboarding.tests import test_handbook_controls as thc
from ai_onboarding.tests import test_handbook_risk as thr
from ai_onboarding.tests.test_native_capability_check import grc_state

# Who may accept each level (S7 Q1/Q2), lowest level first: the dummy appetite of plan Q6 with the sponsor for
# High and Critical, Critical to be urgently addressed.
RULES = ["risk_owner", "risk_owner", "risk_owner", "sponsor", "sponsor"]


@override_settings(MEDIA_ROOT=thr.MEDIA)
class HandbookTreatmentBase(thc.HandbookControlsBase):
    def methodology_fields(self, case):
        draft, fields = super().methodology_fields(case)
        fields["levels"] = [{**x, "accepted_by": RULES[i], "urgent": i == 4} for i, x in enumerate(fields["levels"])]
        return draft, fields

    def rated_case(self, owner_confirmed=("R-06",), ratings=None):
        """Steps 12-17 confirmed through the real services. Inherent L4×I4 (R-09 L5×I4); the AI proposes a low
        current rating, code keeps it at inherent unless a linked control is verified (R-05, R-06: C-02, C-01)."""
        case = self.linked_case()
        m = thr.hr.matrix_view()
        L, I = [x["label"] for x in m["likelihood"]], [x["label"] for x in m["impact"]]

        def answer(p):
            key = p["scenario"]["key"]
            li = (4, 3) if key == "R-09" else (3, 3)
            return {"inherent": {"likelihood": L[li[0]], "impact": I[li[1]], "rationale": f"{key}: exposure, threat."},
                    "current": {"likelihood": L[0], "impact": I[li[1]], "rationale": f"{key}: after the controls."}}

        thr.run_all(self, "ratings_draft", case, sel=thr.scripted(answer))
        today = timezone.localdate().isoformat()
        self.ok(action="confirm_ratings", case_id=str(case.pk), data={"ratings": ratings or {}, "owner_confirmations": {
            k: {"owner": "Risk Owner (DUMMY)", "method": "meeting", "on": today} for k in owner_confirmed}})
        case.refresh_from_db()
        return case, m


class HandbookTreatmentOverviewTests(HandbookTreatmentBase):
    def test_step_18_reads_the_confirmed_ratings_in_priority_order_with_the_banner_and_never_changes_them(self):
        case, m = self.rated_case()
        before, records = grc_state(), thr.risk_records()
        ratings = thr.hr.hc._hb(case)["ratings"]
        view = self.ok(action="get", case_id=str(case.pk))["case"]["treatment_overview"]
        self.assertTrue(view["ready"], view.get("reason"))
        rows = {r["key"]: r for r in view["rows"]}
        # HB p.18: compare current residual risk with appetite; the highest current level first, urgent first.
        self.assertEqual([r["key"] for r in view["rows"]][:1], ["R-09"])
        self.assertEqual([r["key"] for r in view["rows"]][-2:], ["R-05", "R-06"])
        self.assertEqual((rows["R-09"]["current"]["level"], rows["R-09"]["urgent"],
                          rows["R-09"]["rule"]["accepted_by"]), (m["grid"][4][3], True, "sponsor"))
        self.assertEqual((rows["R-01"]["current"]["level"], rows["R-01"]["rule"]["accepted_by"]),
                         (m["grid"][3][3], "sponsor"))
        self.assertEqual((rows["R-06"]["current"]["level"], rows["R-06"]["rule"]["accepted_by"]),
                         (m["grid"][0][3], "risk_owner"))
        # The current rating is the confirmed one, copied (HB p.20: a plan does not reduce it).
        confirmed = {r["key"]: {k: r["current"][k] for k in ("likelihood", "impact", "level")} for r in ratings["rows"]}
        self.assertEqual({k: r["current"] for k, r in rows.items()}, confirmed)
        self.assertEqual(rows["R-01"]["provisional"], "provisional: linked control C-03 contradicted (3 of 12)")
        self.assertIn({"key": "C-03", "text": "linked control C-03 (contradicted)"}, rows["R-01"]["addresses"])
        self.assertIn("C-13", [a["key"] for a in rows["R-06"]["addresses"]])  # planned: what a treatment may add
        self.assertTrue(rows["RS-001"]["addresses"][0]["key"].startswith("W-"))
        # Q7: the banner counts the risks in the same cell and the ratings without owner validation.
        b = view["banner"]
        self.assertEqual((b["same_cell"], b["unvalidated"], b["total"]), (6, 8, 9))
        self.assertTrue(b["text"].startswith(f"6 of 9 risks are at the same current rating ({m['likelihood'][3]['label']}"
                                             f" × {m['impact'][3]['label']}); 8 of 9 ratings are not validated"))
        self.assertEqual([s["key"] for s in view["strategies"]], ["mitigate", "transfer", "avoid", "accept"])
        self.assertEqual((grc_state(), thr.risk_records()), (before, records))

    def test_step_18_needs_a_methodology_that_says_who_may_accept_each_level(self):
        case, _m = self.rated_case(owner_confirmed=())
        hb = thr.hr.hc._hb(case)
        slot = thr.hr._in_force_slot(hb)
        for row in hb[slot]["fields"]["levels"]:  # a version approved before S7: free text only
            row.pop("accepted_by")
        case.save()
        view = self.ok(action="get", case_id=str(case.pk))["case"]["treatment_overview"]
        self.assertEqual((view["ready"], view["code"]), (False, "methodology_authority_required"))

    def test_the_target_is_never_above_the_current_rating_and_accept_keeps_the_current_rating(self):
        m = thr.hr.matrix_view()
        L, I = [x["label"] for x in m["likelihood"]], [x["label"] for x in m["impact"]]
        current = {"likelihood": L[3], "impact": I[2], "level": m["grid"][3][2]}
        t, notes = htr.gated_target(m, current, {"likelihood": L[4], "impact": I[0]}, "mitigate")
        self.assertEqual(((t["likelihood"], t["impact"], t["level"]), notes),
                         ((L[3], I[0], m["grid"][3][0]), [htr.TARGET_ABOVE.format(axis="likelihood")]))
        t, notes = htr.gated_target(m, current, {"likelihood": L[0], "impact": I[0]}, "accept")
        self.assertEqual(((t["likelihood"], t["impact"]), notes), ((L[3], I[2]), [htr.TARGET_ACCEPT]))
        t, notes = htr.gated_target(m, current, {"likelihood": L[1], "impact": I[2]}, "transfer")
        self.assertEqual(((t["likelihood"], t["impact"], t["level"]), notes), ((L[1], I[2], m["grid"][1][2]), []))


def treat_answer(L, I, tries=None, strategy=None):
    """A fake model answer built from the payload: one specific action on the first listed item, a target one step
    lower in likelihood, or above the current rating for R-02 (lowered by code)."""
    def answer(p):
        key = p["risk"]["key"]
        if tries is not None:
            tries[key] = tries.get(key, 0) + 1
        cur = p["current_rating"]
        li = L.index(cur["likelihood"])
        target = (L[min(li + 1, 4)], cur["impact"]) if key == "R-02" else (L[max(li - 1, 0)], cur["impact"])
        chosen = (strategy or {}).get(key, "mitigate")
        action = ("Fix it" if tries is not None and key == "R-01" and tries[key] == 1 else
                  f"Put in place a tracked procedure for {p['addresses'][0]['key']} with a monthly check")
        return {"strategy": chosen, "combined_with": "", "reason": f"{key}: current {cur['level']} is above the appetite.",
                "actions": [] if chosen == "accept" else [
                    {"action": action, "addresses": p["addresses"][0]["key"], "role": p["roles"][-1]["key"],
                     "duration_days": 45, "closure_evidence": "Signed procedure and the first monthly report",
                     "success_criteria": "No exception for three months", "resources": "Two days of the team",
                     "depends_on": [], "effect": "likelihood"}],
                "document_needs": [{"kind": "procedure", "title": "Offboarding procedure", "reason": "Action 0."}],
                "avoid": {"alternative_risk": "", "enforcement": ""},
                "target": {"likelihood": target[0], "impact": target[1],
                           "rationale": f"{key}: after the procedure works for three months."}}
    return answer


class HandbookTreatmentProposalTests(HandbookTreatmentBase):
    def test_the_ai_proposes_one_risk_at_a_time_code_checks_it_and_the_answers_are_reused(self):
        case, m = self.rated_case()
        before, records = grc_state(), thr.risk_records()
        ratings = thr.hr.hc._hb(case)["ratings"]
        L, I = [x["label"] for x in m["likelihood"]], [x["label"] for x in m["impact"]]
        tries = {}
        sel = thr.scripted(treat_answer(L, I, tries))
        draft = thr.run_all(self, "treatment_draft", case, sel=sel)
        self.assertEqual((draft["progress"]["done"], len(sel.provider.calls)), (9, 10))  # R-01's vague action retried
        payloads = {c["user_payload"]["risk"]["key"]: c for c in sel.provider.calls}
        self.assertIn("never a vague task", payloads["R-01"]["user_payload"]["previous_answer_refused"])
        # Q3: "accept" is not offered while the current rating is provisional; offered for a verified one.
        allowed = lambda k: [s["key"] for s in payloads[k]["user_payload"]["allowed_strategies"]]  # noqa: E731
        self.assertEqual((allowed("R-01"), allowed("R-06")),
                         (["mitigate", "transfer", "avoid"], ["mitigate", "transfer", "avoid", "accept"]))
        self.assertEqual(payloads["R-01"]["json_schema"]["properties"]["strategy"]["enum"],
                         ["mitigate", "transfer", "avoid"])
        p = draft["proposals"]
        a = p["R-01"]["actions"][0]
        last = htr.roles(thr.hr.hc._hb(case))[-1]
        self.assertEqual((a["addresses"], a["role"], a["role_text"], a["duration_days"]),
                         ("C-03", last["key"], last["role"], 45))
        self.assertNotIn("due", a)  # Q8: no person, no date from the AI
        # The target is never above the current rating (R-02: code sets it back).
        self.assertEqual((p["R-02"]["target"]["likelihood"], p["R-02"]["target"]["code_notes"]),
                         (L[3], [htr.TARGET_ABOVE.format(axis="likelihood")]))
        self.assertEqual((p["R-01"]["target"]["likelihood"], p["R-01"]["target"]["level"]), (L[2], m["grid"][2][3]))
        self.assertEqual(p["R-01"]["document_needs"], [{"kind": "procedure", "title": "Offboarding procedure",
                                                        "reason": "Action 0."}])
        sel2 = thr.scripted(treat_answer(L, I))
        again = thr.run_all(self, "treatment_draft", case, sel=sel2)
        self.assertEqual((sel2.provider.calls, again["proposals"]), ([], p))  # stored results reused (R2)
        case.refresh_from_db()
        self.assertEqual(thr.hr.hc._hb(case)["ratings"], ratings)  # step 17 unchanged
        self.assertEqual((grc_state(), thr.risk_records()), (before, records))

    def test_an_invalid_dependency_is_removed_not_refused_and_start_again_re_proposes_only_needs_review(self):
        case, m = self.rated_case()
        L, I = [x["label"] for x in m["likelihood"]], [x["label"] for x in m["impact"]]
        base = treat_answer(L, I)
        fail_r03 = {"on": True}

        def answer(p):
            out = base(p)
            key = p["risk"]["key"]
            if key == "R-01":  # action 0 on itself; action 1 on itself and on a later position
                second = {**out["actions"][0], "action": "Review the access list every month with a signed record",
                          "depends_on": [1, 0, 2]}
                out["actions"] = [{**out["actions"][0], "depends_on": [0]}, second]
            if key == "R-03" and fail_r03["on"]:
                out["actions"][0]["action"] = "Fix it"
            return out

        sel = thr.scripted(answer)
        draft = thr.run_all(self, "treatment_draft", case, sel=sel)
        call0 = sel.provider.calls[0]
        self.assertIn("the first action (position 0) depends on nothing", call0["user_payload"]["task"])
        # S7 fix (2026-12-22): a shorter request: scales by label, roles by key, short limits, schema only in format.
        self.assertEqual((call0["schema_name"], call0["json_schema"]["properties"]["actions"]["maxItems"],
                          call0["json_schema"]["properties"]["reason"]["maxLength"]), (htr.SCHEMA_NAME, 3, 160))
        self.assertTrue(all(isinstance(x, str) for x in call0["user_payload"]["likelihood_scale"]))
        self.assertEqual(set(call0["user_payload"]["roles"][0]), {"key", "role"})
        prompt = lp._build_ollama_prompt(capability="c", system_prompt=call0["system_prompt"],
                                         user_payload=call0["user_payload"], json_schema=call0["json_schema"],
                                         schema_name=htr.SCHEMA_NAME)
        self.assertNotIn("maxLength", prompt)
        r01 = draft["proposals"]["R-01"]
        self.assertEqual([a["depends_on"] for a in r01["actions"]], [[], [0]])  # kept the valid one, invented none
        self.assertEqual(r01["code_repairs"], [f"action 1: {htr.DEPENDENCY_REMOVED} (on itself)",
                                               f"action 2: {htr.DEPENDENCY_REMOVED} (on itself, position 2)"])
        self.assertEqual(sum(c["user_payload"]["risk"]["key"] == "R-01" for c in sel.provider.calls), 1)  # no retry
        self.assertEqual(len(draft["needs_review"]), 1)  # R-03 refused twice
        fail_r03["on"] = False
        sel2 = thr.scripted(answer)
        again = thr.run_all(self, "treatment_draft", case, sel=sel2, data={"restart": True})
        self.assertEqual([c["user_payload"]["risk"]["key"] for c in sel2.provider.calls], ["R-03"])  # others reused
        self.assertEqual((again["needs_review"], again["progress"]["done"]), ([], 9))
        self.assertEqual(again["proposals"]["R-01"], r01)

    def test_avoid_needs_the_alternative_risk_and_its_enforcement_and_transfer_keeps_the_responsibility(self):
        case, m = self.rated_case()
        L, I = [x["label"] for x in m["likelihood"]], [x["label"] for x in m["impact"]]
        base = treat_answer(L, I, strategy={"R-03": "avoid", "R-08": "transfer"})
        seen = {}

        def answer(p):
            out = base(p)
            key = p["risk"]["key"]
            seen[key] = seen.get(key, 0) + 1
            if key == "R-03" and seen[key] > 1:
                out["avoid"] = {"alternative_risk": "The manual alternative may delay payments.",
                                "enforcement": "Firewall rule blocks the old interface; checked monthly."}
            return out

        draft = thr.run_all(self, "treatment_draft", case, sel=thr.scripted(answer))
        p = draft["proposals"]
        self.assertEqual(seen["R-03"], 2)  # the first answer had no alternative risk: refused, retried
        self.assertEqual(p["R-03"]["avoid"]["enforcement"], "Firewall rule blocks the old interface; checked monthly.")
        self.assertEqual(p["R-03"]["notes"], [htr.AVOID_NOTE])
        self.assertEqual((p["R-08"]["strategy"], p["R-08"]["notes"]), ("transfer", [htr.TRANSFER_NOTE]))


class HandbookTreatmentPlanTests(HandbookTreatmentBase):
    def test_the_lead_confirms_the_plan_owner_validated_ratings_are_final_and_nothing_is_undone(self):
        from datetime import timedelta

        case, m = self.rated_case(owner_confirmed=("R-06",))
        before, records = grc_state(), thr.risk_records()
        L, I = [x["label"] for x in m["likelihood"]], [x["label"] for x in m["impact"]]
        res = self.call(action="confirm_treatment", case_id=str(case.pk), data={})
        self.assertEqual((res.status_code, res.data["code"]), (409, "treatment_stale"))
        thr.run_all(self, "treatment_draft", case, sel=thr.scripted(treat_answer(L, I)))
        hb = thr.hr.hc._hb(case.__class__.objects.get(pk=case.pk))
        ratings = hb["ratings"]
        lead = htr.stakeholder(hb, "lead")["key"]
        team = htr.roles(hb)[-1]["key"]
        today = timezone.localdate()
        soon, late = (today + timedelta(days=30)).isoformat(), (today + timedelta(days=400)).isoformat()
        basis = {"feasibility": "Feasible with the IT team", "cost": "unknown", "business_need": "Customer trust",
                 "expected_effectiveness": "High once monitored"}
        why = "The team agreed this approach in the workshop."
        shared = {"action": "Review every privileged account each month with a signed record",
                  "addresses": "C-03", "role": team, "closure_evidence": "Signed monthly review records",
                  "depends_on": [], "effect": "likelihood"}
        bad = [({"basis": {}, "assign": {"R-06": {"0": {"person": team, "due": soon}}}}, 400, "basis"),
               ({"basis": {"R-06": basis}}, 400, "person"),
               ({"basis": {"R-06": basis}, "assign": {"R-06": {"0": {"person": team, "due": soon}}},
                 "owner_confirmations": {"R-01": {"owner": "Risk Owner (DUMMY)", "method": "email",
                                                  "on": today.isoformat()}}}, 409, "rating_not_validated"),
               ({"decisions": {"R-01": {"strategy": "accept", "reason": why}}}, 400, "strategy"),
               ({"decisions": {"R-01": {"reason": why, "target": {"likelihood": L[4], "impact": I[3]}}}}, 400,
                "target"),
               ({"decisions": {"R-01": {"reason": why, "actions": [{**shared, "action": "Fix it"}]}}}, 400, "action")]
        for data, code, name in bad:
            res = self.call(action="confirm_treatment", case_id=str(case.pk), data=data)
            self.assertEqual((res.status_code, res.data["code"]), (code, name), data)
        v1 = self.ok(action="confirm_treatment", case_id=str(case.pk), data={
            "decisions": {"R-01": {"reason": why, "actions": [shared]},
                          "R-07": {"reason": why, "actions": [{**shared, "addresses": "C-05"}]}},
            "assign": {"R-06": {"0": {"person": team, "due": late}}, "R-01": {"0": {"person": team, "due": soon}}},
            "basis": {"R-06": basis},
            "owner_confirmations": {"R-06": {"owner": "Risk Owner (DUMMY)", "method": "meeting",
                                             "on": today.isoformat()}}})["result"]
        rows = {r["key"]: r for r in v1["rows"]}
        acts = {a["id"]: a for a in v1["actions"]}
        # Q7: only the owner-validated rating gives a final plan; the others stay proposals.
        self.assertEqual((rows["R-06"]["final"], rows["R-06"]["status"]), (True, htr.STATUS_OPEN))
        self.assertEqual((rows["R-01"]["final"], rows["R-01"]["status"]), (False, htr.PROPOSAL))
        self.assertEqual((rows["R-09"]["rtp"], rows["R-09"]["priority"]), ("RTP-001", 1))
        self.assertEqual(rows["R-06"]["coordinator"]["key"], lead)
        self.assertTrue(rows["R-06"]["owner_state"].startswith("confirmed on behalf of Risk Owner (DUMMY) by "))
        self.assertEqual(rows["R-06"]["basis"]["cost"], "unknown")
        self.assertEqual(rows["R-06"]["basis"]["current_residual_risk"],
                         f"{L[0]} × {I[3]} = {m['grid'][0][3]}")
        # One shared action for R-01 and R-07 (HB p.36: no duplicates), with the lead's person and date (Q8).
        self.assertEqual(rows["R-01"]["action_ids"], rows["R-07"]["action_ids"])
        shared_act = acts[rows["R-01"]["action_ids"][0]]
        self.assertEqual((sorted(shared_act["risks"]), shared_act["person"], shared_act["due"]),
                         (["R-01", "R-07"], team, soon))
        flagged = acts[rows["R-06"]["action_ids"][0]]
        end = hb["mandate"]["valid_until"]
        self.assertEqual(flagged["flags"], [htr.MANDATE_FLAG.format(end=end)])  # flagged, not refused
        self.assertEqual([d["when"] for d in v1["document_needs"]][:1], ["drafted at steps 34-36 (HB p.20)"])
        self.assertIn({"key": "R-01", "final": False},
                      v1["target_matrix"][L.index(rows["R-01"]["target"]["likelihood"])][3])
        self.assertEqual(v1["requests"], [])  # the only final plan is validated on behalf of its owner
        self.assertEqual(v1["findings"], [])
        # A re-confirm with nothing sent keeps the lead's plans, people, dates and the owner's validation.
        v2 = self.ok(action="confirm_treatment", case_id=str(case.pk), data={})["result"]
        rows2 = {r["key"]: r for r in v2["rows"]}
        self.assertEqual((v2["version"], rows2["R-01"]["reason"], rows2["R-06"]["owner_state"]),
                         (2, why, rows["R-06"]["owner_state"]))
        self.assertEqual({a["id"]: (a["person"], a["due"]) for a in v2["actions"]},
                         {a["id"]: (a["person"], a["due"]) for a in v1["actions"]})
        case.refresh_from_db()
        self.assertEqual(thr.hr.hc._hb(case)["ratings"], ratings)  # current never changed (HB p.20)
        self.assertEqual((grc_state(), thr.risk_records()), (before, records))


class HandbookTreatmentPendingTests(HandbookTreatmentBase):
    def test_a_risk_that_still_needs_review_is_treatment_pending_and_does_not_block_the_plan(self):
        """Decision of 2026-12-22 (not in the handbook): same pattern as step 11 "not rated"."""
        from datetime import timedelta

        case, m = self.rated_case(owner_confirmed=("R-06",))
        L, I = [x["label"] for x in m["likelihood"]], [x["label"] for x in m["impact"]]
        base = treat_answer(L, I)

        def answer(p):
            out = base(p)
            if p["risk"]["key"] == "R-03":
                out["actions"][0]["action"] = "Fix it"  # refused twice: needs review
            return out

        team = htr.roles(thr.hr.hc._hb(case))[-1]["key"]
        soon = (timezone.localdate() + timedelta(days=30)).isoformat()
        basis = {"feasibility": "Feasible with the IT team", "cost": "unknown", "business_need": "Customer trust",
                 "expected_effectiveness": "High once monitored"}
        data = {"basis": {"R-06": basis}, "assign": {"R-06": {"0": {"person": team, "due": soon}}}}
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=thr.scripted(answer)):
            self.ok(action="treatment_draft", case_id=str(case.pk), data={})  # one risk only
        res = self.call(action="confirm_treatment", case_id=str(case.pk), data=data)
        self.assertEqual((res.status_code, res.data["code"]), (409, "treatment_pending"))  # not processed yet: blocks
        draft = thr.run_all(self, "treatment_draft", case, sel=thr.scripted(answer))
        self.assertEqual(draft["needs_review_keys"], ["R-03"])
        v1 = self.ok(action="confirm_treatment", case_id=str(case.pk), data=data)["result"]
        self.assertEqual([(p["key"], p["status"]) for p in v1["pending"]], [("R-03", htr.TREATMENT_PENDING)])
        self.assertNotIn("R-03", [r["key"] for r in v1["rows"]])
        cells = lambda mx: sorted(x["key"] for line in mx for cell in line for x in cell)  # noqa: E731
        self.assertEqual(cells(v1["current_matrix"]), sorted([r["key"] for r in v1["rows"]] + ["R-03"]))
        self.assertNotIn("R-03", cells(v1["target_matrix"]))
        self.assertEqual(len(v1["rows"]), 8)
        # The lead's own treatment includes it on the next confirmation.
        rows = {r["key"]: r for r in self.ok(action="get", case_id=str(case.pk))["case"]["treatment_overview"]["rows"]}
        cur = rows["R-03"]["current"]
        mine = {"strategy": "mitigate", "reason": "The team agreed this approach in the workshop.",
                "target": {"likelihood": cur["likelihood"], "impact": cur["impact"]}, "actions": [
            {"action": "Disable the leaver accounts on the last working day with a signed checklist",
             "addresses": rows["R-03"]["addresses"][0]["key"], "role": team,
             "closure_evidence": "Signed leaver checklists", "depends_on": [], "effect": "likelihood"}]}
        v2 = self.ok(action="confirm_treatment", case_id=str(case.pk), data={"decisions": {"R-03": mine}})["result"]
        self.assertEqual((v2["pending"], len(v2["rows"])), ([], 9))


def acceptance_rows():
    from core.models import RiskAcceptance

    return sorted(tuple(sorted((k, str(v)) for k, v in row.items() if k != "updated_at"))
                  for row in RiskAcceptance.objects.values())


class HandbookExistingAcceptanceTests(HandbookTreatmentBase):
    def test_ra_01_is_shown_valid_with_a_contradicted_justification_and_the_authority_line_never_changed(self):
        """Answer key R-07 / plan S7: "acceptance valid (until 2027-02-10) but its justification is contradicted by
        evidence (#2)"; not expired, not revoked; Q5: the current rating High exceeds the authority of its approver
        (the Finance lead): the sponsor decides."""
        from core.models import RiskAcceptance

        case, m = self.rated_case()
        before, accepted = grc_state(), acceptance_rows()
        view = self.ok(action="get", case_id=str(case.pk))["case"]["treatment_overview"]
        rows = {r["key"]: r for r in view["rows"]}
        (ra,) = rows["R-07"]["existing_acceptances"]
        record = RiskAcceptance.objects.get(pk=ra["record_id"])
        hb = thr.hr.hc._hb(case)
        sponsor = htr.stakeholder(hb, "sponsor")
        self.assertEqual((ra["valid"], ra["expiry"], ra["state"]), (True, "2027-02-10", "accepted"))
        self.assertEqual(ra["contradicted"], ["linked control C-05 contradicted (1 of 3)"])
        self.assertTrue(ra["text"].startswith(f"acceptance \"{record.name}\" valid until 2027-02-10; but its "
                                              "justification \"Named administrator accounts limit misuse.\" is "
                                              "contradicted by the evidence: linked control C-05 contradicted (1 of 3)"))
        self.assertEqual(ra["authority"], (f"the current rating {m['grid'][3][3]} exceeds the authority of its approver "
                                           f"{record.approver}: under {rows['R-07']['rule']['methodology']} the sponsor "
                                           f"({sponsor['person']}) decides"))
        self.assertTrue(ra["decide_again"])
        self.assertTrue(ra["text"].endswith(htr.DECIDE_AGAIN + "."))
        self.assertNotIn("expired", ra["text"])
        self.assertEqual([r["key"] for r in view["rows"] if r["existing_acceptances"]], ["R-07"])
        # At a reference date after its expiry it would be reported as expired (R3: never the system date).
        record.expiry_date = "2026-11-01"
        record.save()
        later = self.ok(action="get", case_id=str(case.pk))["case"]["treatment_overview"]
        (ra2,) = {r["key"]: r for r in later["rows"]}["R-07"]["existing_acceptances"]
        self.assertEqual((ra2["valid"], ra2["text"].split("; ")[0]),
                         (False, f"acceptance \"{record.name}\" expired on 2026-11-01"))
        record.expiry_date = "2027-02-10"
        record.save()
        self.assertEqual((grc_state(), acceptance_rows()), (before, accepted))


class HandbookAcceptanceTests(HandbookTreatmentBase):
    def test_acceptance_goes_only_to_the_authorized_approver_and_writes_no_platform_acceptance(self):
        """Plan S7 (mandatory, Q19): a High risk acceptance without the executive sponsor is refused, and it is
        accepted when U-05 approves it. Q2: Critical only by the sponsor, flagged "urgently addressed". Q3: no
        acceptance while the current rating is provisional. Q4: a case ValidationFlow; no RiskAcceptance."""
        from datetime import timedelta

        from core.models import ValidationFlow

        m = thr.hr.matrix_view()
        L, I = [x["label"] for x in m["likelihood"]], [x["label"] for x in m["impact"]]
        why = "The owners agreed this rating in the workshop."
        # R-05 High and R-06 Critical, both with verified controls (not provisional), validated by their owner.
        case, m = self.rated_case(owner_confirmed=("R-05", "R-06"), ratings={
            "R-05": {"inherent": {"likelihood": L[3], "impact": I[3]}, "current": {"likelihood": L[3], "impact": I[3]},
                     "reason": why},
            "R-06": {"inherent": {"likelihood": L[4], "impact": I[3]}, "current": {"likelihood": L[4], "impact": I[3]},
                     "reason": why}})
        before, accepted, flows = grc_state(), acceptance_rows(), ValidationFlow.objects.count()
        thr.run_all(self, "treatment_draft", case,
                    sel=thr.scripted(treat_answer(L, I, strategy={"R-05": "accept", "R-06": "accept"})))
        hb = thr.hr.hc._hb(case.__class__.objects.get(pk=case.pk))
        basis = {"feasibility": "Not needed", "cost": "unknown", "business_need": "Keeps the service simple",
                 "expected_effectiveness": "Not applicable: accepted"}
        plan = self.ok(action="confirm_treatment", case_id=str(case.pk),
                       data={"basis": {"R-05": basis, "R-06": basis}})["result"]
        rows = {r["key"]: r for r in plan["rows"]}
        self.assertEqual((rows["R-05"]["strategy"], rows["R-05"]["target"]["level"], rows["R-05"]["acceptance_needed"]),
                         ("accept", m["grid"][3][3], f"acceptance by the sponsor named in the RACI "
                                                     f"({rows['R-05']['rule']['methodology']})"))
        review = (timezone.localdate() + timedelta(days=180)).isoformat()
        fields = {"justification": "Further controls cost more than the benefit for this service.",
                  "remaining_risk": "Customer data exposure stays possible.", "conditions": "Quarterly review",
                  "monitoring": "Monthly report of exceptions to the sponsor", "review_date": review}
        sponsor = htr.stakeholder(hb, "sponsor")
        other = next(s for s in hb["raci"]["stakeholders"] if s["kind"] == "team")
        from iam.models import User

        other_user = User.objects.get(pk=other["user_id"])
        # Q3: a provisional current rating is never accepted.
        res = self.call(action="request_acceptance", case_id=str(case.pk), data={"risk": "R-01", "fields": fields})
        self.assertEqual((res.status_code, res.data["code"]), (409, "provisional"))
        # A High risk acceptance with another approver is refused (Q1, Q19).
        res = self.call(action="request_acceptance", case_id=str(case.pk),
                        data={"risk": "R-05", "fields": fields, "approver_id": other["user_id"]})
        self.assertEqual((res.status_code, res.data["code"]), (403, "approver_not_authorized"))
        res = self.call(action="request_acceptance", case_id=str(case.pk), data={"risk": "R-05", "fields": {}})
        self.assertEqual((res.status_code, res.data["code"]), (400, "text"))
        high = self.ok(action="request_acceptance", case_id=str(case.pk), data={"risk": "R-05", "fields": fields})
        res = self.call(action="request_acceptance", case_id=str(case.pk), data={"risk": "R-05", "fields": fields})
        self.assertEqual((res.status_code, res.data["code"]), (409, "acceptance_open"))
        flow = ValidationFlow.objects.get(pk=high["result"]["flow_id"])
        self.assertEqual(str(flow.approver_id), sponsor["user_id"])
        self.assertIn(f"Residual rating (current, step 17): {L[3]} × {I[3]} = {m['grid'][3][3]}", flow.request_notes)
        self.assertIn("Monitoring: Monthly report of exceptions to the sponsor", flow.request_notes)
        self.assertIn("Acceptance cannot waive mandatory obligations", flow.request_notes.replace(
            thr.hr.OBLIGATIONS_LINE, "Acceptance cannot waive mandatory obligations"))
        # Only the sponsor decides; neither another team lead nor the requester.
        res = self.call(other_user, action="decide", flow_id=str(flow.pk), decision="accept")
        self.assertEqual((res.status_code, res.data["code"]), (403, "forbidden"))
        res = self.call(action="decide", flow_id=str(flow.pk), decision="accept")
        self.assertEqual((res.status_code, res.data["code"]), (403, "self_approval"))
        self.ok(self.sponsor, action="decide", flow_id=str(flow.pk), decision="accept")
        view = self.ok(action="get", case_id=str(case.pk))["case"]
        state = {a["risk"]: a["state"] for a in view["acceptances"]}
        self.assertTrue(state["R-05"]["in_force"], state["R-05"])
        approvals = self.ok(self.sponsor, action="get")["approvals"]
        self.assertIn(("acceptance", str(flow.pk)), [(a["kind"], a["flow_id"]) for a in approvals])
        # Q2: Critical goes to the sponsor too, always flagged.
        crit = self.ok(action="request_acceptance", case_id=str(case.pk), data={"risk": "R-06", "fields": fields})
        notes = ValidationFlow.objects.get(pk=crit["result"]["flow_id"]).request_notes
        self.assertIn(htr.URGENT_LINE.format(level=m["grid"][4][3]), notes)
        self.assertEqual(crit["result"]["approver_id"], sponsor["user_id"])
        # Q4: no RiskAcceptance and no other platform record; only the two ValidationFlows.
        self.assertEqual((grc_state(), acceptance_rows(), ValidationFlow.objects.count()),
                         (before, accepted, flows + 2))
