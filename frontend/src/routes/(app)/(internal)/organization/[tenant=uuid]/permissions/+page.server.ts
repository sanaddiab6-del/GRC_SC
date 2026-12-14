// Organization management: entity-specific permissions (design §4, Q-P5-4): per entity, the members
// whose scope covers it, with their roles and module capabilities; add or remove the entity from a
// member's scope, change roles. One membership per user and tenant: a member has the same roles in
// every entity of their scope. Membership permissions are on the tenant folder (Tenant
// Administrator); the API decides.
import { membershipScopeSchema, membershipUpdateSchema } from '$lib/utils/schemas';
import { apiAction, listAll, organizationApi, type TenancyApi } from '$lib/utils/tenancy';
import { m } from '$paraglide/messages';
import type { RequestEvent } from '@sveltejs/kit';
import type { Actions, PageServerLoad } from './$types';

const organization = (event: any) => organizationApi(event.fetch, event.params);

export const load: PageServerLoad = async (event) => {
	const { entities } = await event.parent();
	const api = organization(event);
	const entity = event.url.searchParams.get('entity') ?? entities[0]?.id ?? '';
	const [catalogue, memberships, covering, users] = await Promise.all([
		api('catalogue/'),
		listAll(api, 'memberships/'),
		entity ? listAll(api, 'memberships/', { entity }) : Promise.resolve({ data: [] as any[] }),
		listAll(api, 'users/', {}, 'core')
	]);
	const emails = new Map(users.data.map((u: any) => [u.id, u.email]));
	const coveringIds = new Set(covering.data.map((ms: any) => ms.id));
	return {
		title: m.tenancyEntityPermissions(),
		entity,
		catalogue: catalogue.ok ? catalogue.data : { modules: [], roles: [] },
		others: memberships.data
			.filter((ms: any) => ms.tenant === event.params.tenant && !coveringIds.has(ms.id))
			.map((ms: any) => ({ id: ms.id, email: emails.get(ms.user) ?? ms.user }))
	};
};

async function current(api: TenancyApi, id: string) {
	return api(`memberships/${id}/`);
}

export const actions: Actions = {
	updateMembership: apiAction({
		schema: membershipUpdateSchema,
		api: organization,
		request: ({ id, ...data }) => ({ path: `memberships/${id}/`, method: 'PATCH', body: data }),
		success: () => m.tenancyMembershipUpdated()
	}),
	addToScope: apiAction({
		schema: membershipScopeSchema,
		api: organization,
		request: async ({ id, entity }, _event, api) => {
			const membership = await current(api, id);
			if (!membership.ok) return { refused: membership };
			const entities = Array.from(new Set([...(membership.data.entities ?? []), entity]));
			const body = membership.data.all_entities ? {} : { entities };
			return { path: `memberships/${id}/`, method: 'PATCH', body };
		},
		success: () => m.tenancyMembershipUpdated()
	}),
	removeFromScope: apiAction({
		schema: membershipScopeSchema,
		api: organization,
		request: async ({ id, entity }, event: RequestEvent, api) => {
			const membership = await current(api, id);
			if (!membership.ok) return { refused: membership };
			let scope: string[] = membership.data.entities ?? [];
			if (membership.data.all_entities) {
				// the whole tenant minus this entity: the tenant's entities as the API returns them
				const all = await api('entities/', { query: { limit: '1000' } });
				if (!all.ok) return { refused: all };
				scope = (all.data?.results ?? []).filter((e: any) => e.tenant === event.params.tenant).map((e: any) => e.id);
			}
			return {
				path: `memberships/${id}/`,
				method: 'PATCH',
				body: { all_entities: false, entities: scope.filter((e) => e !== entity) }
			};
		},
		success: () => m.tenancyMembershipUpdated()
	})
};
