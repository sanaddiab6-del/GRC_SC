// Multi-tenancy Phase 5: the rows of the organization tables (read-only). The selected tenant is
// the tenant of the URL (Q-P5-1), validated by the API on every call.
import { organizationApi } from '$lib/utils/tenancy';
import { isListKind, listResponse, listRows } from '$lib/utils/tenancyLists';
import { error } from '@sveltejs/kit';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = async ({ fetch, params, url }) => {
	if (!isListKind(params.kind)) error(404, 'Not found');
	return listResponse(await listRows(organizationApi(fetch, params), params.kind, url.searchParams));
};
