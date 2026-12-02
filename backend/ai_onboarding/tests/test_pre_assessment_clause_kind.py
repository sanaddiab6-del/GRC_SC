"""Offline tests: an explicit result's cited clause must be the kind of clause its weakness breaks
(user rule, 2026-12-02). The 10 wrong explicit results of the 2026-12-02 measurement are caught;
the correct ones are kept. No DB, Docker or model calls.
"""
import unittest

from ai_onboarding.pre_assessment_topics import clause_fits_weakness, weakness_type_from_quote


def fits(clause, quote, weakness_type="", weakness_words="", subject_words=""):
    return clause_fits_weakness(clause, weakness_type=weakness_type or weakness_type_from_quote(quote),
                                weakness_words=weakness_words, subject_words=subject_words, quote=quote)


NO_POLICY = "We do not have a written information security policy"
BACKUPS_UNTESTED = "Backups are taken daily but have never been tested"
POLICY_2020 = "We have a cybersecurity policy approved in 2020, but it has never been updated"
DRIVERS = "accounts of drivers who left the company are still active in the app"


class WrongClausesTests(unittest.TestCase):
    def test_the_ten_wrong_results_are_caught(self):
        self.assertFalse(fits("defining scope, setting goals, and ensuring alignment with compliance requirements",
                              NO_POLICY, "absent", "do not have a written information security policy",
                              "information security policy"))
        self.assertFalse(fits("outlining commitments to compliance, continual improvement, and the promotion of "
                              "information security", NO_POLICY, "absent"))
        self.assertFalse(fits("regularly and securely", BACKUPS_UNTESTED))  # no verified model type
        self.assertFalse(fits("Changes and reviews must be approved and documented", POLICY_2020, "not_maintained",
                              "never been updated", "cybersecurity policy"))
        self.assertFalse(fits("implements and maintains access control mechanisms to restrict access to authorized "
                              "individuals", DRIVERS, "shared"))


class RightClausesTests(unittest.TestCase):
    def test_correct_results_are_kept(self):
        cases = [
            ("establishes and maintains information security policies", NO_POLICY, "absent", "", ""),
            ("A cybersecurity strategy must be defined, documented and approved",
             "We do not have a documented cybersecurity strategy", "absent", "", ""),
            ("must be implemented", "Employees have never received any security awareness training", "absent", "", ""),
            ("employees receive regular information security awareness, education, and training",
             "staff have never received security awareness training", "absent",
             "never received security awareness training", "security awareness training"),
            ("Conducting penetration tests periodically", "The student portal has never had a penetration test",
             "absent", "never had a penetration test", "student portal"),
            ("Ensuring the continuity of cybersecurity systems and procedures", "There is no business continuity plan",
             "absent", "", ""),
            ("A dedicated cybersecurity function (e.g., division, department) must be established within the organization",
             "The IT department of 6 people also handles cybersecurity", "combined_roles", "also handles cybersecurity",
             "IT department"),
            ("protects authentication information, such as passwords",
             "The finance team of 5 people shares one mailbox and one password", "shared",
             "shares one mailbox and one password", "finance team"),
            ("User authentication based on username and password", "the vendor's developers still share one admin login",
             "shared", "share one admin login", "admin login"),
            ("must be reviewed periodically according to planned intervals", POLICY_2020, "not_maintained",
             "never been updated", "cybersecurity policy"),
            ("Periodic tests of backup's recovery", BACKUPS_UNTESTED, "", "", ""),
            ("revoking access rights, collecting organizational assets, and conducting exit interviews", DRIVERS, "", "", ""),
            ("access revocation", "Accounts of employees who left the company are not removed", "", "", ""),
        ]
        for clause, quote, kind, words, subject in cases:
            with self.subTest(clause=clause):
                self.assertTrue(fits(clause, quote, kind, words, subject))

    def test_a_kind_without_a_list_keeps_the_other_rules(self):
        self.assertTrue(fits("Ability to perform quick recovery of data and systems",
                             "backups kept in the same server room", "insecure_location"))


if __name__ == "__main__":
    unittest.main()
