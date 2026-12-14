// Multi-tenancy Phase 5, organization management (design §4): the tenants of the caller's own
// memberships (GET /api/tenancy/tenants/ returns only those, B7). No tenant is sent here.
import { listAll, platformApi } from '$lib/utils/tenancy';
import { m } from '$paraglide/messages';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ fetch }) => {
	const tenants = await listAll(platformApi(fetch), 'tenants/');
	return { title: m.organizationManagement(), tenants: tenants.data };
};
