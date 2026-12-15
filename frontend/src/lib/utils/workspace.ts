/**
 * Multi-tenancy Phase 6 (docs/multi_tenant_phase6_design.md §4.4, §4.7): browser side of a
 * workspace switch. Nothing here decides access; the backend validates the selection on every
 * call. These helpers only make sure nothing of the previous workspace stays in the browser.
 */
import { clearFocusMode, createModalCache, tableHandlers } from '$lib/utils/stores';

/** Every browser store that can hold records, names or ids of a workspace (§4.4 step 1). */
export const WORKSPACE_LOCAL_KEYS = [
	'focusMode',
	'tableStates',
	'lastAccordionItem',
	'auditFilters',
	'sanad_ai_onboarding_setup',
	'sanad_ai_onboarding_workflow'
] as const;
export const WORKSPACE_SESSION_KEYS = ['hideSuggestions', 'showAllEvents', 'expandedNodes'] as const;

export const WORKSPACE_CHANNEL = 'sanad-workspace';
export const WORKSPACE_SWITCHED = 'switched';
/**
 * This tab. A BroadcastChannel delivers a message to every other channel object of the same name,
 * including the watcher of the sending tab itself: the watcher ignores its own tab's message, or
 * the tab would reload instead of loading the page it switched to.
 */
export const WORKSPACE_TAB_ID = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;

export interface WorkspaceSwitchMessage {
	type: typeof WORKSPACE_SWITCHED;
	tab: string;
}

export function clearWorkspaceClientState() {
	clearFocusMode();
	for (const key of WORKSPACE_LOCAL_KEYS) {
		try {
			localStorage.removeItem(key);
		} catch {
			// storage unavailable: nothing stored there either
		}
	}
	for (const key of WORKSPACE_SESSION_KEYS) {
		try {
			sessionStorage.removeItem(key);
		} catch {
			// as above
		}
	}
	createModalCache.clear();
	tableHandlers.set({});
}

/** Tell the other open tabs to reload (Q-P6-5). */
export function announceWorkspaceSwitch() {
	try {
		const channel = new BroadcastChannel(WORKSPACE_CHANNEL);
		channel.postMessage({ type: WORKSPACE_SWITCHED, tab: WORKSPACE_TAB_ID } satisfies WorkspaceSwitchMessage);
		channel.close();
	} catch {
		// BroadcastChannel unavailable: the other tabs follow at their next request
	}
}

/** After the server accepted a selection: clear, notify, and load the page fully (§4.4). */
export function completeWorkspaceSwitch(location: string, win: Window = window) {
	clearWorkspaceClientState();
	announceWorkspaceSwitch();
	win.location.assign(location);
}

/**
 * Listeners of every page of the app: reload when another tab switched (Q-P6-5), and reload a
 * page restored from the back-forward cache (Q-P6-10). Returns the clean-up function.
 */
export function watchWorkspaceSwitches(win: Window = window): () => void {
	let channel: BroadcastChannel | null = null;
	try {
		channel = new BroadcastChannel(WORKSPACE_CHANNEL);
		channel.onmessage = (event) => {
			const message = event.data as Partial<WorkspaceSwitchMessage> | null;
			if (message?.type === WORKSPACE_SWITCHED && message.tab !== WORKSPACE_TAB_ID) win.location.reload();
		};
	} catch {
		channel = null;
	}
	const onPageShow = (event: PageTransitionEvent) => {
		if (event.persisted) win.location.reload();
	};
	win.addEventListener('pageshow', onPageShow);
	return () => {
		channel?.close();
		win.removeEventListener('pageshow', onPageShow);
	};
}
