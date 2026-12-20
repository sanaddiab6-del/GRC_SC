import { readFileSync } from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';

// Step 13 "Add a threat from the catalogue": the section must stay open while the lead picks the asset and the
// threat. A reactive `open={...}` on its <details> closed it again on the first choice (browser test 3).
const page = readFileSync(path.resolve(__dirname, '../../routes/(app)/(internal)/sico-ai-next/+page.svelte'), 'utf8');

function section(summary: string): { open: string; body: string } {
    const at = page.indexOf(`<summary>${summary}`);
    expect(at).toBeGreaterThan(0);
    const start = page.lastIndexOf('<details', at);
    const end = page.indexOf('</details>', at);
    return { open: page.slice(start, page.indexOf('>', start) + 1), body: page.slice(start, end) };
}

describe('step 13 add-a-threat section', () => {
    it('is opened and closed only by the person (no reactive open attribute)', () => {
        const { open } = section('Add a threat from the catalogue');
        expect(open).toBe('<details class="cs-skipped">');
        expect(open).not.toMatch(/\bopen\s*=/);
    });
    it('holds the asset and catalogue pickers and the add button', () => {
        const { body } = section('Add a threat from the catalogue');
        expect(body).toContain('aria-label="Asset for the added threat"');
        expect(body).toContain('aria-label="Catalogue threat to add"');
        expect(body).toContain('onclick={addCatalogueThreat}');
        expect(body).not.toMatch(/<input[^>]*type="text"/); // catalogue only, no free text
    });
});
