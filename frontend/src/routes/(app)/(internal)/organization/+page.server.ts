// Multi-tenancy Phase 6 (design §5, Q-P6-8): organization management opens in the selected
// workspace; without one, the user chooses a workspace first. (Phase 5 listed the member's
// tenants here; switching is now the workspace switcher's job.)
import { redirect } from '@sveltejs/kit';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ locals }) => {
	const tenant = locals.user?.workspace?.tenant.id;
	redirect(302, tenant ? `/organization/${tenant}/` : '/workspaces?next=%2Forganization');
};
