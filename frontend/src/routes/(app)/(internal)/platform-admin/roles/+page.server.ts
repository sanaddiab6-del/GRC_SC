// Multi-tenancy Phase 5: roles and capabilities, read-only (design §3.4, §7.2).
import { apiMessage, platformApi } from '$lib/utils/tenancy';
import { m } from '$paraglide/messages';
import { error, type NumericRange } from '@sveltejs/kit';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ fetch }) => {
	const catalogue = await platformApi(fetch)('catalogue/');
	if (!catalogue.ok) error(catalogue.status as NumericRange<400, 599>, apiMessage(catalogue.data));
	return { title: m.tenancyRolesAndCapabilities(), catalogue: catalogue.data };
};
