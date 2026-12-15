// Multi-tenancy Phase 6 (design §4.4): the switcher's list, read when it is opened. An unscoped
// path (§4.3), so no workspace is sent and the API returns all of the caller's workspaces (with a
// workspace selected it would return only that one, design §13). The answer is passed on as is.
import { platformApi, type WorkspaceRow } from '$lib/utils/tenancy';
import { json } from '@sveltejs/kit';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = async ({ fetch }) => {
	const result = await platformApi(fetch)<WorkspaceRow[]>('workspaces/');
	return json(result.data, { status: result.status });
};
