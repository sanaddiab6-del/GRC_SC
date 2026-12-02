"""Nawras Pay (ISO/IEC 27001:2022, SICO-AUD-2026-0008, 2026-12-02): logs nobody reviews, a third
party without an agreement, the judge's clause hint. No model call, no database."""
import unittest
from types import SimpleNamespace

from ai_onboarding import pre_assessment_llm as llm
from ai_onboarding import pre_assessment_service as rules
from ai_onboarding import pre_assessment_topics as topics

LOGS = "Application logs are collected, but nobody reviews them"
A815 = ("Logging This control enables logging of activities within systems to support monitoring, "
        "incident detection, and forensic investigations.")
A816 = ("Monitoring activities This control ensures the ongoing monitoring of system activities to detect, "
        "respond to, and mitigate security threats.")


def _subject(text):
    name, rest = text.split(" This ", 1)
    return topics.requirement_subject(name, "This " + rest)


def outcome(quote, clause, text, *, weakness_type="absent", subject="Application logs", words="nobody reviews them",
            relation="gap_explicit"):
    return rules.decide_outcome(
        relation, fact_uncertain=False, fact_states_deficiency=True, requirement_conditional=False,
        clause=clause, requirement_text=text, requirement_subject=_subject(text),
        fact_quote=quote, weakness_type=weakness_type, subject_words=subject, weakness_words=words)


class LogReviewTests(unittest.TestCase):
    def test_logs_nobody_reviews_is_a_log_review_gap(self):
        self.assertTrue(topics.states_log_review_gap(LOGS))
        self.assertTrue(topics.states_log_review_gap("Audit logs are never checked"))
        self.assertFalse(topics.states_log_review_gap("Nobody reviews the firewall rules"))
        self.assertFalse(topics.states_log_review_gap("Application logs are collected"))

    def test_monitoring_clause_is_non_compliant_whatever_type_the_model_chose(self):
        for kind in ("absent", "not_maintained", ""):
            with self.subTest(kind=kind):
                got = outcome(LOGS, "enables logging of activities within systems to support monitoring", A815,
                              weakness_type=kind)
                self.assertEqual(got.kind, rules.KIND_NON_COMPLIANT)
                got = outcome(LOGS, "ensures the ongoing monitoring of system activities", A816, weakness_type=kind)
                self.assertEqual(got.kind, rules.KIND_NON_COMPLIANT)

    def test_a_clause_without_monitoring_or_review_stays_to_be_confirmed(self):
        got = outcome(LOGS, "forensic investigations", A815)
        self.assertEqual(got.kind, rules.KIND_TO_BE_CONFIRMED)


class SubjectSameTests(unittest.TestCase):
    def test_logs_and_logging_name_the_same_subject(self):
        self.assertTrue(topics.subject_matches("Application logs", "logging this control enables logging"))

    def test_third_party_is_a_supplier(self):
        self.assertTrue(topics.subject_matches("third-party call center",
                                               "information security in supplier relationships"))
        self.assertTrue(topics.subject_matches("our vendor", "supplier agreements"))
        self.assertFalse(topics.subject_matches("third-party call center", "access rights"))

    def test_masking_is_a_sensitive_data_term(self):
        self.assertIn("mask*", topics.TOPICS["sensitive_data_storage"])


class ClauseHintTests(unittest.TestCase):
    def fact(self, quote, **kw):
        base = dict(index=0, quote=quote, sentence=quote + ".", claim="", topics=("governance_policy",),
                    uncertain=False)
        base.update(kw)
        return rules.VerifiedFact(**base)

    def test_absent_weakness_asks_for_the_establishing_words(self):
        fact = self.fact("We do not have a documented information security policy", role="weakness",
                         weakness_words="do not have a documented", subject_words="information security policy",
                         weakness_type="absent")
        self.assertEqual(llm.clause_hint(fact), llm.CLAUSE_HINTS["absent"])

    def test_leavers_and_logs_have_their_own_hint(self):
        self.assertEqual(llm.clause_hint(self.fact(
            "Accounts of employees who left the company are still active")), llm.LEAVERS_HINT)
        self.assertEqual(llm.clause_hint(self.fact(LOGS)), llm.LOG_REVIEW_HINT)

    def test_no_hint_for_a_measure_in_place(self):
        self.assertIsNone(llm.clause_hint(self.fact("MFA is enabled on the AWS console", role="control_in_place")))

    def test_hint_reaches_the_judge_but_not_for_an_uncertain_fact(self):
        sent = {}

        class Provider:
            def generate_structured(self, **kw):
                sent.update(kw["user_payload"])
                return {"judgements": []}

        selection = SimpleNamespace(provider=Provider(), config=SimpleNamespace(model="m", timeout_seconds=60,
                                                                                max_output_tokens=900))
        fact = self.fact(LOGS)
        llm.judge_fact(selection, sentence=fact.sentence, claim="", uncertain=False, shortlist=[], fact=fact)
        self.assertEqual(sent["clause_to_copy"], llm.LOG_REVIEW_HINT)
        llm.judge_fact(selection, sentence=fact.sentence, claim="", uncertain=True, shortlist=[], fact=fact)
        self.assertIsNone(sent["clause_to_copy"])

    def test_the_judge_still_has_no_compliant_or_not_applicable_relation(self):
        self.assertNotIn("compliant", rules.RELATIONS)
        self.assertNotIn("not_applicable", rules.RELATIONS)


if __name__ == "__main__":
    unittest.main()
