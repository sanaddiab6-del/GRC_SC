import fs from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import { HANDBOOK_ACTIONS } from './sicoHandbookActions';

// The backend endpoint's own list (handbook_case_views.py: ACTIONS = [...]), read from the source file.
function backendActions(): string[] {
    const file = path.resolve(__dirname, '../../../../backend/ai_onboarding/handbook_case_views.py');
    const source = fs.readFileSync(file, 'utf8');
    const block = source.match(/^ACTIONS = \[([\s\S]*?)\]/m);
    if (!block) throw new Error('ACTIONS list not found in handbook_case_views.py');
    return [...block[1].matchAll(/"([a-z_]+)"/g)].map((m) => m[1]);
}

describe('handbook case actions', () => {
    it('the page allowlist lists exactly the backend endpoint actions', () => {
        const backend = backendActions();
        expect(backend.length).toBeGreaterThan(25);
        expect([...HANDBOOK_ACTIONS].sort()).toEqual([...backend].sort());
    });

    it('has no duplicate', () => {
        expect(new Set(HANDBOOK_ACTIONS).size).toBe(HANDBOOK_ACTIONS.length);
    });
});
