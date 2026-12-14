/**
 * Multi-tenancy Phase 5, P5-T6 (docs/multi_tenant_phase5_design.md §9.2) for the platform
 * administration pages: every action and load calls the API with the expected endpoint, method and
 * body, never with a tenant; an API refusal is returned as it is, with its status and message;
 * nothing is decided locally (a refusal is only known by making the call).
 */
import { describe, expect, it, vi } from 'vitest';

import { API, calls, mockFetch, requestEvent } from '../../../../tests/tenancyTestKit';

vi.mock('sveltekit-flash-message/server', () => ({ setFlash: vi.fn() }));

const tenants = await import('./tenants/+page.server');
const detail = await import('./tenants/[id=uuid]/+page.server');
const roles = await import('./roles/+page.server');
const audit = await import('./audit-log/+page.server');
const data = await import('./data/[kind]/+server');

const T = '11111111-1111-4111-8111-111111111111';
const U = '22222222-2222-4222-8222-222222222222';
const E = '33333333-3333-4333-8333-333333333333';
const M = '44444444-4444-4444-8444-444444444444';
const R = '55555555-5555-4555-8555-555555555555';

type Case = [string, any, Record<string, string>, Record<string, unknown>, string, string, unknown];

// [action, module, params, form, method, path, body]
const CASES: Case[] = [
	[
		'provision',
		tenants,
		{},
		{
			name: 'NCSC',
			identifier: 'ncsc',
			initial_admin: U,
			status: 'active',
			default_entity_name: 'Ministry of Finance',
			modules: ['compliance', 'risk_management']
		},
		'POST',
		'tenants/provision/',
		{
			name: 'NCSC',
			identifier: 'ncsc',
			initial_admin: U,
			status: 'active',
			default_entity_name: 'Ministry of Finance',
			modules: ['compliance', 'risk_management']
		}
	],
	['update', detail, { id: T }, { name: 'NCSC 2', modules: ['compliance'] }, 'PATCH', `tenants/${T}/`, { name: 'NCSC 2', modules: ['compliance'] }],
	['status', detail, { id: T }, { id: T, status: 'suspended' }, 'POST', `tenants/${T}/status/`, { status: 'suspended' }],
	['createEntity', detail, { id: T }, { name: 'Ministry of Health' }, 'POST', 'entities/', { tenant: T, name: 'Ministry of Health' }],
	['renameEntity', detail, { id: T }, { id: E, name: 'MoH' }, 'PATCH', `entities/${E}/`, { name: 'MoH' }],
	['entityStatus', detail, { id: T }, { id: E, status: 'archived' }, 'POST', `entities/${E}/status/`, { status: 'archived' }],
	[
		'createMembership',
		detail,
		{ id: T },
		{ user: U, roles: [R], all_entities: false, entities: [E], modules: ['compliance'] },
		'POST',
		'memberships/',
		{ tenant: T, user: U, roles: [R], all_entities: false, entities: [E], modules: ['compliance'] }
	],
	[
		'updateMembership',
		detail,
		{ id: T },
		{ id: M, roles: [R], all_entities: true, modules: ['compliance'] },
		'PATCH',
		`memberships/${M}/`,
		{ roles: [R], all_entities: true, entities: [], modules: ['compliance'] }
	],
	['membershipStatus', detail, { id: T }, { id: M, status: 'suspended' }, 'POST', `memberships/${M}/status/`, { status: 'suspended' }],
	['deleteMembership', detail, { id: T }, { id: M }, 'DELETE', `memberships/${M}/`, undefined]
];

describe('P5-T6 platform administration actions call the API', () => {
	it.each(CASES)('%s: one call, expected endpoint, method and body, no tenant', async (name, module, params, form, method, path, body) => {
		const fetch = mockFetch(method === 'DELETE' ? 204 : 200);
		const result = await module.actions[name](requestEvent({ fetch, params, form }));
		const made = calls(fetch);
		expect(made).toHaveLength(1);
		expect(made[0]).toMatchObject({ url: API + path, method });
		expect(made[0].body).toEqual(body);
		expect(made[0].headers).not.toHaveProperty('X-Tenant-Id');
		expect(result?.status ?? 200).toBeLessThan(400);
		expect(result.form.valid).toBe(true);
	});

	it.each(CASES)('%s: a refusal of the API is returned as it is', async (name, module, params, form) => {
		for (const [status, detail] of [
			[403, 'Missing permission change_tenantmembership on this scope.'],
			[404, 'Not found.'],
			[400, 'Choose at least one entity, or the whole tenant.']
		] as const) {
			const fetch = mockFetch(status, { detail });
			const result = await module.actions[name](requestEvent({ fetch, params, form }));
			expect(fetch).toHaveBeenCalledTimes(1); // the API is asked: nothing decided locally
			expect(result.status).toBe(status);
			expect(result.data.apiStatus).toBe(status);
			expect(result.data.apiMessage).toBe(detail);
			expect(result.data.form.valid).toBe(false);
		}
	});

	it('field errors of the API are shown on the form fields', async () => {
		const fetch = mockFetch(400, { identifier: ['A tenant with this identifier already exists.'] });
		const result = await tenants.actions.provision(requestEvent({ fetch, form: CASES[0][3] }));
		expect(result.status).toBe(400);
		expect(result.data.form.errors.identifier).toEqual(['A tenant with this identifier already exists.']);
	});

	it('an invalid form is not sent', async () => {
		const fetch = mockFetch();
		const result = await tenants.actions.provision(requestEvent({ fetch, form: { name: '' } }));
		expect(result.status).toBe(400);
		expect(fetch).not.toHaveBeenCalled();
	});
});

describe('P5-T6 platform administration loads call the API', () => {
	it('tenants: catalogue and user directory, no tenant', async () => {
		const fetch = mockFetch(200, { modules: [], roles: [], results: [] });
		await tenants.load(requestEvent({ fetch }));
		const urls = calls(fetch).map((c) => c.url);
		expect(urls).toContain(`${API}catalogue/`);
		expect(urls.some((u) => u.includes('/users/'))).toBe(true);
		for (const call of calls(fetch)) expect(call.headers).not.toHaveProperty('X-Tenant-Id');
	});

	it('tenant detail: a refusal of the API is the page status', async () => {
		const fetch = mockFetch(404, { detail: 'Not found.' });
		await expect(detail.load(requestEvent({ fetch, params: { id: T } }))).rejects.toMatchObject({ status: 404 });
		expect(calls(fetch)[0].url).toBe(`${API}tenants/${T}/`);
	});

	it('roles: the catalogue as returned; a refusal is the page status', async () => {
		const catalogue = { modules: [{ key: 'compliance', label: 'Compliance' }], roles: [] };
		const ok = await roles.load(requestEvent({ fetch: mockFetch(200, catalogue) }));
		expect(ok.catalogue).toEqual(catalogue);
		await expect(roles.load(requestEvent({ fetch: mockFetch(403, { detail: 'no' }) }))).rejects.toMatchObject({
			status: 403
		});
	});

	it('audit history: filters come from the URL; the rows come from the API through the read endpoint', async () => {
		const fetch = mockFetch(200, { results: [] });
		const page = await audit.load(
			requestEvent({ fetch, url: `http://localhost/platform-admin/audit-log?actor=${U}&tenant=${T}` })
		);
		expect(page.filters).toMatchObject({ actor: U, tenant: T });

		const rows = mockFetch(200, {
			count: 1,
			results: [{ id: 1, actor: { id: U, email: 'a@x' }, changes: { name: ['a', 'b'] }, tenant: T }]
		});
		const response = await data.GET(
			requestEvent({ fetch: rows, params: { kind: 'audit-log' }, url: `http://localhost/x?actor=${U}&tenant=${T}&evil=1` })
		);
		expect(response.status).toBe(200);
		const made = calls(rows);
		expect(made[0].url).toBe(`${API}audit-log/?limit=1000&actor=${U}&tenant=${T}`);
		expect(made[0].headers).not.toHaveProperty('X-Tenant-Id');
		const body = await response.json();
		expect(body.results[0]).toMatchObject({ actor_email: 'a@x' });
	});

	it('read endpoint: a refusal of the API keeps its status; unknown lists do not exist', async () => {
		const refused = await data.GET(
			requestEvent({ fetch: mockFetch(403, { detail: 'Missing permission' }), params: { kind: 'audit-log' } })
		);
		expect(refused.status).toBe(403);
		expect(await refused.json()).toEqual({ detail: 'Missing permission' });
		await expect(
			data.GET(requestEvent({ fetch: mockFetch(), params: { kind: 'users' } }))
		).rejects.toMatchObject({ status: 404 });
	});
});

