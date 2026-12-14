// Multi-tenancy Phase 5: a confirmation (existing ConfirmModal) before a row action. Confirming
// posts the page's form action; the API decides and its answer is shown.
import ConfirmModal from '$lib/components/Modals/ConfirmModal.svelte';
import type { ModalSettings, ModalStore } from '$lib/components/Modals/stores';
import { defaults } from 'sveltekit-superforms';
import { zod } from 'sveltekit-superforms/adapters';
import type { AnyZodObject } from 'zod';

export function confirmAction(
	modalStore: ModalStore,
	options: { action: string; data: Record<string, unknown>; schema: AnyZodObject; title: string; body: string }
): void {
	const modal: ModalSettings = {
		type: 'component',
		component: {
			ref: ConfirmModal,
			props: {
				_form: defaults(options.data, zod(options.schema)),
				schema: zod(options.schema),
				id: String(options.data.id ?? ''),
				formAction: options.action
			}
		},
		title: options.title,
		body: options.body
	};
	modalStore.trigger(modal);
}
