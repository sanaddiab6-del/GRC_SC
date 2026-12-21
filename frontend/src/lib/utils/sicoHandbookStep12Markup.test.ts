import { readFileSync } from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';

// Step 12 (S6 Q5): a new methodology version is prepared with appetite and authority written again.
const page = readFileSync(path.resolve(__dirname, '../../routes/(app)/(internal)/sico-ai-next/+page.svelte'), 'utf8');

describe('step 12 methodology versions', () => {
    it('never passes the click event as the "new version" flag', () => {
        expect(page).not.toContain('onclick={draftMethodology}');
        expect(page).toContain('onclick={() => draftMethodology(false)}>Prepare the methodology');
        expect(page).toContain('onclick={() => draftMethodology(true)}>Prepare a new methodology version');
    });
    it('keeps the appetite and authority of the proposal (empty) in a new version', () => {
        expect(page).toContain('{ ...draft, ...(approved?.fields ?? {}), levels: draft.levels }');
        expect(page).toContain("data: { fields: mtFields, new_version: mtNew }");
    });
});
