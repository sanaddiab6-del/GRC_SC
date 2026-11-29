"""Offline tests: the AI does not invent (gates for drafts that follow the case plan).

Examples are the Masar Logistics drafts the user reviewed on 2026-11-29. No DB or model calls.
"""
import copy
import unittest
from types import SimpleNamespace

from ai_onboarding.tests import test_quality_evidence_requests as fixtures  # noqa: F401 (configures Django)
from ai_onboarding import case_plan_gates as gates
from ai_onboarding import quality_sico_drafts_v5 as quality

PORTAL = "Customers track shipments through our web portal, which has never had a penetration test."
WIFI = ("The warehouse uses handheld scanners connected to the warehouse Wi-Fi, and the Wi-Fi password has not "
        "been changed since 2021.")
DRIVERS = ("Trucks have GPS trackers managed through a fleet app; accounts of drivers who left the company are "
           "still active in the app.")
NAS = "Backups of the file server at the Amman office are copied every night to a NAS in the same office."
POLICY = "We have an IT policy from 2019 that has never been reviewed."
MASAR = " ".join(["Masar Logistics is a freight forwarding company in Amman.", PORTAL, WIFI, DRIVERS, NAS, POLICY])


class YearTests(unittest.TestCase):
    def test_year_not_in_its_own_sentence_is_invented(self):
        self.assertEqual(gates.invented_years(["The portal has had no penetration testing since 2023."], [PORTAL]),
                         ["2023"])
        # 2021 is in the objective, but it is the Wi-Fi's year, not the portal's.
        self.assertEqual(gates.invented_years(["Portal credentials unchanged since 2021."], [PORTAL]), ["2021"])

    def test_year_of_its_own_sentence_is_allowed(self):
        self.assertEqual(gates.invented_years(["Review the IT policy written in 2019."], [POLICY]), [])


class UnstatedWeaknessTests(unittest.TestCase):
    def test_invented_weaknesses_written_as_facts(self):
        for sentence, own in (("There is no audit trail and no policy on portal security.", [PORTAL]),
                              ("The fleet app does not support account deactivation workflows.", [DRIVERS]),
                              ("The portal runs on a shared web server.", [PORTAL])):
            with self.subTest(sentence=sentence):
                self.assertEqual(gates.unstated_weaknesses([sentence], own), [sentence])

    def test_remediation_may_repeat_its_own_weakness(self):
        text = "Disable the accounts of drivers who left the company that are still active in the fleet app."
        self.assertEqual(gates.unstated_weaknesses([text], [DRIVERS]), [])

    def test_conditions_proposals_and_process_statements_are_not_facts(self):
        for text in ("If the portal runs on a shared web server, an attacker could reach other sites.",
                     "Shared accounts must not be used for the fleet app.",
                     "No artifact has been supplied and no compliance result is established."):
            with self.subTest(text=text):
                self.assertEqual(gates.unstated_weaknesses([text], [PORTAL]), [])


class FindingTests(unittest.TestCase):
    def test_finding_must_be_about_its_own_weakness(self):
        invented = "Potential finding: no integrity verification or hashing of the backup files."
        right = "Potential finding: backups copied every night to a NAS in the same office could be lost with it."
        self.assertFalse(gates.shares_the_stated_weakness(invented, NAS))
        self.assertTrue(gates.shares_the_stated_weakness(right, NAS))

    def test_hedging_does_not_excuse_a_new_weakness_in_a_finding(self):
        text = "There is potentially a lack of integrity verification for the backups."
        self.assertEqual(gates.unstated_weaknesses([text], [NAS], hedge_excuses=False), [text])
        self.assertEqual(gates.unstated_weaknesses([text], [NAS]), [])


def finding_output(content, title='Potential finding: Backups kept in the same office as the server'):
    return {
        'title': title,
        'content': content,
        'attributes': {
            'observed_condition_pending': 'Model text that the code replaces with the objective sentence.',
            'evaluation_criterion': 'Proposed criterion to confirm with the framework owner.',
            'potential_impact': 'Proposed: an office incident could destroy the server and its only backup copy.',
            'substantiation_needed': 'Proposed: backup job records and the NAS location, confirmed by the owner.',
        },
        'evidence_request': 'Request the backup job configuration and the physical location of the NAS from IT.',
        'verification_question': 'Is any backup copy kept outside the Amman office, and how is it restored?',
        'related_draft_references': [],
    }


class FakeProvider:
    def __init__(self, output):
        self.output = output

    def generate_structured(self, **kwargs):
        return copy.deepcopy(self.output)


def generate(output, **changes):
    sel = SimpleNamespace(provider=FakeProvider(output), config=SimpleNamespace(
        model='offline', timeout_seconds=60, max_output_tokens=1200))
    args = dict(organization='Masar Logistics', framework='ISO/IEC 27001:2022', objective=MASAR,
                phase=10, draft_index=1, prior_drafts=[], case_context=[], planned_quote=NAS)
    args.update(changes)
    return quality.generate_quality_draft(sel, **args)


class GeneratorTests(unittest.TestCase):
    RIGHT = ('Backups of the file server are copied every night to a NAS in the same office, so one office '
             'incident could destroy both the server and its backup copy. This possible finding needs the '
             'backup records and the NAS location before any conclusion; no verdict is given here.')

    def test_finding_condition_is_the_objective_sentence(self):
        result = generate(finding_output(self.RIGHT))
        attrs = {a['field']: a['proposed_value'] for a in result['draft']['proposed_attributes']}
        self.assertEqual(attrs['observed_condition_pending'], f'Stated in the objective: "{NAS}"')

    def test_finding_about_another_weakness_is_rejected(self):
        invented = ('Potential lack of integrity verification for the copied files: there is no hashing of the '
                    'backup files, so corruption might go unnoticed. This possible finding needs the job records '
                    'and checksum settings before any conclusion is drawn by the reviewer.')
        with self.assertRaisesRegex(ValueError, 'finding_not_the_stated_deficiency|unstated_weakness_as_fact'):
            generate(finding_output(invented, title='Potential finding: No integrity verification of backups'))

    def test_invented_year_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'invented_year'):
            generate(finding_output(self.RIGHT + ' The NAS was installed in 2018 and never replaced.'))

    def test_finding_criterion_is_the_chosen_framework_requirement(self):
        # Was: model-made criteria such as "72 hours" (Masar, 2026-11-29).
        criterion = {'reference': 'A.8.13', 'requirement_name': 'Information backup',
                     'description': 'This control ensures critical information is backed up regularly and securely.'}
        result = generate(finding_output(self.RIGHT), criterion_requirement=criterion)
        attrs = {a['field']: a['proposed_value'] for a in result['draft']['proposed_attributes']}
        self.assertEqual(attrs['evaluation_criterion'], 'A.8.13: Information backup')

    def test_new_codes_have_server_hints(self):
        for code in ('invented_year', 'unstated_weakness_as_fact', 'finding_not_the_stated_deficiency'):
            self.assertIn(code, quality.REJECTION_HINTS)


if __name__ == '__main__':
    unittest.main()
