<script lang="ts">
	// Multi-tenancy Phase 6, workspace selection (design §4.2, §4.4). Every choice is a POST to
	// the `open` action, which asks the backend first; after an accepted choice the browser state
	// of the previous workspace is cleared and the page is loaded fully (completeWorkspaceSwitch).
	import { enhance } from '$app/forms';
	import { completeWorkspaceSwitch } from '$lib/utils/workspace';
	import { m } from '$paraglide/messages';
	import { onMount } from 'svelte';
	import type { ActionData, PageData } from './$types';

	let { data, form }: { data: PageData; form: ActionData } = $props();

	let busy = $state(false);
	let autoForm: HTMLFormElement | undefined = $state();

	const submit = () => {
		busy = true;
		return async ({ result, update }: any) => {
			if (result.type === 'success' && result.data?.switched) {
				completeWorkspaceSwitch(result.data.location);
				return;
			}
			busy = false;
			await update({ reset: false });
		};
	};

	onMount(() => {
		// Q-P6-2: a single workspace is opened directly, through the same action as a click
		if (data.autoOpen && !form?.error) autoForm?.requestSubmit();
	});
</script>

<div class="card bg-white p-4 shadow-sm space-y-4 max-w-3xl" data-testid="workspaces-page">
	<h1 class="text-xl font-bold">{m.workspacesTitle()}</h1>
	<p class="text-sm text-surface-700">{m.workspacesIntro()}</p>

	{#if form?.error}
		<p class="text-sm text-error-600" data-testid="workspace-error">{form.error}</p>
	{/if}
	{#if data.apiError}
		<p class="text-sm text-error-600">{data.apiError}</p>
	{/if}

	{#if data.autoOpen}
		<form method="POST" action="?/open" use:enhance={submit} bind:this={autoForm} class="hidden">
			<input type="hidden" name="tenant" value={data.autoOpen} />
			<input type="hidden" name="next" value={data.next} />
			{#if data.notice}
				<input type="hidden" name="notice" value={data.notice} />
			{/if}
		</form>
	{/if}

	{#if data.workspaces.length === 0 && !data.legacy}
		<p class="text-sm text-surface-600" data-testid="workspace-none">{m.workspaceNoneAvailable()}</p>
	{:else}
		<ul class="flex flex-col gap-3">
			{#each data.workspaces as workspace (workspace.id)}
				<li class="border border-surface-200 rounded-base p-3 flex items-start justify-between gap-4"
					data-testid="workspace-item">
					<div>
						<p class="font-semibold" data-testid="workspace-name">{workspace.name}</p>
						<p class="text-xs text-surface-600">{workspace.identifier}</p>
						{#if workspace.entities.length}
							<p class="text-xs text-surface-700 mt-1">
								{m.workspaceEntitiesLabel()}: {workspace.entities.map((e) => e.name).join(', ')}
							</p>
						{/if}
					</div>
					<form method="POST" action="?/open" use:enhance={submit}>
						<input type="hidden" name="tenant" value={workspace.id} />
						<input type="hidden" name="next" value={data.next} />
						<button class="btn preset-filled-primary-500" disabled={busy}
							data-testid="workspace-open">
							{data.currentId === workspace.id ? m.workspaceCurrentLabel() : m.workspaceOpen()}
						</button>
					</form>
				</li>
			{/each}
			{#if data.legacy}
				<li class="border border-surface-200 rounded-base p-3 flex items-start justify-between gap-4"
					data-testid="workspace-legacy">
					<div>
						<p class="font-semibold">{m.workspaceExistingDomains()}</p>
						<p class="text-xs text-surface-600">{m.workspaceExistingDomainsHelp()}</p>
					</div>
					<form method="POST" action="?/open" use:enhance={submit}>
						<input type="hidden" name="tenant" value="legacy" />
						<input type="hidden" name="next" value={data.next} />
						<button class="btn preset-tonal" disabled={busy} data-testid="workspace-open-legacy">
							{m.workspaceOpen()}
						</button>
					</form>
				</li>
			{/if}
		</ul>
	{/if}
</div>
