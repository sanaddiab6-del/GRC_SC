/**
 * Multi-tenancy Phase 5, P5-T6 and P5-T7 (docs/multi_tenant_phase5_design.md §9.2) for the
 * organization pages: every action and load calls the API with the expected endpoint, method and
 * body, and with X-Tenant-Id equal to the tenant of the URL (never a value of the form); an API
 * refusal is returned as it is; nothing is decided locally.
 */
import { describe, expect, it, vi } from 'vitest';

import { API, apiResponse, calls, mockFetch, requestEvent } from '../../../../../tests/tenancyTestKit';

vi.mock('sveltekit-flash-message/server', () => ({ setFlash: vi.fn() }));

const layout = await import('./+layout.server');
const entities = await import('./entities/+page.server');
const units = await import('./units/+page.server');
const positions = await import('./positions/+page.server');
const assignments = await import('./assignments/+page.server');
const permissions = await import('./permissions/+page.server');
const audit = await import('./audit-log/+page.server');
const data = await import('./data/[kind]/+server');

const T = '11111111-1111-4111-8111-111111111111';
const OTHER_TENANT = '99999999-9999-4999-8999-999999999999';
const E = '33333333-3333-4333-8333-333333333333';
const E0 = '66666666-6666-4666-8666-666666666666';
const M = '44444444-4444-4444-8444-444444444444';
const U1 = '77777777-7777-4777-8777-777777777777';
const U2 = '88888888-8888-4888-8888-888888888888';
const P = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa';
const R = '55555555-5555-4555-8555-555555555555';
const params = { tenant: T };

type Case = [string, any, Record<string, unknown>, string, string, unknown];

// [action, module, form, method, path, body]
const CASES: Case[] = [
	['createEntity', entities, { name: 'Ministry of Health' }, 'POST', 'entities/', { tenant: T, name: 'Ministry of Health' }],
	['renameEntity', entities, { id: E, name: 'MoH' }, 'PATCH', `entities/${E}/`, { name: 'MoH' }],
	['entityStatus', entities, { id: E, status: 'suspended' }, 'POST', `entities/${E}/status/`, { status: 'suspended' }],
	['createUnit', units, { entity: E, name: 'Cybersecurity Department', parent: '' }, 'POST', 'units/', { entity: E, name: 'Cybersecurity Department', parent: null }],
	['createUnit', units, { entity: E, name: 'SOC', parent: U1 }, 'POST', 'units/', { entity: E, name: 'SOC', parent: U1 }],
	['updateUnit', units, { id: U2, name: 'SOC', parent: U1 }, 'PATCH', `units/${U2}/`, { name: 'SOC', parent: U1 }],
	['deleteUnit', units, { id: U2 }, 'DELETE', `units/${U2}/`, undefined],
	['createPosition', positions, { entity: E, name: 'Head', description: 'd' }, 'POST', 'positions/', { entity: E, name: 'Head', description: 'd' }],
	['updatePosition', positions, { id: P, name: 'Head', description: '' }, 'PATCH', `positions/${P}/`, { name: 'Head', description: '' }],
	['deletePosition', positions, { id: P }, 'DELETE', `positions/${P}/`, undefined],
	['createAssignment', assignments, { membership: M, position: P, unit: U1 }, 'POST', 'position-assignments/', { membership: M, position: P, unit: U1 }],
	['deleteAssignment', assignments, { id: P }, 'DELETE', `position-assignments/${P}/`, undefined],
	[
		'updateMembership',
		permissions,
		{ id: M, roles: [R], all_entities: false, entities: [E], modules: ['compliance'] },
		'PATCH',
		`memberships/${M}/`,
		{ roles: [R], all_entities: false, entities: [E], modules: ['compliance'] }
	]
];

function expectTenant(fetch: any) {
	for (const call of calls(fetch)) expect(call.headers['X-Tenant-Id']).toBe(T);
}

describe('P5-T6 organization actions call the API with the URL tenant', () => {
	it.each(CASES)('%s: one call, expected endpoint, method and body', async (name, module, form, method, path, body) => {
		const fetch = mockFetch(method === 'DELETE' ? 204 : 200);
		const result = await module.actions[name](requestEvent({ fetch, params, form }));
		const made = calls(fetch);
		expect(made).toHaveLength(1);
		expect(made[0]).toMatchObject({ url: API + path, method });
		expect(made[0].body).toEqual(body);
		expectTenant(fetch);
		expect(result.form.valid).toBe(true);
	});

	it.each(CASES)('%s: a refusal of the API is returned as it is', async (name, module, form) => {
		for (const [status, detail] of [
			[403, 'Missing permission add_organizationalunit on this scope.'],
			[404, 'Not found.'],
			[400, 'An entity with position assignments cannot be taken out of a scope.']
		] as const) {
			const fetch = mockFetch(status, { detail });
			const result = await module.actions[name](requestEvent({ fetch, params, form }));
			expect(fetch).toHaveBeenCalledTimes(1);
			expect(result.status).toBe(status);
			expect(result.data.apiMessage).toBe(detail);
			expectTenant(fetch);
		}
	});

	it('a tenant in the form never becomes the selected tenant', async () => {
		const fetch = mockFetch();
		await entities.actions.createEntity(
			requestEvent({ fetch, params, form: { name: 'X', tenant: OTHER_TENANT } })
		);
		expect(calls(fetch)[0].body).toEqual({ tenant: T, name: 'X' });
		expectTenant(fetch);
	});

	it('add to scope: reads the membership, then one PATCH with the entity added', async () => {
		const fetch = mockFetch(200, {}, [apiResponse(200, { id: M, all_entities: false, entities: [E0] })]);
		const result = await permissions.actions.addToScope(requestEvent({ fetch, params, form: { id: M, entity: E } }));
		const made = calls(fetch);
		expect(made.map((c) => [c.method, c.url])).toEqual([
			['GET', `${API}memberships/${M}/`],
			['PATCH', `${API}memberships/${M}/`]
		]);
		expect(made[1].body).toEqual({ entities: [E0, E] });
		expectTenant(fetch);
		expect(result.form.valid).toBe(true);
	});

	it('remove from scope: one PATCH with the entity removed; the API answers (e.g. Q-P4-10)', async () => {
		const fetch = mockFetch(400, { entities: ['An entity with position assignments cannot be taken out of a scope.'] }, [
			apiResponse(200, { id: M, all_entities: false, entities: [E0, E] })
		]);
		const result = await permissions.actions.removeFromScope(requestEvent({ fetch, params, form: { id: M, entity: E } }));
		const made = calls(fetch);
		expect(made[1]).toMatchObject({ method: 'PATCH', body: { all_entities: false, entities: [E0] } });
		expect(result.status).toBe(400);
		expect(result.data.apiMessage).toContain('position assignments');
		expectTenant(fetch);
	});

	it('remove from a tenant-wide scope: the other entities of the tenant, as the API lists them', async () => {
		const fetch = mockFetch(200, {}, [
			apiResponse(200, { id: M, all_entities: true, entities: [] }),
			apiResponse(200, { results: [{ id: E, tenant: T }, { id: E0, tenant: T }, { id: 'x', tenant: OTHER_TENANT }] })
		]);
		await permissions.actions.removeFromScope(requestEvent({ fetch, params, form: { id: M, entity: E } }));
		expect(calls(fetch)[2]).toMatchObject({ method: 'PATCH', body: { all_entities: false, entities: [E0] } });
	});

	it('a refused read is reported as returned, and nothing is written', async () => {
		const fetch = mockFetch(403, { detail: 'Missing permission view_tenantmembership' });
		for (const name of ['addToScope', 'removeFromScope']) {
			fetch.mockClear();
			const result = await permissions.actions[name](requestEvent({ fetch, params, form: { id: M, entity: E } }));
			expect(result.status).toBe(403);
			expect(result.data.apiMessage).toBe('Missing permission view_tenantmembership');
			expect(calls(fetch).map((c) => c.method)).toEqual(['GET']);
		}
	});
});

describe('P5-T6/T7 organization loads call the API with the URL tenant', () => {
	it('layout: the tenant is read with the URL tenant; a refusal (403) is the page status', async () => {
		const fetch = mockFetch(403, { detail: 'You are not an active member of this tenant.' });
		await expect(layout.load(requestEvent({ fetch, params }))).rejects.toMatchObject({ status: 403 });
		expect(calls(fetch)[0].url).toBe(`${API}tenants/${T}/`);
		expectTenant(fetch);
	});

	it('layout: the entities of the URL tenant', async () => {
		const fetch = mockFetch(200, {}, [
			apiResponse(200, { id: T, name: 'NCSC' }),
			apiResponse(200, { results: [{ id: E, tenant: T }, { id: 'x', tenant: OTHER_TENANT }] })
		]);
		const page = await layout.load(requestEvent({ fetch, params }));
		expect(page.entities.map((e: any) => e.id)).toEqual([E]);
		expectTenant(fetch);
	});

	it('pages: their reads carry the URL tenant', async () => {
		const parent = async () => ({ entities: [{ id: E, tenant: T }], tenant: { id: T } });
		for (const module of [units, positions, assignments, permissions, audit]) {
			const fetch = mockFetch(200, { results: [], modules: [], roles: [] });
			await module.load(requestEvent({ fetch, params, parent, url: `http://localhost/x?entity=${E}` }));
			expectTenant(fetch);
		}
	});

	it('read endpoint: rows with the URL tenant; a refusal keeps its status', async () => {
		const fetch = mockFetch(200, { results: [{ id: U1, name: 'SOC', parent: null }] });
		const response = await data.GET(
			requestEvent({ fetch, params: { tenant: T, kind: 'units' }, url: `http://localhost/x?entity=${E}` })
		);
		expect(response.status).toBe(200);
		expect(calls(fetch)[0].url).toBe(`${API}units/?limit=1000&entity=${E}`);
		expectTenant(fetch);
		const refused = await data.GET(
			requestEvent({ fetch: mockFetch(403, { detail: 'no' }), params: { tenant: T, kind: 'units' } })
		);
		expect(refused.status).toBe(403);
	});
});
