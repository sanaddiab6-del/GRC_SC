"""Offline tests: quality drafts that follow the case plan (subject, quote, one parent).

Without plan fields the draft request, prompt and links are exactly as before. With a plan,
the subject and its verified quote go to the model, the only allowed link is the parent,
and the draft must name its subject. No DB, Docker or model calls.
"""
from __future__ import annotations

import copy
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from ai_onboarding.tests import test_quality_evidence_requests as fixtures  # configures Django if needed
from ai_onboarding.tests.test_quality_threats import threat_output
from ai_onboarding import quality_sico_drafts_v5 as quality
from ai_onboarding import sico_ai_case_quality_views as views
from rest_framework.test import APIRequestFactory, force_authenticate

PETRA = (
    "We are an online store in Amman selling electronics. Customers pay by card on our website and we also have "
    "3 shops with card machines. Our website runs on a hosting company server and the developer still uses the "
    "same admin password since 2022."
)
CARD_SENTENCE = ("Customers pay by card on our website and we also have 3 shops with card machines.")


def asset_draft(ref, title):
    return {'draft_reference': ref, 'record_type': 'Asset', 'title': title,
            'content': 'Previously accepted asset draft retained in the browser checkpoint.'}


CONTEXT = [asset_draft('draft-04-01', 'Asset: Online store website'),
           asset_draft('draft-04-02', 'Asset: Card machines in three shops')]


def card_threat(parent='draft-04-02'):
    output = threat_output()
    output['title'] = 'Threat hypothesis: Conditional skimming of the card machines in the shops'
    output['content'] = (
        'A potential criminal actor could tamper with the card machines in the three shops to capture card data. '
        'If device inspection were weak, altered terminals might expose payments. This is an unverified '
        'hypothesis; confirm device checks and scope with the owner before assessing any weakness.'
    )
    output['attributes']['asset_reference'] = parent
    output['related_draft_references'] = [parent]
    return output


def asset_output(title='Asset: Card machines used in the three shops'):
    return {
        'title': title,
        'content': ('The card machines in the three shops take customer card payments for the store. This asset '
                    'record proposes an owner, classification and purpose to confirm with the business; no '
                    'configuration, serial numbers or security state are claimed as facts.'),
        'attributes': {
            'asset_type': 'Payment device (card machine) in three shops; count to confirm.',
            'business_purpose': 'Proposed: take in-store card payments for customers.',
            'owner_role': 'Proposed shop operations manager; to confirm.',
            'information_classification': 'Proposed confidential (payment data); to confirm.',
        },
        'evidence_request': 'Request the list of card machines per shop with supplier and model, confirmed by the owner.',
        'verification_question': 'Which card machines are used in each shop and who is responsible for them?',
        'related_draft_references': [],
    }


class FakeProvider:
    def __init__(self, output):
        self.output = output
        self.calls = []

    def generate_structured(self, **kwargs):
        self.calls.append(kwargs)
        return copy.deepcopy(self.output)


def selection(output):
    return SimpleNamespace(provider=FakeProvider(output), config=SimpleNamespace(
        model='offline-qwen-fixture', timeout_seconds=60, max_output_tokens=1200))


def generate(sel, **changes):
    args = dict(organization='Petra Online Store', framework='PCI DSS', objective=PETRA,
                phase=4, draft_index=1, prior_drafts=[], case_context=CONTEXT)
    args.update(changes)
    return quality.generate_quality_draft(sel, **args)


class LegacyBehaviourTests(unittest.TestCase):
    def test_without_a_plan_the_request_is_unchanged(self):
        sel = selection(card_threat())
        result = generate(sel)
        call = sel.provider.calls[0]
        self.assertEqual(call['system_prompt'], quality.LEGACY_SYSTEM_PROMPT)
        payload = call['user_payload']
        for key in ('planned_subject_from_objective', 'objective_quote_VERIFIED', 'mandatory_parent_reference'):
            self.assertNotIn(key, payload)
        self.assertEqual(payload['specific_subject_to_develop'], quality.FOCUS['threats'][0])
        # Both assets stay linkable, as before.
        self.assertEqual(sorted(call['json_schema']['properties']['related_draft_references']['items']['enum']),
                         ['draft-04-01', 'draft-04-02'])
        self.assertNotIn('planned', result)

    def test_legacy_prompt_text_is_the_old_one(self):
        self.assertTrue(quality.LEGACY_SYSTEM_PROMPT.startswith(
            'Generate ONE new, specific, hypothetical UNSAVED GRC draft for the existing SICO model.'))
        self.assertIn('invent organizational facts', quality.LEGACY_SYSTEM_PROMPT)


class PlannedDraftTests(unittest.TestCase):
    def test_threat_links_only_its_parent_asset(self):
        sel = selection(card_threat())
        result = generate(sel, planned_subject='Card machines', planned_quote=CARD_SENTENCE,
                          parent_reference='draft-04-02')
        call = sel.provider.calls[0]
        schema = call['json_schema']
        self.assertEqual(schema['properties']['related_draft_references']['items']['enum'], ['draft-04-02'])
        self.assertEqual(schema['properties']['attributes']['properties']['asset_reference']['enum'], ['draft-04-02'])
        payload = call['user_payload']
        self.assertEqual(payload['planned_subject_from_objective'], 'Card machines')
        self.assertEqual(payload['objective_quote_VERIFIED'], CARD_SENTENCE)
        self.assertEqual(payload['mandatory_parent_reference'], 'draft-04-02')
        self.assertEqual(payload['specific_subject_to_develop'], 'Card machines')
        self.assertEqual([d['draft_reference'] for d in payload['allowed_linked_drafts']], ['draft-04-02'])
        self.assertEqual(call['system_prompt'], quality.PLANNED_SYSTEM_PROMPT)
        self.assertEqual(result['draft']['related_draft_references'], ['draft-04-02'])
        self.assertEqual(result['planned'], {'subject': 'Card machines', 'quote': CARD_SENTENCE,
                                             'parent_reference': 'draft-04-02'})

    def test_parent_missing_from_the_checkpoint_stops_before_the_model(self):
        sel = selection(card_threat())
        with self.assertRaisesRegex(ValueError, 'planned_parent_not_available'):
            generate(sel, planned_subject='Card machines', parent_reference='draft-04-05')
        self.assertEqual(sel.provider.calls, [])

    def test_parent_of_an_unrelated_activity_is_refused(self):
        context = CONTEXT + [{'draft_reference': 'draft-07-01', 'record_type': 'AppliedControl',
                              'title': 'Applied control: Proposed card machine inspection',
                              'content': 'Previously accepted control.'}]
        sel = selection(card_threat())
        with self.assertRaisesRegex(ValueError, 'planned_parent_not_available'):
            generate(sel, case_context=context, planned_subject='Card machines', parent_reference='draft-07-01')
        self.assertEqual(sel.provider.calls, [])

    def test_draft_about_another_subject_is_rejected(self):
        output = card_threat()
        output['title'] = 'Threat hypothesis: Conditional phishing of employee mailboxes'
        output['content'] = (
            'A potential external actor could send phishing messages to employee mailboxes to steal credentials. '
            'If awareness were weak, accounts might be misused. This is an unverified hypothesis; confirm '
            'protections and scope with the owner before assessing any weakness or incident.'
        )
        with self.assertRaisesRegex(ValueError, 'planned_subject_missing'):
            generate(selection(output), planned_subject='Card machines', planned_quote=CARD_SENTENCE,
                     parent_reference='draft-04-02')

    def test_asset_draft_must_name_its_asset_in_the_title(self):
        ok = generate(selection(asset_output()), phase=3, case_context=[],
                      planned_subject='Card machines', planned_quote=CARD_SENTENCE)
        self.assertEqual(ok['draft']['title'], 'Asset: Card machines — used in the three shops')
        with self.assertRaisesRegex(ValueError, 'planned_subject_missing'):
            generate(selection(asset_output('Asset: Employee endpoint fleet for the shops')), phase=3,
                     case_context=[], planned_subject='Card machines', planned_quote=CARD_SENTENCE)

    def test_duplicate_gate_is_unchanged_for_planned_drafts(self):
        prior = [{'draft_reference': 'draft-05-01', 'title': card_threat()['title'],
                  'content': card_threat()['content']}]
        with self.assertRaisesRegex(ValueError, 'repeated_or_near_duplicate'):
            generate(selection(card_threat()), draft_index=2, prior_drafts=prior,
                     planned_subject='Card machines', planned_quote=CARD_SENTENCE, parent_reference='draft-04-02')

    def test_weakness_of_another_asset_is_not_borrowed(self):
        # Petra measurement: "Stale card machine credentials" took the website/server admin
        # password weakness and gave it to the card machines.
        output = card_threat()
        output['title'] = 'Threat hypothesis: Stale card machine credentials enable unauthorized transactions'
        sel = selection(output)
        with self.assertRaisesRegex(ValueError, 'borrowed_deficiency'):
            generate(sel, planned_subject='Card machines', planned_quote=CARD_SENTENCE, parent_reference='draft-04-02')
        self.assertEqual(sel.provider.calls[0]['user_payload']['weaknesses_the_text_states_for_this_subject'], [])

    def test_weakness_named_with_the_subject_may_be_used(self):
        admin = [asset_draft('draft-04-01', 'Asset: Hosting company server admin account')]
        output = card_threat('draft-04-01')
        output['title'] = 'Threat hypothesis: Misuse of the admin account unchanged since 2022'
        output['content'] = (
            'The developer still uses the same admin password since 2022 on the hosting company server, so a '
            'potential attacker who learned it could misuse the admin account. This is an unverified hypothesis; '
            'confirm account controls and scope with the owner before assessing any weakness.'
        )
        sel = selection(output)
        result = generate(sel, case_context=admin, planned_subject='Admin account',
                          planned_quote='the developer still uses the same admin password since 2022',
                          parent_reference='draft-04-01')
        self.assertEqual(result['draft']['related_draft_references'], ['draft-04-01'])
        own = sel.provider.calls[0]['user_payload']['weaknesses_the_text_states_for_this_subject']
        self.assertEqual(len(own), 1)
        self.assertIn('same admin password since 2022', own[0])

    def test_typical_threat_for_the_kind_of_asset_is_accepted(self):
        result = generate(selection(card_threat()), planned_subject='Card machines', planned_quote=CARD_SENTENCE,
                          parent_reference='draft-04-02')
        self.assertIn('skimming', result['draft']['title'])

    def test_legacy_drafts_are_not_checked_for_borrowed_weaknesses(self):
        output = card_threat('draft-04-01')
        output['title'] = 'Threat hypothesis: Stale admin password on the proposed directory'
        self.assertEqual(generate(selection(output))['draft']['title'], output['title'])

    def test_planned_title_starts_with_its_subject(self):
        sel = selection(card_threat())
        result = generate(sel, planned_subject='card machines', planned_quote=CARD_SENTENCE,
                          parent_reference='draft-04-02')
        self.assertEqual(result['draft']['title'],
                         'Threat hypothesis: Card machines — Conditional skimming of the card machines in the shops')
        self.assertEqual(sel.provider.calls[0]['user_payload']['title_must_start_with'],
                         'Threat hypothesis: Card machines — ')

    def test_subject_is_not_repeated_when_the_model_already_wrote_it(self):
        self.assertEqual(quality.subject_title('Risk scenario:', 'Website', 'Risk scenario: Website - admin panel misuse'),
                         'Risk scenario: Website — admin panel misuse')
        self.assertEqual(quality.subject_title('Risk scenario:', 'Website', 'Risk scenario: Website'),
                         'Risk scenario: Website')

    def test_long_titles_stay_within_the_schema_limit(self):
        long_rest = ' '.join(['unauthorized access to the administration panel'] * 4)
        title = quality.subject_title('Risk scenario:', 'Online store website', 'Risk scenario: ' + long_rest)
        self.assertLessEqual(len(title), quality.TITLE_MAX_CHARS)
        self.assertTrue(title.startswith('Risk scenario: Online store website — unauthorized'))
        self.assertFalse(title.endswith(' '))

    def test_measured_false_duplicates_are_no_longer_alike(self):
        # Petra full run: risk 06-03 (website) was rejected as a near duplicate of 06-01
        # (hosting server), similarity 0.86. With the subject first the gate (0.84, unchanged)
        # sees two different titles.
        from difflib import SequenceMatcher
        before = SequenceMatcher(None, quality.canonical_title('Risk scenario: Unauthorized access to website admin panel'),
                                 quality.canonical_title('Risk scenario: Unauthorized access to hosting server admin panel')).ratio()
        a = quality.subject_title('Risk scenario:', 'Online store website',
                                  'Risk scenario: Unauthorized access to website admin panel')
        b = quality.subject_title('Risk scenario:', 'Hosting company server',
                                  'Risk scenario: Unauthorized access to hosting server admin panel')
        after = SequenceMatcher(None, quality.canonical_title(a), quality.canonical_title(b)).ratio()
        self.assertGreaterEqual(before, 0.84)
        self.assertLess(after, 0.84)

    def test_new_rejection_codes_have_server_hints(self):
        for code in ('planned_subject_missing', 'planned_parent_not_linked', 'borrowed_deficiency'):
            self.assertIn(code, quality.REJECTION_HINTS)
            self.assertEqual(quality.rejection_hint('threats', code), quality.REJECTION_HINTS[code])


class PlannedEndpointTests(unittest.TestCase):
    def post(self, **extra):
        meta = {'status': 'matched', 'framework_id': '00000000-0000-0000-0000-000000000001'}
        rows = [{'reference': 'OFFLINE-REQ', 'requirement_id': 'offline-source-only'}]
        body = {'organization_name': 'Petra Online Store', 'framework_name': 'PCI DSS', 'problem': PETRA,
                'activity_number': 5, 'draft_index': 1, 'source_digest': 'a' * 64,
                'previous_drafts': CONTEXT}
        body.update(extra)
        request = APIRequestFactory().post('/api/ai/workforce/assistant/case-draft/quality-one/', body, format='json')
        force_authenticate(request, user=SimpleNamespace(pk='offline-user', is_active=True, is_authenticated=True))
        captured = {}

        def fake_generate(sel, **kwargs):
            captured.update(kwargs)
            return {'activity_number': 5, 'draft': {'draft_reference': 'draft-05-01'},
                    'quality_contract_checked': True, 'business_records_written': False}
        with patch.object(views, '_load_authorized_requirements', return_value=(meta, rows)), \
             patch.object(views, '_page_and_digest', return_value=(rows, 114, 'a' * 64)), \
             patch.object(views, 'resolve_advisory_capability_config'), \
             patch.object(views, 'get_advisory_provider_selection', return_value=None), \
             patch.object(views, 'generate_quality_draft', side_effect=fake_generate):
            response = views.SicoQualityDraftOneView.as_view()(request)
        return response, captured

    def test_plan_fields_reach_the_generator_with_the_full_sentence(self):
        response, captured = self.post(planned_subject='Card machines', planned_quote='3 shops with card machines',
                                       parent_reference='draft-04-02')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(captured['planned_subject'], 'Card machines')
        self.assertEqual(captured['planned_quote'], CARD_SENTENCE)
        self.assertEqual(captured['parent_reference'], 'draft-04-02')

    def test_without_plan_fields_the_generator_gets_empty_plan(self):
        response, captured = self.post()
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual((captured['planned_subject'], captured['planned_quote'], captured['parent_reference']),
                         ('', '', ''))

    def test_finding_criterion_must_be_an_authorized_requirement(self):
        ok, captured = self.post(activity_number=11, previous_drafts=[], criterion_reference='OFFLINE-REQ')
        self.assertEqual(ok.status_code, 200, ok.data)
        self.assertEqual(captured['criterion_requirement']['reference'], 'OFFLINE-REQ')
        unknown, captured = self.post(activity_number=11, previous_drafts=[], criterion_reference='A.99.99')
        self.assertEqual(unknown.status_code, 400)
        self.assertEqual(captured, {})
        wrong_activity, captured = self.post(criterion_reference='OFFLINE-REQ')
        self.assertEqual(wrong_activity.status_code, 400)

    def test_quote_not_in_the_objective_is_refused(self):
        response, captured = self.post(planned_subject='Firewall', planned_quote='our firewall blocks all traffic')
        self.assertEqual(response.status_code, 400)
        self.assertIn('planned_quote', response.data)
        self.assertEqual(captured, {})

    def test_parent_not_in_the_checkpoint_is_refused(self):
        response, captured = self.post(planned_subject='Card machines', parent_reference='draft-04-03')
        self.assertEqual(response.status_code, 400)
        self.assertIn('parent_reference', response.data)
        self.assertEqual(captured, {})

    def test_parent_of_an_activity_this_one_does_not_use_is_refused(self):
        response, captured = self.post(planned_subject='Card machines', parent_reference='draft-07-01')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(captured, {})


if __name__ == '__main__':
    unittest.main()
