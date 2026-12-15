<script lang="ts">
	import SuperForm from '$lib/components/Forms/Form.svelte';
	import HiddenInput from '$lib/components/Forms/HiddenInput.svelte';
	import TextField from '$lib/components/Forms/TextField.svelte';
	import { getModalStore } from '$lib/components/Modals/stores';
	import EntityPicker from '$lib/components/Tenancy/EntityPicker.svelte';
	import TenancyTable from '$lib/components/Tenancy/TenancyTable.svelte';
	import { confirmAction } from '$lib/components/Tenancy/confirm';
	import { positionCreateSchema, positionUpdateSchema, tenancyIdSchema } from '$lib/utils/schemas';
	import { m } from '$paraglide/messages';
	import { defaults } from 'sveltekit-superforms';
	import { zod } from 'sveltekit-superforms/adapters';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();
	const modalStore = getModalStore();
	let editing: any = $state(null);

	function editForm(position: any) {
		return defaults(
			{ id: position.id, name: position.name, description: position.description ?? '' },
			zod(positionUpdateSchema),
			{ id: `position-${position.id}` }
		);
	}
	function askDelete(id: string) {
		confirmAction(modalStore, {
			action: '?/deletePosition',
			data: { id },
			schema: tenancyIdSchema,
			title: m.delete(),
			body: m.tenancyConfirmDelete()
		});
	}
</script>

<div class="card bg-white p-4 shadow-sm space-y-3" data-testid="organization-positions">
	<h2 class="text-lg font-semibold">{m.tenancyPositions()}</h2>
	<EntityPicker entities={data.entities} entity={data.entity} />
	{#if data.entity}
		{#key data.entity}
			<TenancyTable
				endpoint="/organization/{data.tenant.id}/data/positions?entity={data.entity}"
				head={{ name: 'name', description: 'description', created_at: 'createdAt' }}
			>
				{#snippet actions({ meta })}
					<span class="inline-flex gap-1">
						<button type="button" class="btn btn-sm preset-tonal" onclick={() => (editing = meta)}
							>{m.edit()}</button
						>
						<button
							type="button"
							class="btn btn-sm preset-tonal-error"
							onclick={() => askDelete(meta.id)}>{m.delete()}</button
						>
					</span>
				{/snippet}
			</TenancyTable>
		{/key}
		{#if editing}
			{#key editing.id}
				<SuperForm
					taintedMessage={null}
					data={editForm(editing)}
					action="?/updatePosition"
					dataType="json"
					validators={zod(positionUpdateSchema)}
					class="flex flex-wrap items-end gap-2"
				>
					{#snippet children({ form })}
						<TextField {form} field="name" label={m.name()} />
						<TextField {form} field="description" label={m.description()} />
						<button class="btn preset-filled-primary-500" type="submit">{m.save()}</button>
						<button type="button" class="btn preset-tonal" onclick={() => (editing = null)}
							>{m.cancel()}</button
						>
					{/snippet}
				</SuperForm>
			{/key}
		{/if}
		{#key data.entity}
			<SuperForm
				taintedMessage={null}
				data={data.positionForm}
				action="?/createPosition"
				dataType="json"
				validators={zod(positionCreateSchema)}
				class="flex flex-wrap items-end gap-2"
			>
				{#snippet children({ form })}
					<HiddenInput {form} field="entity" />
					<TextField {form} field="name" label={m.tenancyPosition()} />
					<TextField {form} field="description" label={m.description()} />
					<button class="btn preset-filled-primary-500" type="submit" data-testid="create-position"
						>{m.add()}</button
					>
				{/snippet}
			</SuperForm>
		{/key}
	{/if}
</div>
