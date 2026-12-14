// Organization management: entities of the tenant (design §4; Phase 4 rules E1 – E5).
import {
	tenancyEntityCreateSchema,
	tenancyRenameSchema,
	tenancyStatusSchema
} from '$lib/utils/schemas';
import { apiAction, organizationApi } from '$lib/utils/tenancy';
import { m } from '$paraglide/messages';
import { superValidate } from 'sveltekit-superforms/server';
import { zod } from 'sveltekit-superforms/adapters';
import type { Actions, PageServerLoad } from './$types';

const organization = (event: any) => organizationApi(event.fetch, event.params);

export const load: PageServerLoad = async () => {
	return {
		title: m.tenancyEntities(),
		entityForm: await superValidate(zod(tenancyEntityCreateSchema), { id: 'entity' })
	};
};

export const actions: Actions = {
	createEntity: apiAction({
		schema: tenancyEntityCreateSchema,
		api: organization,
		request: (data, event) => ({
			path: 'entities/',
			method: 'POST',
			body: { tenant: event.params.tenant, name: data.name }
		}),
		success: () => m.tenancyEntityCreated()
	}),
	renameEntity: apiAction({
		schema: tenancyRenameSchema,
		api: organization,
		request: (data) => ({ path: `entities/${data.id}/`, method: 'PATCH', body: { name: data.name } }),
		success: () => m.tenancyEntityUpdated()
	}),
	entityStatus: apiAction({
		schema: tenancyStatusSchema,
		api: organization,
		request: (data) => ({
			path: `entities/${data.id}/status/`,
			method: 'POST',
			body: { status: data.status }
		}),
		success: () => m.tenancyStatusChanged()
	})
};
