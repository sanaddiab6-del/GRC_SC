import { describe, expect, it } from 'vitest';
import {
    SCOPE_SOURCES_SCHEMA, emptyScopeSources, hasScopeResults, parseScopeSources
} from './sicoScopeSourcesCheckpoint';

const DOMAIN = '08633c4e-0000-4000-8000-000000000001';
const PERIMETER = '08633c4e-0000-4000-8000-000000000002';
const FRAMEWORK = '08633c4e-0000-4000-8000-000000000003';
const unit = { file_id: 'F1', file: 'register.csv', locator: { row: 2 }, text: 'A', evidence_id: 'e1' };

function fullState() {
    return {
        ...emptyScopeSources(),
        domain_id: DOMAIN, perimeter_id: PERIMETER, framework_id: FRAMEWORK, assessment_type: 'custom',
        custom_type: 'Supplier review', purpose: 'Why',
        scope_result: { counts: { assets: 2, files: 1 }, files: [{ evidence_id: 'e1', labels: ['IT'] }] },
        scope_preview: { file: { file_name: 'register.csv' }, units: [unit] },
        understand_drafts: [
            { kind: 'objective', objective: 'Assess access control.' },
            { kind: 'profile', statements: [{ topic: 't', text: 'x', sources: [{ kind: 'file', locator: { row: 1 } }] }] },
            { kind: 'scope', included: { departments: ['IT'], assets: [], suppliers: [], files: [] },
              information_types: [], exclusions: [], missing_information: [{ text: 'm', by_code: true }] },
            { kind: 'asset', asset: 'A1', owner: { present: true, owners: ['IT'] },
              ratings: { confidentiality: { level: 'high', sources: [] }, integrity: { level: 'not_rated' }, availability: {} } },
            { kind: 'asset', failed: true, asset: 'A2', reason: 'failed' }
        ],
        understand_progress: '5 drafts in 40s · not saved', understand_step: 5, understand_total: 5,
        assumptions: [{ id: 'policy_review_max_age_days', value: 365 }],
        assumption_edits: { policy_review_max_age_days: '400' },
        plans: [{ id: 'P1' }], planned: [{ file: 'F1', plans: [{ id: 'P1' }], dropped: [] }],
        discovery_result: {
            counts: { checks: 1 }, checks: [{ plan: { id: 'P1', parameters: {} }, result: { outcome: 'fail', counts: {} } }],
            drafts: [
                { kind: 'potential_finding', requirement: { ref_id: 'A.5.1' }, criterion: { text: 'c' }, condition: 'x',
                  evidence: { files: ['register.csv'], units: [unit], total: 1 } },
                { kind: 'needs_clarification', requirement: { ref_id: 'A.5.1' }, question: 'were they reviewed since?',
                  evidence: { files: ['register.csv'], units: [unit], total: 1 } },
                { kind: 'evidence_supports', requirement: { ref_id: 'A.8.5' }, criterion: { text: 'c' },
                  evidence: { files: ['mfa.csv'] } }
            ],
            not_assessed: { refs: ['A.5.2'], note: 'n' }
        },
        discovery_progress: '1 checks in 20s', discovery_step: 2, discovery_total: 2
    };
}

describe('Scope & sources checkpoint', () => {
    it('restores every part of the section exactly (selections, Step 1 drafts, discovery, edited assumptions)', () => {
        const state = fullState();
        // the same path as leaving the page and coming back: JSON in sessionStorage, parsed on load
        const restored = parseScopeSources(JSON.parse(JSON.stringify(state)));
        expect(restored).toEqual(state);
        expect(hasScopeResults(restored!)).toBe(true);
    });

    it('an empty section has nothing to clear', () => {
        expect(hasScopeResults(emptyScopeSources())).toBe(false);
        expect(parseScopeSources(emptyScopeSources())).toEqual(emptyScopeSources());
    });

    it('refuses malformed or foreign checkpoints instead of breaking the page', () => {
        const bad = (patch: Record<string, unknown>) => parseScopeSources({ ...fullState(), ...patch });
        expect(parseScopeSources(null)).toBeNull();
        expect(parseScopeSources({ ...fullState(), schema: 'other' })).toBeNull();
        expect(bad({ understand_drafts: [{ kind: 'profile', statements: 'x' }] })).toBeNull();
        expect(bad({ understand_drafts: [{ kind: 'asset', owner: {}, ratings: {} }] })).toBeNull();
        expect(bad({ discovery_result: { counts: {}, checks: [], drafts: [{ kind: 'needs_clarification',
            requirement: {}, evidence: { files: [], units: [{ text: 'no locator' }] } }] } })).toBeNull();
        const check = { plan: { id: 'P1' }, result: {} };
        expect(bad({ discovery_result: { counts: {}, checks: [check, check], drafts: [] } })).toBeNull();  // duplicate keys
        expect(bad({ assumptions: [{ id: 'a' }, { id: 'a' }] })).toBeNull();
        expect(bad({ scope_result: { counts: {}, files: [{ evidence_id: 'e' }, { evidence_id: 'e' }] } })).toBeNull();
    });

    it('cleans identifiers and free text', () => {
        const restored = parseScopeSources({ ...fullState(), domain_id: 'not-a-uuid', assessment_type: '<b>',
            purpose: 'x'.repeat(5000), assumption_edits: { 'Bad Key': '1', ok_key: 7 }, understand_step: -3 })!;
        expect(restored.domain_id).toBe('');
        expect(restored.perimeter_id).toBe('');  // no scope without an organization
        expect(restored.assessment_type).toBe('compliance_gap');
        expect(restored.purpose.length).toBe(2000);
        expect(restored.assumption_edits).toEqual({ ok_key: '7' });
        expect(restored.understand_step).toBe(0);
        expect(restored.schema).toBe(SCOPE_SOURCES_SCHEMA);
    });
});
