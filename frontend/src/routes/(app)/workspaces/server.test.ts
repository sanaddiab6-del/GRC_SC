/**
 * Multi-tenancy Phase 6, P6-T10 (docs/multi_tenant_phase6_design.md §4.2, §9.2): the selection page
 * lists the API's answer as it is; opening asks the backend first and stores the selection only
 * when the backend accepts it; a refusal is shown as returned; one workspace opens directly; no
 * GET changes the selection; members without a selection are sent here.
 */
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it, vi } from 'vitest';

import { apiResponse, calls, mockFetch } from '../../../tests/tenancyTestKit';

vi.mock('sveltekit-flash-message/server', () => ({ setFlash: vi.fn() }));

import { BASE_API_URL } from '$lib/utils/constants';
import { safeTranslate } from '$lib/utils/i18n';
import { setFlash } from 'sveltekit-flash-message/server';
import { needsWorkspaceSelection, workspaceNext } from '$lib/utils/tenancy';

const page = await import('./+page.server');

const T = '11111111-1111-4111-8111-111111111111';
const T2 = '22222222-2222-4222-8222-222222222222';
const E = '33333333-3333-4333-8333-333333333333';
const ROWS = [
	{ id: T, identifier: 'ncsc', name: 'NCSC', entities: [{ id: E, name: 'Ministry of Finance' }] },
	{ id: T2, identifier: 'banking-group', name: 'Banking Group', entities: [] }
];

function jar(values: Record<string, string> = {}) {
	const store = { ...values };
	return {
		store,
		get: (name: string) => store[name],
		set: vi.fn((name: string, value: string, options: any) => {
			store[name] = value;
			(store as any)[`${name}:options`] = options;
		}),
		delete: vi.fn((name: string) => {
			delete store[name];
		})
	};
}

function loadEvent(
	fetch: any,
	options: { next?: string; domains?: string[]; cookies?: any; flash?: { type: string; message: string } } = {}
) {
	const url = new URL(`http://localhost/workspaces${options.next ? `?next=${options.next}` : ''}`);
	return {
		fetch,
		url,
		cookies: options.cookies ?? jar(),
		locals: { user: { id: 'u', accessible_domains: options.domains ?? [] } },
		parent: async () => ({ flash: options.flash })
	} as any;
}

function actionEvent(fetch: any, form: Record<string, string>, cookies = jar()) {
	const body = new URLSearchParams(form);
	return {
		fetch,
		cookies,
		url: new URL('http://localhost/workspaces?/open'),
		request: new Request('http://localhost/workspaces?/open', {
			method: 'POST',
			headers: { 'content-type': 'application/x-www-form-urlencoded' },
			body: body.toString()
		})
	} as any;
}

describe('P6-T10 the selection page', () => {
	it('lists the API answer as it is, without sending a workspace, and never sets a cookie', async () => {
		const fetch = mockFetch(200, ROWS);
		const cookies = jar({ workspace_tenant: T });
		const data: any = await page.load(loadEvent(fetch, { cookies }));
		expect(data.workspaces).toEqual(ROWS);
		const [call] = calls(fetch);
		expect(call.url).toBe(`${BASE_API_URL}/tenancy/workspaces/`);
		expect(call.method).toBe('GET');
		expect(call.headers).not.toHaveProperty('X-Tenant-Id');
		expect(call.headers).not.toHaveProperty('X-Entity-Id');
		expect(cookies.set).not.toHaveBeenCalled();
		expect(cookies.delete).not.toHaveBeenCalled();
		expect(data.currentId).toBe(T);
		expect(data.autoOpen).toBeNull();
	});

	it('Q-P6-2: one workspace and no legacy access opens directly; with legacy access it does not',
		async () => {
			let data: any = await page.load(loadEvent(mockFetch(200, [ROWS[0]])));
			expect(data.autoOpen).toBe(T);
			data = await page.load(loadEvent(mockFetch(200, [ROWS[0]]), { domains: ['d'] }));
			expect(data.autoOpen).toBeNull();
			expect(data.legacy).toBe(true);
		});

	it('Q-P6-3: "Existing domains" only for users with legacy domains', async () => {
		expect(((await page.load(loadEvent(mockFetch(200, ROWS)))) as any).legacy).toBe(false);
		expect(((await page.load(loadEvent(mockFetch(200, []), { domains: ['d'] }))) as any).legacy).toBe(true);
	});

	it('an API refusal of the list is shown, nothing is listed', async () => {
		const data: any = await page.load(loadEvent(mockFetch(403, { detail: 'refused' })));
		expect(data.workspaces).toEqual([]);
		expect(data.apiError).toBe('refused');
		expect(data.autoOpen).toBeNull();
	});

	it('next is a path inside the app, never this page, else the home page', async () => {
		expect(((await page.load(loadEvent(mockFetch(200, []), { next: '/risk-assessments' }))) as any).next)
			.toBe('/risk-assessments');
		for (const bad of ['https://evil.example', '//evil.example', '/workspaces', '', 'x'])
			expect(workspaceNext(bad)).toBe('/');
	});
});

describe('P6-T10 opening a workspace', () => {
	it('asks the backend with the requested tenant and entity, then stores them', async () => {
		const fetch = mockFetch(200, { id: 'u', workspace: {} });
		const cookies = jar();
		const result: any = await page.actions.open(actionEvent(fetch, { tenant: T, entity: E, next: '/assets' }, cookies));
		const [call] = calls(fetch);
		expect(call.url).toBe(`${BASE_API_URL}/iam/current-user/`);
		expect(call.headers).toEqual({ 'X-Tenant-Id': T, 'X-Entity-Id': E });
		expect(result).toEqual({ switched: true, location: '/assets' });
		expect(cookies.store.workspace_tenant).toBe(T);
		expect(cookies.store.workspace_entity).toBe(E);
		expect((cookies.store as any)['workspace_tenant:options']).toMatchObject({
			httpOnly: true, secure: true, sameSite: 'lax', path: '/'
		});
	});

	it('all authorized entities: the tenant only, a previous entity is removed', async () => {
		const cookies = jar({ workspace_entity: E });
		await page.actions.open(actionEvent(mockFetch(200, {}), { tenant: T2, next: '' }, cookies));
		expect(cookies.store.workspace_tenant).toBe(T2);
		expect(cookies.store.workspace_entity).toBeUndefined();
	});

	it('a refusal is shown as returned and nothing is stored', async () => {
		const fetch = mockFetch(403, { detail: 'You do not have access to this tenant.', code: 'tenant_not_selectable' });
		const cookies = jar({ workspace_tenant: T2 });
		const result: any = await page.actions.open(actionEvent(fetch, { tenant: T }, cookies));
		expect(result.status).toBe(403);
		expect(result.data.error).toBe('You do not have access to this tenant.');
		expect(cookies.set).not.toHaveBeenCalled();
		expect(cookies.store.workspace_tenant).toBe(T2);
	});

	it('values that are not ids are refused without a call', async () => {
		const fetch = mockFetch(200, {});
		for (const form of [{ tenant: 'x' }, { tenant: T, entity: '../x' }, {}]) {
			const result: any = await page.actions.open(actionEvent(fetch, form as any));
			expect(result.status).toBe(400);
		}
		expect(fetch).not.toHaveBeenCalled();
	});

	it('"Existing domains" stores the legacy marker and no entity, without a tenant header', async () => {
		const fetch = mockFetch(200, {});
		const cookies = jar({ workspace_tenant: T, workspace_entity: E });
		const result: any = await page.actions.open(actionEvent(fetch, { tenant: 'legacy', next: '/x' }, cookies));
		expect(result).toEqual({ switched: true, location: '/x' });
		expect(cookies.store.workspace_tenant).toBe('legacy');
		expect(cookies.store.workspace_entity).toBeUndefined();
		expect(fetch).not.toHaveBeenCalled();
	});

	it('only the action changes the selection (no GET handler does)', () => {
		expect(Object.keys(page.actions)).toEqual(['open']);
		expect(apiResponse).toBeTypeOf('function');
	});
});

describe('P6-T10 members without a selection are sent to the selection page', () => {
	const cookies = (v: Record<string, string> = {}) => jar(v);
	const member = { workspaces_available: 2, workspace: null };

	it('redirects a member with no workspace selected', () => {
		expect(needsWorkspaceSelection(member, cookies(), '/analytics')).toBe(true);
	});

	it('not a user without workspaces, not with a workspace, not on unscoped pages, not for legacy', () => {
		expect(needsWorkspaceSelection({}, cookies(), '/analytics')).toBe(false);
		expect(needsWorkspaceSelection({ workspaces_available: 0 }, cookies(), '/analytics')).toBe(false);
		expect(needsWorkspaceSelection({ workspaces_available: 2, workspace: { tenant: { id: T } } },
			cookies(), '/analytics')).toBe(false);
		for (const path of ['/workspaces', '/platform-admin/tenants', '/setup-mfa', '/login'])
			expect(needsWorkspaceSelection(member, cookies(), path)).toBe(false);
		expect(needsWorkspaceSelection(member, cookies({ workspace_tenant: 'legacy' }), '/analytics')).toBe(false);
		expect(needsWorkspaceSelection(null, cookies(), '/analytics')).toBe(false);
	});
});

describe('decisions of 2026-12-15 (P6-T15 findings 1 and 2): refusal messages reach the screen', () => {
	const unavailable = { type: 'warning', message: safeTranslate('workspaceNoLongerAvailable') };

	it('finding 2: sent here by a refusal with one workspace left, the auto-open carries the message', async () => {
		const one = [ROWS[0]];
		expect((await page.load(loadEvent(mockFetch(200, one), { flash: unavailable })) as any).notice).toBe(
			'workspaceNoLongerAvailable'
		);
		// not on a normal login, not when the list is shown (the message stays visible there)
		expect((await page.load(loadEvent(mockFetch(200, one))) as any).notice).toBeNull();
		expect((await page.load(loadEvent(mockFetch(200, ROWS), { flash: unavailable })) as any).notice).toBeNull();
		const other = { type: 'warning', message: 'something else' };
		expect((await page.load(loadEvent(mockFetch(200, one), { flash: other })) as any).notice).toBeNull();
	});

	it('finding 2: the accepted auto-open sets the message again for the page that opens', async () => {
		vi.mocked(setFlash).mockClear();
		const ok = mockFetch(200, { id: 'u' });
		await (page.actions.open as any)(actionEvent(ok, { tenant: T, next: '/', notice: 'workspaceNoLongerAvailable' }));
		expect(setFlash).toHaveBeenCalledTimes(1);
		expect(vi.mocked(setFlash).mock.calls[0][0]).toEqual(unavailable);
		// an ordinary choice, or a refused one, sets nothing
		await (page.actions.open as any)(actionEvent(mockFetch(200, { id: 'u' }), { tenant: T, next: '/' }));
		const refused = mockFetch(403, { detail: 'x', code: 'tenant_not_selectable' });
		await (page.actions.open as any)(
			actionEvent(refused, { tenant: T, next: '/', notice: 'workspaceNoLongerAvailable' })
		);
		expect(setFlash).toHaveBeenCalledTimes(1);
	});

	it('finding 1: the flash message is loaded once, by the (app) layout only', () => {
		const routes = join(process.cwd(), 'src', 'routes', '(app)');
		expect(readFileSync(join(routes, '+layout.server.ts'), 'utf-8')).toContain('loadFlash(');
		expect(readFileSync(join(routes, '(internal)', '+layout.server.ts'), 'utf-8')).not.toMatch(
			/import\s*\{[^}]*loadFlash/
		);
	});
});
