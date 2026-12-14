/**
 * Multi-tenancy Phase 5: rows of the administration tables (design §8.1: ModelTable with a source
 * served by the section's own read endpoint). Reads only, through the caller's `TenancyApi`
 * (platform: no tenant; organization: the URL tenant), so the API decides every row. The only
 * work done here is display: names in place of ids, lists joined, and keeping the rows of the
 * tenant a page is about (the list endpoints have no tenant filter; the rows are the caller's to
 * see either way).
 */
import { listAll, type TenancyApi } from './tenancy';

export const LIST_KINDS = [
	'tenants',
	'entities',
	'memberships',
	'units',
	'positions',
	'position-assignments',
	'audit-log'
] as const;
export type ListKind = (typeof LIST_KINDS)[number];

export function isListKind(value: string): value is ListKind {
	return (LIST_KINDS as readonly string[]).includes(value);
}

// query parameters passed to the API for each list (anything else is dropped)
const API_PARAMS: Record<ListKind, string[]> = {
	tenants: ['search', 'ordering'],
	entities: ['search', 'ordering'],
	memberships: ['entity', 'ordering'],
	units: ['entity', 'parent', 'search', 'ordering'],
	positions: ['entity', 'search', 'ordering'],
	'position-assignments': ['entity', 'unit', 'position', 'membership', 'ordering'],
	'audit-log': ['timestamp_after', 'timestamp_before', 'actor', 'object_type', 'tenant']
};

const join = (value: unknown) => (Array.isArray(value) ? value.join(', ') : String(value ?? ''));

async function byId(api: TenancyApi, path: string, root: 'tenancy' | 'core' = 'tenancy') {
	const result = await listAll(api, path, {}, root);
	return new Map<string, any>(result.data.map((row: any) => [String(row.id), row]));
}

export interface ListResponse {
	status: number;
	body: { count: number; results: any[] } | Record<string, unknown>;
}

/** One table's rows. A refusal of the API is returned as it is (status and body). */
export async function listRows(
	api: TenancyApi,
	kind: ListKind,
	params: URLSearchParams
): Promise<ListResponse> {
	const query: Record<string, string> = { limit: '1000' };
	for (const key of API_PARAMS[kind]) {
		const value = params.get(key);
		if (value) query[key] = value;
	}
	const result = await api(`${kind}/`, { query });
	if (!result.ok) return { status: result.status, body: result.data ?? {} }; // as returned
	let rows: any[] = Array.isArray(result.data) ? result.data : (result.data?.results ?? []);

	// the tenant a page is about (display only; audit-log passes it to the API instead)
	const tenant = params.get('tenant');
	if (tenant && kind !== 'audit-log') {
		rows = rows.filter((row) => String(kind === 'tenants' ? row.id : row.tenant) === tenant);
	}

	if (kind === 'tenants') {
		rows = rows.map((row) => ({ ...row, modules_display: join(row.modules) }));
	} else if (kind === 'memberships') {
		const [users, entities] = await Promise.all([
			byId(api, 'users/', 'core'),
			byId(api, 'entities/')
		]);
		rows = rows.map((row) => ({
			...row,
			user_email: users.get(String(row.user))?.email ?? String(row.user),
			roles_display: join(row.roles),
			scope_display: row.all_entities
				? '*'
				: join((row.entities ?? []).map((id: string) => entities.get(String(id))?.name ?? id)),
			modules_display: join(row.modules)
		}));
	} else if (kind === 'units') {
		const units = new Map(rows.map((row) => [String(row.id), row]));
		rows = rows.map((row) => ({
			...row,
			parent_name: row.parent ? (units.get(String(row.parent))?.name ?? String(row.parent)) : ''
		}));
	} else if (kind === 'position-assignments') {
		const [memberships, users, positions, units] = await Promise.all([
			byId(api, 'memberships/'),
			byId(api, 'users/', 'core'),
			byId(api, 'positions/'),
			byId(api, 'units/')
		]);
		rows = rows.map((row) => {
			const user = memberships.get(String(row.membership))?.user;
			return {
				...row,
				member_email: users.get(String(user))?.email ?? String(user ?? row.membership),
				position_name: positions.get(String(row.position))?.name ?? String(row.position),
				unit_name: units.get(String(row.unit))?.name ?? String(row.unit)
			};
		});
	} else if (kind === 'audit-log') {
		rows = rows.map((row) => ({
			...row,
			actor_email: row.actor?.email ?? '',
			changes_display: row.changes ? JSON.stringify(row.changes) : ''
		}));
	}

	const offset = Number(params.get('offset') ?? 0) || 0;
	const limit = Number(params.get('limit') ?? 0) || rows.length;
	return {
		status: 200,
		body: { count: rows.length, results: rows.slice(offset, offset + limit) }
	};
}

/** The JSON response of a section's read endpoint. */
export function listResponse({ status, body }: ListResponse): Response {
	return new Response(JSON.stringify(body), {
		status,
		headers: { 'Content-Type': 'application/json' }
	});
}
