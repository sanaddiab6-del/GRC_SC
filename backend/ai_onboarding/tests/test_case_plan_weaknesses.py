"""Offline tests: the case plan's weaknesses as the model reads them, and the draft gate that
uses their kind (Al-Noor, ECC, 2026-12-01).

Diagnosis that led here (replay of threat draft-05-02, "main campus data room", 5 attempts):
2 rejections were right (invented "no role-based access controls", borrowed shared login),
but "stored in the same location as the servers", "without segregation" and "not isolated
from server systems" repeat the stated "tapes stored in the same data room" and were rejected.

No DB, Docker or model calls.
"""
import unittest

from ai_onboarding import case_plan_gates as gates
from ai_onboarding.case_plan_service import stated_deficiencies, verify_weaknesses, weakness_types

AL_NOOR = (
    "The student information system runs on servers in the main campus data room. Backups of the "
    "student information system are taken weekly to tapes stored in the same data room. The IT "
    "department of 6 people also handles cybersecurity. We think some lab computers still run "
    "Windows 7, but we are not sure. The Ministry requires us to comply with ECC before the next "
    "academic year."
)
BACKUPS = ("Backups of the student information system are taken weekly to tapes stored in the same "
           "data room.")
IT_TEAM = "The IT department of 6 people also handles cybersecurity."


class VerifyWeaknessesTests(unittest.TestCase):
    def test_only_checked_weaknesses_are_kept(self):
        raw = [
            {"quote": "The IT department of 6 people also handles cybersecurity", "subject_words": "IT department",
             "weakness_type": "combined_roles"},
            {"quote": "tapes stored in the same data room", "subject_words": "Backups",
             "weakness_type": "insecure location"},
            {"quote": "The IT team has no budget", "subject_words": "IT team", "weakness_type": "absent"},  # not in text
            {"quote": "some lab computers still run Windows 7", "subject_words": "lab computers",
             "weakness_type": "not_maintained"},  # uncertain sentence
            {"quote": "The Ministry requires us to comply with ECC", "subject_words": "Ministry",
             "weakness_type": "absent"},  # a compliance demand
            {"quote": "The student information system runs on servers", "subject_words": "lab computers",
             "weakness_type": "insecure_location"},  # subject words not in its sentence
            {"quote": "Backups of the student information system", "subject_words": "Backups",
             "weakness_type": "bad"},  # unknown type
        ]
        kept = verify_weaknesses(raw, AL_NOOR)
        self.assertEqual([(w["sentence"], w["weakness_type"]) for w in kept],
                         [(IT_TEAM, "combined_roles"), (BACKUPS, "insecure_location")])

    def test_model_weakness_becomes_a_stated_deficiency(self):
        self.assertNotIn(IT_TEAM, stated_deficiencies(AL_NOOR))
        weaknesses = verify_weaknesses([{"quote": IT_TEAM, "subject_words": "IT department",
                                         "weakness_type": "combined_roles"}], AL_NOOR)
        self.assertIn(IT_TEAM, stated_deficiencies(AL_NOOR, weaknesses))
        self.assertEqual(weakness_types([IT_TEAM], weaknesses), ["combined_roles"])


class GateKindTests(unittest.TestCase):
    OWN = [BACKUPS]

    def test_paraphrases_of_the_same_kind_pass(self):
        for text in ("The backups are stored in the same location as the servers, increasing exposure.",
                     "Backups are stored in the same room as operational servers, allowing physical access to "
                     "tapes without segregation",
                     "Backups are stored in the same data room and are not isolated from server systems"):
            with self.subTest(text=text):
                self.assertEqual(gates.unstated_weaknesses([text], self.OWN), [text])  # before: rejected
                self.assertEqual(gates.unstated_weaknesses([text], self.OWN, own_types=["insecure_location"]), [])

    def test_new_weaknesses_are_still_rejected(self):
        for text in ("There is no role-based access control in the data room.",
                     "No access controls or audit logs are mentioned for the tapes, creating a conditional "
                     "vulnerability."):
            with self.subTest(text=text):
                self.assertEqual(gates.unstated_weaknesses([text], self.OWN, own_types=["insecure_location"]),
                                 [text])

    def test_outdated_repeats_never_updated(self):
        # Al-Noor drafts measurement 2026-12-02: finding 11-02 rejected for this paraphrase.
        own = ["We have a cybersecurity policy approved in 2020, but it has never been updated."]
        text = "The policy is outdated and lacks updates to reflect current threats or organizational changes."
        self.assertEqual(gates.unstated_weaknesses([text], own, hedge_excuses=False), [text])
        self.assertEqual(gates.unstated_weaknesses([text], own, hedge_excuses=False, own_types=["not_maintained"]), [])

    def test_absent_type_gives_no_excuse(self):
        text = "There is no role-based access control in the data room."
        self.assertEqual(gates.unstated_weaknesses([text], self.OWN, own_types=["absent"]), [text])

    def test_combined_roles_paraphrase(self):
        text = "The university has no dedicated cybersecurity function."
        self.assertEqual(gates.unstated_weaknesses([text], [IT_TEAM], own_types=["combined_roles"]), [])
        self.assertEqual(gates.unstated_weaknesses(["There is no incident response team."], [IT_TEAM],
                                                   own_types=["combined_roles"]),
                         ["There is no incident response team."])


if __name__ == "__main__":
    unittest.main()
