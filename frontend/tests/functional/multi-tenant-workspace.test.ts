/**
 * Multi-tenancy Phase 6, P6-T15 (docs/multi_tenant_phase6_design.md §9.3): workspace selection,
 * switching and entity selection through the screens, against the isolated throw-away stack.
 *
 * Data: `stack.sh demo` then `stack.sh workspaces` (tests/e2e/stack/workspaces.py): NCSC (Ministry
 * of Finance, Ministry of Health), Banking Group (Bank A), one applied control per entity, and
 * - multi@e2e.test: Reader in NCSC (all entities) and in Banking Group (Bank A);
 * - mof-only@e2e.test: Reader in NCSC, Ministry of Finance only;
 * - legacy@e2e.test: no membership, Domain Manager of the existing domain "Legacy Domain".
 * Environment: E2E_BASE_URL (frontend), E2E_PASSWORD.
 *
 * §14: the backend rules are checked by P6-T1..P6-T7; this scenario checks that the screens carry
 * the selection, show it, and drop it when the backend refuses it.
 */
import { expect, test, type Page } from '@playwright/test';

const PASSWORD = process.env.E2E_PASSWORD ?? '';
const USERS = {
	admin: 'admin@e2e.test',
	multi: 'multi@e2e.test',
	mofOnly: 'mof-only@e2e.test',
	legacy: 'legacy@e2e.test'
};
const ALL_ENTITIES = 'All authorized entities';
const WORKSPACE_GONE = 'This workspace is no longer available to you.';
const ENTITY_GONE = 'This entity is no longer available to you.';
const MOF = 'MoF E2E control';
const MOH = 'MoH E2E control';
const BANK = 'Bank A E2E control';
const LEGACY = 'Legacy E2E control';
const ids: Record<string, string> = {};
const ncscIds: string[] = []; // NCSC tenant and entity ids, as the selection list gives them

test.describe.configure({ mode: 'serial' });

async function login(page: Page, email: string) {
	await page.context().clearCookies();
	await page.goto('/login');
	await page.getByTestId('form-input-username').fill(email);
	await page.getByTestId('form-input-password').fill(PASSWORD);
	await page.getByTestId('login-btn').click();
	await page.waitForURL((url) => !url.pathname.startsWith('/login'));
	// the platform administrator's first-login dialog (fresh stack): skipped as in P5-T10
	await page.context().addCookies([
		{ name: 'show_first_login_modal', value: 'false', url: new URL(page.url()).origin, secure: true }
	]);
	await page.waitForLoadState('networkidle');
}

/** The applied controls the list endpoint returns for `search` (the list's own search, `?search=`). */
async function controls(page: Page, search = 'E2E control'): Promise<string[]> {
	const response = await page.request.get(`/applied-controls?search=${encodeURIComponent(search)}`, {
		headers: { accept: 'application/json' }
	});
	expect(response.status()).toBe(200);
	return (await response.json()).results.map((c: any) => c.name).sort();
}

/** The dashboard's "Controls / Total (all categories)" card (summary tab, from get_metrics). */
async function dashboardCount(page: Page): Promise<number> {
	await page.goto('/analytics');
	const card = page.locator('#summary a[href="/applied-controls/"]').first();
	await expect(card).toBeVisible({ timeout: 60000 });
	return Number(((await card.textContent()) ?? '').match(/\d+/)?.[0]);
}

async function current(page: Page, workspace: string, entity?: string) {
	await expect(page.getByTestId('workspace-current-name')).toHaveText(workspace);
	if (entity) await expect(page.getByTestId('workspace-current-entity')).toHaveText(entity);
}

async function openOnSelectionPage(page: Page, name: string) {
	await expect(page).toHaveURL(/\/workspaces/);
	// retried: a click before hydration posts the form without JavaScript and stays on the page
	// (the Vite dev server hydrates slowly); a click on the hydrated page loads the next page
	await expect(async () => {
		if (!new URL(page.url()).pathname.startsWith('/workspaces')) return;
		await page.getByTestId('workspace-item').filter({ hasText: name }).getByTestId('workspace-open').click();
		await page.waitForURL((url) => !url.pathname.startsWith('/workspaces'), { timeout: 15000 });
	}).toPass({ timeout: 90000 });
	await page.waitForLoadState('networkidle');
	await current(page, name);
}

/** Opens the switcher menu (retried: a click before hydration does nothing) and clicks `target`. */
async function fromSwitcher(page: Page, testId: string, name?: string) {
	const target = name
		? page.getByTestId(testId).filter({ hasText: name })
		: page.getByTestId(testId);
	await expect(async () => {
		if (!(await page.getByTestId('workspace-menu').isVisible())) {
			await page.getByTestId('workspace-current').click();
		}
		await expect(target).toBeVisible({ timeout: 3000 });
	}).toPass({ timeout: 30000 });
	await target.click();
	await page.waitForURL((url) => !url.pathname.startsWith('/workspaces'));
	await page.waitForLoadState('networkidle');
}

async function confirm(page: Page) {
	await page.locator('.modal-form').getByRole('button', { name: /submit/i }).click();
}

/** Platform administrator: changes a status on the tenant page (tenant, entity or membership). */
async function setStatus(admin: Page, tenant: string, status: string, row?: { section: string; name: string }) {
	await admin.goto(`/platform-admin/tenants/${ids[tenant]}`);
	await admin.waitForLoadState('networkidle');
	if (row) {
		const line = admin.getByTestId(row.section).getByRole('row', { name: new RegExp(row.name) });
		await line.getByTestId(`status-${status}`).click();
		await confirm(admin);
		// the table translates the value when a key exists ("active" shows as "Active")
		await expect(line).toContainText(new RegExp(status, 'i'));
	} else {
		await admin.getByTestId('tenant-status').locator('..').getByTestId(`status-${status}`).click();
		await confirm(admin);
		await expect(admin.getByTestId('tenant-status')).toHaveText(status);
	}
}

test('1. two-tenant user: the selection page lists exactly NCSC and Banking Group, NCSC opens', async ({ page }) => {
	await login(page, USERS.multi);
	await expect(page).toHaveURL(/\/workspaces/);
	await expect(page.getByTestId('workspace-name')).toHaveText(['Banking Group', 'NCSC']);
	await expect(page.getByTestId('workspace-legacy')).toHaveCount(0); // Q-P6-3: no existing domains
	const rows = await (await page.request.get('/workspaces/list')).json();
	for (const row of rows) ids[row.name] = row.id;
	const ncsc = rows.find((r: any) => r.name === 'NCSC');
	ncscIds.push(ncsc.id, ...ncsc.entities.map((e: any) => e.id));
	expect(ncsc.entities.map((e: any) => e.name).sort()).toEqual(['Ministry of Finance', 'Ministry of Health']);

	await openOnSelectionPage(page, 'NCSC');
	await current(page, 'NCSC', ALL_ENTITIES);
	expect(await controls(page)).toEqual([MOF, MOH]);
	await page.goto('/applied-controls');
	await expect(page.locator('body')).toContainText(MOF);
	await expect(page.locator('body')).toContainText(MOH);
	await current(page, 'NCSC', ALL_ENTITIES); // the switcher is on every page
});

test('2. Ministry of Finance narrows lists, search and dashboard counts; all entities brings them back', async ({ page }) => {
	await login(page, USERS.multi);
	await openOnSelectionPage(page, 'NCSC');
	expect(await dashboardCount(page)).toBe(2);

	await fromSwitcher(page, 'workspace-entity', 'Ministry of Finance');
	await current(page, 'NCSC', 'Ministry of Finance');
	expect(await controls(page)).toEqual([MOF]);
	expect(await controls(page, 'MoH')).toEqual([]); // search
	expect(await dashboardCount(page)).toBe(1);
	await page.goto('/applied-controls');
	await expect(page.locator('body')).toContainText(MOF);
	await expect(page.locator('body')).not.toContainText(MOH);

	await fromSwitcher(page, 'workspace-entity-all');
	await current(page, 'NCSC', ALL_ENTITIES);
	expect(await controls(page)).toEqual([MOF, MOH]);
	expect(await dashboardCount(page)).toBe(2);
});

test('3. switching to Banking Group: nothing of NCSC, back button, the other tab follows', async ({ page, context }) => {
	await login(page, USERS.multi);
	await openOnSelectionPage(page, 'NCSC');
	const other = await context.newPage(); // a second tab of the same session
	await other.goto('/applied-controls');
	await expect(other.locator('body')).toContainText(MOF);
	await page.goto('/applied-controls');
	await expect(page.locator('body')).toContainText(MOF);

	await fromSwitcher(page, 'workspace-switch-to', 'Banking Group');
	await current(page, 'Banking Group', ALL_ENTITIES);

	// back button: the NCSC page is not shown again (Q-P6-10)
	await page.goBack();
	await page.waitForLoadState('networkidle');
	await current(page, 'Banking Group');
	await expect(page.locator('body')).toContainText(BANK);
	await expect(page.locator('body')).not.toContainText(/MoF E2E control|MoH E2E control|NCSC|Ministry of/);

	// the other tab reloads into Banking Group (Q-P6-5)
	await expect(other.getByTestId('workspace-current-name')).toHaveText('Banking Group');
	await expect(other.locator('body')).toContainText(BANK);
	await expect(other.locator('body')).not.toContainText(/MoF E2E control|MoH E2E control/);

	// lists, search, dashboard: no NCSC name or id
	expect(await controls(page)).toEqual([BANK]);
	expect(await controls(page, 'MoF')).toEqual([]);
	expect(await dashboardCount(page)).toBe(1);
	await expect(page.locator('body')).not.toContainText(/NCSC|Ministry of/);
	const raw = await (
		await page.request.get('/applied-controls', { headers: { accept: 'application/json' } })
	).text();
	expect(raw).not.toMatch(/NCSC|Ministry of|MoF|MoH/);
	for (const id of ncscIds) expect(raw).not.toContain(id);
	await other.close();
});

test('4. Ministry of Finance-only user: the one workspace opens at once, only Ministry of Finance', async ({ page }) => {
	await login(page, USERS.mofOnly);
	await expect(page).not.toHaveURL(/\/workspaces/); // Q-P6-2
	await current(page, 'NCSC', ALL_ENTITIES);
	const rows = await (await page.request.get('/workspaces/list')).json();
	expect(rows.map((r: any) => [r.name, r.entities.map((e: any) => e.name)])).toEqual([
		['NCSC', ['Ministry of Finance']]
	]);
	await expect(async () => {
		if (!(await page.getByTestId('workspace-menu').isVisible())) await page.getByTestId('workspace-current').click();
		await expect(page.getByTestId('workspace-switch-to')).toHaveText(['NCSC'], { timeout: 3000 });
	}).toPass({ timeout: 30000 });
	await expect(page.getByTestId('workspace-entity')).toHaveCount(0); // nothing else to choose
	expect(await controls(page)).toEqual([MOF]);
});

test('5. suspensions made in another session send the user back, the other workspace keeps working', async ({ page, browser }) => {
	const adminContext = await browser.newContext();
	const admin = await adminContext.newPage();
	await login(admin, USERS.admin);

	// a suspended entity: the entity is dropped, the workspace stays, with the message (decision of
	// 2026-12-15, finding 1: the flash message is loaded once, by the (app) layout)
	await login(page, USERS.multi);
	// the tenant ids, also when this test runs on its own (test 1 collects them too)
	for (const row of await (await page.request.get('/workspaces/list')).json()) ids[row.name] = row.id;
	await openOnSelectionPage(page, 'NCSC');
	await fromSwitcher(page, 'workspace-entity', 'Ministry of Health');
	await current(page, 'NCSC', 'Ministry of Health');
	await setStatus(admin, 'NCSC', 'suspended', { section: 'tenant-entities', name: 'Ministry of Health' });
	await page.goto('/applied-controls');
	await expect(page.getByTestId('toast').first()).toContainText(ENTITY_GONE);
	await current(page, 'NCSC', ALL_ENTITIES);
	expect(await controls(page)).toEqual([MOF]);
	await setStatus(admin, 'NCSC', 'active', { section: 'tenant-entities', name: 'Ministry of Health' });

	// a suspended membership: back to the selection page with the message; Banking Group, the only
	// workspace left, is opened at once (Q-P6-2)
	const visited: string[] = [];
	page.on('framenavigated', (frame) => {
		if (frame === page.mainFrame()) visited.push(new URL(frame.url()).pathname);
	});
	await setStatus(admin, 'NCSC', 'suspended', { section: 'tenant-memberships', name: USERS.multi });
	await page.goto('/applied-controls');
	await page.waitForURL((url) => url.pathname === '/applied-controls' && visited.includes('/workspaces'));
	await page.waitForLoadState('networkidle');
	await current(page, 'Banking Group');
	// decision of 2026-12-15 (finding 2): the message is still shown on the page that opened
	await expect(page.getByTestId('toast').first()).toContainText(WORKSPACE_GONE);
	expect(await controls(page)).toEqual([BANK]);
	await setStatus(admin, 'NCSC', 'active', { section: 'tenant-memberships', name: USERS.multi });

	// a suspended tenant: the same, NCSC is the one left
	visited.length = 0;
	await setStatus(admin, 'Banking Group', 'suspended');
	await page.goto('/applied-controls');
	await page.waitForURL((url) => url.pathname === '/applied-controls' && visited.includes('/workspaces'));
	await page.waitForLoadState('networkidle');
	await current(page, 'NCSC');
	await expect(page.getByTestId('toast').first()).toContainText(WORKSPACE_GONE);
	expect(await controls(page)).toEqual([MOF, MOH]);
	await setStatus(admin, 'Banking Group', 'active');
	await adminContext.close();
});

test('6. platform administrator without membership: no selection page, platform screens, no tenant record', async ({ page }) => {
	await login(page, USERS.admin);
	await expect(page).not.toHaveURL(/\/workspaces/);
	await expect(page.getByTestId('workspace-switcher')).toHaveCount(0);
	expect((await page.goto('/platform-admin/tenants'))?.status()).toBe(200);
	await expect(page.getByRole('row', { name: /NCSC/ })).toBeVisible();
	await expect(page.getByRole('row', { name: /Banking Group/ })).toBeVisible();
	const names = await controls(page);
	expect(names.filter((n) => [MOF, MOH, BANK].includes(n))).toEqual([]);
});

test('7. legacy user without membership: nothing changes', async ({ page }) => {
	await login(page, USERS.legacy);
	await expect(page).not.toHaveURL(/\/workspaces/);
	await expect(page.getByTestId('workspace-switcher')).toHaveCount(0);
	expect(await controls(page)).toEqual([LEGACY]);
	await page.goto('/applied-controls');
	await expect(page.locator('body')).toContainText(LEGACY);
});
