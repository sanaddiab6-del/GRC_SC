// Organization management: the tenant's audit history (design §4, §7.1, Q-P5-6: tenant-wide
// Tenant Administrators; the API decides).
import { listAll, organizationApi } from '$lib/utils/tenancy';
import { m } from '$paraglide/messages';
import type { PageServerLoad } from './$types';

const AUDIT_FILTERS = ['timestamp_after', 'timestamp_before', 'actor', 'object_type'];

export const load: PageServerLoad = async ({ fetch, params, url }) => {
	const users = await listAll(organizationApi(fetch, params), 'users/', {}, 'core');
	return {
		title: m.tenancyAuditHistory(),
		filters: Object.fromEntries(AUDIT_FILTERS.map((k) => [k, url.searchParams.get(k) ?? ''])),
		actors: users.data.map((u: any) => ({ value: u.id, label: u.email }))
	};
};
