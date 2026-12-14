// Multi-tenancy Phase 5, platform administration: one tenant (design §3.1, §3.2, §3.5): name and
// modules, status and its entities. Every action is one API call.
import {
	tenancyEntityCreateSchema,
	tenancyRenameSchema,
	tenancyStatusSchema,
	tenantUpdateSchema
} from '$lib/utils/schemas';
import { apiAction, apiMessage, listAll, platformApi } from '$lib/utils/tenancy';
import { m } from '$paraglide/messages';
import { error, type NumericRange } from '@sveltejs/kit';
import { superValidate } from 'sveltekit-superforms/server';
import { zod } from 'sveltekit-superforms/adapters';
import type { Actions, PageServerLoad } from './$types';

const platform = (event: { fetch: typeof fetch }) => platformApi(event.fetch);

export const load: PageServerLoad = async ({ fetch, params }) => {
	const api = platformApi(fetch);
	const tenant = await api(`tenants/${params.id}/`);
	if (!tenant.ok) error(tenant.status as NumericRange<400, 599>, apiMessage(tenant.data));
	const [catalogue, entities] = await Promise.all([api('catalogue/'), listAll(api, 'entities/')]);
	return {
		title: tenant.data.name,
		tenant: tenant.data,
		catalogue: catalogue.ok ? catalogue.data : { modules: [], roles: [] },
		entities: entities.data.filter((e: any) => e.tenant === params.id),
		updateForm: await superValidate(
			{ name: tenant.data.name, modules: tenant.data.modules },
			zod(tenantUpdateSchema),
			{ id: 'update', errors: false }
		),
		entityForm: await superValidate(zod(tenancyEntityCreateSchema), { id: 'entity' })
	};
};

export const actions: Actions = {
	update: apiAction({
		schema: tenantUpdateSchema,
		api: platform,
		request: (data, event) => ({ path: `tenants/${event.params.id}/`, method: 'PATCH', body: data }),
		success: () => m.tenancyTenantUpdated()
	}),
	status: apiAction({
		schema: tenancyStatusSchema,
		api: platform,
		request: (data) => ({
			path: `tenants/${data.id}/status/`,
			method: 'POST',
			body: { status: data.status }
		}),
		success: () => m.tenancyStatusChanged()
	}),
	createEntity: apiAction({
		schema: tenancyEntityCreateSchema,
		api: platform,
		request: (data, event) => ({
			path: 'entities/',
			method: 'POST',
			body: { tenant: event.params.id, name: data.name }
		}),
		success: () => m.tenancyEntityCreated()
	}),
	renameEntity: apiAction({
		schema: tenancyRenameSchema,
		api: platform,
		request: (data) => ({ path: `entities/${data.id}/`, method: 'PATCH', body: { name: data.name } }),
		success: () => m.tenancyEntityUpdated()
	}),
	entityStatus: apiAction({
		schema: tenancyStatusSchema,
		api: platform,
		request: (data) => ({
			path: `entities/${data.id}/status/`,
			method: 'POST',
			body: { status: data.status }
		}),
		success: () => m.tenancyStatusChanged()
	})
};
