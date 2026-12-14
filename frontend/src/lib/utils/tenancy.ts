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
import { safeTranslate } from '$lib/utils/i18n';
import { fail, type RequestEvent } from '@sveltejs/kit';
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
