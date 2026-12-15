<script lang="ts">
	import Logo from '$lib/components/Logo/Logo.svelte';
	import WorkspaceSwitcher from './WorkspaceSwitcher.svelte';
</script>

<header class="py-4">
	<a href="/analytics" class="flex flex-col items-center justify-center hover:opacity-90 transition-opacity">
		<Logo />
	</a>
</header>
<!-- Multi-tenancy Phase 6 (design §4.5): the current workspace on every page -->
<WorkspaceSwitcher />
