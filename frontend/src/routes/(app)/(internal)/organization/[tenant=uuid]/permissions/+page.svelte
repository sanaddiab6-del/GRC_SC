<script lang="ts">
	import { getModalStore } from '$lib/components/Modals/stores';
	import EntityPicker from '$lib/components/Tenancy/EntityPicker.svelte';
	import MembershipForm from '$lib/components/Tenancy/MembershipForm.svelte';
	import TenancyTable from '$lib/components/Tenancy/TenancyTable.svelte';
	import { confirmAction } from '$lib/components/Tenancy/confirm';
	import { membershipScopeSchema, membershipUpdateSchema } from '$lib/utils/schemas';
	import { m } from '$paraglide/messages';
	import { defaults } from 'sveltekit-superforms';
	import { zod } from 'sveltekit-superforms/adapters';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();
	const modalStore = getModalStore();
	let editing: any = $state(null);

	const roleOptions = $derived(
		(data.catalogue.roles ?? []).map((r: any) => ({ value: r.id, label: r.display_name }))
	);
	const roleIdByName = $derived(
		Object.fromEntries((data.catalogue.roles ?? []).map((r: any) => [r.name, r.id]))
	);
	const tenantModules = $derived(
		(data.catalogue.modules ?? [])
			.filter((x: any) => (data.tenant.modules ?? []).includes(x.key))
			.map((x: any) => ({ value: x.key, label: x.label }))
	);
	const entityOptions = $derived(data.entities.map((e: any) => ({ value: e.id, label: e.name })));

	function editForm(membership: any) {
		return defaults(
			{
				id: membership.id,
				roles: (membership.roles ?? []).map((name: string) => roleIdByName[name] ?? name),
				all_entities: membership.all_entities,
				entities: membership.entities ?? [],
				modules: membership.modules ?? []
			},
			zod(membershipUpdateSchema),
			{ id: `edit-${membership.id}` }
		);
	}
	function ask(action: string, id: string, title: string) {
		confirmAction(modalStore, {
			action,
			data: { id, entity: data.entity },
			schema: membershipScopeSchema,
			title,
			body: title
		});
	}
</script>

<div class="card bg-white p-4 shadow-sm space-y-3" data-testid="organization-permissions">
	<h2 class="text-lg font-semibold">{m.tenancyEntityPermissions()}</h2>
	<EntityPicker entities={data.entities} entity={data.entity} />
	{#if data.entity}
		<h3 class="font-semibold">{m.tenancyMembersOfEntity()}</h3>
		{#key data.entity}
			<TenancyTable
				endpoint="/organization/{data.tenant.id}/data/memberships?entity={data.entity}"
				head={{
					user_email: 'user',
					roles_display: 'roles',
					scope_display: 'tenancyEntityScope',
					modules_display: 'tenancyModuleCapabilities',
					status: 'status'
				}}
			>
				{#snippet actions({ meta })}
					<span class="inline-flex gap-1">
						<button type="button" class="btn btn-sm preset-tonal" onclick={() => (editing = meta)}
							>{m.edit()}</button
						>
						<button
							type="button"
							class="btn btn-sm preset-tonal-error"
							onclick={() => ask('?/removeFromScope', meta.id, m.tenancyRemoveFromScope())}
							>{m.tenancyRemoveFromScope()}</button
						>
					</span>
				{/snippet}
			</TenancyTable>
		{/key}
		{#if editing}
			{#key editing.id}
				<div class="card p-3 space-y-2 border border-surface-200">
					<h3 class="font-semibold">{m.tenancyEditMembership()}: {editing.user_email}</h3>
					<MembershipForm
						data={editForm(editing)}
						action="?/updateMembership"
						roles={roleOptions}
						entities={entityOptions}
						modules={tenantModules}
					/>
					<button type="button" class="btn preset-tonal" onclick={() => (editing = null)}
						>{m.cancel()}</button
					>
				</div>
			{/key}
		{/if}
		{#if data.others.length}
			<h3 class="font-semibold">{m.tenancyOtherMembers()}</h3>
			<ul class="flex flex-col gap-1" data-testid="other-members">
				{#each data.others as other}
					<li class="flex items-center gap-2">
						<span>{other.email}</span>
						<button
							type="button"
							class="btn btn-sm preset-tonal"
							onclick={() => ask('?/addToScope', other.id, m.tenancyAddToScope())}
							>{m.tenancyAddToScope()}</button
						>
					</li>
				{/each}
			</ul>
		{/if}
	{/if}
</div>
