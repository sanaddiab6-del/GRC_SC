// Multi-tenancy Phase 5, platform administration: tenants (design §3.1). Creating a tenant is ONE
// call to `provision/` (atomic in the service, spec §3).
import { tenantProvisionSchema } from '$lib/utils/schemas';
import { apiAction, listAll, platformApi } from '$lib/utils/tenancy';
import { m } from '$paraglide/messages';
import { superValidate } from 'sveltekit-superforms/server';
import { zod } from 'sveltekit-superforms/adapters';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ fetch }) => {
	const api = platformApi(fetch);
	const [catalogue, users] = await Promise.all([
		api('catalogue/'),
		listAll(api, 'users/', {}, 'core')
	]);
	return {
		title: m.tenancyTenants(),
		catalogue: catalogue.ok ? catalogue.data : { modules: [], roles: [] },
		users: users.data.map((u: any) => ({ value: u.id, label: u.email })),
		provisionForm: await superValidate(zod(tenantProvisionSchema), { id: 'provision' })
	};
};

export const actions: Actions = {
	provision: apiAction({
		schema: tenantProvisionSchema,
		api: (event) => platformApi(event.fetch),
		request: (data) => ({ path: 'tenants/provision/', method: 'POST', body: data }),
		success: () => m.tenancyTenantCreated()
	})
};
