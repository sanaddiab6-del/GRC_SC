<script lang="ts">
	import AutocompleteSelect from '$lib/components/Forms/AutocompleteSelect.svelte';
	import SuperForm from '$lib/components/Forms/Form.svelte';
	import HiddenInput from '$lib/components/Forms/HiddenInput.svelte';
	import { getModalStore } from '$lib/components/Modals/stores';
	import EntityPicker from '$lib/components/Tenancy/EntityPicker.svelte';
	import TenancyTable from '$lib/components/Tenancy/TenancyTable.svelte';
	import { confirmAction } from '$lib/components/Tenancy/confirm';
	import { assignmentCreateSchema, tenancyIdSchema } from '$lib/utils/schemas';
	import { m } from '$paraglide/messages';
	import { zod } from 'sveltekit-superforms/adapters';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();
	const modalStore = getModalStore();

	function askDelete(id: string) {
		confirmAction(modalStore, {
			action: '?/deleteAssignment',
			data: { id },
			schema: tenancyIdSchema,
			title: m.delete(),
			body: m.tenancyConfirmDelete()
		});
	}
</script>

<div class="card bg-white p-4 shadow-sm space-y-3" data-testid="organization-assignments">
	<h2 class="text-lg font-semibold">{m.tenancyAssignments()}</h2>
	<EntityPicker entities={data.entities} entity={data.entity} units={data.units} unit={data.unit} />
	{#if data.entity}
		{#key `${data.entity}-${data.unit}`}
			<TenancyTable
				endpoint="/organization/{data.tenant.id}/data/position-assignments?entity={data.entity}{data.unit
					? '&unit=' + data.unit
					: ''}"
				head={{ member_email: 'tenancyMember', position_name: 'tenancyPosition', unit_name: 'tenancyUnit' }}
			>
				{#snippet actions({ meta })}
					<button
						type="button"
						class="btn btn-sm preset-tonal-error"
						onclick={() => askDelete(meta.id)}>{m.delete()}</button
					>
				{/snippet}
			</TenancyTable>
		{/key}
		{#if data.unit}
			{#key data.unit}
				<SuperForm
					taintedMessage={null}
					data={data.assignmentForm}
					action="?/createAssignment"
					dataType="json"
					validators={zod(assignmentCreateSchema)}
					class="flex flex-wrap items-end gap-2"
				>
					{#snippet children({ form })}
						<HiddenInput {form} field="unit" />
						<AutocompleteSelect
							{form}
							field="membership"
							options={data.members}
							translateOptions={false}
							label={m.tenancyMember()}
						/>
						<AutocompleteSelect
							{form}
							field="position"
							options={data.positions}
							translateOptions={false}
							label={m.tenancyPosition()}
						/>
						<button class="btn preset-filled-primary-500" type="submit" data-testid="create-assignment"
							>{m.add()}</button
						>
					{/snippet}
				</SuperForm>
			{/key}
		{/if}
	{/if}
</div>
