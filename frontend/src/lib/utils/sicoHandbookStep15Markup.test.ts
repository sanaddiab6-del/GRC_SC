import { readFileSync } from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';

// Step 15: the asset name and the "criticality pending" mark were glued together ("(DUMMY)criticality pending").
const page = readFileSync(path.resolve(__dirname, '../../routes/(app)/(internal)/sico-ai-next/+page.svelte'), 'utf8');

describe('step 15 scenario table', () => {
    it('separates the asset name from the "criticality pending" mark', () => {
        expect(page).toContain('{it.asset}{#if it.criticality_pending} <span class="hb-warn">criticality pending</span>{/if}');
        expect(page).not.toMatch(/\{it\.asset\}\{#if it\.criticality_pending\}<span/);
    });
});
