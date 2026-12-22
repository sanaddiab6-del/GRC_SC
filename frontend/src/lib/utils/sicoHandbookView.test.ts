import { describe, expect, it } from 'vitest';
import { criticalityPending, flowLabel, isoDay } from './sicoHandbookView';

describe('isoDay', () => {
    it('keeps a valid ISO date', () => {
        expect(isoDay('2026-12-01')).toBe('2026-12-01');
        expect(isoDay('2028-02-29')).toBe('2028-02-29');
    });
    it('refuses anything else', () => {
        for (const v of ['', null, undefined, '12/01/2026', '2026-02-30', '2026-13-01', '2026-12-01T10:00', 20261201]) {
            expect(isoDay(v)).toBe('');
        }
    });
});

describe('criticalityPending', () => {
    it('counts the rows with no criticality', () => {
        const rows = [{ criticality: 'High' }, { criticality: null }, {}, { criticality: '' }, { criticality: 'Low' }];
        expect(criticalityPending(rows)).toBe('3 of 5 assets not rated — criticality pending');
    });
    it('is empty when every asset is rated or there is no row', () => {
        expect(criticalityPending([{ criticality: 'Medium' }])).toBe('');
        expect(criticalityPending([])).toBe('');
        expect(criticalityPending(undefined)).toBe('');
    });
});

describe('flowLabel', () => {
    it('names the three approval flows of a case', () => {
        expect([flowLabel('mandate'), flowLabel('scope'), flowLabel('methodology'), flowLabel(undefined)])
            .toEqual(['Mandate', 'Scope', 'Risk methodology', 'Mandate']);
        expect(flowLabel('methodology_next')).toBe('Risk methodology (new version)');
        expect(flowLabel('acceptance')).toBe('Risk acceptance');
    });
});
