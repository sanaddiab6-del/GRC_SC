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
                              ("The portal runs on a shared web server.", [PORTAL]),
                              ("Unsecured database access with no role-based permissions.", [PORTAL]),
                              ("The drive is unencrypted and stored with operational equipment.", [NAS])):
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


class ReplayTuningTests(unittest.TestCase):
    """Cases from the replay of saved drafts (2026-11-30)."""

    def test_the_standards_own_year_is_not_invented(self):
        self.assertEqual(gates.invented_years(["Maps to ISO/IEC 27001:2022 A.5.17."], [WIFI],
                                              "International standard ISO/IEC 27001:2022"), [])
        self.assertEqual(gates.invented_years(["No penetration test since 2023."], [PORTAL],
                                              "International standard ISO/IEC 27001:2022"), ["2023"])

    def test_conditions_questions_and_review_statements_are_not_facts(self):
        for text in ("Without secure access and updates, the system risks data corruption.",
                     "Can a sample of daily backups be restored without data loss?",
                     "The lack of testing does not confirm actual breaches.",
                     "not_assessed",
                     "This control restricts access by ensuring passwords are not static."):
            with self.subTest(text=text):
                self.assertEqual(gates.unstated_weaknesses([text], [PORTAL]), [])

    def test_share_as_a_verb_is_not_a_weakness(self):
        self.assertEqual(gates.unstated_weaknesses(["Staff access and share test data for diagnosis."], [NAS]), [])

    def test_a_paraphrase_of_the_subjects_own_weakness_is_accepted(self):
        for text, own in (("This static credential lacks rotation.", [WIFI]),
                          ("The lab system retains accounts of departed staff without deletion.",
                           ["Accounts of employees who left the company are not removed."]),
                          ("The lack of a structured evaluation process may result in unmitigated risk.",
                           ["We have never done a risk assessment."])):
            with self.subTest(text=text):
                self.assertEqual(gates.unstated_weaknesses([text], own, hedge_excuses=False), [])

    def test_known_limit_a_claim_that_reuses_the_subjects_word(self):
        # "account" is in the drivers' sentence, so this invented detail is not caught.
        self.assertEqual(gates.unstated_weaknesses(["The fleet app does not support account deactivation."],
                                                   [DRIVERS]), [])

    def test_policy_rules_and_request_scope_are_not_checked(self):
        rule = "No reuse of the last four passwords; access restricted to authorized staff."
        self.assertIsNone(gates.planned_draft_failure(code="policies", title="Policy: Passwords", content=rule,
                                                      texts=[rule], planned_quote="", own_weaknesses=[]))
        self.assertEqual(gates.planned_draft_failure(code="threats", title="Threat hypothesis: X", content=rule,
                                                     texts=[rule], planned_quote="", own_weaknesses=[]),
                         "unstated_weakness_as_fact")

    def test_a_case_wide_draft_may_use_the_objectives_years(self):
        text = "Management report: the admin password has been unchanged since 2022."
        self.assertIsNone(gates.planned_draft_failure(
            code="reports", title=text, content=text, texts=[text], planned_quote="", own_weaknesses=[],
            objective="The developer still uses the same admin password since 2022.", has_subject=False))


class HedgePositionTests(unittest.TestCase):
    """Masar batch run (2026-11-30): "This lack of segmentation undermines data confidentiality
    and could lead to fraud" passed because of "could", which comes after the claim."""

    def test_a_probability_word_after_the_claim_does_not_excuse_it(self):
        text = "This lack of segmentation undermines data confidentiality and could lead to fraud."
        self.assertEqual(gates.unstated_weaknesses([text], [WIFI]), [text])

    def test_a_probability_word_before_the_claim_makes_a_condition(self):
        self.assertEqual(gates.unstated_weaknesses(["If the server lacks logging, misuse could go unnoticed."],
                                                   [WIFI]), [])
        self.assertEqual(gates.unstated_weaknesses(["Attackers could exploit the lack of segmentation."], [WIFI]), [])

    def test_each_claim_is_checked_on_its_own(self):
        # Masar: the portal's own weakness first, then a hypothetical attacker scenario.
        text = ("The web portal lacks penetration testing, creating a potential entry point for attackers to "
                "exploit unvalidated input fields or outdated code.")
        self.assertEqual(gates.unstated_weaknesses([text], [PORTAL]), [])
        invented = "The web portal lacks penetration testing and has no web application firewall."
        self.assertEqual(gates.unstated_weaknesses([invented], [PORTAL]), [invented])

    def test_rules_stay_rules_wherever_the_word_stands(self):
        self.assertEqual(gates.unstated_weaknesses(["Shared accounts must not be used for the fleet app."],
                                                   [PORTAL]), [])


class ParaphraseTests(unittest.TestCase):
    """Masar batch3 (2026-12-01): "This shared access increases the risk" and "without dedicated
    accounts" repeat the mailbox's own weakness ("shares one mailbox and one password")."""

    MAILBOX = "The finance team of 5 people shares one mailbox and one password."

    def test_sharing_repeats_shares(self):
        for text in ("This shared access increases the risk of unauthorized access.",
                     "The team works without dedicated accounts.",
                     "There are no individual logins for the five members."):
            self.assertEqual(gates.unstated_weaknesses([text], [self.MAILBOX], hedge_excuses=False), [], text)

    def test_sharing_is_not_own_where_the_text_states_no_sharing(self):
        text = "The portal runs on a shared hosting platform."
        self.assertEqual(gates.unstated_weaknesses([text], [PORTAL]), [text])

    def test_testing_repeats_penetration_test(self):
        # Already true before this change; kept so it stays true.
        self.assertEqual(gates.unstated_weaknesses(["The web portal lacks penetration testing."], [PORTAL],
                                                   hedge_excuses=False), [])
        self.assertEqual(gates.unstated_weaknesses(["The lack of testing leaves the portal exposed."], [PORTAL],
                                                   hedge_excuses=False), [])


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

    def test_invented_year_sentence_is_removed(self):
        # Was rejected before "repair instead of reject" (user, 2026-12-01).
        result = generate(finding_output(self.RIGHT + ' The NAS was installed in 2018 and never replaced.'))
        self.assertEqual(result['draft']['content'], self.RIGHT)
        self.assertEqual(result['removed_sentences'],
                         [{'gate': 'invented_year', 'sentence': 'The NAS was installed in 2018 and never replaced.'}])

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


ISO_REFS = ['4', '4.1', '5', '5.1', '9.2', 'A.5', 'A.5.17', 'A.5.18', 'A.8', 'A.8.8', 'A.8.13']
NIST_REFS = ['PR', 'PR.AA', 'PR.AA-01', 'PR.AA-05', 'GV.OC-01']


def rows(refs):
    return [{'reference': r, 'requirement_id': f'id-{r}', 'requirement_name': r, 'description': r} for r in refs]


class FrameworkReferenceTests(unittest.TestCase):
    """Masar batch3 (2026-12-01): an accepted review package cited "ISO/IEC 27001:2022 control
    A.12.1", a number from the 2013 edition that the selected framework does not have."""

    def test_numbers_the_framework_does_not_have(self):
        text = 'This action supports ISO/IEC 27001:2022 control A.12.1 and A.5.17.'
        self.assertEqual(gates.unknown_framework_references([text], ISO_REFS), ['A.12.1'])

    def test_existing_parents_and_annex_without_its_letter(self):
        for text in ('See A.5 and clause 9.2.', 'Annex A control 5.17 applies.', 'Clause 4 sets the scope.'):
            self.assertEqual(gates.unknown_framework_references([text], ISO_REFS), [], text)

    def test_nist_and_ecc_formats(self):
        self.assertEqual(gates.unknown_framework_references(['Maps to PR.AA-1 and PR.AC-01.'], NIST_REFS),
                         ['PR.AC-01'])
        self.assertEqual(gates.unknown_framework_references(['ECC 2-3-1 and 9-9-9.'], ['2', '2-3', '2-3-1']),
                         ['9-9-9'])

    def test_versions_amounts_and_draft_links_are_not_references(self):
        text = 'PCI DSS 4.0.1 and NIST CSF v2.0 cost 2.5 million; see draft-07-01 since 2021-05-01.'
        self.assertEqual(gates.unknown_framework_references([text], ISO_REFS), [])

    def test_without_a_reference_list_nothing_is_checked(self):
        self.assertEqual(gates.unknown_framework_references(['A.12.1'], []), [])


class GeneratorReferenceTests(unittest.TestCase):
    RIGHT = GeneratorTests.RIGHT

    def test_the_sentence_with_an_unknown_number_is_removed(self):
        output = finding_output(self.RIGHT + ' This condition relates to ISO/IEC 27001:2022 control A.12.1.')
        output['attributes']['potential_impact'] = ('Proposed: an office incident could destroy both copies. '
                                                     'See control A.12.3 for backups.')
        result = generate(output, authorized_requirements=rows(ISO_REFS))
        draft = result['draft']
        self.assertEqual(draft['content'], self.RIGHT)
        attrs = {a['field']: a['proposed_value'] for a in draft['proposed_attributes']}
        self.assertEqual(attrs['potential_impact'], 'Proposed: an office incident could destroy both copies.')
        self.assertEqual(sorted(x['sentence'] for x in result['removed_sentences']),
                         ['See control A.12.3 for backups.',
                          'This condition relates to ISO/IEC 27001:2022 control A.12.1.'])

    def test_known_numbers_stay_and_nothing_is_reported(self):
        output = finding_output(self.RIGHT + ' The criterion to confirm is A.8.13.')
        result = generate(output, authorized_requirements=rows(ISO_REFS))
        self.assertIn('A.8.13', result['draft']['content'])
        self.assertNotIn('removed_sentences', result)

    def test_unknown_number_in_the_title_is_rejected(self):
        output = finding_output(self.RIGHT, title='Potential finding: A.12.3 backups in the same office')
        with self.assertRaisesRegex(ValueError, 'unknown_framework_reference'):
            generate(output, authorized_requirements=rows(ISO_REFS))

    def test_too_little_left_is_rejected(self):
        output = finding_output(self.RIGHT)
        output['evidence_request'] = 'Request the records required by ISO/IEC 27001:2022 control A.12.3 from IT.'
        with self.assertRaisesRegex(ValueError, 'unknown_framework_reference'):
            generate(output, authorized_requirements=rows(ISO_REFS))


class RepairTests(unittest.TestCase):
    """Repair instead of reject (user, 2026-12-01): for invented_year and
    unstated_weakness_as_fact the code deletes only the failing sentences; the draft is kept
    if every field stays above its minimum and every gate passes, otherwise rejected as before."""
    RIGHT = GeneratorTests.RIGHT
    INVENTED = 'The NAS has no encryption of the stored copies.'

    def test_an_unstated_weakness_sentence_is_removed_word_for_word(self):
        output = finding_output(self.RIGHT + ' ' + self.INVENTED)
        output['verification_question'] = ('Is any backup copy kept outside the Amman office? '
                                           'The NAS has no access logging.')
        result = generate(output)
        self.assertEqual(result['draft']['content'], self.RIGHT)
        self.assertEqual(result['draft']['verification_question'],
                         'Is any backup copy kept outside the Amman office?')
        self.assertEqual(sorted(x['sentence'] for x in result['removed_sentences']),
                         ['The NAS has no access logging.', self.INVENTED])
        self.assertEqual({x['gate'] for x in result['removed_sentences']}, {'unstated_weakness_as_fact'})

    def test_nothing_is_added(self):
        output = finding_output(self.RIGHT + ' ' + self.INVENTED)
        result = generate(output)
        before = set(gates.sentences([output['content']]))
        self.assertTrue(set(gates.sentences([result['draft']['content']])) <= before)

    def test_too_little_left_is_rejected_with_the_gate(self):
        short = 'Backups are copied every night to a NAS in the same office as the file server.'
        with self.assertRaisesRegex(ValueError, 'unstated_weakness_as_fact'):
            generate(finding_output(short + ' ' + self.INVENTED + ' The NAS also has no access logging at all.'))

    def test_a_failing_title_is_rejected(self):
        output = finding_output(self.RIGHT, title='Potential finding: NAS in the same office since 2018')
        with self.assertRaisesRegex(ValueError, 'invented_year'):
            generate(output)

    def test_other_gates_are_not_repaired(self):
        other = ('The warehouse Wi-Fi password has not been changed, so former staff could join the network and '
                 'read shipment data. This possible finding needs the router settings and the change records '
                 'before any conclusion; no verdict is given here.')
        with self.assertRaisesRegex(ValueError, 'finding_not_the_stated_deficiency'):
            generate(finding_output(other, title='Potential finding: Warehouse Wi-Fi password not changed'))

    def test_code_written_fields_are_not_judged(self):
        # The observed condition is replaced by the objective's sentence, so the model's words there
        # neither fail the draft nor get repaired.
        output = finding_output(self.RIGHT)
        output['attributes']['observed_condition_pending'] = 'The NAS has no encryption since 2017.'
        result = generate(output)
        self.assertNotIn('removed_sentences', result)

    def test_offending_sentences_name_their_gate(self):
        found = gates.offending_sentences(['The Wi-Fi password was set in 2019.', 'The portal has no WAF.'],
                                          code='threats', planned_quote='', own_weaknesses=[PORTAL])
        self.assertEqual(found, [('The Wi-Fi password was set in 2019.', 'invented_year'),
                                 ('The portal has no WAF.', 'unstated_weakness_as_fact')])


class LeakTests(unittest.TestCase):
    def test_words_of_another_subjects_weakness_are_a_leak(self):
        # Masar 08-02: the Wi-Fi policy spoke of "untested interfaces" taken from the portal.
        text = "The warehouse Wi-Fi policy also covers the web portal and its penetration test."
        self.assertEqual(gates.leaked_terms([text], [WIFI], [PORTAL, DRIVERS]), ["penetration", "portal"])

    def test_generic_and_own_words_are_not_a_leak(self):
        text = "Staff training on the Wi-Fi password policy; the password is changed every quarter."
        self.assertEqual(gates.leaked_terms([text], [WIFI], [PORTAL, DRIVERS, NAS]), [])


def control(ref, subject):
    return {'draft_reference': ref, 'record_type': 'AppliedControl',
            'title': f'Applied control: {subject} \u2014 proposed safeguard', 'content': 'Accepted control.'}


def policy_output(links):
    return {
        'title': 'Policy: Fleet app account removal for drivers who leave',
        'content': ('The fleet app policy states that accounts of drivers who left the company must be disabled on '
                    'the last working day. The owner shall review the list of app accounts each month and record it.'),
        'attributes': {
            'policy_scope': 'Proposed: all fleet app accounts used by drivers.',
            'mandatory_requirements': 'Accounts of drivers who leave must be disabled on their last day.',
            'owner_role': 'Proposed fleet operations manager; to confirm.',
            'approval_role': 'Proposed general manager; to confirm.',
        },
        'evidence_request': 'Request the list of fleet app accounts and the list of drivers who left this year.',
        'verification_question': 'Which fleet app accounts belong to drivers who no longer work for the company?',
        'related_draft_references': links,
    }


class IsolationTests(unittest.TestCase):
    CONTEXT = [control('draft-07-01', 'Web portal'), control('draft-07-02', 'Fleet app'),
               control('draft-07-03', 'Warehouse Wi-Fi')]

    def test_policy_links_only_controls_of_its_own_weakness(self):
        captured = {}

        class Capture(FakeProvider):
            def generate_structured(self, **kwargs):
                captured.update(kwargs)
                return super().generate_structured(**kwargs)

        sel = SimpleNamespace(provider=Capture(policy_output(['draft-07-02'])), config=SimpleNamespace(
            model='offline', timeout_seconds=60, max_output_tokens=1200))
        result = quality.generate_quality_draft(
            sel, organization='Masar Logistics', framework='ISO/IEC 27001:2022', objective=MASAR, phase=7,
            draft_index=1, prior_drafts=[], case_context=self.CONTEXT, planned_quote=DRIVERS)
        self.assertEqual(captured['json_schema']['properties']['related_draft_references']['items']['enum'],
                         ['draft-07-02'])
        self.assertEqual(result['draft']['related_draft_references'], ['draft-07-02'])

    def test_planned_report_links_nothing(self):
        report = {
            'title': 'Management report: Masar Logistics pre-assessment outline',
            'content': ('This report outline lists the stated weaknesses, the proposed controls and the decisions '
                        'management is asked to take. All metrics are unknown until evidence is reviewed by the owner.'),
            'attributes': {'report_audience': 'Proposed: general manager and IT lead.',
                           'sections_and_metrics': 'Scope, weaknesses, proposed actions; metrics unknown.',
                           'evidence_limitations': 'No evidence reviewed yet; every item needs confirmation.',
                           'decisions_requested': 'Approve the proposed remediation order.'},
            'evidence_request': 'Request the owners of each proposed action to confirm scope and dates.',
            'verification_question': 'Which proposed actions has management accepted, and who owns each one?',
            'related_draft_references': [],
        }
        sel = SimpleNamespace(provider=FakeProvider(report), config=SimpleNamespace(
            model='offline', timeout_seconds=60, max_output_tokens=1200))
        result = quality.generate_quality_draft(
            sel, organization='Masar Logistics', framework='ISO/IEC 27001:2022', objective=MASAR, phase=15,
            draft_index=1, prior_drafts=[], case_context=[{'draft_reference': 'draft-11-03', 'record_type': 'Finding',
                                                            'title': 'Potential finding: drivers', 'content': 'x'}],
            in_case_plan=True)
        self.assertEqual(result['draft']['related_draft_references'], [])


if __name__ == '__main__':
    unittest.main()
