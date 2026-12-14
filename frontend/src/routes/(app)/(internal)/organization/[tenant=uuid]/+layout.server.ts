// Multi-tenancy Phase 5, organization management of one tenant (design §4, §4.1, Q-P5-1): the
// selected tenant is the tenant of the URL, sent as X-Tenant-Id; the API validates it on every
// call (active membership in an active tenant, otherwise 403), and that answer is shown.
import { apiMessage, listAll, organizationApi } from '$lib/utils/tenancy';
import { error, type NumericRange } from '@sveltejs/kit';
import type { LayoutServerLoad } from './$types';

export const load: LayoutServerLoad = async ({ fetch, params }) => {
	const api = organizationApi(fetch, params);
	const tenant = await api(`tenants/${params.tenant}/`);
	if (!tenant.ok) error(tenant.status as NumericRange<400, 599>, apiMessage(tenant.data));
	const entities = await listAll(api, 'entities/');
	return {
		tenant: tenant.data,
		entities: entities.data.filter((e: any) => e.tenant === params.tenant)
	};
};
