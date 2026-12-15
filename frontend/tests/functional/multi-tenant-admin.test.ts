/**
 * Multi-tenancy Phase 5, P5-T10 (docs/multi_tenant_phase5_design.md §9.3): the spec §13 scenario
 * through the administration screens, against an isolated throw-away stack (Q-P5-7).
 *
 * Environment: E2E_BASE_URL (frontend), E2E_PASSWORD (password of the seeded accounts below).
 * The accounts are created beforehand by the platform administrator (Q-P5-2, existing Users
 * screen / identity); every tenancy object is created here through the new screens.
 *
 * Phase 6 (docs/multi_tenant_phase6_design.md §5, Q-P6-8): the organization screens open in the
 * selected workspace. A member with one workspace has it opened at login (Q-P6-2); a URL naming
 * another tenant than the selected workspace goes to the selection page, which lists only the
 * user's own workspaces (before Phase 6 the same URL answered 403).
 */
import { expect, test, type Page } from '@playwright/test';

const PASSWORD = process.env.E2E_PASSWORD ?? '';
const USERS = {
	admin: 'admin@e2e.test',
	ncsc: 'ncsc-admin@e2e.test',
	bank: 'bank-admin@e2e.test',
	mof: 'mof-user@e2e.test'
};
const MODULE = 'Compliance management, framework libraries and compliance assessments';
const ids: Record<string, string> = {};

test.describe.configure({ mode: 'serial' });

async function login(page: Page, email: string) {
	await page.context().clearCookies();
	await page.goto('/login');
	await page.getByTestId('form-input-username').fill(email);
	await page.getByTestId('form-input-password').fill(PASSWORD);
	await page.getByTestId('login-btn').click();
	await page.waitForURL((url) => !url.pathname.startsWith('/login'));
	// an administrator without domains gets the existing first-login dialog (fresh stack): skip it,
	// as its "Skip for now" does, by clearing the cookie the login sets
	await page.context().addCookies([
		{ name: 'show_first_login_modal', value: 'false', url: new URL(page.url()).origin, secure: true }
	]);
	// Phase 6: one workspace is opened directly from the selection page (Q-P6-2)
	await page.waitForLoadState('networkidle');
}

/** Phase 6: the selection page lists exactly `names` (the user's own workspaces). */
async function expectWorkspaceChoices(page: Page, names: string[]) {
	await expect(page).toHaveURL(/\/workspaces/);
	await expect(page.getByTestId('workspace-name')).toHaveText(names);
}

async function pick(page: Page, scope: Page | ReturnType<Page['locator']>, field: string, label: string) {
	const box = scope.getByTestId(`form-input-${field.replaceAll('_', '-')}`);
	const option = box.getByRole('option', { name: label, exact: true }).first();
	const selected = box.getByRole('list', { name: 'selected options' });
	let preselected = false;
	// retried: a click that lands before hydration opens nothing
	await expect(async () => {
		// a required field with a single option is selected (and disabled) by AutocompleteSelect itself
		if (((await selected.textContent()) ?? '').includes(label) && (await box.locator('.multiselect.disabled').count()) > 0) {
			preselected = true;
			return;
		}
		if (!(await option.isVisible())) {
			await box.getByRole('textbox').click();
			await box.getByRole('textbox').fill(label);
		}
		await expect(option).toBeVisible({ timeout: 2000 });
	}).toPass({ timeout: 30000 });
	if (preselected) return;
	await option.click();
	await page.keyboard.press('Escape');
}

async function confirm(page: Page) {
	await page.locator('.modal-form').getByRole('button', { name: /submit/i }).click();
}

async function createTenant(page: Page, name: string, identifier: string, admin: string, entity: string) {
	const form = page.getByTestId('create-tenant');
	await form.getByTestId('form-input-name').fill(name);
	await form.getByTestId('form-input-identifier').fill(identifier);
	await pick(page, form, 'initial_admin', admin);
	await form.getByTestId('form-input-default-entity-name').fill(entity);
	await pick(page, form, 'modules', MODULE);
	await form.getByTestId('create-tenant-submit').click();
}

async function openTenant(page: Page, name: string): Promise<string> {
	await page.goto('/platform-admin/tenants');
	await page.getByRole('row', { name: new RegExp(name) }).getByTestId('open-tenant').click();
	await page.waitForURL(/\/platform-admin\/tenants\/[0-9a-f-]{36}$/);
	return page.url().split('/').pop()!;
}

async function addMembership(page: Page, email: string, role: string, entity: string) {
	const section = page.getByTestId('tenant-memberships');
	const form = section.getByTestId('membership-form').last();
	await pick(page, form, 'user', email);
	await pick(page, form, 'roles', role);
	await pick(page, form, 'entities', entity);
	await pick(page, form, 'modules', MODULE);
	await form.getByTestId('save-membership').click();
	await expect(section.getByRole('row', { name: new RegExp(email) })).toBeVisible();
}

test('platform administrator creates NCSC and Banking Group with the create-tenant form', async ({ page }) => {
	await login(page, USERS.admin);
	await page.goto('/platform-admin/tenants');
	await createTenant(page, 'NCSC', 'ncsc', USERS.ncsc, 'Ministry of Finance');
	await expect(page.getByRole('row', { name: /NCSC/ })).toBeVisible();
	await createTenant(page, 'Banking Group', 'banking-group', USERS.bank, 'Bank A');
	await expect(page.getByRole('row', { name: /Banking Group/ })).toBeVisible();

	// a refused creation (duplicate identifier) leaves nothing: the API answer is shown
	await createTenant(page, 'NCSC copy', 'ncsc', USERS.ncsc, 'Other entity');
	await expect(page.getByTestId('create-tenant')).toContainText(/identifier|exists/i);
	await page.goto('/platform-admin/tenants');
	await expect(page.getByRole('row', { name: /NCSC copy/ })).toHaveCount(0);
	const rows = await page.request.get('/platform-admin/data/tenants');
	const tenants = (await rows.json()).results.map((t: any) => t.name).sort();
	expect(tenants).toEqual(['Banking Group', 'NCSC']);

	ids.ncsc = await openTenant(page, 'NCSC');
	await addMembership(page, USERS.mof, 'Entity Administrator', 'Ministry of Finance');
	ids.bank = await openTenant(page, 'Banking Group');
	await addMembership(page, USERS.mof, 'Entity Administrator', 'Bank A');
});

test('NCSC Tenant Administrator builds the §13 organization', async ({ page }) => {
	await login(page, USERS.ncsc);
	await page.goto('/organization'); // Phase 6: opens in the selected workspace (NCSC)
	await expect(page.getByTestId('organization-tenant-name')).toHaveText('NCSC');

	// entity
	await page.getByTestId('organization-entities').getByTestId('form-input-name').fill('Ministry of Health');
	await page.getByTestId('create-entity').click();
	await expect(page.getByRole('row', { name: /Ministry of Health/ })).toBeVisible();

	// units and sub-units of Ministry of Finance
	await page.getByTestId('organization-tab-units').click();
	await page.waitForURL(/\/units(\?|$)/);
	const units = page.getByTestId('organization-units');
	await units.getByTestId('form-input-name').last().fill('Cybersecurity Department');
	await units.getByTestId('create-unit').click();
	await expect(units.getByRole('row', { name: /Cybersecurity Department/ })).toBeVisible();
	await units.getByTestId('form-input-name').last().fill('SOC');
	await units.getByTestId('form-input-parent').last().selectOption({ label: 'Cybersecurity Department' });
	await units.getByTestId('create-unit').click();
	await expect(units.getByRole('row', { name: /SOC/ })).toBeVisible();
	await expect(units.getByTestId('unit-tree')).toContainText('Cybersecurity Department');
	await expect(units.getByTestId('unit-tree')).toContainText('SOC');

	// position and assignment
	await page.getByTestId('organization-tab-positions').click();
	await page.waitForURL(/\/positions(\?|$)/);
	const positions = page.getByTestId('organization-positions');
	await positions.getByTestId('form-input-name').last().fill('Head of SOC');
	await positions.getByTestId('create-position').click();
	await expect(positions.getByRole('row', { name: /Head of SOC/ })).toBeVisible();

	await page.getByTestId('organization-tab-assignments').click();
	await page.waitForURL(/\/assignments(\?|$)/);
	await page.getByTestId('entity-picker').locator('select[name="unit"]').selectOption({ label: 'SOC' });
	await page.waitForURL(/unit=/);
	const assignments = page.getByTestId('organization-assignments');
	await pick(page, assignments, 'membership', USERS.mof);
	await pick(page, assignments, 'position', 'Head of SOC');
	await assignments.getByTestId('create-assignment').click();
	await expect(assignments.getByRole('row', { name: new RegExp(USERS.mof) })).toBeVisible();

	// entity-specific permissions: add Ministry of Health to the member's scope, then remove it
	await page.getByTestId('organization-tab-permissions').click();
	await page.waitForURL(/\/permissions(\?|$)/);
	await page.getByTestId('entity-picker').locator('select[name="entity"]').selectOption({ label: 'Ministry of Health' });
	await page.waitForURL(/entity=/);
	const permissions = page.getByTestId('organization-permissions');
	await permissions.getByTestId('other-members').getByRole('button').first().click();
	await confirm(page);
	await expect(permissions.getByRole('row', { name: new RegExp(USERS.mof) })).toBeVisible();
	await permissions.getByRole('row', { name: new RegExp(USERS.mof) }).getByRole('button', { name: /remove/i }).click();
	await confirm(page);
	await expect(permissions.getByRole('row', { name: new RegExp(USERS.mof) })).toHaveCount(0);
});

test('Banking Group administrator sees none of it', async ({ page }) => {
	await login(page, USERS.bank);
	await page.goto('/organization');
	await expect(page.getByTestId('organization-tenant-name')).toHaveText('Banking Group');
	await page.goto(`/organization/${ids.ncsc}/units`);
	await expectWorkspaceChoices(page, ['Banking Group']); // NCSC is not offered
	await expect(page.locator('body')).not.toContainText(/Cybersecurity Department|Ministry of Health/);
	for (const kind of ['units', 'positions', 'position-assignments', 'entities', 'audit-log']) {
		const response = await page.request.get(`/organization/${ids.bank}/data/${kind}`);
		const text = await response.text();
		expect(text).not.toMatch(/Cybersecurity Department|Head of SOC|Ministry of Health|"SOC"/);
	}
});

test('platform administrator sees no organization data and is refused the organization screens', async ({ page }) => {
	await login(page, USERS.admin);
	await page.goto(`/organization/${ids.ncsc}/entities`);
	await expectWorkspaceChoices(page, []); // no membership: no workspace at all
	await expect(page.getByTestId('workspace-none')).toBeVisible();
	await page.goto('/platform-admin/audit-log');
	const audit = await page.request.get('/platform-admin/data/audit-log');
	expect(audit.status()).toBe(200);
	const entries = (await audit.json()).results;
	expect(entries.length).toBeGreaterThan(0);
	expect(JSON.stringify(entries)).not.toMatch(/Cybersecurity Department|Head of SOC|"SOC"/);
	for (const entry of entries) {
		expect(['tenancy.tenant', 'tenancy.tenantentity', 'tenancy.tenantmembership', 'tenancy.membershipentityscope', 'iam.user']).toContain(entry.object_type);
	}
});

test('suspending a membership removes that tenant only', async ({ page }) => {
	await login(page, USERS.admin);
	await page.goto(`/platform-admin/tenants/${ids.ncsc}`);
	const row = page.getByTestId('tenant-memberships').getByRole('row', { name: new RegExp(USERS.mof) });
	await row.getByTestId('status-suspended').click();
	await confirm(page);
	await expect(row).toContainText('suspended');

	await login(page, USERS.mof); // only Banking Group is left: opened directly
	await page.goto('/organization');
	await expect(page.getByTestId('organization-tenant-name')).toHaveText('Banking Group');
	await page.goto(`/organization/${ids.ncsc}/units`);
	await expectWorkspaceChoices(page, ['Banking Group']);
	expect((await page.goto(`/organization/${ids.bank}/units`))?.status()).toBe(200);
});
