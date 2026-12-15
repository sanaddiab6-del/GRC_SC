<script lang="ts">
	import SuperForm from '$lib/components/Forms/Form.svelte';
	import Select from '$lib/components/Forms/Select.svelte';
	import TextField from '$lib/components/Forms/TextField.svelte';
	import HiddenInput from '$lib/components/Forms/HiddenInput.svelte';
	import { getModalStore } from '$lib/components/Modals/stores';
	import EntityPicker from '$lib/components/Tenancy/EntityPicker.svelte';
	import TenancyTable from '$lib/components/Tenancy/TenancyTable.svelte';
	import UnitTree from '$lib/components/Tenancy/UnitTree.svelte';
	import { confirmAction } from '$lib/components/Tenancy/confirm';
	import { tenancyIdSchema, unitCreateSchema, unitUpdateSchema } from '$lib/utils/schemas';
	import { m } from '$paraglide/messages';
	import { defaults } from 'sveltekit-superforms';
	import { zod } from 'sveltekit-superforms/adapters';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();
	const modalStore = getModalStore();
	let editing: any = $state(null);

	const parentOptions = $derived(data.units.map((u: any) => ({ value: u.id, label: u.name })));

	function editForm(unit: any) {
		return defaults({ id: unit.id, name: unit.name, parent: unit.parent ?? '' }, zod(unitUpdateSchema), {
			id: `unit-${unit.id}`
		});
	}
	function askDelete(id: string) {
		confirmAction(modalStore, {
			action: '?/deleteUnit',
			data: { id },
			schema: tenancyIdSchema,
			title: m.delete(),
			body: m.tenancyConfirmDelete()
		});
	}
</script>

<div class="card bg-white p-4 shadow-sm space-y-3" data-testid="organization-units">
	<h2 class="text-lg font-semibold">{m.tenancyUnits()}</h2>
	<EntityPicker entities={data.entities} entity={data.entity} />
	{#if data.entity}
		<UnitTree units={data.units} />
		{#key data.entity}
			<TenancyTable
				endpoint="/organization/{data.tenant.id}/data/units?entity={data.entity}"
				head={{ name: 'name', parent_name: 'tenancyParentUnit', created_at: 'createdAt' }}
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
					action="?/updateUnit"
					dataType="json"
					validators={zod(unitUpdateSchema)}
					class="flex flex-wrap items-end gap-2"
				>
					{#snippet children({ form })}
						<TextField {form} field="name" label={m.name()} />
						<Select {form} field="parent" options={parentOptions}
							blank
							translateOptions={false}
							label={m.tenancyParentUnit()}
						/>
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
				data={data.unitForm}
				action="?/createUnit"
				dataType="json"
				validators={zod(unitCreateSchema)}
				class="flex flex-wrap items-end gap-2"
			>
				{#snippet children({ form })}
					<HiddenInput {form} field="entity" />
					<TextField {form} field="name" label={m.tenancyUnit()} />
					<Select {form} field="parent" options={parentOptions}
							blank
							translateOptions={false}
							label={m.tenancyParentUnit()}
						/>
					<button class="btn preset-filled-primary-500" type="submit" data-testid="create-unit"
						>{m.add()}</button
					>
				{/snippet}
			</SuperForm>
		{/key}
	{/if}
</div>
