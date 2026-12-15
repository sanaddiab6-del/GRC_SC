/**
 * Multi-tenancy Phase 6 (docs/multi_tenant_phase6_design.md §4.1, §4.3, §4.8, §9.2):
 * P6-T8 the selected workspace goes with every backend call (not on the unscoped pages, never to
 * other hosts, never over a tenant the page chose itself); P6-T9 a refused selection is dropped and
 * the user stays logged in; P6-T13 login and logout clear the selection.
 */
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('sveltekit-flash-message/server', () => ({ setFlash: vi.fn() }));

import { BASE_API_URL } from './constants';
import {
	CODE_ENTITY_REFUSED,
	CODE_TENANT_REFUSED,
	currentUserWorkspaceHeaders,
	dropRefusedSelection,
	isUnscopedPath,
	WORKSPACE_ENTITY_COOKIE,
	WORKSPACE_TENANT_COOKIE,
	workspaceHeaders
} from './tenancy';

const { handleFetch } = await import('../../hooks.server');

const T = '11111111-1111-4111-8111-111111111111';
const E = '33333333-3333-4333-8333-333333333333';
const URL_TENANT = '22222222-2222-4222-8222-222222222222';
const FOCUS = '44444444-4444-4444-8444-444444444444';
const SRC = join(process.cwd(), 'src');

function jar(values: Record<string, string>) {
	const store = { ...values };
	return {
		store,
		get: (name: string) => store[name],
		set: vi.fn((name: string, value: string) => {
			store[name] = value;
		}),
		delete: vi.fn((name: string) => {
			delete store[name];
		})
	};
}

function event(path: string, cookies: Record<string, string>, focusMode = true) {
	return {
		url: new URL(`http://localhost${path}`),
		cookies: jar({ token: 'tok', ...cookies }),
		request: new Request(`http://localhost${path}`),
		locals: { featureflags: { focus_mode: focusMode } }
	} as any;
}

async function sent(path: string, cookies: Record<string, string>, url = `${BASE_API_URL}/assets/`,
	init: RequestInit = {}) {
	const fetch = vi.fn(async () => new Response('{}'));
	await handleFetch({ request: new Request(url, init), fetch, event: event(path, cookies) } as any);
	return (fetch.mock.calls[0] as any)[0] as Request;
}

describe('P6-T8 the workspace goes with every backend call', () => {
	it('adds the tenant and the entity from the cookies on a scoped page', async () => {
		const request = await sent('/assets', { workspace_tenant: T, workspace_entity: E });
		expect(request.headers.get('X-Tenant-Id')).toBe(T);
		expect(request.headers.get('X-Entity-Id')).toBe(E);
		expect(request.headers.get('Authorization')).toBe('Token tok');
	});

	it('all authorized entities: the tenant only', async () => {
		const request = await sent('/analytics', { workspace_tenant: T });
		expect(request.headers.get('X-Tenant-Id')).toBe(T);
		expect(request.headers.has('X-Entity-Id')).toBe(false);
	});

	it.each(['/workspaces', '/workspaces/list', '/platform-admin', '/platform-admin/tenants/x', '/login',
		'/logout', '/setup-mfa', '/sso/authenticate/x'])('sends nothing from the unscoped page %s',
		async (path) => {
			expect(isUnscopedPath(path)).toBe(true);
			const request = await sent(path, { workspace_tenant: T, workspace_entity: E });
			expect(request.headers.has('X-Tenant-Id')).toBe(false);
			expect(request.headers.has('X-Entity-Id')).toBe(false);
		});

	it('is not fooled by a prefix', () => {
		expect(isUnscopedPath('/workspaces-x')).toBe(false);
		expect(isUnscopedPath('/organization/x')).toBe(false);
		expect(isUnscopedPath('/platform-administration')).toBe(false);
	});

	it('never sends the workspace to another host', async () => {
		const request = await sent('/assets', { workspace_tenant: T, workspace_entity: E },
			'https://example.org/api/assets/');
		expect(request.headers.has('X-Tenant-Id')).toBe(false);
		expect(request.headers.has('X-Entity-Id')).toBe(false);
	});

	it('keeps a tenant the page chose itself (organization screens) and adds no entity', async () => {
		const request = await sent('/organization/x/units', { workspace_tenant: T, workspace_entity: E },
			`${BASE_API_URL}/tenancy/units/`, { headers: { 'X-Tenant-Id': URL_TENANT } });
		expect(request.headers.get('X-Tenant-Id')).toBe(URL_TENANT);
		expect(request.headers.has('X-Entity-Id')).toBe(false);
	});

	it('sends nothing for "Existing domains", no selection, or values that are not ids', () => {
		expect(workspaceHeaders(jar({ workspace_tenant: 'legacy', workspace_entity: E }))).toEqual({});
		expect(workspaceHeaders(jar({}))).toEqual({});
		expect(workspaceHeaders(jar({ workspace_entity: E }))).toEqual({});
		expect(workspaceHeaders(jar({ workspace_tenant: 'x;y', workspace_entity: E }))).toEqual({});
		expect(workspaceHeaders(jar({ workspace_tenant: T, workspace_entity: '../x' }))).toEqual({
			'X-Tenant-Id': T
		});
	});

	it('Q-P6-7: the legacy focus header is not sent inside a tenant workspace, unchanged otherwise',
		async () => {
			let request = await sent('/assets', { workspace_tenant: T, focus_folder_id: FOCUS });
			expect(request.headers.has('X-Focus-Folder-Id')).toBe(false);
			request = await sent('/assets', { workspace_tenant: 'legacy', focus_folder_id: FOCUS });
			expect(request.headers.get('X-Focus-Folder-Id')).toBe(FOCUS);
			request = await sent('/assets', { focus_folder_id: FOCUS });
			expect(request.headers.get('X-Focus-Folder-Id')).toBe(FOCUS);
		});

	it('the session check asks the current user for the same workspace, except on unscoped pages',
		() => {
			const cookies = { workspace_tenant: T, workspace_entity: E };
			expect(currentUserWorkspaceHeaders(event('/assets', cookies))).toEqual({
				'X-Tenant-Id': T,
				'X-Entity-Id': E
			});
			expect(currentUserWorkspaceHeaders(event('/workspaces', cookies))).toEqual({});
			const hooks = readFileSync(join(SRC, 'hooks.server.ts'), 'utf-8');
			const session = hooks.slice(hooks.indexOf('async function validateUserSession'),
				hooks.indexOf('export const handle'));
			expect(session).toContain('...currentUserWorkspaceHeaders(event)');
			const refusedAt = session.indexOf('await dropRefusedSelection(event, res)');
			expect(refusedAt).toBeGreaterThan(0);
			expect(refusedAt).toBeLessThan(session.search(/if \(!res\.ok\) logoutUser\(event\)/));
		});
});

function response(status: number, body: unknown) {
	return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
}

async function drop(path: string, res: Response) {
	const ev = event(path, { workspace_tenant: T, workspace_entity: E });
	try {
		await dropRefusedSelection(ev, res);
		return { ev, redirect: null as any };
	} catch (thrown: any) {
		return { ev, redirect: thrown };
	}
}

describe('P6-T9 a refused selection is dropped, the user stays logged in', () => {
	beforeEach(() => vi.clearAllMocks());

	it('tenant refused: both cookies deleted, to the selection page with the page as next', async () => {
		const { ev, redirect } = await drop('/assets?x=1',
			response(403, { detail: 'You do not have access to this tenant.', code: CODE_TENANT_REFUSED }));
		expect(redirect.status).toBe(302);
		expect(redirect.location).toBe('/workspaces?next=%2Fassets');
		expect(ev.cookies.store[WORKSPACE_TENANT_COOKIE]).toBeUndefined();
		expect(ev.cookies.store[WORKSPACE_ENTITY_COOKIE]).toBeUndefined();
		expect(ev.cookies.store.token).toBe('tok'); // still logged in
	});

	it('entity refused: only the entity cookie, same page', async () => {
		const { ev, redirect } = await drop('/assets?x=1',
			response(403, { detail: 'You do not have access to this entity.', code: CODE_ENTITY_REFUSED }));
		expect(redirect.status).toBe(302);
		expect(redirect.location).toBe('/assets?x=1');
		expect(ev.cookies.store[WORKSPACE_TENANT_COOKIE]).toBe(T);
		expect(ev.cookies.store[WORKSPACE_ENTITY_COOKIE]).toBeUndefined();
	});

	it.each([
		[403, { detail: 'nope' }],
		[403, { detail: 'x', code: 'module_not_enabled' }],
		[401, { detail: 'x', code: CODE_TENANT_REFUSED }],
		[200, { id: 'u' }]
	])('any other answer (%s) changes nothing here', async (status, body) => {
		const { ev, redirect } = await drop('/assets', response(status, body));
		expect(redirect).toBeNull();
		expect(ev.cookies.delete).not.toHaveBeenCalled();
	});
});

describe('P6-T13 login and logout clear the selection (Q-P6-6)', () => {
	it('logout deletes both workspace cookies', async () => {
		const { POST } = await import('../../routes/(authentication)/logout/+server');
		const cookies = jar({ token: 't', workspace_tenant: T, workspace_entity: E });
		const fetch = vi.fn(async () => response(200, { meta: { is_authenticated: false } }));
		await expect(POST({ fetch, cookies } as any)).rejects.toMatchObject({ status: 302 });
		expect(cookies.store[WORKSPACE_TENANT_COOKIE]).toBeUndefined();
		expect(cookies.store[WORKSPACE_ENTITY_COOKIE]).toBeUndefined();
	});

	it('every place that starts a session clears the selection first', () => {
		const files = [
			join('routes', '(authentication)', 'login', '+page.server.ts'),
			join('routes', '(authentication)', 'sso', 'authenticate', '[token]', '+page.server.ts')
		];
		let starts = 0;
		for (const file of files) {
			const text = readFileSync(join(SRC, file), 'utf-8');
			for (const match of text.matchAll(/cookies\.set\('token'/g)) {
				starts++;
				const before = text.slice(Math.max(0, match.index! - 200), match.index);
				expect(before, file).toMatch(/clearWorkspaceCookies\((event\.)?cookies\)/);
			}
		}
		expect(starts).toBe(3);
		const hooks = readFileSync(join(SRC, 'hooks.server.ts'), 'utf-8');
		const logout = hooks.slice(hooks.indexOf('function logoutUser'), hooks.indexOf('async function validateUserSession'));
		expect(logout).toContain('clearWorkspaceCookies(event.cookies)');
	});
});
