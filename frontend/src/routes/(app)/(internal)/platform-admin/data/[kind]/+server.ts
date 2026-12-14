// Multi-tenancy Phase 5: the rows of the platform administration tables (read-only). No tenant
// is sent (design §4.1); the API decides every row.
import { platformApi } from '$lib/utils/tenancy';
import { isListKind, listResponse, listRows } from '$lib/utils/tenancyLists';
import { error } from '@sveltejs/kit';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = async ({ fetch, params, url }) => {
	if (!isListKind(params.kind)) error(404, 'Not found');
	return listResponse(await listRows(platformApi(fetch), params.kind, url.searchParams));
};
