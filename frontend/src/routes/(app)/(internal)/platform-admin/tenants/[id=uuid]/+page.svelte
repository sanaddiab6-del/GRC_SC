<script lang="ts">
	// Multi-tenancy Phase 5, platform administration: one tenant (design §3.1, §3.2, §3.5).
	// Every button and form posts this page's actions; each is one API call, whose answer is
	// shown. Nothing is hidden or allowed here as a protection: the API decides.
	import AutocompleteSelect from '$lib/components/Forms/AutocompleteSelect.svelte';
	import SuperForm from '$lib/components/Forms/Form.svelte';
	import TextField from '$lib/components/Forms/TextField.svelte';
	import StatusActions from '$lib/components/Tenancy/StatusActions.svelte';
	import TenancyTable from '$lib/components/Tenancy/TenancyTable.svelte';
	import {
		tenancyEntityCreateSchema,
		tenancyRenameSchema,
		tenantUpdateSchema
	} from '$lib/utils/schemas';
	import { m } from '$paraglide/messages';
	import { defaults } from 'sveltekit-superforms';
	import { zod } from 'sveltekit-superforms/adapters';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();

	const tenantId = $derived(data.tenant.id);
	const allModules = $derived(
		(data.catalogue.modules ?? []).map((x: any) => ({ value: x.key, label: x.label }))
	);
	let renaming: any = $state(null);

	function renameForm(entity: any) {
		return defaults({ id: entity.id, name: entity.name }, zod(tenancyRenameSchema), {
			id: `rename-${entity.id}`
		});
	}
</script>

<div class="flex flex-col gap-4">
	<div class="card bg-white p-4 shadow-sm space-y-3">
		<div class="flex flex-wrap items-center justify-between gap-2">
			<h1 class="text-xl font-bold" data-testid="tenant-name">
				{data.tenant.name}
				<span class="text-sm font-normal text-surface-500">({data.tenant.identifier})</span>
			</h1>
			<div class="flex items-center gap-2">
				<span class="badge preset-tonal" data-testid="tenant-status">{data.tenant.status}</span>
				<StatusActions id={tenantId} status={data.tenant.status} action="?/status" />
			</div>
		</div>
		<SuperForm
			data={data.updateForm}
			action="?/update"
			dataType="json"
			validators={zod(tenantUpdateSchema)}
			class="flex flex-col gap-3"
		>
			{#snippet children({ form })}
				<TextField {form} field="name" label={m.name()} />
				<AutocompleteSelect
					{form}
					field="modules"
					multiple
					options={allModules}
					translateOptions={false}
					label={m.tenancyModules()}
				/>
				<button class="btn preset-filled-primary-500 font-semibold w-fit" type="submit"
					>{m.save()}</button
				>
			{/snippet}
		</SuperForm>
	</div>

	<div class="card bg-white p-4 shadow-sm space-y-3" data-testid="tenant-entities">
		<h2 class="text-lg font-semibold">{m.tenancyEntities()}</h2>
		<TenancyTable
			endpoint="/platform-admin/data/entities?tenant={tenantId}"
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
</div>
