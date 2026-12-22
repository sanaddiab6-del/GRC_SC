"""S7 (handbook step 18): risk treatment on the server-side case. The current rating is never changed, no finding is
created and no platform record is written (Q4): the only platform rows are acceptance ValidationFlows. Test DB only;
the model is a fake."""
from django.test import override_settings
from django.utils import timezone

from ai_onboarding import handbook_treatment as htr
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

    def rated_case(self, owner_confirmed=("R-06",)):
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
        self.ok(action="confirm_ratings", case_id=str(case.pk), data={"owner_confirmations": {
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
                    {"action": action, "addresses": p["addresses"][0]["key"], "role": p["roles"][-1],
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

