/**
 * Multi-tenancy Phase 5 (docs/multi_tenant_phase5_design.md §9.2):
 * P5-T7 the selected tenant comes from the URL only, and only the organization pages send it;
 * P5-T8 the tenancy models never go through the generic model paths.
 */
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative, sep } from 'node:path';
import { describe, expect, it, vi } from 'vitest';

import { BASE_API_URL } from './constants';
import { organizationApi, platformApi, TENANT_HEADER } from './tenancy';
import { URL_MODEL } from './types';
import { match as urlModelMatch } from '../../params/urlmodel';

const SRC = join(process.cwd(), 'src');
const ORGANIZATION_ROUTES = join('routes', '(app)', '(internal)', 'organization', '[tenant=uuid]');
const TENANT = '11111111-1111-4111-8111-111111111111';
const OTHER = '22222222-2222-4222-8222-222222222222';

function sourceFiles(dir: string): string[] {
	return readdirSync(dir).flatMap((name) => {
		const path = join(dir, name);
		if (statSync(path).isDirectory()) return name === 'paraglide' ? [] : sourceFiles(path);
		return /\.(ts|js|svelte)$/.test(name) && !/\.test\.ts$/.test(name) ? [path] : [];
	});
}

function okFetch() {
	return vi.fn().mockImplementation(
		async () =>
			new Response(JSON.stringify({ results: [] }), {
				status: 200,
				headers: { 'Content-Type': 'application/json' }
			})
	);
}

function headersOf(fetch: any, call = 0): Record<string, string> {
	return fetch.mock.calls[call][1].headers;
}

describe('P5-T7 selected tenant from the URL only', () => {
	it('organization calls send X-Tenant-Id equal to the URL tenant, on every call', async () => {
		const fetch = okFetch();
		const api = organizationApi(fetch, { tenant: TENANT });
		await api('units/', { query: { entity: OTHER } });
		await api('units/', { method: 'POST', body: { tenant: OTHER, name: 'x' } });
		await api('users/', { root: 'core' });
		expect(fetch).toHaveBeenCalledTimes(3);
		for (let i = 0; i < 3; i++) expect(headersOf(fetch, i)[TENANT_HEADER]).toBe(TENANT);
		// a tenant id in the query or the body never becomes the selected tenant
		expect(String(fetch.mock.calls[0][0])).toBe(`${BASE_API_URL}/tenancy/units/?entity=${OTHER}`);
	});

	it('platform calls never send a tenant', async () => {
		const fetch = okFetch();
		const api = platformApi(fetch);
		await api('tenants/');
		await api('memberships/', { method: 'POST', body: { tenant: TENANT } });
		for (let i = 0; i < 2; i++) expect(headersOf(fetch, i)).not.toHaveProperty(TENANT_HEADER);
	});

	it('only the tenancy helper writes the header, and only organization pages use it', () => {
		const files = sourceFiles(SRC).map((f) => relative(SRC, f));
		const header = files.filter((f) =>
			/['"`]x-tenant-id['"`]/i.test(readFileSync(join(SRC, f), 'utf-8'))
		);
		expect(header).toEqual([join('lib', 'utils', 'tenancy.ts')]);
		const users = files.filter(
			(f) =>
				f !== join('lib', 'utils', 'tenancy.ts') &&
				/\borganizationApi\b/.test(readFileSync(join(SRC, f), 'utf-8'))
		);
		expect(users.length).toBeGreaterThan(0);
		for (const file of users) {
			expect(file.startsWith(ORGANIZATION_ROUTES + sep), file).toBe(true);
			// the tenant passed is always the route parameter, never a value of a form or query
			const text = readFileSync(join(SRC, file), 'utf-8');
			for (const call of text.matchAll(/organizationApi\(([^)]*)\)/g)) {
				expect(['fetch, params', 'event.fetch, event.params'], `${file}: ${call[0]}`).toContain(
					call[1].trim()
				);
			}
		}
	});
});

describe('P5-T8 no generic path for the tenancy models', () => {
	const TENANCY = ['tenants', 'memberships', 'units', 'positions', 'position-assignments', 'audit-log', 'catalogue'];

	it('the generic model map does not reach the tenancy API', () => {
		const crud = readFileSync(join(SRC, 'lib', 'utils', 'crud.ts'), 'utf-8');
		expect(crud).not.toMatch(/tenancy/i);
		for (const name of TENANCY) {
			expect(URL_MODEL as readonly string[]).not.toContain(name);
			expect(urlModelMatch(name)).toBe(false);
		}
		expect(urlModelMatch('platform-admin')).toBe(false);
		expect(urlModelMatch('organization')).toBe(false);
	});

	it('the tenancy form schemas are not in the generic schema map', () => {
		const schemas = readFileSync(join(SRC, 'lib', 'utils', 'schemas.ts'), 'utf-8');
		const map = schemas.slice(schemas.indexOf('const SCHEMA_MAP'), schemas.indexOf('export const modelSchema'));
		expect(map).not.toMatch(/tenan|membership|unitCreate|position(Create|Update)|assignmentCreate/i);
	});
});
