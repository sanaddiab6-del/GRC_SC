# Multi-tenancy Phase 5 — Administration interface (design, Step A)

| | |
|---|---|
| Specification | "Multi-Tenant Architecture Transformation Requirements" v1.0 (7 Dec 2026): §17 phase 5 ("Administration interface: tenant creation, entity creation, user and permission management"), §9 (administration interfaces), §2 (platform level; "must not automatically gain unrestricted access to confidential tenant business records"), §3 (tenant creation), §4 (entity management), §5 (user and membership management), §6 (RBAC; "enforced by the backend, not only by hiding frontend buttons"); also §13, §14 (tests), §15 (reuse) |
| Branch | `feature/multi-tenant` (pushed as a backup only; no further push in this phase) |
| Base | Phase 4 accepted with the review corrections, `e6885d0` (tag `mt-phase4`) |
| Status | **Approved on 2026-12-14** with the answers in §13; implementation follows §12. |
| Rules | Test DB only; no push, no deploy; no change to live data, containers or volumes. Phase 3 isolation must stay intact. Nothing that is not in the specification; where it is silent, an open question (§11), and any default that adds something is marked **[ADDS]**. |

---

## 1. Scope

### 1.1 In Phase 5 (§17 phase 5, §9)

| §9 item | Where in this design |
|---|---|
| Platform administration: tenant and entity management | §3.1, §3.2 |
| User and membership management | §3.3 |
| Role and capability management | §3.4 |
| Module configuration | §3.5 |
| Administrative audit history | §3.6 |
| Tenant-level organization: entities, organizational units and hierarchy, positions, user positions and assignments, entity-specific permissions | §4 |

### 1.2 Not in Phase 5 (§17 assigns them elsewhere)

| Item | Spec | Phase |
|---|---|---|
| Workspace selection after login, switching, entity selection | §8 | 6 |
| Tenant-aware and entity-aware GRC module screens | §10 | 7 |
| Platform-level reporting, "monitoring platform operations" (§2), entity dashboards ("view entity-specific dashboards and GRC records", §4) | §11, §2, §4 | 8 |
| Mapping the existing domains and data to tenants | §12 | 9 |

### 1.3 Principle

Phase 5 is **screens over the API that Phases 2–4 already built and tested**. Every action on a screen calls the existing tenancy API, which calls the existing services, which check the actor's permission again (deny by default, §6). The screens make no authorization decision of their own: they never hide or allow something as the only protection, and they never compute a tenant, scope or role locally. Missing backend pieces are kept to the two read endpoints and one permission in §7.

---

## 2. What exists, and what is missing

| Need | Exists (backend, tested) | Exists (frontend) | Missing |
|---|---|---|---|
| Create tenant (§3) | `POST /api/tenancy/tenants/provision/` → `services.provision_tenant` (atomic; name, identifier, initial admin = existing user (X1), status, default entity name (X2), modules) | — | Screen |
| Tenant status, name, modules | `POST tenants/{id}/status/`, `PATCH tenants/{id}/` | — | Screen |
| Entities (§4) | `entities/` create, rename, `status` (Phase 4) | — | Screen |
| Memberships (§5) | `memberships/` create, update (roles, all_entities, entities, modules), `status`, delete; `?entity=` filter | — | Screen |
| Units, positions, assignments | `units/`, `positions/`, `position-assignments/` (Phase 4) | — | Screens |
| User accounts | `/api/users/` (existing; `add_user` is held by the platform Administrator only) | Users list and form (`/users`, `UserForm.svelte`) | Nothing: reused |
| Roles and their capabilities | Roles are built in (startup sync); the roles API exists only in the enterprise edition, which this installation does not run | `RoleForm.svelte`, `roles` model entry (enterprise only) | A read-only list of the roles a membership may hold and what each allows (§7.2) |
| Module list | `tenancy/modules.py` registry (spec §10 list) | — | The same read-only endpoint (§7.2) |
| Administrative audit history | Entries written by django-auditlog; tenant id in `additional_data` since Phase 3 (Q-P3-7). **No API reads them** (Phase 3 §6) | — | A read endpoint (§7.1) and a screen |
| Selected tenant for tenant data | `X-Tenant-Id` header, validated per request by `TenantContextMiddleware` (active membership + active tenant, otherwise 403) | **Never sent** by the frontend today | See §4.1 (Q-P5-1) |

---

## 3. Platform administration interface (§9, first list)

Shown to users who hold the platform administration permissions on the root folder (today: the `BI-UG-ADM` group, Administrator role). Section in the sidebar: **"Platform administration"**.

### 3.1 Tenants (§2 platform level, §3)

| Screen | Action | API (existing) |
|---|---|---|
| Tenants list | name, identifier, status, default entity, modules, created | `GET /api/tenancy/tenants/` |
| Create tenant | Form with exactly the §3 fields: **name**, **unique identifier**, **initial administrator** (picker over existing user accounts, X1), **status** (active / suspended / archived), **default entity** name (required, X2), **available modules** (from the registry). One submit = one `provision` call; the service is atomic, so a failure leaves nothing (§3). Errors shown as returned by the API (duplicate identifier or name, invalid module, …). | `POST /api/tenancy/tenants/provision/` |
| Tenant detail | Name and modules editable; status actions (activate, suspend, archive; leaving `archived` only for the platform administrator, Q-P2-4); its entities (§3.2) and memberships (§3.3) | `PATCH tenants/{id}/`, `POST tenants/{id}/status/` |

No tenant deletion (not in the specification).

### 3.2 Entities of a tenant (§4)

From the tenant detail: list, create, rename, activate / suspend / archive (Phase 4 rules E1–E5, Q-P4-2: the platform administrator may do it too). No delete (Q-P4-15), no transfer to another tenant (§4). API: `entities/` (Phase 4).

### 3.3 Users and memberships (§5)

- **User accounts** (identity): the existing Users screen (`/users`), unchanged. Creating an account stays a platform-administrator act (only that role holds `add_user`). §5 "separate user identity from tenant membership" is already the data model (Phase 2).
- **Memberships** (per tenant, from the tenant detail): user, status, roles, entity scope (all entities, or selected entities), module capabilities. Create, change, suspend / reactivate, delete. API: `memberships/` (Phase 2, Phase 4 rule Q-P4-10: an entity with position assignments cannot be taken out of a scope, and a membership with assignments cannot be deleted; the screen shows the API's message).
- "Permissions" separate from roles: through roles only (Q-P2-10). "Engagement or project scope": still deferred (Q-P2-11); the screen shows nothing for it.

### 3.4 Roles and capabilities (§9)

In this installation roles are the built-in ones; the platform has no role editor outside the enterprise edition, and memberships accept only the six built-in roles of Q-P2-8 (Tenant Administrator, Entity Administrator, Analyst, Approver, Reader, Auditee). Phase 5 therefore offers:

- a **read-only roles screen**: each role a membership may hold, with the capabilities (permissions) it grants, grouped by model — so an administrator can see what a role allows before giving it (§7.2 endpoint);
- **assigning** roles and module capabilities to a membership (§3.3).

Creating or editing roles is not offered (Q-P5-3).

### 3.5 Module configuration (§2 "configuring available modules for each tenant", §5 "module capabilities")

- Tenant level: the tenant's available modules (tenant detail, `PATCH tenants/{id}/ {modules}`), platform administrator only.
- Membership level: the member's module capabilities, a subset of the tenant's (membership form). Enforcement exists since Phase 3 (B4, Q-P3-13).
- The existing platform feature flags (`/settings`) are not changed.

### 3.6 Administrative audit history (§2 "reviewing administrative audit logs", §9)

A list of audit entries (time, actor, action, object type, object, changes) with filters on time range, actor, object type and tenant. Read-only. Backend: §7.1. What each level sees: §6.

---

## 4. Tenant-level organization management (§9, second list)

Shown to members whose roles hold the organization permissions in that tenant (Tenant Administrator: every entity; Entity Administrator: the entities in their scope, Phase 4 §7). Section in the sidebar: **"Organization management"**, then the tenant (a member of several tenants picks it from their own memberships, `GET /api/tenancy/tenants/` already returns only those, B7).

| Screen | Action | API (existing) | Who (enforced by the API) |
|---|---|---|---|
| Entities | list, create, rename, status | `entities/` | Tenant Administrator (tenant-wide) |
| Units and hierarchy | tree per entity (parent–child, several levels); create, rename, move within the entity, delete (no sub-units, no assignments) | `units/?entity=` | Tenant Administrator; Entity Administrator in scope |
| Positions | per entity: create, rename, description, delete (nobody holds it) | `positions/?entity=` | as units |
| User positions and assignments | per unit: who holds which position; assign a member (only members whose scope covers the entity are offered, `memberships/?entity=`), remove | `position-assignments/`, `memberships/?entity=` | Tenant Administrator (Q-P5-5 for Entity Administrators) |
| Entity-specific permissions | per entity: the members whose scope covers it, with their roles and module capabilities; add or remove the entity from a member's scope, change roles | `memberships/?entity=`, `PATCH memberships/{id}/` | Tenant Administrator (membership permissions are on the tenant folder, Phase 2 §9.4) |
| Tenant audit history | the tenant's entries (§6) | §7.1 | Q-P5-6 |

"Entity-specific responsibilities" (§4) are the entity's positions and their holders (Q-P4-5): the Positions and Assignments screens. "Entity-specific permissions" (§9) are the membership's entity scope with its roles: one membership per user and tenant (Phase 2), so a member has the same roles in every entity of their scope (Q-P5-4).

### 4.1 Selected tenant on these screens

Units, positions and assignments are tenant data (not B7-exempt, Phase 4 §7): the API returns them only when a tenant is selected (B3) through `X-Tenant-Id`, which the frontend never sends today, and the workspace interface that will send it is Phase 6.

Proposal (Q-P5-1): the organization screens carry the tenant in their URL (`/organization/{tenant id}/…`); their server-side loads and actions send `X-Tenant-Id: {tenant id}` on their own API calls only. The backend validates it on every call exactly as today (active membership in an active tenant, otherwise 403); the frontend decides nothing. Every other screen of the application stays as it is until Phase 6.

---

## 5. Authorization boundary between platform administration and tenant GRC operations (§9)

| | Platform administration | Tenant administration and GRC operations |
|---|---|---|
| Who | Holders of the Administrator role on the root (`BI-UG-ADM`) | Tenant members, through their memberships (generated RoleAssignments on tenant/entity folders) |
| What | Tenancy administration rows only: tenants, entities, memberships (B7), user accounts (B6 root exception), roles reference, administrative audit history | The tenant's organization and GRC records, within the member's scope, roles and modules (B1–B4) |
| How it is enforced | Backend: B7 lets the root administrator reach the three tenancy administration models; B1 keeps every tenant folder out of reach without a membership; the middleware refuses `X-Tenant-Id` without an active membership | Backend: B1–B4, entity status E2, Phase 4 services |
| UI | "Platform administration" section | "Organization management" section, and the existing GRC screens |

A platform administrator who needs tenant data must be given a membership; that is explicit and audited (Q-P3-3).

**Separate administration application: not needed.** §9 allows one "if required by the existing architecture or security model". Neither requires it:

1. The boundary is enforced in the backend on every request (B1–B7, middleware, services), whatever screen or client sends it. A second application would not add a check; a platform administrator using the same application still cannot read tenant records.
2. Both levels already share one identity, one session (Knox token) and one API namespace (`/api/tenancy/`); a second application would duplicate login, MFA, session handling, translations and styles.
3. §15: "do not introduce a completely new architecture when the existing platform can be safely extended".

The separation is therefore: different permissions, different API endpoints, different screen sections, and the backend rules above.

---

## 6. What the platform administrator sees in these screens (§2)

| Can see and manage | Cannot see |
|---|---|
| Tenants: name, identifier, status, modules, default entity | Any GRC record of a tenant (assessments, risks, assets, controls, evidence, tasks, …): B1 |
| Entities: name, status (B7) | Units, positions, assignments (tenant data, Phase 4 P4-T10) |
| Memberships: user, roles, entity scope, modules, status (B7) | Tenant dashboards, reports, search results (B1) |
| User accounts directory (B6 root exception) | Audit entries of tenant business records or organization structure (§7.1) |
| Roles and capabilities reference | Anything through the organization screens: the middleware refuses the tenant header without a membership (403) |
| Administrative audit history: entries of tenants, entities, memberships (and their scope rows, Q-P5-10) and user accounts | — |

---

## 7. Backend additions (the only ones)

### 7.1 Audit history read endpoint

`GET /api/tenancy/audit-log/` (read-only; list; filters: time range, actor, object type, tenant), over `auditlog.LogEntry`:

- **Platform administrator** (`view_logentry` on the root): entries whose content type is in the administration set: `tenancy.tenant`, `tenancy.tenantentity`, `tenancy.tenantmembership` (with its roles), `iam.user`; and `tenancy.membershipentityscope` if Q-P5-10 is approved. Never entries of other models, so the changes of confidential records are not shown (§2).
- **Tenant level** (with a selected tenant, §4.1): entries whose `additional_data.tenant_id` is the selected tenant (Q-P3-7), for the roles of Q-P5-6.
- Anyone else: nothing (deny by default). Entries of another tenant: never.

New permission use: `auditlog.view_logentry` (exists, created by Django) added to the Administrator role list and to the role(s) of Q-P5-6 in `core/startup.py`. No schema change.

### 7.2 Membership roles and modules reference

`GET /api/tenancy/catalogue/` (read-only): the module registry (key, label) and the roles a membership may hold (name, display name, permission codenames grouped by model). It reads `tenancy.modules.MODULES` and `services.MEMBERSHIP_ROLE_NAMES`, so the screens never repeat these lists. Visible to anyone who may create or change memberships or tenants.

### 7.3 Not changed

Services, models, migrations, the RBAC engine, the boundary rules and every existing endpoint stay as they are. No migration in Phase 5. The only other backend change is the audit registration of Q-P5-10, if approved.

---

## 8. Frontend: reuse versus new (§15)

### 8.1 Reused

| Existing | Used for |
|---|---|
| The SvelteKit application, its `(app)/(internal)` layout, login, MFA and session (`hooks.server.ts` adds the token to every API call) | All Phase 5 screens; no second application (§5) |
| Sidebar (`navData.ts`), its permission filter | Two new sections; the filter is convenience only, the API decides |
| `ModelTable` with a source built by the page's own load (as the action-plan and EBIOS pages already do) | Every list |
| Form components (`Form.svelte` with superforms + zod, `TextField`, `Select`, `Checkbox`, `AutocompleteSelect`), `Modals` (confirmations), flash messages and toasts, `Breadcrumbs`, `TreeView` (unit hierarchy) | Every form and action |
| Users screen and `UserForm` | User accounts (§3.3) |
| Styles (Skeleton, Tailwind, `ciso-theme.css`) and translations (Paraglide; English and Arabic keys added, other locales fall back as today) | Look and language |

### 8.2 New

| New | Reason |
|---|---|
| Route folders `routes/(app)/(internal)/platform-admin/…` and `routes/(app)/(internal)/organization/[tenant]/…`, each page with its own server load and actions | The tenancy API is not the generic one: writes are `PATCH` only (generic forms send `PUT`), creation is the `provision` action, status is its own action, input fields differ from the read fields. The tenancy models are therefore **not** added to the generic model map (`crud.ts`), so the generic create / edit / batch paths never reach them (batch-action was closed in the Phase 4 review for the same reason). |
| Zod schemas for the tenancy forms (in `schemas.ts`) | Shape of the input only (required fields, types); every rule stays in the services |
| Three small view components: tenant form, membership form (roles, scope, modules), unit tree | No existing component edits a scope or a module subset |

---

## 9. Tests

### 9.1 Backend (pytest, test DB)

| Test | Source | What |
|---|---|---|
| P5-T1 Audit history, platform | §2, §9 | The platform administrator sees entries of tenants, entities, memberships (scope rows if Q-P5-10) and user accounts; **no** entry of a GRC record, unit, position or assignment of any tenant, even with every filter |
| P5-T2 Audit history, tenant | §2, §7 | With NCSC selected, an authorized NCSC administrator sees NCSC entries only; Banking Group entries never appear (filters, ids); without the permission or the tenant header: refused / empty; header for a tenant without membership: 403 |
| P5-T3 Catalogue | §9 | Returns exactly the registry modules and the six membership roles with their permissions; it is read-only (POST/PATCH/DELETE refused) |
| P5-T4 Sweep | §14 cross-tenant API | The Phase 3/4 sweep (P3-T2/T3, P4-T11) runs over the two new routes with marked audit entries in both tenants: no leak; the 89 known server errors unchanged |
| P5-T5 Full suite | §14 regression | The same 488 failing ids, no new failure |

### 9.2 Frontend (vitest, run locally with Node; no container)

| Test | Source | What |
|---|---|---|
| P5-T6 Every action calls the API | §6 "enforced by the backend" | For each server action and load of the new pages: the expected endpoint, method and body; an API refusal (400/403/404) is shown as returned; **no action decides a permission locally** (the test feeds a 403 and checks the action reports it instead of skipping the call) |
| P5-T7 Selected tenant from the URL only | §7 "must not rely on untrusted tenant identifiers supplied by the frontend" | The organization pages send `X-Tenant-Id` equal to the URL tenant, only on their own calls; no other page sends it |
| P5-T8 No generic path | §6 | The tenancy models are absent from the generic model map; the generic routes do not match them |
| P5-T9 Baseline | regression | The existing vitest suite: same results as before Phase 5 (baseline measured before the first code commit) |

### 9.3 End to end (§13, §14)

| Test | What |
|---|---|
| P5-T10 Scenario through the screens | Platform administrator creates NCSC (default entity Ministry of Finance) and Banking Group (Bank A) with the create-tenant form; a failure in the middle leaves nothing (§3); NCSC Tenant Administrator creates Ministry of Health, the §13 units and sub-units, positions, assignments, and scopes a Ministry of Finance user; Banking Group administrator sees none of it; the platform administrator sees no unit, position, assignment or record and gets 403 on the organization screens; suspending a membership removes that tenant only (§5, §14 "membership suspension and permission revocation") |
| How | Playwright against an isolated, throw-away stack (Q-P5-7) |

§14: "A successful frontend demonstration alone is not sufficient": P5-T6 and P5-T7 check the screens call the API, and the API tests of Phases 2–4 plus P5-T1–T5 check the rules.

---

## 10. Rollback

- Code: revert the Phase 5 commits. No migration, no data written by Phase 5 code, so nothing to undo in the database.
- `view_logentry` rows added to roles by the startup sync stay after a revert, as recorded for Phase 2 (T13); they are harmless without the endpoint.
- Phase 3 isolation and Phase 4 behaviour unchanged (P5-T4, P5-T5).

---

## 11. Open questions (the specification is silent)

| # | Question | Proposed default | Note |
|---|---|---|---|
| Q-P5-1 | How do the organization screens select the tenant before the Phase 6 workspace interface exists? | Tenant id in the URL of those screens; their server-side calls send `X-Tenant-Id`; the backend validates it as today (§4.1) | Alternative: build these screens in Phase 6 together with workspace selection |
| Q-P5-2 | Who creates user accounts? | The platform administrator, on the existing Users screen (unchanged); tenant administrators manage memberships of existing members only | **[ADDS]** if tenant administrators should create or invite accounts (not stated) |
| Q-P5-3 | "Role and capability management": view and assign, or also create and edit roles? | View the built-in roles and their capabilities, assign them to memberships (§3.4); no role editor | **[ADDS]** if a role editor is wanted: custom roles were left out of memberships (Q-P2-8), and the platform has no role editor outside the enterprise edition |
| Q-P5-4 | "Entity-specific permissions": the membership's entity scope with its roles (same roles in every entity of the scope), or different roles per entity? | Entity scope with the membership's roles (the Phase 2 model) | **[ADDS]** per-entity roles would change the Phase 2 membership model |
| Q-P5-5 | May an Entity Administrator assign positions in their entities? They hold the assignment permissions (Phase 4) but cannot list memberships (membership permissions are on the tenant folder) | Assignments through the screen for Tenant Administrators; Entity Administrators manage units and positions, and see and remove assignments | **[ADDS]** if Entity Administrators should assign: a read endpoint of the members covering their entities would be added |
| Q-P5-6 | Who sees the tenant audit history? | Tenant Administrators with tenant-wide scope only (an entry stores the tenant, not the entity, Q-P3-7) | Alternative: also Entity Administrators, which needs the entity on each entry **[ADDS]** |
| Q-P5-7 | End-to-end test (P5-T10): run Playwright against an isolated throw-away stack (own network, tmpfs database, the branch code mounted read-only, as P3-T18 / P4-T12), with the Vite dev server run locally? | Yes; nothing live is touched and everything is removed at the end | Alternative: backend and vitest tests only |
| Q-P5-8 | Audit retention (Q-P3-8): the existing jobs delete audit entries older than 90 days and prune by count; §2 asks for administrative audit history | Unchanged in Phase 5 (no retention change is specified); recorded here | **[ADDS]** if retention should change |
| Q-P5-9 | §6 lists example roles (Compliance Manager, Risk Manager, GRC Officer, …) that differ from the built-in roles | Not created: the list is "example roles"; the six built-in membership roles stay (Q-P2-8) | **[ADDS]** if they should be created |
| Q-P5-10 | A membership's entity scope is stored in `MembershipEntityScope` rows, which django-auditlog does not record today (only `TenantMembership` with its roles is registered), so scope changes are missing from the administrative audit history | Register `MembershipEntityScope` with django-auditlog, so the history shows who added or removed an entity from a member's scope (§2 "reviewing administrative audit logs", §5 entity scope) | Adds audit entries only; no schema change. Alternative: leave scope changes out of the history |

---

## 12. Implementation order after approval (one commit each, tests in the same commit)

1. Backend: catalogue endpoint (§7.2) and audit-log endpoint with `view_logentry` (§7.1); P5-T1–P5-T3; sweep extended (P5-T4).
2. Frontend baseline (P5-T9 measured), sidebar sections, route skeletons, the tenant header helper of §4.1 (P5-T7, P5-T8).
3. Platform administration: tenants (list, create, detail, status, modules), entities (P5-T6 for these actions).
4. Platform administration: memberships, roles and capabilities, audit history.
5. Organization management: entities, units tree, positions.
6. Organization management: assignments, entity-specific permissions, tenant audit history.
7. P5-T10 end to end (if Q-P5-7 is approved), P5-T5 full suite, report and STOP.

---

## 13. Decisions recorded on 2026-12-14 (design approval)

| Question | Decision |
|---|---|
| Q-P5-1 | **Approved.** Until the Phase 6 workspace interface, the organization screens take the tenant id from the URL and send `X-Tenant-Id`; the backend validates it on every request as today (spec §7). |
| Q-P5-10 | **Approved.** `MembershipEntityScope` is registered in the audit log. Required by §9 (administrative audit history) and §2 (each tenant has its own audit history); not an addition. |
| Q-P5-2 … Q-P5-6, Q-P5-8, Q-P5-9 ([ADDS]) | **Strict defaults; nothing is added.** Accounts are created by the platform administrator on the existing Users screen (Q-P5-2); roles are viewed and assigned, no role editor (Q-P5-3); entity-specific permissions = the membership's entity scope with its roles (Q-P5-4); assignments through the screens by Tenant Administrators (Q-P5-5); tenant audit history for tenant-wide Tenant Administrators only (Q-P5-6); audit retention unchanged (Q-P5-8); the §6 example roles are not created (Q-P5-9). |
| Q-P5-7 | **Approved.** Playwright end-to-end test (P5-T10) on a temporary isolated stack, as P4-T12. Before starting it, the available memory is checked; if it is not enough, the live containers are not stopped or restarted: stop and report instead. |
| Implementation (step 1), password hashes | **Decided 2026-12-14:** the audit log stores a user account's password field (a hash) in an entry's changes. The audit-history endpoint (§7.1) returns it masked (`"***"`): the entry still shows that the password changed; stored entries and the audit registration are unchanged. |
| Implementation (step 1), role id in the catalogue | **Decided 2026-12-14:** the membership API takes roles by id, so each role of `GET /api/tenancy/catalogue/` (§7.2) also returns its `id`. Read-only; same six roles and same visibility. |
| Implementation (step 7, found by P5-T10), tenants of the caller's memberships | **Decided 2026-12-15 (option A):** §4 assumed `GET /api/tenancy/tenants/` returns a member's tenants; it returned only tenants where the caller holds `view_tenant` on the tenant folder, so an Entity Administrator (permissions on entity folders) saw no tenant and could not open the organization screens. `tenants/` list and retrieve now also return the tenants of the caller's own memberships, with the same rule as the tenant header (`middleware.tenant_selectable`: active membership in an active tenant). Read only (update, status and provision unchanged), and such rows carry only id, identifier, name, status and modules. Administrators' rows are unchanged. |

## 14. Known pre-existing issue — not fixed

Found while building the P5-T10 stack (2026-12-15). It predates multi-tenancy and is **not fixed**; no migration was changed.

- **Symptom:** an empty database cannot be migrated. `manage.py migrate` (also run by `startup.sh`) stops at `core.0152_fix_library_import_defaults` with `column "outcomes_definition" of relation "core_framework" does not exist`. The post-migrate startup sync therefore never runs: no built-in roles or user groups, and `createsuperuser` fails (`BI-UG-ADM` missing).
- **Cause:** `0152` (commit abeb7fc, "Fix library import defaults") is raw SQL that alters and back-fills `core_framework.outcomes_definition`, `editing_version`, `editing_history`, `field_visibility` and `core_requirementnode.display_mode`. No migration in the repository creates these columns (`core/migrations` has no `0149`; it goes from `0148` to `0150`), and the models do not declare `outcomes_definition`, `field_visibility` or `display_mode`.
- **Live database:** `0152` is recorded as applied (2026-11-22), and the columns it alters do not exist there. Read-only check of `django_migrations` and `information_schema.columns`; nothing was changed.
- **Effect:** a new installation from the repository fails at its first migration. Existing databases are not affected. The test suite is not affected (it runs with `--nomigrations`).
- **What Phase 5 did:** only on the throw-away P5-T10 database (tmpfs, removed afterwards), `migrate core 0152 --fake` was run before finishing the migrations, which matches the state of the live database. This is the `fix` step of `frontend/tests/e2e/stack/stack.sh`. It is a test-environment workaround, not a fix.
- **Not decided here:** how to repair it (for example, restore the missing `0149`, or make `0152` skip absent columns). That needs its own decision and a check on a restored copy of the live database.
