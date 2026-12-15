/**
 * Multi-tenancy Phase 5: calls of the administration screens to the tenancy API
 * (docs/multi_tenant_phase5_design.md §4.1, §5, §8).
 *
 * The screens make no authorization decision: every action calls the API, and whatever the API
 * answers (data, 400, 403, 404) is returned as it is. Two callers only:
 *
 * - `platformApi`: the "Platform administration" screens. Never sends a tenant.
 * - `organizationApi`: the "Organization management" screens. Sends `X-Tenant-Id` equal to the
 *   tenant of the page URL (`/organization/{tenant}/…`, Q-P5-1), on its own calls only. The
 *   backend validates it on every request (active membership in an active tenant, otherwise 403).
 *
 * The tenancy models are not in the generic model map (`crud.ts`): writes are PATCH only, creation
 * and status are their own actions, so the generic create, edit and batch paths never reach them.
 */
import { BASE_API_URL } from '$lib/utils/constants';
import { getSecureRedirect } from '$lib/utils/helpers';
import { safeTranslate } from '$lib/utils/i18n';
import { fail, redirect, type RequestEvent } from '@sveltejs/kit';
import { setFlash } from 'sveltekit-flash-message/server';
import { message, setError, superValidate } from 'sveltekit-superforms/server';
import type { SuperValidated } from 'sveltekit-superforms';
import { zod } from 'sveltekit-superforms/adapters';
import type { AnyZodObject, z } from 'zod';

export const TENANT_HEADER = 'X-Tenant-Id';
export const TENANCY_API = `${BASE_API_URL}/tenancy`;

type Fetch = typeof fetch;
type Method = 'GET' | 'POST' | 'PATCH' | 'DELETE';

export interface ApiResult<T = any> {
	ok: boolean;
	status: number;
	data: T;
}

export interface CallOptions {
	method?: Method;
	body?: unknown;
	query?: Record<string, string | undefined | null>;
	/** `tenancy` (default): /api/tenancy/…; `core`: /api/… (the existing user directory) */
	root?: 'tenancy' | 'core';
}

export type TenancyApi = <T = any>(path: string, options?: CallOptions) => Promise<ApiResult<T>>;

function tenancyUrl(path: string, query?: CallOptions['query'], root: CallOptions['root'] = 'tenancy'): string {
	const base = root === 'core' ? BASE_API_URL : TENANCY_API;
	const url = `${base}/${path.replace(/^\/+/, '')}`;
	const params = new URLSearchParams();
	for (const [key, value] of Object.entries(query ?? {})) {
		if (value !== undefined && value !== null && value !== '') params.set(key, value);
	}
	const search = params.toString();
	return search ? `${url}?${search}` : url;
}

async function call(
	fetch: Fetch,
	path: string,
	{ method = 'GET', body, query, root }: CallOptions,
	headers: Record<string, string>
): Promise<ApiResult> {
	const response = await fetch(tenancyUrl(path, query, root), {
		method,
		headers: { 'Content-Type': 'application/json', ...headers },
		body: body === undefined ? undefined : JSON.stringify(body)
	});
	let data: any = null;
	if (response.status !== 204) {
		const text = await response.text();
		try {
			data = text ? JSON.parse(text) : null;
		} catch {
			data = { detail: text };
		}
	}
	return { ok: response.ok, status: response.status, data };
}

/** Platform administration screens: no tenant is ever sent. */
export function platformApi(fetch: Fetch): TenancyApi {
	return (path, options = {}) => call(fetch, path, options, {});
}

/** Organization screens: the selected tenant is the tenant of the page URL, nothing else. */
export function organizationApi(fetch: Fetch, params: { tenant: string }): TenancyApi {
	const tenant = params.tenant;
	return (path, options = {}) => call(fetch, path, options, { [TENANT_HEADER]: tenant });
}

/** All rows of a list endpoint (the API paginates; the screens show every row they may see). */
export async function listAll<T = any>(
	api: TenancyApi,
	path: string,
	query: CallOptions['query'] = {},
	root: CallOptions['root'] = 'tenancy'
): Promise<ApiResult<T[]>> {
	const result = await api(path, { query: { limit: '1000', ...query }, root });
	if (!result.ok) return { ...result, data: [] as T[] };
	const data = result.data;
	return { ...result, data: (Array.isArray(data) ? data : (data?.results ?? [])) as T[] };
}

/** The message of an API refusal, as returned. */
export function apiMessage(data: any): string {
	if (!data) return '';
	if (typeof data === 'string') return data;
	if (data.detail) return String(data.detail);
	if (data.error) return String(data.error);
	return Object.entries(data)
		.map(([key, value]) => `${key}: ${Array.isArray(value) ? value.join(' ') : String(value)}`)
		.join(' ');
}

/**
 * The result of a form action: success → flash and the form; refusal → the API's answer shown as
 * returned (field errors on the form, otherwise the message), with the API's status.
 */
export function actionResult(
	event: RequestEvent,
	form: SuperValidated<any>,
	result: ApiResult,
	success: string
) {
	if (result.ok) {
		setFlash({ type: 'success', message: success }, event);
		return message(form, { status: result.status });
	}
	const data = result.data ?? {};
	const fields = typeof data === 'object' && !Array.isArray(data) ? data : {};
	let onField = false;
	for (const [key, value] of Object.entries(fields)) {
		if (key in (form.data ?? {})) {
			onField = true;
			for (const item of Array.isArray(value) ? value : [value]) {
				setError(form, key as any, safeTranslate(String(item)));
			}
		}
	}
	const text = apiMessage(data) || `HTTP ${result.status}`;
	if (!onField) setError(form, '' as any, text);
	setFlash({ type: 'error', message: text, timeout: 10000 }, event);
	return fail(result.status, { form, apiStatus: result.status, apiMessage: text });
}

export interface ApiRequest {
	path: string;
	method: Method;
	body?: unknown;
}

/**
 * A form action of the administration screens: parse the form (shape only), make ONE call to the
 * tenancy API, and report the API's answer. Nothing is decided here: a refusal of the API (400,
 * 403, 404, …) is returned with its status and message.
 */
export function apiAction<S extends AnyZodObject>(options: {
	schema: S;
	api: (event: RequestEvent) => TenancyApi;
	/** the write to make; `{ refused }` reports a refused read made to build it, as returned */
	request: (
		data: z.infer<S>,
		event: RequestEvent,
		api: TenancyApi
	) => ApiRequest | { refused: ApiResult } | Promise<ApiRequest | { refused: ApiResult }>;
	success: () => string;
}) {
	return async (event: RequestEvent) => {
		const form = await superValidate(event.request, zod(options.schema));
		if (!form.valid) return fail(400, { form });
		const api = options.api(event);
		const request = await options.request(form.data, event, api);
		const result =
			'refused' in request
				? request.refused
				: await api(request.path, { method: request.method, body: request.body });
		return actionResult(event, form, result, options.success());
	};
}

/* ------------------------------------------------------------------------------------------------
 * Multi-tenancy Phase 6: the selected workspace (docs/multi_tenant_phase6_design.md §4).
 *
 * The selection is kept in two cookies set only by the server (the `/workspaces` form actions):
 * `workspace_tenant` (a tenant id, or `legacy` for "Existing domains", Q-P6-3) and
 * `workspace_entity` (an entity id). They are only carriers: every backend call made through
 * `handleFetch` sends them as `X-Tenant-Id` / `X-Entity-Id`, and the backend validates them on
 * every call (active membership in an active tenant; active entity inside the membership scope),
 * otherwise 403 with a stable code. The frontend decides nothing.
 * ---------------------------------------------------------------------------------------------- */

export const ENTITY_HEADER = 'X-Entity-Id';
export const WORKSPACE_TENANT_COOKIE = 'workspace_tenant';
export const WORKSPACE_ENTITY_COOKIE = 'workspace_entity';
/** "Existing domains (no workspace)" (Q-P6-3): no tenant header is sent. */
export const LEGACY_WORKSPACE = 'legacy';
export const CODE_TENANT_REFUSED = 'tenant_not_selectable';
export const CODE_ENTITY_REFUSED = 'entity_not_selectable';

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/**
 * Pages whose calls never carry the workspace (§4.3): the selection page (it must work when the
 * stored workspace was revoked), platform administration (never in a tenant, Phase 5 §5), and
 * the authentication pages (no workspace before authentication; MFA setup is part of them).
 */
const UNSCOPED_PREFIXES = [
	'/workspaces',
	'/platform-admin',
	'/login',
	'/logout',
	'/password-reset',
	'/first-connexion',
	'/register',
	'/sso',
	'/setup-mfa'
];

export function isUnscopedPath(pathname: string): boolean {
	return UNSCOPED_PREFIXES.some((p) => pathname === p || pathname.startsWith(p + '/'));
}

interface CookieReader {
	get(name: string): string | undefined;
}

/** The headers of the stored selection (nothing for "Existing domains" or no selection). */
export function workspaceHeaders(cookies: CookieReader): Record<string, string> {
	const tenant = cookies.get(WORKSPACE_TENANT_COOKIE) ?? '';
	if (!UUID_RE.test(tenant)) return {};
	const headers: Record<string, string> = { [TENANT_HEADER]: tenant };
	const entity = cookies.get(WORKSPACE_ENTITY_COOKIE) ?? '';
	if (UUID_RE.test(entity)) headers[ENTITY_HEADER] = entity;
	return headers;
}

/** True when a tenant workspace (not "Existing domains") is stored. */
export function hasTenantWorkspace(cookies: CookieReader): boolean {
	return UUID_RE.test(cookies.get(WORKSPACE_TENANT_COOKIE) ?? '');
}

export const WORKSPACE_COOKIE_OPTIONS = {
	httpOnly: true,
	sameSite: 'lax' as const,
	path: '/',
	secure: true
};

interface CookieJar extends CookieReader {
	set(name: string, value: string, options: typeof WORKSPACE_COOKIE_OPTIONS): void;
	delete(name: string, options: { path: string }): void;
}

/** Store a selection the backend has accepted. `entity` null = "All authorized entities". */
export function setWorkspaceCookies(cookies: CookieJar, tenant: string, entity: string | null) {
	cookies.set(WORKSPACE_TENANT_COOKIE, tenant, WORKSPACE_COOKIE_OPTIONS);
	if (entity) cookies.set(WORKSPACE_ENTITY_COOKIE, entity, WORKSPACE_COOKIE_OPTIONS);
	else cookies.delete(WORKSPACE_ENTITY_COOKIE, { path: '/' });
}

/** Login, logout, revocation (Q-P6-6, §4.8): nothing of a selection is remembered. */
export function clearWorkspaceCookies(cookies: CookieJar) {
	cookies.delete(WORKSPACE_TENANT_COOKIE, { path: '/' });
	cookies.delete(WORKSPACE_ENTITY_COOKIE, { path: '/' });
}

/** The refusal code of a backend answer (§3.4), or null. */
export function refusalCode(status: number, body: any): string | null {
	if (status !== 403 || !body || typeof body !== 'object') return null;
	return body.code === CODE_TENANT_REFUSED || body.code === CODE_ENTITY_REFUSED ? body.code : null;
}

/** Headers of the current-user call made by the session check: none on the unscoped pages. */
export function currentUserWorkspaceHeaders(event: { url: URL; cookies: CookieReader }) {
	return isUnscopedPath(event.url.pathname) ? {} : workspaceHeaders(event.cookies);
}

/**
 * §4.8: when the backend refuses the stored selection, drop it and send the user on, logged in.
 * Tenant refused → both cookies deleted, to `/workspaces`; entity refused → the entity cookie
 * only, same page (all authorized entities). Any other answer: nothing happens here.
 */
export async function dropRefusedSelection(event: any, response: Response): Promise<void> {
	if (response.status !== 403) return;
	const code = refusalCode(response.status, await response.clone().json().catch(() => null));
	if (code === CODE_TENANT_REFUSED) {
		clearWorkspaceCookies(event.cookies);
		setFlash({ type: 'warning', message: safeTranslate('workspaceNoLongerAvailable') }, event);
		redirect(302, `/workspaces?next=${encodeURIComponent(event.url.pathname)}`);
	}
	if (code === CODE_ENTITY_REFUSED) {
		event.cookies.delete(WORKSPACE_ENTITY_COOKIE, { path: '/' });
		setFlash({ type: 'warning', message: safeTranslate('entityNoLongerAvailable') }, event);
		redirect(302, event.url.pathname + event.url.search);
	}
}

/** One row of `GET /api/tenancy/workspaces/` (design §3.1). */
export interface WorkspaceRow {
	id: string;
	identifier: string;
	name: string;
	entities: { id: string; name: string }[];
}

/** A path inside the app to open after a selection (never the selection page), else home (Q-P6-9). */
export function workspaceNext(next: string | null | undefined): string {
	const path = getSecureRedirect(next ?? '');
	return path && !path.startsWith('/workspaces') ? path : '/';
}

/**
 * §4.2: a user with workspaces and no selection is sent to the selection page, except on the
 * unscoped pages and when "Existing domains" was chosen (Q-P6-3).
 */
export function needsWorkspaceSelection(
	user: { workspaces_available?: number; workspace?: unknown } | null | undefined,
	cookies: CookieReader,
	pathname: string
): boolean {
	if (!user || isUnscopedPath(pathname)) return false;
	if ((user.workspaces_available ?? 0) === 0 || user.workspace) return false;
	return cookies.get(WORKSPACE_TENANT_COOKIE) !== LEGACY_WORKSPACE;
}

const ORGANIZATION_TENANT_RE = /^\/organization\/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})(\/|$)/i;

/**
 * Q-P6-8: the organization screens keep their `/organization/{tenant}/…` routes, but open only in
 * the selected workspace. Returns where to send a request whose URL names another tenant (pages,
 * form actions and data endpoints alike), or null. Never switches the workspace itself.
 */
export function organizationRedirect(
	pathname: string,
	user: { workspace?: { tenant: { id: string } } | null } | null | undefined
): string | null {
	const match = ORGANIZATION_TENANT_RE.exec(pathname);
	if (!match || !user) return null;
	if (user.workspace?.tenant.id?.toLowerCase() === match[1].toLowerCase()) return null;
	return `/workspaces?next=${encodeURIComponent(pathname)}`;
}
