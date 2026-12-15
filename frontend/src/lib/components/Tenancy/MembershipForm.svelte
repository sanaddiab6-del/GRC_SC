<script lang="ts">
	// A membership's roles, entity scope and module capabilities (spec §5, design §3.3). Shape only:
	// the membership service validates everything (allowed roles, entities of the tenant, modules
	// within the tenant's, Q-P4-10) and its answer is shown on the form.
	import AutocompleteSelect from '$lib/components/Forms/AutocompleteSelect.svelte';
	import Checkbox from '$lib/components/Forms/Checkbox.svelte';
	import SuperForm from '$lib/components/Forms/Form.svelte';
	import { membershipCreateSchema, membershipUpdateSchema } from '$lib/utils/schemas';
	import { m } from '$paraglide/messages';
	import type { SuperValidated } from 'sveltekit-superforms';
	import { zod } from 'sveltekit-superforms/adapters';

	interface Option {
		value: string;
		label: string;
	}
	interface Props {
		data: SuperValidated<any>;
		action: string;
		roles: Option[];
		entities: Option[];
		modules: Option[];
		/** create mode: the user accounts to choose from */
		users?: Option[];
	}

	let { data, action, roles, entities, modules, users }: Props = $props();
	const schema = users ? membershipCreateSchema : membershipUpdateSchema;
</script>

<SuperForm
	taintedMessage={null}
	{data}
	{action}
	dataType="json"
	validators={zod(schema)}
	class="flex flex-col gap-3"
	data-testid="membership-form"
>
	{#snippet children({ form, data: values })}
		{#if users}
			<AutocompleteSelect
				{form}
				field="user"
				options={users}
				translateOptions={false}
				label={m.user()}
			/>
		{/if}
		<AutocompleteSelect
			{form}
			field="roles"
			multiple
			options={roles}
			translateOptions={false}
			label={m.roles()}
		/>
		<Checkbox
			{form}
			field="all_entities"
			label={m.tenancyAllEntities()}
			onChange={(checked: boolean) => {
				// the whole tenant: the entity list is not part of the scope (input shape only)
				if (checked) form.form.update((f: any) => ({ ...f, entities: [] }));
			}}
		/>
		{#if !values.all_entities}
			<AutocompleteSelect
				{form}
				field="entities"
				multiple
				options={entities}
				translateOptions={false}
				label={m.tenancyEntityScope()}
			/>
		{/if}
		<AutocompleteSelect
			{form}
			field="modules"
			multiple
			options={modules}
			translateOptions={false}
			label={m.tenancyModuleCapabilities()}
		/>
		<button class="btn preset-filled-primary-500 font-semibold w-fit" type="submit" data-testid="save-membership"
			>{m.save()}</button
		>
	{/snippet}
</SuperForm>
