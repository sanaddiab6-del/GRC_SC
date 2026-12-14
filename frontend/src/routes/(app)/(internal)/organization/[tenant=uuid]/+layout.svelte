<script lang="ts">
	import { page } from '$app/state';
	import { m } from '$paraglide/messages';
	import type { LayoutData } from './$types';

	let { data, children }: { data: LayoutData; children: any } = $props();

	const tabs = $derived([
		{ href: 'entities', label: m.tenancyEntities() },
		{ href: 'units', label: m.tenancyUnits() },
		{ href: 'positions', label: m.tenancyPositions() },
		{ href: 'assignments', label: m.tenancyAssignments() },
		{ href: 'permissions', label: m.tenancyEntityPermissions() },
		{ href: 'audit-log', label: m.tenancyAuditHistory() }
	]);
</script>

<div class="flex flex-col gap-4">
	<div class="card bg-white p-4 shadow-sm space-y-2">
		<h1 class="text-xl font-bold" data-testid="organization-tenant-name">{data.tenant.name}</h1>
		<nav class="flex flex-wrap gap-2">
			{#each tabs as tab}
				<a
					class="btn btn-sm {page.url.pathname.endsWith('/' + tab.href)
						? 'preset-filled-primary-500'
						: 'preset-tonal'}"
					href="/organization/{data.tenant.id}/{tab.href}"
					data-testid="organization-tab-{tab.href}">{tab.label}</a
				>
			{/each}
		</nav>
	</div>
	{@render children()}
</div>
