"""Offline tests: a planned draft must not state a security measure the objective never names
(Al-Noor asset drafts, 2026-12-01: "dedicated servers", "regular monitoring", "secure API
endpoints", "cloud-based", "identity directory"). The sentence is deleted (repair), the draft is
kept when the rest still passes.

No DB, Docker or model calls.
"""
import unittest

from ai_onboarding import case_plan_gates as gates

AL_NOOR = (
    "The student information system runs on servers in the main campus data room. The online exam "
    "portal is hosted by an external vendor. All staff accounts use multi-factor authentication."
)


class InventedPositiveFactTests(unittest.TestCase):
    def test_inventions_from_al_noor_are_found(self):
        for sentence in (
            "The student information system operates on dedicated servers housed in the main campus data room.",
            "The system connects to internal network services and relies on stable server configurations and "
            "regular monitoring to maintain integrity and availability.",
            "This asset connects directly to the student information system via secure API endpoints.",
            "The asset operates within a cloud-based service environment.",
            "Staff accounts are managed within the university's identity directory system.",
        ):
            with self.subTest(sentence=sentence):
                self.assertEqual(gates.invented_positive_facts([sentence], AL_NOOR), [sentence])

    def test_what_the_text_states_or_proposes_is_not_an_invention(self):
        for sentence in (
            "Staff accounts use multi-factor authentication for every login.",  # stated in the objective
            "Implement role-based access controls and audit logging on the portal.",  # a proposal
            "The portal should be monitored for unusual admin logins.",  # a rule
            "If the data room is not monitored, tapes could be taken unnoticed.",  # a condition
            "The data room is not monitored.",  # a weakness: the weakness gate decides
            "Is the portal protected by a firewall?",  # a question
            "The student information system holds grades and enrollment records.",  # no security measure
        ):
            with self.subTest(sentence=sentence):
                self.assertEqual(gates.invented_positive_facts([sentence], AL_NOOR), [])

    def test_gate_order_and_repair(self):
        content = ("The student information system holds grades and enrollment records. "
                   "It operates on dedicated servers in the main campus data room.")
        failure = gates.planned_draft_failure(code="assets", title="Asset: Student information system",
                                              content=content, texts=[content], planned_quote="",
                                              own_weaknesses=[], objective=AL_NOOR)
        self.assertEqual(failure, "invented_positive_fact")
        self.assertIn("invented_positive_fact", gates.REPAIRABLE_FAILURES)
        bad = gates.offending_sentences([content], code="assets", planned_quote="", own_weaknesses=[],
                                        objective=AL_NOOR, content=content)
        self.assertEqual(bad, [("It operates on dedicated servers in the main campus data room.",
                                "invented_positive_fact")])

    def test_only_planned_activities_that_describe_the_organization(self):
        content = "Monitoring runs on dedicated servers."
        for code in ("applied_controls", "policies", "evidence_requests", "remediation"):
            with self.subTest(code=code):
                self.assertIsNone(gates.planned_draft_failure(code=code, title="t", content=content, texts=[content],
                                                              planned_quote="", own_weaknesses=[], objective=AL_NOOR))


if __name__ == "__main__":
    unittest.main()
