<script lang="ts">
	// Activate / suspend / archive (spec §3, §4, §5): each button asks for confirmation and posts
	// the page's status action; the service decides (e.g. leaving `archived`).
	import { getModalStore } from '$lib/components/Modals/stores';
	import { tenancyStatusSchema } from '$lib/utils/schemas';
	import { m } from '$paraglide/messages';
	import { confirmAction } from './confirm';

	interface Props {
		id: string;
		status: string;
		action: string;
	}
	let { id, status, action }: Props = $props();
	const modalStore = getModalStore();

	const choices = [
		{ status: 'active', label: () => m.tenancyActivate() },
		{ status: 'suspended', label: () => m.tenancySuspend() },
		{ status: 'archived', label: () => m.tenancyArchive() }
	];

	function ask(target: string, label: string) {
		confirmAction(modalStore, {
			action,
			data: { id, status: target },
			schema: tenancyStatusSchema,
			title: label,
			body: m.tenancyConfirmStatus({ status: label })
		});
	}
</script>

<span class="inline-flex gap-1">
	{#each choices as choice}
		{#if choice.status !== status}
			<button
				type="button"
				class="btn btn-sm preset-tonal"
				data-testid="status-{choice.status}"
				onclick={() => ask(choice.status, choice.label())}>{choice.label()}</button
			>
		{/if}
	{/each}
</span>
