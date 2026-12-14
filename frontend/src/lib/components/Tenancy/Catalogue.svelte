<script lang="ts">
	// The membership roles with the permissions each grants (grouped by model) and the module
	// registry, as returned by GET /api/tenancy/catalogue/ (design §3.4, §3.5). Read-only.
	import { m } from '$paraglide/messages';

	let { catalogue }: { catalogue: any } = $props();
</script>

<div class="flex flex-col gap-4">
	<div class="card bg-white p-4 shadow-sm space-y-3">
		<h1 class="text-xl font-bold">{m.tenancyRolesAndCapabilities()}</h1>
		<p class="text-sm text-surface-600">{m.tenancyRolesHelp()}</p>
		{#each catalogue.roles ?? [] as role}
			<details class="border border-surface-200 rounded-base p-2" data-testid="role-{role.name}">
				<summary class="cursor-pointer font-semibold">
					{role.display_name}
					<span class="text-xs text-surface-500">({Object.values(role.permissions).flat().length})</span>
				</summary>
				<table class="table text-sm mt-2">
					<tbody>
						{#each Object.entries(role.permissions) as [model, codenames]}
							<tr>
								<td class="font-mono whitespace-nowrap align-top">{model}</td>
								<td class="font-mono">{(codenames as string[]).join(', ')}</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</details>
		{/each}
	</div>
	<div class="card bg-white p-4 shadow-sm space-y-3">
		<h2 class="text-lg font-semibold">{m.tenancyModules()}</h2>
		<ul class="list-disc ps-6 text-sm">
			{#each catalogue.modules ?? [] as module}
				<li data-testid="module-{module.key}"><span class="font-mono">{module.key}</span> — {module.label}</li>
			{/each}
		</ul>
	</div>
</div>
