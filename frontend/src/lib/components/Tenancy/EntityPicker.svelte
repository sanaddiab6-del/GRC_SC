<script lang="ts">
	// Which entity (and unit) a page shows: a GET form on the page URL. Display only.
	import { m } from '$paraglide/messages';

	interface Props {
		entities: any[];
		entity: string;
		units?: any[];
		unit?: string;
	}
	let { entities, entity, units, unit }: Props = $props();
</script>

<form method="GET" class="flex flex-wrap items-end gap-2" data-testid="entity-picker">
	<label class="label text-sm"
		>{m.tenancyChooseEntity()}
		<select class="select" name="entity" value={entity} onchange={(e) => e.currentTarget.form?.requestSubmit()}>
			{#each entities as option}<option value={option.id}>{option.name}</option>{/each}
		</select>
	</label>
	{#if units}
		<label class="label text-sm"
			>{m.tenancyChooseUnit()}
			<select class="select" name="unit" value={unit} onchange={(e) => e.currentTarget.form?.requestSubmit()}>
				<option value="">—</option>
				{#each units as option}<option value={option.id}>{option.name}</option>{/each}
			</select>
		</label>
	{/if}
	<noscript><button class="btn preset-tonal" type="submit">{m.apply()}</button></noscript>
</form>
