<script lang="ts">
	import Catalogue from '$lib/components/Tenancy/Catalogue.svelte';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();
</script>

<Catalogue catalogue={data.catalogue} />
