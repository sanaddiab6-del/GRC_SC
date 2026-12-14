// Organization management: user positions and assignments (design §4, Q-P5-5). The members
// offered are those whose scope covers the entity (`memberships/?entity=`, Phase 4 P4-T5); the
// service checks it again.
import { assignmentCreateSchema, tenancyIdSchema } from '$lib/utils/schemas';
import { apiAction, listAll, organizationApi } from '$lib/utils/tenancy';
import { m } from '$paraglide/messages';
import { superValidate } from 'sveltekit-superforms/server';
import { zod } from 'sveltekit-superforms/adapters';
import type { Actions, PageServerLoad } from './$types';

const organization = (event: any) => organizationApi(event.fetch, event.params);

export const load: PageServerLoad = async (event) => {
	const { entities } = await event.parent();
	const api = organization(event);
	const entity = event.url.searchParams.get('entity') ?? entities[0]?.id ?? '';
	const unit = event.url.searchParams.get('unit') ?? '';
	const empty = { ok: true, status: 200, data: [] as any[] };
	const [units, positions, members, users] = entity
		? await Promise.all([
				listAll(api, 'units/', { entity }),
				listAll(api, 'positions/', { entity }),
				listAll(api, 'memberships/', { entity }),
				listAll(api, 'users/', {}, 'core')
			])
		: [empty, empty, empty, empty];
	const emails = new Map(users.data.map((u: any) => [u.id, u.email]));
	return {
		title: m.tenancyAssignments(),
		entity,
		unit,
		units: units.data,
		positions: positions.data.map((p: any) => ({ value: p.id, label: p.name })),
		members: members.data.map((ms: any) => ({
			value: ms.id,
			label: emails.get(ms.user) ?? ms.user
		})),
		assignmentForm: await superValidate(
			{ membership: '', position: '', unit },
			zod(assignmentCreateSchema),
			{ id: 'assignment', errors: false }
		)
	};
};

export const actions: Actions = {
	createAssignment: apiAction({
		schema: assignmentCreateSchema,
		api: organization,
		request: (data) => ({ path: 'position-assignments/', method: 'POST', body: data }),
		success: () => m.tenancyAssignmentCreated()
	}),
	deleteAssignment: apiAction({
		schema: tenancyIdSchema,
		api: organization,
		request: (data) => ({ path: `position-assignments/${data.id}/`, method: 'DELETE' }),
		success: () => m.tenancyAssignmentDeleted()
	})
};
