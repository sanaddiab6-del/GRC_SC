/**
 * Test helpers for the Phase 5 server modules (P5-T6): a request event with a mocked API, and the
 * calls the module made. Used by tests only.
 */
import { vi } from 'vitest';

import { BASE_API_URL } from '$lib/utils/constants';

export const API = `${BASE_API_URL}/tenancy/`;

export function apiResponse(status: number, body?: unknown) {
	return new Response(body === undefined ? null : JSON.stringify(body), {
		status,
		headers: { 'Content-Type': 'application/json' }
	});
}

/** A fetch answering every call with `status` (and `body`), or with the given responses in turn. */
export function mockFetch(status = 200, body: unknown = { id: 'x', results: [] }, sequence?: Response[]) {
	const fetch = vi.fn();
	if (sequence) for (const response of sequence) fetch.mockResolvedValueOnce(response);
	fetch.mockImplementation(async () => apiResponse(status, status === 204 ? undefined : body));
	return fetch;
}

export function formBody(data: Record<string, unknown>): string {
	const body = new URLSearchParams();
	for (const [key, value] of Object.entries(data)) {
		if (Array.isArray(value)) value.forEach((item) => body.append(key, String(item)));
		else if (value !== undefined && value !== null) body.append(key, String(value));
	}
	return body.toString();
}

export function requestEvent(options: {
	fetch: any;
	params?: Record<string, string>;
	form?: Record<string, unknown>;
	url?: string;
	parent?: () => Promise<any>;
}): any {
	const url = options.url ?? 'http://localhost/page';
	return {
		fetch: options.fetch,
		params: options.params ?? {},
		url: new URL(url),
		locals: { user: { id: 'user-1' } },
		cookies: { get: () => undefined, set: () => {}, delete: () => {} },
		request: new Request(url, {
			method: 'POST',
			headers: { 'content-type': 'application/x-www-form-urlencoded' },
			body: formBody(options.form ?? {})
		}),
		parent: options.parent ?? (async () => ({}))
	};
}

export interface Call {
	url: string;
	method: string;
	body: unknown;
	headers: Record<string, string>;
}

export function calls(fetch: any): Call[] {
	return fetch.mock.calls.map(([url, init]: [string, RequestInit]) => ({
		url: String(url),
		method: init?.method ?? 'GET',
		body: init?.body ? JSON.parse(String(init.body)) : undefined,
		headers: (init?.headers ?? {}) as Record<string, string>
	}));
}
