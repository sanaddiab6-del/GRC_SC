/**
 * Multi-tenancy Phase 6, P6-T12 (docs/multi_tenant_phase6_design.md §5, Q-P6-8): the organization
 * screens keep their /organization/{tenant}/… routes but open only in the selected workspace.
 * A URL naming another tenant (page, form action or data endpoint) goes to the selection page; it
 * never switches the workspace. The Phase 5 tests of these screens (P5-T6..P5-T8) still pass.
 */
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it, vi } from 'vitest';

vi.mock('sveltekit-flash-message/server', () => ({ setFlash: vi.fn() }));

import { organizationRedirect } from '$lib/utils/tenancy';

const index = await import('./+page.server');

const T = '11111111-1111-4111-8111-111111111111';
const OTHER = '22222222-2222-4222-8222-222222222222';
const SRC = join(process.cwd(), 'src');
const inT = { workspace: { tenant: { id: T } } };

describe('P6-T12 organization screens follow the selected workspace', () => {
	it('the selected tenant: as in Phase 5', () => {
		for (const path of [`/organization/${T}`, `/organization/${T}/`, `/organization/${T}/units`,
			`/organization/${T}/data/units`, `/organization/${T.toUpperCase()}/entities`])
			expect(organizationRedirect(path, inT), path).toBeNull();
	});

	it('another tenant, no workspace, or "Existing domains": to the selection page with next', () => {
		expect(organizationRedirect(`/organization/${OTHER}/units`, inT)).toBe(
			`/workspaces?next=${encodeURIComponent(`/organization/${OTHER}/units`)}`);
		expect(organizationRedirect(`/organization/${T}/data/units`, { workspace: null })).toBe(
			`/workspaces?next=${encodeURIComponent(`/organization/${T}/data/units`)}`);
		expect(organizationRedirect(`/organization/${T}/entities`, {})).not.toBeNull();
	});

	it('other paths are not concerned', () => {
		for (const path of ['/organization', '/organization/', '/analytics', `/platform-admin/tenants/${OTHER}`,
			`/organizations/${OTHER}`])
			expect(organizationRedirect(path, inT), path).toBeNull();
		expect(organizationRedirect(`/organization/${OTHER}/units`, null)).toBeNull(); // not logged in
	});

	it('applied in the request hook, so pages, form actions and data endpoints are all covered', () => {
		const hooks = readFileSync(join(SRC, 'hooks.server.ts'), 'utf-8');
		expect(hooks).toContain('const elsewhere = organizationRedirect(event.url.pathname, user);');
		expect(hooks).toContain('if (elsewhere) redirect(302, elsewhere);');
	});

	it('/organization opens the selected workspace, or the selection page', async () => {
		await expect(index.load({ locals: { user: inT } } as any)).rejects.toMatchObject({
			status: 302, location: `/organization/${T}/`
		});
		await expect(index.load({ locals: { user: { workspace: null } } } as any)).rejects.toMatchObject({
			status: 302, location: '/workspaces?next=%2Forganization'
		});
	});
});
