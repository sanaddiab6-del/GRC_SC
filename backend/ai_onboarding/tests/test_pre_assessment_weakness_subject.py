"""Offline tests: the weakness type and what it is about choose the clause (Al-Noor, ECC,
2026-12-01).

* absent + same subject: a thing that does not exist is not defined, documented or approved
  either ("There is no business continuity plan" -> ECC 3-1-1 Non-compliant);
* the same absence says nothing about a requirement on another subject;
* not_maintained: only a review/update requirement about the same subject ("policy approved in
  2020, never updated" -> ECC 1-3-4, not 1-8-1 "Cybersecurity reviews").

No DB, Docker or model calls.
"""
import unittest

from ai_onboarding import pre_assessment_service as rules
from ai_onboarding.pre_assessment_topics import (RequirementCandidate, requirement_subject, shortlist_requirements,
                                                 subject_matches)

ECC_311 = "Cybersecurity requirements for business continuity management must be defined, documented and approved."
ECC_131 = ("Cybersecurity policies and procedures must be defined and documented by the cybersecurity function, "
           "approved by the Authorizing Official, and disseminated to relevant parties inside and outside the "
           "organization.")
ECC_134 = ("The cybersecurity policies and procedures must be reviewed periodically according to planned intervals "
           "or upon changes to related laws and regulations. Changes and reviews must be approved and documented.")
ECC_181 = ("Cybersecurity reviews must be conducted periodically by the cybersecurity function in the organization "
           "to assess the compliance with the cybersecurity controls in the organization.")
BCP = "There is no business continuity plan"
POLICY = "We have a cybersecurity policy approved in 2020, but it has never been updated"


def outcome(quote, text, clause, *, weakness_type="", subject_words="", relation="gap_explicit"):
    return rules.decide_outcome(
        relation, fact_uncertain=False, fact_states_deficiency=True, requirement_conditional=False,
        clause=clause, requirement_text=text, requirement_subject=requirement_subject("", text),
        fact_quote=quote, weakness_type=weakness_type, subject_words=subject_words)


class SubjectMatchTests(unittest.TestCase):
    def test_distinctive_words_decide(self):
        self.assertTrue(subject_matches("business continuity plan", requirement_subject("", ECC_311)))
        self.assertTrue(subject_matches("cybersecurity policy", requirement_subject("", ECC_134)))
        # "cybersecurity" alone is in every ECC requirement: it is not a match.
        self.assertFalse(subject_matches("cybersecurity policy", requirement_subject("", ECC_181)))
        self.assertFalse(subject_matches("", requirement_subject("", ECC_311)))


ECC_1101 = ("A cybersecurity awareness program must be developed and approved. The program must be conducted "
            "periodically through multiple channels to strengthen the awareness about cybersecurity.")


class AbsenceTests(unittest.TestCase):
    def test_activity_never_done_does_not_show_the_programme_was_never_approved(self):
        # Najd measurement 2026-12-01: 1-10-1 Non-compliant on "must be developed and approved" x3.
        result = outcome("Employees have never received any security awareness training", ECC_1101,
                         "A cybersecurity awareness program must be developed and approved",
                         weakness_type="absent", subject_words="security awareness training")
        self.assertEqual(result.kind, rules.KIND_TO_BE_CONFIRMED)

    def test_absent_thing_is_not_documented_either(self):
        result = outcome(BCP, ECC_311, "must be defined, documented and approved",
                         weakness_type="absent", subject_words="business continuity plan")
        self.assertEqual(result.kind, rules.KIND_NON_COMPLIANT)

    def test_without_the_subject_it_stays_to_be_confirmed(self):
        self.assertEqual(outcome(BCP, ECC_311, "must be defined, documented and approved").kind,
                         rules.KIND_TO_BE_CONFIRMED)

    def test_absence_says_nothing_about_another_subject(self):
        result = outcome(BCP, ECC_131, "Cybersecurity policies and procedures must be defined and documented",
                         weakness_type="absent", subject_words="business continuity plan")
        self.assertEqual(result.kind, rules.KIND_TO_BE_CONFIRMED)


class MaintenanceTests(unittest.TestCase):
    def test_review_requirement_of_the_same_subject_is_partial(self):
        result = outcome(POLICY, ECC_134, "must be reviewed periodically according to planned intervals",
                         weakness_type="not_maintained", subject_words="cybersecurity policy")
        self.assertEqual(result.kind, rules.KIND_PARTIAL)

    def test_review_requirement_of_another_subject_is_to_be_confirmed(self):
        result = outcome(POLICY, ECC_181, "Cybersecurity reviews must be conducted periodically",
                         weakness_type="not_maintained", subject_words="cybersecurity policy")
        self.assertEqual(result.kind, rules.KIND_TO_BE_CONFIRMED)


ECC_293 = ("The cybersecurity requirements for backup and recovery management must include at least the "
           "following: 2-9-3-1 Scope and coverage of backups to cover critical technology and information assets. "
           "2-9-3-2 Ability to perform quick recovery of data and systems after cybersecurity incidents.")


class LocationTests(unittest.TestCase):
    def test_weakness_of_place_is_partial_at_most(self):
        # Najd re-measurement 2026-12-02: 2-9-3 Non-compliant x3; gold: Partially at most.
        result = outcome("We take backups once a week to an external hard drive kept in the same server room",
                         ECC_293, "Ability to perform quick recovery of data and systems after cybersecurity incidents",
                         weakness_type="insecure_location", subject_words="backups")
        self.assertEqual(result.kind, rules.KIND_PARTIAL)


class SubjectFirstRetrievalTests(unittest.TestCase):
    def test_requirements_on_the_weakness_subject_come_first(self):
        # Al-Noor measurement 2026-12-01: 1-3-4 was rank 17, the short list held 1-8-x and 1-1-x.
        candidates = [RequirementCandidate(key=r, ref_id=r, text=t, order=i, subject=requirement_subject("", t))
                      for i, (r, t) in enumerate([("1-8-1", ECC_181), ("1-3-4", ECC_134), ("1-3-1", ECC_131)])]
        claim = "cybersecurity reviews conducted periodically by the cybersecurity function"
        self.assertEqual(shortlist_requirements(candidates, ("governance_policy",), claim, k=1)[0].ref_id, "1-8-1")
        first = shortlist_requirements(candidates, ("governance_policy",), claim, k=1,
                                       subject_words="cybersecurity policy")[0]
        self.assertIn(first.ref_id, ("1-3-4", "1-3-1"))


class RetrievalTests(unittest.TestCase):
    def test_verified_weakness_brings_the_review_requirement_of_its_subject(self):
        candidates = [RequirementCandidate(key=r, ref_id=r, text=t, order=i, subject=requirement_subject("", t))
                      for i, (r, t) in enumerate([("1-3-1", ECC_131), ("1-3-4", ECC_134), ("1-8-1", ECC_181),
                                                  ("3-1-1", ECC_311)])]
        fact = rules.VerifiedFact(index=0, quote=POLICY, sentence=POLICY + ".", claim="Policy not updated since 2020.",
                                  topics=("governance_policy",), uncertain=False, role="weakness",
                                  weakness_words="never been updated", subject_words="cybersecurity policy",
                                  weakness_type="not_maintained")
        shortlist = shortlist_requirements(candidates, fact.topics, fact.retrieval_claim, k=2)
        self.assertEqual(shortlist[0].ref_id, "1-3-4")


if __name__ == "__main__":
    unittest.main()
