// Organization management: positions of an entity (design §4; Phase 4 design §5.1). A position
// grants nothing (Phase 4 §5.3).
import { positionCreateSchema, positionUpdateSchema, tenancyIdSchema } from '$lib/utils/schemas';
import { apiAction, organizationApi } from '$lib/utils/tenancy';
import { m } from '$paraglide/messages';
import { superValidate } from 'sveltekit-superforms/server';
import { zod } from 'sveltekit-superforms/adapters';
import type { Actions, PageServerLoad } from './$types';

const organization = (event: any) => organizationApi(event.fetch, event.params);

export const load: PageServerLoad = async (event) => {
	const { entities } = await event.parent();
	const entity = event.url.searchParams.get('entity') ?? entities[0]?.id ?? '';
	return {
		title: m.tenancyPositions(),
		entity,
		positionForm: await superValidate(
			{ entity, name: '', description: '' },
			zod(positionCreateSchema),
			{ id: 'position', errors: false }
		)
	};
};

export const actions: Actions = {
	createPosition: apiAction({
		schema: positionCreateSchema,
		api: organization,
		request: (data) => ({ path: 'positions/', method: 'POST', body: data }),
		success: () => m.tenancyPositionCreated()
	}),
	updatePosition: apiAction({
		schema: positionUpdateSchema,
		api: organization,
		request: ({ id, ...data }) => ({ path: `positions/${id}/`, method: 'PATCH', body: data }),
		success: () => m.tenancyPositionUpdated()
	}),
	deletePosition: apiAction({
		schema: tenancyIdSchema,
		api: organization,
		request: (data) => ({ path: `positions/${data.id}/`, method: 'DELETE' }),
		success: () => m.tenancyPositionDeleted()
	})
};
