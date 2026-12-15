<script lang="ts">
	// The units of one entity as a tree (parent – child, several levels; design §4), with the
	// existing TreeView. Display only: the rows are what GET units/?entity= returned.
	import RecursiveTreeView from '$lib/components/TreeView/RecursiveTreeView.svelte';
	import type { TreeViewNode } from '$lib/components/TreeView/types';

	let { units }: { units: any[] } = $props();

	function build(parent: string | null): TreeViewNode[] {
		return units
			.filter((u) => (u.parent ?? null) === parent)
			.sort((a, b) => String(a.name).localeCompare(String(b.name)))
			.map((u) => ({ id: u.id, content: u.name, contentProps: {}, children: build(u.id) }));
	}
	const nodes = $derived(build(null));
	const expanded = $derived(units.map((u) => u.id));
	// TreeView items read open/children state when created: rebuild the tree when the units change
	const signature = $derived(units.map((u) => `${u.id}:${u.parent ?? ''}:${u.name}`).join('|'));
</script>

<div data-testid="unit-tree">
	{#key signature}
		<RecursiveTreeView {nodes} expandedNodes={expanded} padding="py-1 px-2" />
	{/key}
</div>
