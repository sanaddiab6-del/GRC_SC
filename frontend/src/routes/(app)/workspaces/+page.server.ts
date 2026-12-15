// Multi-tenancy Phase 6, workspace selection after authentication (design §4.2, Q-P6-2, Q-P6-3).
// The list is the API's answer as it is; opening a workspace asks the backend first and stores
// the selection only when the backend accepts it. This page never sends a stored workspace
// (it is an unscoped page, §4.3), so it works when the stored one was revoked.
import { BASE_API_URL } from '$lib/utils/constants';
import { safeTranslate } from '$lib/utils/i18n';
import {
	apiMessage,
	ENTITY_HEADER,
	LEGACY_WORKSPACE,
	platformApi,
	workspaceNext as safeNext,
	type WorkspaceRow,
	setWorkspaceCookies,
	TENANT_HEADER,
	WORKSPACE_COOKIE_OPTIONS,
	WORKSPACE_ENTITY_COOKIE,
	WORKSPACE_TENANT_COOKIE
} from '$lib/utils/tenancy';
import { m } from '$paraglide/messages';
import { fail, type Actions } from '@sveltejs/kit';
import { setFlash } from 'sveltekit-flash-message/server';
import type { PageServerLoad } from './$types';

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const UNAVAILABLE = 'workspaceNoLongerAvailable';
/** The refusal message (§4.8), as dropRefusedSelection sets it. */
const unavailableMessage = () => safeTranslate(UNAVAILABLE);

export const load: PageServerLoad = async ({ fetch, locals, url, cookies, parent }) => {
	const { flash } = await parent();
	const result = await platformApi(fetch)<WorkspaceRow[]>('workspaces/');
	const workspaces = result.ok && Array.isArray(result.data) ? result.data : [];
	// Q-P6-3: "Existing domains" only for users who reach legacy domains (this page's current-user
	// answer is the one without a workspace, so its domains are the legacy ones only)
	const legacy = (locals.user?.accessible_domains?.length ?? 0) > 0;
	const autoOpen = workspaces.length === 1 && !legacy ? workspaces[0].id : null;
	return {
		title: m.workspacesTitle(),
		workspaces,
		legacy,
		next: safeNext(url.searchParams.get('next')),
		// display only (the button label of the stored workspace); the backend decides on every call
		currentId: cookies.get(WORKSPACE_TENANT_COOKIE) ?? null,
		// Q-P6-2: exactly one choice is opened directly (through the same action as a click)
		autoOpen,
		// decision of 2026-12-15 (finding 2): a user sent here because the stored workspace was
		// refused, with one workspace left, gets it opened at once (Q-P6-2) and keeps the message
		notice: autoOpen && flash?.message === unavailableMessage() ? UNAVAILABLE : null,
		apiError: result.ok ? null : apiMessage(result.data) || `HTTP ${result.status}`
	};
};

export const actions: Actions = {
	open: async (event) => {
		const data = await event.request.formData();
		const tenant = String(data.get('tenant') ?? '');
		const entity = String(data.get('entity') ?? '');
		const next = safeNext(String(data.get('next') ?? ''));
		if (tenant === LEGACY_WORKSPACE) {
			event.cookies.set(WORKSPACE_TENANT_COOKIE, LEGACY_WORKSPACE, WORKSPACE_COOKIE_OPTIONS);
			event.cookies.delete(WORKSPACE_ENTITY_COOKIE, { path: '/' });
			return { switched: true, location: next };
		}
		if (!UUID_RE.test(tenant) || (entity && !UUID_RE.test(entity))) {
			return fail(400, { error: m.workspaceInvalidSelection() });
		}
		// the backend decides: the same validation as on every later call
		const headers: Record<string, string> = { [TENANT_HEADER]: tenant };
		if (entity) headers[ENTITY_HEADER] = entity;
		const response = await event.fetch(`${BASE_API_URL}/iam/current-user/`, { headers });
		if (!response.ok) {
			const body = await response.json().catch(() => null);
			return fail(response.status, { error: apiMessage(body) || `HTTP ${response.status}` });
		}
		setWorkspaceCookies(event.cookies, tenant, entity || null);
		// shown again on the page that opens (the selection page is left at once, finding 2)
		if (data.get('notice') === UNAVAILABLE) {
			setFlash({ type: 'warning', message: unavailableMessage() }, event);
		}
		return { switched: true, location: next };
	}
};
