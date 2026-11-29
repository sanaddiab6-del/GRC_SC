"""Offline tests: SICO AI Pre-Assessment subject anchor, replayed on the real libraries.

The "drop" cases are the exact clauses qwen3:4b-instruct cited in the baseline measurement
(2026-11-25) for findings about another subject, or citing a clause the quote does not
contradict. The "keep" cases are correct GRC findings. No DB, Docker or model calls.
"""
import unittest
from pathlib import Path

import yaml

from ai_onboarding import pre_assessment_service as rules
from ai_onboarding.pre_assessment_topics import build_candidates, missing_anchors, requirement_subject

LIBRARIES = Path(__file__).resolve().parents[2] / "library" / "libraries"

NAJD = (
    "We are a water utility company in Riyadh with 150 employees. We do not have a documented cybersecurity "
    "strategy. Our IT manager is also responsible for cybersecurity because we have no separate cybersecurity "
    "team. Employees have never received any security awareness training. We take backups once a week to an "
    "external hard drive kept in the same server room. Our maintenance vendor connects remotely using one "
    "shared VPN account. We need to comply with ECC this year."
)
PETRA = (
    "We are an online store in Amman selling electronics. Customers pay by card on our website and we also have "
    "3 shops with card machines. Our website runs on a hosting company server and the developer still uses the "
    "same admin password since 2022. We keep customer orders in a database but not sure if card numbers are "
    "saved there. We need PCI DSS compliance because the bank asked us."
)
ZAYTOUNA = (
    "Zaytouna Medical Labs runs 3 diagnostic labs in Amman with 90 staff. Patient test results are stored in a lab "
    "system on a local server, and staff use Microsoft 365 for email. We do not have a written information security "
    "policy. We have never done a risk assessment. Accounts of employees who left the company are not removed. "
    "Backups are taken daily but have never been tested. We are not sure if staff laptops are encrypted. A hospital "
    "client asked us to get ISO 27001 certified within 9 months."
)
MASAR = (
    "Trucks have GPS trackers managed through a fleet app; accounts of drivers who left the company are still active "
    "in the app. The warehouse uses handheld scanners connected to the warehouse Wi-Fi, and the Wi-Fi password has not "
    "been changed since 2021. The finance team of 5 people shares one mailbox and one password. We have an IT "
    "policy from 2019 that has never been reviewed. Customers track shipments through our web portal, which has "
    "never had a penetration test. Backups of the file server at the Amman office are copied every night to a NAS "
    "in the same office. Last year an accountant's laptop was infected by ransomware from an email, and staff have "
    "never received security awareness training."
)
QUOTES = {
    "strategy": "We do not have a documented cybersecurity strategy",
    "it_manager": "Our IT manager is also responsible for cybersecurity because we have no separate cybersecurity team",
    "awareness": "Employees have never received any security awareness training",
    "backups": "We take backups once a week to an external hard drive kept in the same server room",
    "vpn": "Our maintenance vendor connects remotely using one shared VPN account",
    "password": "the developer still uses the same admin password since 2022",
    "no_policy": "We do not have a written information security policy",
    "no_risk": "We have never done a risk assessment",
    "untested_backups": "Backups are taken daily but have never been tested",
    "shared_mailbox": "The finance team of 5 people shares one mailbox and one password",
    "wifi_password": "the Wi-Fi password has not been changed since 2021",
    "old_policy": "We have an IT policy from 2019 that has never been reviewed",
    "no_pentest": "Customers track shipments through our web portal, which has never had a penetration test",
    "nas_same_office": "Backups of the file server at the Amman office are copied every night to a NAS in the same office",
    "no_training": "staff have never received security awareness training",
}

# (library, objective, quote key, ref, relation, clause cited, expected kind)
KEEP = [
    ("ecc-1.yaml", NAJD, "strategy", "1-1-1", "gap_explicit",
     "A cybersecurity strategy must be defined, documented and approved", rules.KIND_NON_COMPLIANT),
    ("ecc-1.yaml", NAJD, "it_manager", "1-2-1", "gap_explicit",
     "A dedicated cybersecurity function (e.g., division, department) must be established within the organization",
     rules.KIND_NON_COMPLIANT),
    ("ecc-1.yaml", NAJD, "awareness", "1-10-2", "gap_explicit", "must be implemented", rules.KIND_NON_COMPLIANT),
    # The clause the quote really contradicts.
    ("ecc-1.yaml", NAJD, "awareness", "1-10-1", "gap_explicit",
     "The program must be conducted periodically through multiple channels", rules.KIND_NON_COMPLIANT),
    ("ecc-1.yaml", NAJD, "vpn", "2-2-3", "gap_explicit",
     "User authentication based on username and password", rules.KIND_NON_COMPLIANT),
    ("ecc-1.yaml", NAJD, "backups", "2-9-3", "partial_explicit",
     "Ability to perform quick recovery of data and systems after cybersecurity incidents", rules.KIND_PARTIAL),
    # Zaytouna (ISO 27001:2022, the user's browser test of 2026-11-28).
    ("iso27001-2022.yaml", ZAYTOUNA, "no_policy", "A.5.1", "gap_explicit",
     "establishes and maintains information security policies aligned with organizational objectives",
     rules.KIND_NON_COMPLIANT),
    ("iso27001-2022.yaml", ZAYTOUNA, "no_policy", "5.2", "gap_explicit",
     "Establish an information security policy aligned with the organization's objectives and strategic direction",
     rules.KIND_NON_COMPLIANT),
    ("iso27001-2022.yaml", ZAYTOUNA, "no_risk", "6.1.2", "gap_explicit",
     "Establish a process to assess information security risks at planned intervals", rules.KIND_NON_COMPLIANT),
    ("iso27001-2022.yaml", ZAYTOUNA, "no_risk", "8.2", "gap_explicit",
     "Implement the risk assessment process to identify, evaluate, and prioritize information security risks",
     rules.KIND_NON_COMPLIANT),
    # Accepted by the user: the official A.8.13 text requires backup testing; the library text is short.
    ("iso27001-2022.yaml", ZAYTOUNA, "untested_backups", "A.8.13", "partial_explicit",
     "critical information is backed up regularly and securely", rules.KIND_PARTIAL),
    # Masar (2026-11-29): one shared mailbox password breaks individual identity.
    ("iso27001-2022.yaml", MASAR, "shared_mailbox", "A.5.16", "gap_explicit",
     "identities are managed securely to guarantee accurate and reliable access to systems", rules.KIND_NON_COMPLIANT),
    ("iso27001-2022.yaml", MASAR, "shared_mailbox", "A.5.17", "gap_explicit",
     "protects authentication information, such as passwords", rules.KIND_NON_COMPLIANT),
    # Exists but not maintained: only a review/update/test clause, and only in part.
    ("iso27001-2022.yaml", MASAR, "wifi_password", "A.5.17", "gap_explicit", "periodic password updates",
     rules.KIND_PARTIAL),
    ("iso27001-2022.yaml", MASAR, "old_policy", "A.5.1", "gap_explicit",
     "establishes and maintains information security policies aligned with organizational objectives",
     rules.KIND_PARTIAL),
    ("iso27001-2022.yaml", ZAYTOUNA, "untested_backups", "A.8.13", "gap_explicit",
     "critical information is backed up regularly and securely", rules.KIND_PARTIAL),
    # A weakness of place contradicts availability after an incident.
    ("iso27001-2022.yaml", MASAR, "nas_same_office", "A.8.13", "partial_explicit",
     "to ensure its availability in case of incidents or disasters", rules.KIND_PARTIAL),
    # Total absence: Non-compliant even when the model says "partial" (user, 2026-11-29).
    ("iso27001-2022.yaml", MASAR, "no_training", "A.6.3", "partial_explicit",
     "employees receive regular information security awareness, education, and training", rules.KIND_NON_COMPLIANT),
    # Conditional requirement: stays a Potential gap.
    ("pcidss-4_0.yaml", PETRA, "password", "8.3.9", "gap_explicit",
     "Passwords/passphrases are changed at least once every 90 days", rules.KIND_POTENTIAL_GAP),
]
DROP = [
    # Another subject.
    ("pcidss-4_0.yaml", PETRA, "password", "8.6.3", "gap_explicit", "Passwords/passphrases are changed periodically"),
    ("ecc-1.yaml", NAJD, "it_manager", "1-2-3", "gap_explicit",
     "The committee must include the head of the cybersecurity function as one of its members"),
    ("ecc-1.yaml", NAJD, "it_manager", "1-4-1", "gap_explicit",
     "Cybersecurity organizational structure and related roles and responsibilities must be defined, documented, "
     "approved, supported and assigned by the Authorizing Official"),
    ("ecc-1.yaml", NAJD, "awareness", "1-10-3", "gap_explicit",
     "must cover the latest cyber threats and how to protect against them"),
    # Audits / reviews are another subject (seen after the first anchor commit).
    ("ecc-1.yaml", NAJD, "it_manager", "1-8-2", "gap_explicit",
     "Cybersecurity audits and reviews must be conducted by independent parties outside the cybersecurity function"),
    ("ecc-1.yaml", NAJD, "awareness", "1-10-5", "gap_explicit", "must be reviewed periodically"),
    # The policy exists: "Establish a policy" is not contradicted by "never been reviewed".
    ("iso27001-2022.yaml", MASAR, "old_policy", "5.2", "gap_explicit",
     "aligned with the organization's objectives and strategic direction"),
    # Access rights are another subject for an IT policy.
    ("iso27001-2022.yaml", MASAR, "old_policy", "A.5.18", "gap_explicit",
     "regularly reviewed and managed to align with roles and responsibilities"),
    # Measured 2026-11-29 (commit 1 v2): browsing, need-to-know and secure development are
    # other subjects; "backed up regularly" is not what a NAS in the same office contradicts.
    ("ecc-1.yaml", NAJD, "vpn", "2-5-3", "gap_explicit",
     "Secure browsing and Internet connectivity including restrictions on the use of file storage/sharing and "
     "remote access websites"),
    ("iso27001-2022.yaml", MASAR, "shared_mailbox", "A.8.3", "gap_explicit",
     "restricts access to sensitive information based on need-to-know principles"),
    ("iso27001-2022.yaml", MASAR, "no_pentest", "A.8.26", "partial_explicit", "safeguard against vulnerabilities"),
    ("iso27001-2022.yaml", MASAR, "no_pentest", "A.8.29", "partial_explicit",
     "security testing is conducted during development and acceptance phases to identify weaknesses"),
    ("iso27001-2022.yaml", MASAR, "nas_same_office", "A.8.13", "partial_explicit",
     "critical information is backed up regularly and securely"),
    # Contracts are another subject for a shared VPN account (Najd, commit 1 v3).
    ("ecc-1.yaml", NAJD, "vpn", "4-1-2", "gap_explicit",
     "Non-disclosure clauses and secure removal of organization's data by third parties upon end of service"),
    # Identity is another subject for a Wi-Fi password (Masar, 2026-11-29).
    ("iso27001-2022.yaml", MASAR, "wifi_password", "A.5.16", "gap_explicit",
     "identities are managed securely to guarantee accurate and reliable access to systems"),
    # Project management is another subject (Zaytouna, 2026-11-28).
    ("iso27001-2022.yaml", ZAYTOUNA, "no_risk", "A.5.8", "partial_explicit", "Measures include risk assessments"),
    # A clause the quote does not contradict.
    ("ecc-1.yaml", NAJD, "awareness", "1-10-1", "gap_explicit", "must be developed and approved"),
    ("ecc-1.yaml", NAJD, "vpn", "2-2-3", "gap_explicit", "Multi-factor authentication for remote access"),
    ("ecc-1.yaml", NAJD, "backups", "2-9-3", "partial_explicit",
     "Scope and coverage of backups to cover critical technology and information assets"),
]


def _candidate(library, ref):
    nodes = yaml.safe_load((LIBRARIES / library).read_text(encoding="utf-8"))["objects"]["framework"]["requirement_nodes"]
    return next(c for c in build_candidates(nodes) if c.ref_id == ref)


def _decide(library, objective, quote_key, ref, relation, clause):
    facts, _ = rules.verify_facts([{"quote": QUOTES[quote_key], "topics": ["governance_policy"],
                                    "certainty": "stated"}], objective)
    candidate = _candidate(library, ref)
    results, _ = rules.plan_fact_results(facts[0], [candidate], [
        {"ref_id": ref, "relation": relation, "violated_clause": clause}])
    return results[0].outcome.kind


@unittest.skipUnless(LIBRARIES.is_dir(), "framework libraries are not available")
class SubjectAnchorReplayTests(unittest.TestCase):
    def test_correct_findings_are_kept(self):
        for library, objective, quote_key, ref, relation, clause, expected in KEEP:
            with self.subTest(ref=ref, clause=clause):
                self.assertEqual(_decide(library, objective, quote_key, ref, relation, clause), expected)

    def test_other_subject_or_wrong_clause_becomes_to_be_confirmed(self):
        for library, objective, quote_key, ref, relation, clause in DROP:
            with self.subTest(ref=ref, clause=clause):
                self.assertEqual(_decide(library, objective, quote_key, ref, relation, clause),
                                 rules.KIND_TO_BE_CONFIRMED)


class SubjectAnchorUnitTests(unittest.TestCase):
    def test_requirement_subject_is_the_text_before_the_first_verb(self):
        self.assertEqual(
            requirement_subject(None, "Passwords/passphrases for any application and system accounts are protected"),
            "passwords/passphrases for any application and system accounts")
        # ISO "This control <verb> ...": the subject is the control's name, whatever the verb.
        self.assertEqual(requirement_subject("Access control", "This control implements access control"),
                         "access control")
        self.assertEqual(requirement_subject("Authentication information",
                                             "This control protects authentication information. Measures include encryption"),
                         "authentication information")

    def test_missing_anchor_names_the_concept(self):
        self.assertEqual(missing_anchors("a cybersecurity steering committee", "", "no separate cybersecurity team"),
                         ["committee"])
        self.assertEqual(missing_anchors("", "Multi-factor authentication for remote access",
                                         "connects remotely using one shared VPN account"), ["mfa"])
        self.assertEqual(missing_anchors("a cybersecurity strategy", "", "We do not have a documented cybersecurity strategy"), [])

    def test_audit_and_review_need_their_own_evidence(self):
        self.assertEqual(missing_anchors("", "must be reviewed periodically",
                                         "Employees have never received any security awareness training"),
                         ["audit_review"])
        self.assertEqual(missing_anchors("", "must be reviewed periodically",
                                         "We have never reviewed our access rights"), [])

    def test_project_management_needs_its_own_evidence(self):
        self.assertEqual(missing_anchors("information security in project management this control",
                                         "Measures include risk assessments", "We have never done a risk assessment"),
                         ["project_management"])
        self.assertEqual(missing_anchors("information security in project management this control",
                                         "Measures include risk assessments",
                                         "Our IT projects never include a risk assessment"), [])

    def test_exists_but_not_maintained(self):
        from ai_onboarding.pre_assessment_topics import is_maintenance_clause, states_maintenance_gap
        for quote in ("We have an IT policy from 2019 that has never been reviewed",
                      "Backups are taken daily but have never been tested",
                      "the Wi-Fi password has not been changed since 2021"):
            self.assertTrue(states_maintenance_gap(quote), quote)
        for quote in ("We do not have a written information security policy", "We have never done a risk assessment",
                      "Employees have never received any security awareness training"):
            self.assertFalse(states_maintenance_gap(quote), quote)
        self.assertTrue(is_maintenance_clause("periodic password updates"))
        self.assertTrue(is_maintenance_clause("critical information is backed up regularly and securely"))
        self.assertFalse(is_maintenance_clause("Establish an information security policy aligned with objectives"))

    def test_total_absence_is_not_a_maintenance_gap(self):
        from ai_onboarding.pre_assessment_topics import states_absence
        for quote in ("staff have never received security awareness training", "We have never done a risk assessment",
                      "We do not have a written information security policy",
                      "we have no separate cybersecurity team",
                      "the web portal has never had a penetration test"):
            self.assertTrue(states_absence(quote), quote)
        for quote in ("Backups are taken daily but have never been tested",
                      "We have an IT policy from 2019 that has never been reviewed",
                      "We take backups once a week to an external hard drive kept in the same server room"):
            self.assertFalse(states_absence(quote), quote)

    def test_incidents_in_a_clause_are_context_not_subject(self):
        self.assertEqual(missing_anchors("backup and recovery management",
                                         "quick recovery of data and systems after cybersecurity incidents",
                                         "We take backups once a week"), [])
        self.assertEqual(missing_anchors("cybersecurity incident management", "", "We take backups once a week"),
                         ["incidents"])

    def test_arabic_quote_shows_no_english_anchor(self):
        # Recorded for phase 3: Arabic objectives fall back to To be confirmed.
        self.assertEqual(missing_anchors("a cybersecurity strategy", "", "ما عنا استراتيجية أمن سيبراني موثقة"),
                         ["strategy"])


if __name__ == "__main__":
    unittest.main()
