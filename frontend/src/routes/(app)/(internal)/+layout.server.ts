import type { LayoutServerLoad } from './$types';
import { redirect } from '@sveltejs/kit';

// The flash message is loaded once, by the parent (app) layout. A second loadFlash here found the
// cookie already consumed and returned `flash: undefined`, which hid every message sent with a
// server redirect to these pages (multi-tenancy Phase 6, decision of 2026-12-15, finding 1).
export const load = (async ({ locals }) => {
	if (locals.user.is_third_party) {
		redirect(302, `/compliance-assessments`);
	}
	return { user: locals.user };
}) satisfies LayoutServerLoad;
