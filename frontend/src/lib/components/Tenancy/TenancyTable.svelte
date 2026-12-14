<script lang="ts">
	// Multi-tenancy Phase 5 (design §8.1): the existing ModelTable over a section's own read
	// endpoint. No URL model: the generic row links, edit and delete paths are never used; the
	// row actions are the page's own (one API call each, through the page's form actions).
	import ModelTable from '$lib/components/ModelTable/ModelTable.svelte';
	import type { Snippet } from 'svelte';

	interface Props {
		/** the section's read endpoint, e.g. /platform-admin/data/tenants?… */
		endpoint: string;
		/** column → label (message key) */
		head: Record<string, string>;
		actions?: Snippet<[any]>;
	}

	let { endpoint, head, actions }: Props = $props();
</script>

<ModelTable
	source={{ head, body: [] }}
	baseEndpoint={endpoint}
	fields={Object.keys(head)}
	search={false}
	thFilter={false}
	interactive={false}
	hideFilters={true}
	displayActions={!!actions}
	{actions}
/>
