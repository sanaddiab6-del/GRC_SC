// Organization management: units and sub-units of an entity (design §4; Phase 4 design §4).
import { tenancyIdSchema, unitCreateSchema, unitUpdateSchema } from '$lib/utils/schemas';
import { apiAction, listAll, organizationApi } from '$lib/utils/tenancy';
import { m } from '$paraglide/messages';
import { superValidate } from 'sveltekit-superforms/server';
import { zod } from 'sveltekit-superforms/adapters';
import type { Actions, PageServerLoad } from './$types';

const organization = (event: any) => organizationApi(event.fetch, event.params);

export const load: PageServerLoad = async (event) => {
	const { entities } = await event.parent();
	const entity = event.url.searchParams.get('entity') ?? entities[0]?.id ?? '';
	const units = entity
		? await listAll(organization(event), 'units/', { entity })
		: { ok: true, status: 200, data: [] };
	return {
		title: m.tenancyUnits(),
		entity,
		units: units.data,
		unitForm: await superValidate({ entity, name: '', parent: '' }, zod(unitCreateSchema), {
			id: 'unit',
			errors: false
		})
	};
};

export const actions: Actions = {
	createUnit: apiAction({
		schema: unitCreateSchema,
		api: organization,
		request: (data) => ({
			path: 'units/',
			method: 'POST',
			body: { entity: data.entity, name: data.name, parent: data.parent || null }
		}),
		success: () => m.tenancyUnitCreated()
	}),
	updateUnit: apiAction({
		schema: unitUpdateSchema,
		api: organization,
		request: (data) => ({
			path: `units/${data.id}/`,
			method: 'PATCH',
			body: { name: data.name, parent: data.parent || null }
		}),
		success: () => m.tenancyUnitUpdated()
	}),
	deleteUnit: apiAction({
		schema: tenancyIdSchema,
		api: organization,
		request: (data) => ({ path: `units/${data.id}/`, method: 'DELETE' }),
		success: () => m.tenancyUnitDeleted()
	})
};
