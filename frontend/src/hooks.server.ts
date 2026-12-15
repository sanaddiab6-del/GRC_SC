import { BASE_API_URL, DEFAULT_LANGUAGE } from '$lib/utils/constants';
import { safeTranslate } from '$lib/utils/i18n';
import type { User } from '$lib/utils/types';
import { redirect, type Handle, type HandleFetch, type RequestEvent } from '@sveltejs/kit';
import { setFlash } from 'sveltekit-flash-message/server';

import { loadFeatureFlags } from '$lib/feature-flags';
import { paraglideMiddleware } from '$paraglide/server';
import {
	TENANT_HEADER as TENANT_HEADER_NAME,
	clearWorkspaceCookies,
	currentUserWorkspaceHeaders,
	dropRefusedSelection,
	hasTenantWorkspace,
	isUnscopedPath,
	organizationRedirect,
	workspaceHeaders
} from '$lib/utils/tenancy';

async function ensureCsrfToken(event: RequestEvent): Promise<string> {
	let csrfToken = event.cookies.get('csrftoken') || '';
	if (!csrfToken) {
		const response = await fetch(`${BASE_API_URL}/csrf/`, {
			credentials: 'include',
			headers: { 'content-type': 'application/json' }
		});
		const data = await response.json();
		csrfToken = data.csrfToken;
		event.cookies.set('csrftoken', csrfToken, {
			httpOnly: false,
			sameSite: 'lax',
			path: '/',
			secure: true
		});
	}
	return csrfToken;
}

function logoutUser(event: RequestEvent) {
	event.cookies.delete('token', {
		path: '/'
	});
	const allauthSessionToken = event.cookies.get('allauth_session_token');
	if (allauthSessionToken) {
		event.cookies.delete('allauth_session_token', { path: '/' });
	}
	clearWorkspaceCookies(event.cookies); // Q-P6-6
	redirect(302, `/login?next=${event.url.pathname}`);
}

async function validateUserSession(event: RequestEvent): Promise<User | null> {
	const token = event.cookies.get('token');
	if (!token) return null;

	const allauthSessionToken = event.cookies.get('allauth_session_token');
	if (!allauthSessionToken) logoutUser(event);

	// Phase 6 (design §3.3, §4.3, §4.8): the current user is answered for the selected workspace,
	// and a refused selection is dropped (the user stays logged in)
	const res = await fetch(`${BASE_API_URL}/iam/current-user/`, {
		credentials: 'include',
		headers: {
			'content-type': 'application/json',
			Authorization: `Token ${token}`,
			...currentUserWorkspaceHeaders(event)
		}
	});
	await dropRefusedSelection(event, res);

	if (!res.ok) logoutUser(event);

	return res.json();
}

export const handle: Handle = async ({ event, resolve }) =>
	paraglideMiddleware(event.request, async ({ request: localizedRequest, locale }) => {
		event.request = localizedRequest;

		event.locals.featureFlags = loadFeatureFlags();

		await ensureCsrfToken(event);

		if (event.locals.user)
			return await resolve(event, {
				transformPageChunk: ({ html }) => {
					const dir = ['ar', 'he', 'fa', 'ur'].includes(locale) ? 'rtl' : 'ltr';
					return html.replace('%lang%', locale).replace('%dir%', dir);
				}
			});

		const errorId = new URL(event.request.url).searchParams.get('error');
		if (errorId) {
			setFlash({ type: 'error', message: safeTranslate(errorId) }, event);
			redirect(302, '/login');
		}

		const user = await validateUserSession(event);
		if (user) {
			event.locals.user = user;
			const generalSettings = await fetch(`${BASE_API_URL}/settings/general/object/`, {
				credentials: 'include',
				headers: {
					'content-type': 'application/json',
					Authorization: `Token ${event.cookies.get('token')}`
				}
			});
			event.locals.settings = await generalSettings.json();

			const featureFlagSettings = await fetch(`${BASE_API_URL}/settings/feature-flags/`, {
				credentials: 'include',
				headers: {
					'content-type': 'application/json',
					Authorization: `Token ${event.cookies.get('token')}`
				}
			});
			try {
				event.locals.featureflags = await featureFlagSettings.json();
			} catch (e) {
				console.error('Error fetching feature flags', e);
				event.locals.featureflags = {};
			}
			// Phase 6 (Q-P6-8): organization screens of another tenant than the selected workspace
			const elsewhere = organizationRedirect(event.url.pathname, user);
			if (elsewhere) redirect(302, elsewhere);
		}

		return await resolve(event, {
			transformPageChunk: ({ html }) => {
				const dir = ['ar', 'he', 'fa', 'ur'].includes(locale) ? 'rtl' : 'ltr';
				return html.replace('%lang%', locale).replace('%dir%', dir);
			}
		});
	});

export const handleFetch: HandleFetch = async ({ request, fetch, event }) => {
	const unsafeMethods = new Set(['POST', 'PUT', 'PATCH', 'DELETE']);
	const currentLang = event.locals.user?.preferences?.lang || DEFAULT_LANGUAGE;
	if (request.url.startsWith(BASE_API_URL)) {
		request.headers.set('Content-Type', 'application/json');
		request.headers.set('Accept-Language', currentLang);

		const cookieHeader = event.request.headers.get('cookie');
		if (cookieHeader) request.headers.set('cookie', cookieHeader);

		const token =
			event.cookies.get('token') ||
			event.cookies.get('access_token') ||
			event.cookies.get('auth_token') ||
			event.cookies.get('knox_token');

		const csrfToken = event.cookies.get('csrftoken');

		if (token) {
			request.headers.set('Authorization', `Token ${token}`);
		}

		// Phase 6 (design §4.3): the selected workspace goes with every backend call, except on the
		// unscoped pages and when the caller already chose the tenant (organization screens)
		if (!isUnscopedPath(event.url.pathname) && !request.headers.has(TENANT_HEADER_NAME)) {
			for (const [name, value] of Object.entries(workspaceHeaders(event.cookies))) {
				request.headers.set(name, value);
			}
		}

		// Inject focus folder ID header from cookie; not inside a tenant workspace (Q-P6-7)
		const focusFolderId = event.cookies.get('focus_folder_id');
		const focusModeEnabled = event.locals.featureflags?.focus_mode ?? false;
		if (focusFolderId && focusModeEnabled && !hasTenantWorkspace(event.cookies)) {
			request.headers.set('X-Focus-Folder-Id', focusFolderId);
		}
		if (unsafeMethods.has(request.method) && csrfToken) {
			request.headers.append('X-CSRFToken', csrfToken);
			request.headers.append('Cookie', `csrftoken=${csrfToken}`);
		}
	}

	if (request.url.startsWith(`${BASE_API_URL}/_allauth/app`)) {
		const allauthSessionToken = event.cookies.get('allauth_session_token');
		if (allauthSessionToken) {
			request.headers.append('X-Session-Token', allauthSessionToken);
		}
		const response = await fetch(request);
		const clonedResponse = response.clone();

		// Session is invalid
		if (clonedResponse.status === 410) logoutUser(event);

		// Skip 401 interception for auth endpoints (/auth/login, /auth/2fa/authenticate, etc.)
		// because 401 is an expected response during login/MFA flows (e.g. "MFA required").
		// Only intercept 401 on account management endpoints (/account/...).
		const isAuthEndpoint = request.url.includes('/_allauth/app/v1/auth/');

		if (clonedResponse.status === 401 && request.method !== 'DELETE' && !isAuthEndpoint) {
			try {
				const data = await clonedResponse.json();
				const reauthenticationFlows = ['reauthenticate', 'mfa_reauthenticate'];

				if (!data.meta?.is_authenticated) {
					// Allauth session has fully expired — force logout
					logoutUser(event);
				} else if (
					// User is authenticated, but needs to reauthenticate to perform a sensitive action
					data.data?.flows?.some((flow: Record<string, any>) =>
						reauthenticationFlows.includes(flow.id)
					)
				) {
					setFlash(
						{ type: 'warning', message: safeTranslate('reauthenticateForSensitiveAction') },
						event
					);
					// NOTE: This is a temporary solution to force the user to reauthenticate
					// We have to properly implement allauth's reauthentication flow
					// https://docs.allauth.org/en/latest/headless/openapi-specification/#tag/Authentication:-Account/paths/~1_allauth~1%7Bclient%7D~1v1~1auth~1reauthenticate/post
					logoutUser(event);
				}
			} catch {
				// Malformed response — force logout to be safe
				logoutUser(event);
			}
		}

		return response;
	}

	return fetch(request);
};
