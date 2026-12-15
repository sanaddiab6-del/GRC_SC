<script lang="ts">
	// Multi-tenancy Phase 5, platform administration: tenants list and create-tenant form with
	// exactly the spec §3 fields (design §3.1).
	import AutocompleteSelect from '$lib/components/Forms/AutocompleteSelect.svelte';
	import SuperForm from '$lib/components/Forms/Form.svelte';
	import Select from '$lib/components/Forms/Select.svelte';
	import TextField from '$lib/components/Forms/TextField.svelte';
	import TenancyTable from '$lib/components/Tenancy/TenancyTable.svelte';
	import { tenantProvisionSchema } from '$lib/utils/schemas';
	import { m } from '$paraglide/messages';
	import { zod } from 'sveltekit-superforms/adapters';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();

	const modules = $derived(
		(data.catalogue.modules ?? []).map((x: any) => ({ value: x.key, label: x.label }))
	);
	const statuses = [
		{ value: 'active', label: m.tenancyStatusActive() },
		{ value: 'suspended', label: m.tenancyStatusSuspended() },
		{ value: 'archived', label: m.tenancyStatusArchived() }
	];
</script>

<div class="flex flex-col gap-4">
	<div class="card bg-white p-4 shadow-sm space-y-3">
		<h1 class="text-xl font-bold">{m.tenancyTenants()}</h1>
		<TenancyTable
			endpoint="/platform-admin/data/tenants"
			head={{
				name: 'name',
				identifier: 'tenancyIdentifier',
				status: 'status',
				modules_display: 'tenancyModules',
				created_at: 'createdAt'
			}}
		>
			{#snippet actions({ meta })}
				<a
					class="btn btn-sm preset-tonal"
					href="/platform-admin/tenants/{meta.id}"
					data-testid="open-tenant">{m.tenancyOpen()}</a
				>
			{/snippet}
		</TenancyTable>
	</div>

	<div class="card bg-white p-4 shadow-sm space-y-3" data-testid="create-tenant">
		<h2 class="text-lg font-semibold">{m.tenancyCreateTenant()}</h2>
		<SuperForm
			taintedMessage={null}
			data={data.provisionForm}
			action="?/provision"
			dataType="json"
			validators={zod(tenantProvisionSchema)}
			class="flex flex-col gap-3"
		>
			{#snippet children({ form })}
				<TextField {form} field="name" label={m.name()} />
				<TextField {form} field="identifier" label={m.tenancyIdentifier()} />
				<AutocompleteSelect
					{form}
					field="initial_admin"
					options={data.users}
					translateOptions={false}
					label={m.tenancyInitialAdministrator()}
				/>
				<Select
					{form}
					field="status"
					options={statuses}
					translateOptions={false}
					label={m.status()}
				/>
				<TextField {form} field="default_entity_name" label={m.tenancyDefaultEntity()} />
				<AutocompleteSelect
					{form}
					field="modules"
					multiple
					options={modules}
					translateOptions={false}
					label={m.tenancyModules()}
				/>
				<button
					class="btn preset-filled-primary-500 font-semibold w-fit"
					type="submit"
					data-testid="create-tenant-submit">{m.tenancyCreateTenant()}</button
				>
			{/snippet}
		</SuperForm>
	</div>
</div>
