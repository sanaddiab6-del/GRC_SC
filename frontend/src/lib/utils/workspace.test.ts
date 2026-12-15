/**
 * Multi-tenancy Phase 6, P6-T11 (docs/multi_tenant_phase6_design.md §4.4, §4.7, Q-P6-5, Q-P6-10):
 * a switch removes every browser store that can hold a workspace's records, names or ids, loads the
 * page fully, tells the other tabs to reload, and a page restored by the back button reloads.
 */
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { get } from 'svelte/store';
import { describe, expect, it, vi } from 'vitest';

import { createModalCache, focusMode, tableHandlers } from './stores';
import {
	clearWorkspaceClientState,
	completeWorkspaceSwitch,
	watchWorkspaceSwitches,
	WORKSPACE_CHANNEL,
	WORKSPACE_LOCAL_KEYS,
	WORKSPACE_SESSION_KEYS,
	WORKSPACE_SWITCHED,
	WORKSPACE_TAB_ID
} from './workspace';

const SRC = join(process.cwd(), 'src');
const tick = () => new Promise((resolve) => setTimeout(resolve, 20));

function fakeWindow() {
	const target = new EventTarget();
	return Object.assign(target, {
		location: { assign: vi.fn(), reload: vi.fn() }
	}) as unknown as Window & { location: { assign: any; reload: any } };
}

describe('P6-T11 a switch leaves nothing of the previous workspace in the browser', () => {
	it('removes every listed store', () => {
		for (const key of WORKSPACE_LOCAL_KEYS) localStorage.setItem(key, 'x');
		for (const key of WORKSPACE_SESSION_KEYS) sessionStorage.setItem(key, 'x');
		localStorage.setItem('showNotification', 'true'); // a display preference, not workspace data
		focusMode.set({ id: 'f', name: 'Ministry of Finance' });
		createModalCache.data['x'] = { name: 'MoF asset' };
		tableHandlers.set({ assets: {} as any });
		clearWorkspaceClientState();
		for (const key of WORKSPACE_LOCAL_KEYS) expect(localStorage.getItem(key), key).toBeNull();
		for (const key of WORKSPACE_SESSION_KEYS) expect(sessionStorage.getItem(key), key).toBeNull();
		expect(localStorage.getItem('showNotification')).toBe('true');
		expect(get(focusMode)).toEqual({ id: null, name: null });
		expect(Object.keys(createModalCache.data)).toEqual([]);
		expect(get(tableHandlers)).toEqual({});
	});

	it('the list covers every persisted store of the application', () => {
		const stores = readFileSync(join(SRC, 'lib', 'utils', 'stores.ts'), 'utf-8');
		const persisted = [...stores.matchAll(/persisted\(\s*'([^']+)'/g)].map((x) => x[1]);
		const local = [...stores.matchAll(/localStorage\.(?:getItem|setItem)\('([^']+)'/g)].map((x) => x[1]);
		const cleared = new Set<string>([...WORKSPACE_LOCAL_KEYS, ...WORKSPACE_SESSION_KEYS]);
		for (const key of [...persisted, ...local].filter((k) => k !== 'showNotification'))
			expect(cleared.has(key), key).toBe(true);
		const ai = readFileSync(join(SRC, 'lib', 'components', 'AiOnboarding', 'aiOnboardingState.svelte.ts'), 'utf-8');
		for (const [, key] of ai.matchAll(/_STORAGE_KEY = '([^']+)'/g)) expect(cleared.has(key), key).toBe(true);
	});

	it('loads the target page fully and tells the other tabs', async () => {
		const other = new BroadcastChannel(WORKSPACE_CHANNEL);
		const received: unknown[] = [];
		other.onmessage = (event) => received.push(event.data);
		localStorage.setItem('tableStates', 'x');
		const win = fakeWindow();
		completeWorkspaceSwitch('/', win);
		expect(localStorage.getItem('tableStates')).toBeNull();
		expect(win.location.assign).toHaveBeenCalledWith('/');
		await tick();
		expect(received).toEqual([{ type: WORKSPACE_SWITCHED, tab: WORKSPACE_TAB_ID }]);
		other.close();
	});
});

describe('P6-T11 other tabs and the back button (Q-P6-5, Q-P6-10)', () => {
	it('another tab switching makes this tab reload', async () => {
		const win = fakeWindow();
		const stop = watchWorkspaceSwitches(win);
		const sender = new BroadcastChannel(WORKSPACE_CHANNEL);
		sender.postMessage('something else');
		await tick();
		expect(win.location.reload).not.toHaveBeenCalled();
		sender.postMessage({ type: WORKSPACE_SWITCHED, tab: 'another-tab' });
		await tick();
		expect(win.location.reload).toHaveBeenCalledTimes(1);
		sender.close();
		stop();
	});

	it('the switching tab does not reload itself: it loads the page it switched to', async () => {
		// found by P6-T15: the tab's own watcher received the message and reloaded the current page,
		// cancelling the navigation (on the selection page: reload, open again, reload, ...)
		const win = fakeWindow();
		const stop = watchWorkspaceSwitches(win);
		completeWorkspaceSwitch('/analytics', win);
		await tick();
		expect(win.location.assign).toHaveBeenCalledWith('/analytics');
		expect(win.location.reload).not.toHaveBeenCalled();
		stop();
	});

	it('a page restored from the back-forward cache reloads; a normal show does not', () => {
		const win = fakeWindow();
		const stop = watchWorkspaceSwitches(win);
		const show = (persisted: boolean) => {
			const event = new Event('pageshow') as any;
			event.persisted = persisted;
			win.dispatchEvent(event);
		};
		show(false);
		expect(win.location.reload).not.toHaveBeenCalled();
		show(true);
		expect(win.location.reload).toHaveBeenCalledTimes(1);
		stop();
		show(true);
		expect(win.location.reload).toHaveBeenCalledTimes(1); // removed on clean-up
	});

	it('the app layout installs the watcher; the switcher and the selection page use the switch', () => {
		const layout = readFileSync(join(SRC, 'routes', '(app)', '+layout.svelte'), 'utf-8');
		expect(layout).toContain('onMount(() => watchWorkspaceSwitches())');
		for (const file of [join('lib', 'components', 'SideBar', 'WorkspaceSwitcher.svelte'),
			join('routes', '(app)', 'workspaces', '+page.svelte')]) {
			const text = readFileSync(join(SRC, file), 'utf-8');
			expect(text, file).toContain('completeWorkspaceSwitch(result.data.location)');
			expect(text, file).toMatch(/method="POST"/);
		}
		const header = readFileSync(join(SRC, 'lib', 'components', 'SideBar', 'SideBarHeader.svelte'), 'utf-8');
		expect(header).toContain('<WorkspaceSwitcher />');
	});
});
