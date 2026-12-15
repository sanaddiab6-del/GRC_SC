<script lang="ts">
	// Multi-tenancy Phase 6 (design §4.4-§4.6): shows the current workspace and entity on every
	// page, and switches. Every choice is a POST to the `/workspaces` action, which asks the backend
	// first; after an accepted choice the browser state is cleared and the home page is loaded
	// fully (Q-P6-9). Nothing here decides access: the list is the API's answer.
	import { enhance } from '$app/forms';
	import { page } from '$app/stores';
	import { completeWorkspaceSwitch } from '$lib/utils/workspace';
	import { m } from '$paraglide/messages';

	interface Row {
		id: string;
		identifier: string;
		name: string;
		entities: { id: string; name: string }[];
	}

	const user = $derived($page.data?.user);
	const workspace = $derived(user?.workspace ?? null);
	const legacy = $derived(Boolean($page.data?.workspaceLegacy));
	const visible = $derived(Boolean(workspace) || (user?.workspaces_available ?? 0) > 0);

	let open = $state(false);
	let rows: Row[] | null = $state(null);
	let error = $state('');
	let busy = $state(false);

	async function toggle() {
		open = !open;
		if (open && rows === null) {
			const response = await fetch('/workspaces/list');
			const body = await response.json().catch(() => null);
			if (response.ok && Array.isArray(body)) rows = body;
			else error = body?.detail ?? `HTTP ${response.status}`;
		}
	}

	const current = $derived(rows?.find((r) => r.id === workspace?.tenant.id) ?? null);

	const submit = () => {
		busy = true;
		return async ({ result }: any) => {
			if (result.type === 'success' && result.data?.switched) {
				completeWorkspaceSwitch(result.data.location);
				return;
			}
			busy = false;
			error = result.data?.error ?? `HTTP ${result.status ?? ''}`;
		};
	};
</script>

{#if visible}
	<div class="px-3 pb-2 text-sm" data-testid="workspace-switcher">
		<button
			type="button"
			class="w-full text-start rounded-base border border-surface-200 bg-white px-2 py-1 hover:bg-surface-50"
			onclick={toggle}
			aria-expanded={open}
			data-testid="workspace-current"
		>
			<span class="block text-xs text-surface-600">{m.workspaceSwitcherLabel()}</span>
			<span class="block font-semibold truncate" data-testid="workspace-current-name">
				{workspace ? workspace.tenant.name : legacy ? m.workspaceExistingDomains() : m.workspaceNone()}
			</span>
			{#if workspace}
				<span class="block text-xs truncate" data-testid="workspace-current-entity">
					{workspace.entity ? workspace.entity.name : m.workspaceAllEntities()}
				</span>
			{/if}
		</button>

		{#if open}
			<div class="mt-1 rounded-base border border-surface-200 bg-white p-2 space-y-2" data-testid="workspace-menu">
				{#if error}
					<p class="text-xs text-error-600" data-testid="workspace-switch-error">{error}</p>
				{/if}
				{#if rows === null && !error}
					<p class="text-xs text-surface-600">…</p>
				{/if}
				{#if workspace && current && current.entities.length > 1}
					<div>
						<p class="text-xs text-surface-600">{m.workspaceEntitySelect()}</p>
						<form method="POST" action="/workspaces?/open" use:enhance={submit}>
							<input type="hidden" name="tenant" value={workspace.tenant.id} />
							<input type="hidden" name="next" value="/" />
							<button class="w-full text-start px-1 py-0.5 rounded hover:bg-surface-100"
								class:font-semibold={!workspace.entity} disabled={busy}
								data-testid="workspace-entity-all">{m.workspaceAllEntities()}</button>
						</form>
						{#each current.entities as entity (entity.id)}
							<form method="POST" action="/workspaces?/open" use:enhance={submit}>
								<input type="hidden" name="tenant" value={workspace.tenant.id} />
								<input type="hidden" name="entity" value={entity.id} />
								<input type="hidden" name="next" value="/" />
								<button class="w-full text-start px-1 py-0.5 rounded hover:bg-surface-100"
									class:font-semibold={workspace.entity?.id === entity.id} disabled={busy}
									data-testid="workspace-entity">{entity.name}</button>
							</form>
						{/each}
					</div>
				{/if}
				{#if rows && rows.length}
					<div>
						<p class="text-xs text-surface-600">{m.workspaceSwitch()}</p>
						{#each rows as row (row.id)}
							<form method="POST" action="/workspaces?/open" use:enhance={submit}>
								<input type="hidden" name="tenant" value={row.id} />
								<input type="hidden" name="next" value="/" />
								<button class="w-full text-start px-1 py-0.5 rounded hover:bg-surface-100"
									class:font-semibold={workspace?.tenant.id === row.id} disabled={busy}
									data-testid="workspace-switch-to">{row.name}</button>
							</form>
						{/each}
					</div>
				{/if}
				<a href="/workspaces" class="block text-xs underline" data-testid="workspace-all-link">
					{m.workspacesTitle()}
				</a>
			</div>
		{/if}
	</div>
{/if}
