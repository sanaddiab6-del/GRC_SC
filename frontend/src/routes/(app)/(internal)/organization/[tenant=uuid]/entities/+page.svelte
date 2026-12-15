<script lang="ts">
	import SuperForm from '$lib/components/Forms/Form.svelte';
	import TextField from '$lib/components/Forms/TextField.svelte';
	import StatusActions from '$lib/components/Tenancy/StatusActions.svelte';
	import TenancyTable from '$lib/components/Tenancy/TenancyTable.svelte';
	import { tenancyEntityCreateSchema, tenancyRenameSchema } from '$lib/utils/schemas';
	import { m } from '$paraglide/messages';
	import { defaults } from 'sveltekit-superforms';
	import { zod } from 'sveltekit-superforms/adapters';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();
	let renaming: any = $state(null);

	function renameForm(entity: any) {
		return defaults({ id: entity.id, name: entity.name }, zod(tenancyRenameSchema), {
			id: `rename-${entity.id}`
		});
	}
</script>

<div class="card bg-white p-4 shadow-sm space-y-3" data-testid="organization-entities">
	<h2 class="text-lg font-semibold">{m.tenancyEntities()}</h2>
	<TenancyTable
		endpoint="/organization/{data.tenant.id}/data/entities?tenant={data.tenant.id}"
		head={{ name: 'name', status: 'status', created_at: 'createdAt' }}
	>
		{#snippet actions({ meta })}
			<span class="inline-flex gap-1">
				<button type="button" class="btn btn-sm preset-tonal" onclick={() => (renaming = meta)}
					>{m.rename()}</button
				>
				<StatusActions id={meta.id} status={meta.status} action="?/entityStatus" />
			</span>
		{/snippet}
	</TenancyTable>
	{#if renaming}
		{#key renaming.id}
			<SuperForm
				taintedMessage={null}
				data={renameForm(renaming)}
				action="?/renameEntity"
				dataType="json"
				validators={zod(tenancyRenameSchema)}
				class="flex items-end gap-2"
			>
				{#snippet children({ form })}
					<TextField {form} field="name" label={m.rename()} />
					<button class="btn preset-filled-primary-500" type="submit">{m.save()}</button>
					<button type="button" class="btn preset-tonal" onclick={() => (renaming = null)}
						>{m.cancel()}</button
					>
				{/snippet}
			</SuperForm>
		{/key}
	{/if}
	<SuperForm
		taintedMessage={null}
		data={data.entityForm}
		action="?/createEntity"
		dataType="json"
		validators={zod(tenancyEntityCreateSchema)}
		class="flex items-end gap-2"
	>
		{#snippet children({ form })}
			<TextField {form} field="name" label={m.entity()} />
			<button class="btn preset-filled-primary-500" type="submit" data-testid="create-entity"
				>{m.add()}</button
			>
		{/snippet}
	</SuperForm>
</div>
