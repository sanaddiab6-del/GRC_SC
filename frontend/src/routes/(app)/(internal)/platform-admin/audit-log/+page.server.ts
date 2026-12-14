// Multi-tenancy Phase 5: administrative audit history of the platform (design §3.6, §7.1). The
// rows come from the section's read endpoint; this load only gives the filter choices.
import { listAll, platformApi } from '$lib/utils/tenancy';
import { m } from '$paraglide/messages';
import type { PageServerLoad } from './$types';

const AUDIT_FILTERS = ['timestamp_after', 'timestamp_before', 'actor', 'object_type', 'tenant'];

export const load: PageServerLoad = async ({ fetch, url }) => {
	const api = platformApi(fetch);
	const [users, tenants] = await Promise.all([listAll(api, 'users/', {}, 'core'), listAll(api, 'tenants/')]);
	return {
		title: m.tenancyAuditHistory(),
		filters: Object.fromEntries(AUDIT_FILTERS.map((k) => [k, url.searchParams.get(k) ?? ''])),
		actors: users.data.map((u: any) => ({ value: u.id, label: u.email })),
		tenants: tenants.data.map((t: any) => ({ value: t.id, label: t.name }))
	};
};
