<script lang="ts">
	import AuditHistory from '$lib/components/Tenancy/AuditHistory.svelte';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();
</script>

<AuditHistory
	endpoint="/platform-admin/data/audit-log"
	filters={data.filters}
	actors={data.actors}
	tenants={data.tenants}
/>
