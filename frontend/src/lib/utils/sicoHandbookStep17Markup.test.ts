import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const page = readFileSync('src/routes/(app)/(internal)/sico-ai-next/+page.svelte', 'utf-8');

describe('handbook step 17 markup (S6)', () => {
	it('sends the lead ratings and the owner confirmations recorded on behalf of the owner', () => {
		expect(page).toContain("s2Action('confirm_ratings', { ratings: rtEdits, owner_confirmations: rtOwner }");
		expect(page).toContain('never as the owner\'s own validation');
	});
	it('needs the confirmed controls and the methodology in force (Q5)', () => {
		expect(page).toContain('Confirm the control inventory first (step 16).');
		expect(page).toContain('{:else if !hbCase.methodology_in_force}');
	});
	it('shows the provisional state, the code notes and both populated matrices', () => {
		expect(page).toContain('{#if r.provisional} <span class="hb-warn">{r.provisional}</span>{/if}');
		expect(page).toContain("{#each r.current.code_notes ?? [] as n (n)}");
		expect(page).toContain("[['Inherent', rt.inherent_matrix], ['Current residual', rt.current_matrix]]");
	});
	it('keeps the confirmed inherent rating and lets the lead ask for a new proposal (HB p.17)', () => {
		expect(page).toContain("await aiLoop('ratings_draft', { inherent_again: [key] }");
		expect(page).toContain("{#if r?.inherent?.source?.startsWith('kept from')}");
	});
});
