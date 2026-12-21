import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const page = readFileSync('src/routes/(app)/(internal)/sico-ai-next/+page.svelte', 'utf-8');

describe('handbook step 16 markup (S6)', () => {
	it('sends only what the lead changed, so platform links keep their source', () => {
		expect(page).toContain("s2Action('confirm_controls', { links, requirements: ctReqs, overrides: ctOverrides }");
		expect(page).toContain('for (const [k, rows] of Object.entries(ctLinks)) links[k]');
	});
	it('edits on top of the confirmed version, never a fresh AI proposal', () => {
		expect(page).toContain('return hbCase?.controls?.links?.[key] ?? hbCase?.controls_draft?.links?.[key] ?? [];');
	});
	it('asks for the effect of every link (HB p.17) before confirming', () => {
		expect(page).toContain("['likelihood', 'impact', 'both'].includes(x.effect)");
	});
	it('runs the link loop one scenario at a time', () => {
		expect(page).toContain("aiLoop('control_links', { restart }");
	});
});
