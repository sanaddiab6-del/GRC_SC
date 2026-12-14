<script lang="ts">
	import { m } from '$paraglide/messages';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();
</script>

<div class="card bg-white p-4 shadow-sm space-y-3">
	<h1 class="text-xl font-bold">{m.organizationManagement()}</h1>
	{#if data.tenants.length === 0}
		<p class="text-sm text-surface-600">{m.tenancyNoTenant()}</p>
	{:else}
		<ul class="flex flex-col gap-2">
			{#each data.tenants as tenant}
				<li>
					<a
						class="btn preset-tonal"
						href="/organization/{tenant.id}/entities"
						data-testid="organization-tenant">{tenant.name}</a
					>
				</li>
			{/each}
		</ul>
	{/if}
</div>
