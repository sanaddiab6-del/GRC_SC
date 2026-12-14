<script lang="ts">
	// Administrative audit history (design §3.6, §7.1): filters on time range, actor, object type
	// and tenant; the list is what GET /api/tenancy/audit-log/ returns to the caller. Read-only.
	import { m } from '$paraglide/messages';
	import TenancyTable from './TenancyTable.svelte';

	interface Option {
		value: string;
		label: string;
	}
	interface Props {
		/** the section's read endpoint for audit-log rows */
		endpoint: string;
		filters: Record<string, string>;
		actors: Option[];
		tenants?: Option[];
	}
	let { endpoint, filters, actors, tenants }: Props = $props();

	const query = $derived(
		new URLSearchParams(Object.entries(filters).filter(([, v]) => !!v)).toString()
	);
</script>

<div class="card bg-white p-4 shadow-sm space-y-3">
	<h1 class="text-xl font-bold">{m.tenancyAuditHistory()}</h1>
	<form method="GET" class="flex flex-wrap items-end gap-3" data-testid="audit-filters">
		<label class="label text-sm"
			>{m.tenancyFrom()}
			<input class="input" type="date" name="timestamp_after" value={filters.timestamp_after ?? ''} />
		</label>
		<label class="label text-sm"
			>{m.tenancyTo()}
			<input class="input" type="date" name="timestamp_before" value={filters.timestamp_before ?? ''} />
		</label>
		<label class="label text-sm"
			>{m.actor()}
			<select class="select" name="actor" value={filters.actor ?? ''}>
				<option value="">—</option>
				{#each actors as actor}<option value={actor.value}>{actor.label}</option>{/each}
			</select>
		</label>
		<label class="label text-sm"
			>{m.objectType()}
			<input
				class="input"
				name="object_type"
				placeholder="tenancy.tenantmembership"
				value={filters.object_type ?? ''}
			/>
		</label>
		{#if tenants}
			<label class="label text-sm"
				>{m.tenancyTenant()}
				<select class="select" name="tenant" value={filters.tenant ?? ''}>
					<option value="">—</option>
					{#each tenants as tenant}<option value={tenant.value}>{tenant.label}</option>{/each}
				</select>
			</label>
		{/if}
		<button class="btn preset-filled-primary-500" type="submit">{m.apply()}</button>
		<a class="btn preset-tonal" href="?">{m.reset()}</a>
	</form>
	{#key query}
		<TenancyTable
			endpoint="{endpoint}{query ? '?' + query : ''}"
			head={{
				timestamp: 'timestamp',
				actor_email: 'actor',
				action: 'action',
				object_type: 'objectType',
				object_repr: 'object',
				changes_display: 'tenancyChanges',
				tenant: 'tenancyTenant'
			}}
		/>
	{/key}
</div>
