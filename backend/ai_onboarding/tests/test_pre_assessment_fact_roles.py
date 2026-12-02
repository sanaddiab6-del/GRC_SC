"""Offline tests: extract v2. The model says whether a quote states a weakness (also one with
no negative word), what it is about and its type; the code only checks the copied words.

Al-Noor Private University (ECC, 2026-12-01) cases. No DB, Docker or model calls.
"""
import unittest

from ai_onboarding import pre_assessment_service as rules
from ai_onboarding.pre_assessment_topics import is_external_demand

AL_NOOR = (
    "Al-Noor Private University in Riyadh has 4,000 students and 350 staff. We have a cybersecurity "
    "policy approved in 2020, but it has never been updated. There is no business continuity plan. "
    "The IT department of 6 people also handles cybersecurity. All staff accounts use multi-factor "
    "authentication. The Ministry requires us to comply with ECC before the next academic year."
)
ECC_121 = (
    "A dedicated cybersecurity function (e.g., division) must be established within the organization. "
    "This function must be independent from the Information Technology/Information Communication and "
    "Technology (IT/ICT) functions."
)


def fact(quote, **fields):
    raw = {"quote": quote, "claim_en": "", "topics": ["governance_policy"], "certainty": "stated", **fields}
    facts, dropped = rules.verify_facts([raw], AL_NOOR)
    return facts[0] if facts else None


IT_TEAM = "The IT department of 6 people also handles cybersecurity"


class ModelWeaknessTests(unittest.TestCase):
    def test_weakness_without_negative_word_counts_when_words_are_copied(self):
        f = fact(IT_TEAM, role="weakness", weakness_words="also handles cybersecurity",
                 subject_words="IT department", weakness_type="combined_roles")
        self.assertTrue(f.model_weakness)
        self.assertTrue(f.states_deficiency)
        self.assertEqual(f.weakness_words, "also handles cybersecurity")

    def test_without_the_model_the_regex_alone_finds_nothing_there(self):
        self.assertFalse(fact(IT_TEAM).states_deficiency)

    def test_words_not_in_the_quote_are_not_a_weakness(self):
        f = fact(IT_TEAM, role="weakness", weakness_words="no dedicated cybersecurity team",
                 subject_words="IT department", weakness_type="combined_roles")
        self.assertFalse(f.model_weakness)
        self.assertEqual(f.weakness_words, "")
        self.assertFalse(f.states_deficiency)  # no regex cue either

    def test_subject_must_be_in_the_same_sentence(self):
        f = fact(IT_TEAM, role="weakness", weakness_words="also handles cybersecurity",
                 subject_words="cybersecurity policy", weakness_type="combined_roles")
        self.assertEqual(f.subject_words, "")
        self.assertFalse(f.model_weakness)

    def test_unknown_type_is_not_a_verified_weakness(self):
        f = fact(IT_TEAM, role="weakness", weakness_words="also handles cybersecurity",
                 subject_words="IT department", weakness_type="bad governance")
        self.assertFalse(f.model_weakness)

    def test_cut_role_word_is_read_when_unambiguous(self):
        # Najd measurement 2026-12-01: the model wrote "role": "weak" in all 3 runs.
        f = fact(IT_TEAM, role="weak", weakness_words="also handles cybersecurity",
                 subject_words="IT department", weakness_type="combined_roles")
        self.assertEqual(f.role, "weakness")
        self.assertTrue(f.model_weakness)
        self.assertEqual(fact(IT_TEAM, role="con").role, "")  # too short to tell

    def test_type_spelling_is_normalised(self):
        f = fact(IT_TEAM, role="Weakness", weakness_words="also handles cybersecurity",
                 subject_words="IT department", weakness_type="combined roles")
        self.assertEqual((f.role, f.weakness_type), ("weakness", "combined_roles"))

    def test_regex_floor_model_says_no_weakness_gives_no_explicit_result(self):
        f = fact("There is no business continuity plan", role="control_in_place")
        self.assertFalse(f.states_deficiency)
        self.assertTrue(f.judgeable)  # still judged: at most To be confirmed

    def test_missing_role_keeps_the_regex_rule(self):
        self.assertTrue(fact("There is no business continuity plan").states_deficiency)

    def test_uncertain_role_makes_the_fact_uncertain(self):
        self.assertTrue(fact(IT_TEAM, role="uncertain").uncertain)

    def test_weakness_fields_are_dropped_for_other_roles(self):
        f = fact("All staff accounts use multi-factor authentication", role="control_in_place",
                 weakness_words="multi-factor authentication", subject_words="staff accounts", weakness_type="absent")
        self.assertEqual((f.weakness_words, f.subject_words, f.weakness_type), ("", "", ""))


class PlanIsNotAWeaknessTests(unittest.TestCase):
    ISO_CITY = ("ISO CITY is a university in Amman. All data is hosted on internal on-premise servers, including "
                "student and staff records. A new internal data protection policy was approved and must be "
                "implemented within 2 months.")

    def test_obligation_copied_as_weakness_is_not_a_weakness(self):
        # ISO CITY measurement 2026-12-01: A.5.1 Partially from this plan.
        facts, _ = rules.verify_facts([{
            "quote": "A new internal data protection policy was approved and must be implemented within 2 months",
            "claim_en": "", "topics": ["governance_policy"], "certainty": "stated", "role": "weakness",
            "weakness_words": "must be implemented within 2 months", "subject_words": "data protection policy",
            "weakness_type": "not_maintained"}], self.ISO_CITY)
        self.assertFalse(facts[0].model_weakness)
        self.assertFalse(facts[0].states_deficiency)

    def test_plan_as_a_noun_is_still_a_weakness(self):
        # 2026-12-02 re-measurement: "no business continuity plan" was dropped as a "plan".
        from ai_onboarding.pre_assessment_topics import states_obligation_or_plan
        self.assertFalse(states_obligation_or_plan("no business continuity plan"))
        self.assertFalse(states_obligation_or_plan("no incident response plan and no plans for one"))
        self.assertTrue(states_obligation_or_plan("we plan to buy a firewall"))
        self.assertTrue(states_obligation_or_plan("is scheduled to be reviewed"))
        f = fact("There is no business continuity plan", role="weakness",
                 weakness_words="no business continuity plan", subject_words="business continuity plan",
                 weakness_type="absent")
        self.assertTrue(f.model_weakness)

    def test_case_plan_skips_it_too(self):
        from ai_onboarding.case_plan_service import verify_weaknesses
        self.assertEqual(verify_weaknesses([{"quote": "must be implemented within 2 months",
                                             "subject_words": "data protection policy",
                                             "weakness_type": "not_maintained"}], self.ISO_CITY), [])


class ContextTests(unittest.TestCase):
    def test_who_asks_for_compliance_is_never_judged(self):
        f = fact("The Ministry requires us to comply with ECC before the next academic year")
        self.assertFalse(f.judgeable)
        self.assertTrue(is_external_demand("We need PCI DSS compliance because the bank asked us."))

    def test_a_demand_with_a_weakness_is_still_judged(self):
        self.assertFalse(is_external_demand("The bank asked us to comply because we still share one password."))

    def test_model_context_without_weakness_word_is_not_judged(self):
        self.assertFalse(fact("Al-Noor Private University in Riyadh has 4,000 students", role="context").judgeable)


class OutcomeTests(unittest.TestCase):
    def test_implicit_weakness_can_be_explicit(self):
        f = fact(IT_TEAM, role="weakness", weakness_words="also handles cybersecurity",
                 subject_words="IT department", weakness_type="combined_roles")
        outcome = rules.decide_outcome(
            "gap_explicit", fact_uncertain=False, fact_states_deficiency=f.states_deficiency,
            requirement_conditional=False,
            clause="This function must be independent from the Information Technology",
            requirement_text=ECC_121, requirement_subject="a dedicated cybersecurity function (e.g., division)",
            fact_quote=f.quote)
        self.assertEqual(outcome.kind, rules.KIND_NON_COMPLIANT)

    def test_without_the_model_it_stays_to_be_confirmed(self):
        outcome = rules.decide_outcome(
            "gap_explicit", fact_uncertain=False, fact_states_deficiency=fact(IT_TEAM).states_deficiency,
            requirement_conditional=False,
            clause="This function must be independent from the Information Technology",
            requirement_text=ECC_121, requirement_subject="a dedicated cybersecurity function (e.g., division)",
            fact_quote=IT_TEAM)
        self.assertEqual(outcome.kind, rules.KIND_TO_BE_CONFIRMED)


if __name__ == "__main__":
    unittest.main()
