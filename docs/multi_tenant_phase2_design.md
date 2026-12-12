# Multi-tenancy, Phase 2: Multi-tenancy foundation (design, Step A)

| Item | Value |
|---|---|
| Specification | "Multi-Tenant Architecture Transformation Requirements" v1.0 (7 Dec 2026): §17 phase 2, §2, §3, §5 (and §7, §12, §15, §16 where they constrain the design) |
| Phase 2 scope (§17) | "Tenant models, memberships, provisioning and default entities." |
| Inputs | Phase 1 report `docs/multi_tenant_phase1_inventory.md` (commit 8f6ba3e) |
| Decisions applied | D1 on-premises installation, local AI · D2 multi-tenancy is the priority · D3 this proposal · D4 domain→tenant mapping deferred to Phase 9 |
| Branch / environment | `feature/multi-tenant`, local only. Test database only. No push, no deployment. |
| Status | **Design approved 2026-12-09 with the answers in §9; strict alternatives X1–X3 approved (§9.5). Implemented (commits 818032d..ea88840) and accepted 2026-12-12; differences from this design in §10.** |

Rule used throughout: anything the specification does not state is marked **Not specified** and listed in §8 of this document. Each "proposed" choice below needs approval. The rest of Phase 2 scope is left to the phases §17 assigns it to:
- entity management beyond the default entity: Phase 4/5;
- the admin UI: Phase 5;
- the workspace selector: Phase 6;
- full RBAC/isolation: Phase 3.

---

## 1. How Tenant and Entity are represented (D3)

### 1.1 Constraints from the specification and Phase 1

| Source | Constraint |
|---|---|
| §15 | "Do not introduce a completely new architecture when the existing platform can be safely extended." Reuse existing components. |
| §16 | The result must not be "simply a single-tenant platform with additional folders, workspace names or frontend filters". |
| §19 | Identify what exists, verify it, implement only what is missing. |
| §2 / §3 | A tenant has a unique identifier, a name, a status (active / suspended / archived), an initial administrator, a default entity and available modules. |
| §4 | Every entity belongs to exactly one tenant; cross-tenant entity relationships and transfers are prohibited. |
| §7 | Tenant association "either directly or through a securely enforced ownership relationship"; DB constraints against invalid relationships. |
| §2 (OU) | An organizational unit must not automatically be treated as a separate entity or tenant. |
| Phase 1 | Every business record in 97 tables is already scoped by `folder`. All querysets, object checks, exports, notifications and AI helpers filter through `RoleAssignment` on folders. Folders carry none of the tenant attributes (no status, identifier, modules or membership). `tprm.Entity` is the third-party register (suppliers, DORA fields; the built-in "main" entity plus 3 suppliers live). |

### 1.2 Options considered

| Option | Description | Verdict |
|---|---|---|
| A. Folders only | A tenant = top-level domain folder; an entity = sub-folder | **Rejected.** This is exactly what §16 excludes. Folders have no status, identifier, modules or memberships (§2, §3, §5). |
| B. New isolation layer | A new Tenant model plus a `tenant_id` column on every business table, with new query filtering everywhere | **Rejected for Phase 2.** It replaces the working folder-based scoping (§15), changes 97 existing tables, and touches existing data, which D4 forbids in this phase. Whether a denormalised tenant column or row-level security is added later is a Phase 3 question (Q7 from Phase 1). |
| C. Reuse `tprm.Entity` as the organizational entity | Attach tenants to the existing third-party Entity model | **Rejected.** It would mix the organization's own entities with its supplier register. The live suppliers would look like scopes. The model is folder content, not a scope. |
| **D. New first-class models anchored to the existing folder tree (proposed)** | New `Tenant` and `TenantEntity` models, each bound one-to-one to a folder. Existing records keep their `folder` FK; the folder is the "securely enforced ownership relationship" of §7. Access is granted only through new `TenantMembership` objects, which generate the existing `RoleAssignment`s. | **Proposed.** |

### 1.3 Proposed representation (option D)

```
Platform  = the existing Global (root) folder + platform administrators
Tenant    = new model tenancy.Tenant        ─1:1─> Folder (DOMAIN, parent = root)        "tenant folder"
Entity    = new model tenancy.TenantEntity  ─1:1─> Folder (DOMAIN, parent = tenant folder) "entity folder"
Records   = unchanged: every business record keeps its folder FK → entity folder → entity → tenant
Membership= new model tenancy.TenantMembership (user × tenant), the source of truth for access in a tenant
           └─ generates RoleAssignment rows (existing RBAC engine), linked in tenancy.MembershipRoleAssignment
```

Why this meets the constraints:
- **§15 reuse.** No existing query, check, export, notification or AI path changes in Phase 2. Records placed in an entity folder are scoped by the same engine that already isolates the 8 domains.
- **§16 not just folders.** Tenant and entity are real objects. Each has an identifier, status, modules, memberships and DB constraints. A folder is only their storage anchor.
- **§4 one tenant per entity.** `TenantEntity.tenant` is non-null and immutable. DB constraints keep the entity folder under the tenant folder's id pair (see §1.4).
- **§2 organizational units** will not be folders (Phase 4). So a unit can never become a separate scope by accident.
- **D4.** The 8 existing domains get no Tenant in Phase 2. They stay "legacy, unassigned" until Phase 9.

Name choice: `TenantEntity` (not `Entity`) avoids a clash with `tprm.Entity` and with the existing `/entities` UI route, which belongs to TPRM.

Code placement (proposed): a new Django app `backend/tenancy/` (models, service, serializers, views, migrations, tests). Its URLs go under `/api/tenancy/`. Keeping it a separate app means:
- no existing `iam` or `core` table is altered;
- removing the app (rollback) removes only its own tables (§6).

### 1.4 Models (Phase 2)

**`tenancy.Tenant`**

| Field | Type | Rule | Spec |
|---|---|---|---|
| `id` | UUID PK | — | §2 "unique identifier" (internal) |
| `identifier` | slug, 3–63 chars, `[a-z0-9-]` | Unique, case-insensitive (`UniqueConstraint(Lower("identifier"))`); **immutable** after creation | §2, §3 "unique tenant identifier" |
| `name` | text ≤ 200 | Required. Also the tenant folder's name (folder names are unique among siblings, so it cannot equal an existing domain's name) | §2 "organization name", §3 |
| `status` | `active` / `suspended` / `archived` | Default `active` | §2, §3 |
| `folder` | OneToOne → `iam.Folder`, `on_delete=PROTECT` | Top-level DOMAIN folder created by provisioning; never an existing folder | §7 anchor |
| `default_entity` | FK → `TenantEntity`, nullable at DB level, `PROTECT` | Set inside the provisioning transaction. A composite FK (`default_entity_id`, `id`) → `TenantEntity(id, tenant_id)` guarantees the default entity belongs to this tenant | §3 "default entity", §4 |
| `modules` | JSON list of module keys | Every key must be in the module registry (§2.3 below) | §2, §3 "available modules" |
| `created_at`, `updated_at`, `created_by` (FK user, `SET_NULL`) | — | — | §2 audit |

**`tenancy.TenantEntity`**

| Field | Type | Rule | Spec |
|---|---|---|---|
| `id` | UUID PK | — | |
| `tenant` | FK → `Tenant`, `PROTECT`, immutable | Exactly one tenant | §4 |
| `name` | text ≤ 200 | Unique per tenant (case-insensitive) | §4 |
| `status` | `active` / `suspended` / `archived` | Default `active`. Only stored in Phase 2; behaviour comes in Phase 4/5 | §4 |
| `folder` | OneToOne → `iam.Folder`, `PROTECT` | DOMAIN folder whose parent is the tenant folder | §7 |
| `created_at`, `updated_at` | — | — | |
| DB | `UNIQUE (id, tenant_id)` (target of the composite FKs) | | §7 |

The rule "entity folder's parent = tenant folder" cannot be a plain CHECK constraint (it spans tables). It is enforced in the service and in model `clean()`, and tested. A DB trigger is a Phase 3 option (Q-P2-9).

**`tenancy.TenantMembership`** is in §4 below.

---

## 2. Tenant fields required by §2 and §3

### 2.1 Field list

| §3 item | Where | Notes |
|---|---|---|
| Tenant name | `Tenant.name` | |
| Unique tenant identifier | `Tenant.identifier` (+ UUID `id`) | Immutable |
| Initial administrator | A `TenantMembership` created during provisioning, with the tenant-administrator role (§4.4) and scope "all entities" | Existing user, or a new user created inside the transaction **without** sending mail (§3.2) |
| Tenant status | `Tenant.status` | Initial value `active` or `suspended`; `archived` at creation: Q-P2-3 |
| Default entity | `Tenant.default_entity` → `TenantEntity` created in the same transaction | Name given by the administrator; when omitted, the tenant name (proposed) |
| Available modules | `Tenant.modules` | Subset of the registry |

### 2.2 Status in Phase 2

| Status | Effect in Phase 2 (proposed) |
|---|---|
| `active` | Members hold their generated RoleAssignments. |
| `suspended` | All generated RoleAssignments of the tenant's memberships are removed in one transaction. Membership rows are kept, so reactivation regenerates them. |
| `archived` | Same as suspended. Records are kept. Whether archived is reversible and whether anyone keeps read access is **Not specified** (Q-P2-4). |

This uses only the existing RBAC engine. The access effect is real in Phase 2, with no change to `iam`. The full test matrix ("Membership suspension and permission revocation") stays in Phase 3.

### 2.3 Module registry (decided in §9.3: the §10 modules)

- §2/§3 require "available modules" per tenant but do not list them. The only existing module switch is the platform `feature-flags` row (Phase 1).
- Proposed: the registry is the set of existing feature-flag keys. No invented module names.
- Which keys count as "modules" is Q4 (Phase 1). Phase 2 only stores and validates the list. Enforcement (authorization factor 5 "enabled modules", §6) is Phase 3.
- How a tenant module combines with the platform flag is **Not specified** (Q-P2-5). The D1 note proposes effective = platform flag **and** tenant module.

---

## 3. Atomic provisioning (§3)

### 3.1 What is created in one transaction

The service `tenancy.services.provision_tenant(...)` runs inside a single `transaction.atomic()`:

1. Validate the input: identifier format and uniqueness, name, status, module keys, initial-admin input, caller permission. No write happens before validation passes.
2. Create the tenant folder: `Folder(name=tenant name, parent=root, content_type=DOMAIN, create_iam_groups=False)`.
3. Create the `Tenant` row (default_entity still empty).
4. Create the default entity folder: `Folder(name=entity name, parent=tenant folder, DOMAIN, create_iam_groups=False)`.
5. Create the `TenantEntity` row and set `Tenant.default_entity`.
6. Initial administrator: use the existing user, or create a user with `mailing=False`.
7. Create the `TenantMembership` (status `active`, tenant-administrator role, scope all entities, modules = the tenant's modules).
8. Generate its `RoleAssignment`(s) (perimeter = tenant folder, recursive) and the `MembershipRoleAssignment` link rows.
9. Write audit entries (django-auditlog, registered for the new models).
10. **After commit only** (`transaction.on_commit`): the welcome/invitation mail for a newly created user, if mail is configured.

Not created (proposed):
- The existing per-domain default groups (`create_default_ug_and_ra`). That function puts RoleAssignments in the root folder, and access in a tenant must come from memberships (§5). Whether tenants also need default groups: Q-P2-6.

### 3.2 How a failure leaves nothing behind

| Hazard (Phase 1 finding) | Handling |
|---|---|
| Domain creation today is not atomic (F8: folder saved, groups created outside one transaction) | Provisioning does not use `FolderViewSet.perform_create`. Every step is inside the one `atomic()` block. |
| `User.objects.create_user` sends mail synchronously | Called with `mailing=False`; the mail goes out in `on_commit`, so a rolled-back tenant sends nothing. |
| The RBAC cache bumps its version row inside the caller's transaction (`iam/snapshot_cache.py:82-91`) and keeps a per-process snapshot. After a rollback, a snapshot built from uncommitted rows could match a version number that another process commits later. | On any exception, the service calls `clear_local()` on the folder, role, group and assignment caches, then re-raises. Tested. |
| Unique-name clash with an existing domain folder (folder names are unique among siblings) | Detected in validation. If it still happens at insert time, the transaction rolls back. |
| Concurrent provisioning with the same identifier | The DB unique constraint makes one of them fail; its transaction rolls back. |

Atomicity test (§6): a failure is injected after each of steps 2–8. Each time, the row counts of `tenancy_*`, `iam_folder`, `iam_user`, `iam_roleassignment`, `iam_roleassignment_perimeter_folders` and `iam_usergroup` must equal the "before" counts, no mail is sent, and no phantom folder is visible through the RBAC cache.

### 3.3 Who may provision

- The `add_tenant` permission on the root folder. It is added to `ADMINISTRATOR_PERMISSIONS_LIST` (`core/startup.py:780`), which the platform re-syncs into the built-in Administrator role on every start.
- Checked in the backend (§6), never only in the UI.
- Phase 1 finding F2 (the Administrator sees all business records, including new tenants') is **not** changed in Phase 2. It belongs to Phase 3 (Q-P2-1).

---

## 4. Membership separate from user identity (§5)

### 4.1 Model `tenancy.TenantMembership`

| Field | Type | Rule | §5 item |
|---|---|---|---|
| `id` | UUID PK | | |
| `user` | FK → `iam.User`, `PROTECT` | Users stay global identities, as today | identity separate from membership |
| `tenant` | FK → `Tenant`, `PROTECT` | `UNIQUE (user, tenant)`: one membership per user per tenant, any number of tenants per user | "belong to multiple tenants" |
| `folder` | FK → `iam.Folder` | Always the tenant folder: composite FK (`tenant_id`, `folder_id`) → `Tenant(id, folder_id)`. It lets the existing RBAC engine scope memberships by folder (`get_accessible_object_ids` uses `folder`). | §7 |
| `status` | `active` / `suspended` | Default `active`. Other states: Q-P2-7 | "membership status" |
| `roles` | M2M → `iam.Role` | Allowed: built-in roles except Administrator, which stays platform-level (§9), and Third-party respondent (Q-P2-8). Custom roles: Q5. | "roles" |
| `all_entities` | bool | `true` = whole tenant (current and future entities) | "entity scope" |
| `entities` | M2M → `TenantEntity` through `MembershipEntityScope(membership, entity, tenant)` | Composite FKs (`membership_id`, `tenant_id`) and (`entity_id`, `tenant_id`) make a cross-tenant scope impossible at DB level. Must be empty when `all_entities` is true, and non-empty otherwise. | "entity scope", §4 |
| `modules` | JSON list | Must be a subset of `tenant.modules`. Stored in Phase 2, enforced in Phase 3. | "module capabilities" |
| `created_at`, `updated_at`, `created_by` | | | audit |

**Not in Phase 2:**
- "Permissions" as a separate per-membership list. §5 lists "Roles" and "Permissions" separately but does not say how they differ. Proposed: permissions come only through roles (Q-P2-10).
- "Engagement or project scope where applicable". The spec does not say which objects. Deferred (Q-P2-11).

### 4.2 Generated RoleAssignments (reuse of the existing RBAC engine)

For an active membership in an active tenant, the service `sync_membership(membership)` keeps exactly these rows:

- one `RoleAssignment` per role, with `user = membership.user`, `role`, `folder = tenant folder`, `is_recursive = True`, `builtin = False`;
- `perimeter_folders` = `[tenant folder]` if `all_entities`, else the selected entity folders;
- a link row `MembershipRoleAssignment(membership, role_assignment)`, with a OneToOne on the role assignment.

Each RoleAssignment save or delete calls the existing `invalidate_assignments_cache()`. The service deletes per object, never with `QuerySet.delete()`, which would skip the invalidation.

`sync_membership` runs on:
- membership create, update and delete;
- membership suspend and reactivate;
- tenant suspend, archive and reactivate.

When the membership or the tenant is not active, it removes all generated rows. Every change runs in one transaction.

Known limit (to Phase 3/5): an existing admin screen for role assignments could still edit a generated row directly. Phase 2 tests detect drift: re-running `sync_membership` restores the expected rows.

### 4.3 One user in several tenants (§5)

- One membership per tenant, each with its own status, roles, scope and modules.
- Admin in tenant A ≠ admin in tenant B. The generated perimeters are limited to each tenant's own folder, so no RoleAssignment ever spans two tenant folders.
- Suspending the membership in A removes only A's generated rows. The user's memberships elsewhere and their legacy domain assignments are untouched.

### 4.4 Tenant administrator in Phase 2 (superseded by §9.2: dedicated roles)

- §6 lists "Tenant Administrator" and "Entity Administrator" as example roles; no such built-in role exists.
- Proposed for Phase 2, reusing the existing role: the built-in **Domain manager** role in a membership with `all_entities = true` acts as the tenant administrator; with selected entities it acts as the entity administrator.
- Membership management permissions (`add/change/delete/view_tenantmembership`) are added to the Domain manager and Administrator permission lists. They act only on the folder where they are held, so a legacy domain manager cannot reach a tenant, and an entity-scoped manager cannot change tenant-wide memberships.
- Whether dedicated built-in roles are created instead is a Phase 3 decision (Q-P2-2).

### 4.5 API in Phase 2 (backend only; the UI is Phase 5)

| Endpoint | Who | Purpose |
|---|---|---|
| `POST /api/tenancy/tenants/provision/` | `add_tenant` on root | §3 workflow (§3.1) |
| `GET /api/tenancy/tenants/`, `GET …/{id}/` | RBAC scoped | List and read |
| `PATCH /api/tenancy/tenants/{id}/` | `change_tenant` | Name and modules; identifier immutable |
| `POST /api/tenancy/tenants/{id}/status/` | `change_tenant` on root | active / suspended / archived (§2.2) |
| `GET /api/tenancy/entities/`, `GET …/{id}/` | RBAC scoped | Read only in Phase 2 |
| `GET/POST/PATCH/DELETE /api/tenancy/memberships/` and `POST …/{id}/status/` | Membership permissions on the tenant folder | §5 |

All views use the existing `BaseModelViewSet` and RBAC permission class (deny by default). The serializer checks do not rely on the fail-open branch F1: `Folder.get_folder` resolves every new model through its `folder` field.

---

## 5. How existing domains and data stay untouched (D4)

| Area | Phase 2 change | Existing rows affected |
|---|---|---|
| Existing tables | **No `ALTER TABLE`** on any existing table; no data migration on existing rows | None |
| New tables | `tenancy_tenant`, `tenancy_tenantentity`, `tenancy_tenantmembership`, `tenancy_tenantmembership_roles`, `tenancy_membershipentityscope`, `tenancy_membershiproleassignment` | — |
| Rows added to existing tables by Django or startup | `django_content_type` (+6), `auth_permission` (+~24), `django_migrations` (+n), `iam_role_permissions` (new permission links for Administrator and Domain manager via the startup sync) | Added rows only; no existing row is changed or deleted |
| The 8 domains, their groups, role assignments, users, records, files | Not read or written by migrations; they get no Tenant | None |
| Existing code paths | Changed only in `INSTALLED_APPS`, `core/urls.py` (one `include`), the two permission lists in `core/startup.py`, and auditlog registration of the new models | No behaviour change for existing objects |
| Live system | Nothing is deployed in Phase 2 | — |

Verification (test environment only): apply the migrations to a restored copy of `before-mt-phase1.dump` (method of Phase 1 §6) and compare every existing table:
- row counts and primary-key sets must be identical;
- the exceptions are the four tables above, whose differences must be additions only.

Visible side effect to note: once a tenant is created in a test DB, its tenant and entity folders appear as domains in existing screens (Folders page, SICO AI domain picker). That is expected until Phases 5–7. Q-P2-12 covers it.

---

## 6. Migrations, tests and rollback

### 6.1 Migrations

| # | Migration | Content | Reversible |
|---|---|---|---|
| 0001 | `tenancy/0001_initial` | The 6 tables, unique constraints, indexes | Yes (drops the tables) |
| 0002 | `tenancy/0002_composite_constraints` | `RunSQL`: `UNIQUE (id, folder_id)` on tenant, `UNIQUE (id, tenant_id)` on entity and membership, plus the composite FKs of §1.4 and §4.1 (Django has no composite FKs) | Yes (`reverse_sql` drops them) |
| 0003 | `tenancy/0003_reverse_cleanup` | No forward action. The reverse action deletes the generated RoleAssignments listed in `membershiproleassignment` (per object, with cache invalidation), then the tenant and entity folders created by provisioning, **only if those folders hold no other records**; otherwise it refuses (§12: never delete data silently) | Yes |

### 6.2 Tests

Tests live in `backend/tenancy/tests/`. They run with the approved separate test DB method (`--create-db`; the live DB is untouched), plus one migration run on a restored dump copy in throwaway containers.

| Test | Source | What it proves |
|---|---|---|
| T1 Provision a tenant: tenant, tenant folder, default entity + folder, initial-admin membership, generated RoleAssignment, audit entries | §14 "Tenant creation and provisioning"; §3 | §3 fields |
| T2 Failure injected after each step 2–8: zero new rows in every listed table, no mail, no phantom folder in the RBAC cache | §3 atomic; §14 provisioning | Atomicity |
| T3 Duplicate identifier (case-insensitive) and name clash with an existing domain: refused, nothing written | §2, §3 | Uniqueness |
| T4 Provisioning by a non-administrator (Domain manager, Reader, unauthenticated): 403 / 401, nothing written | §6 backend enforcement, deny by default | Authorization |
| T5 Default entity: exists, belongs to the tenant, folder under the tenant folder; a cross-tenant default entity is rejected by the DB constraint | §14 "Entity creation"; §4 | Default entity |
| T6 §13 synthetic structure in the test DB: tenants NCSC and Banking Group; entities Ministry of Finance, Ministry of Health, Bank A, Bank B. Creating the extra entities in the test uses the service directly (entity management is Phase 4/5). | §13 | Structure |
| T7 One user with memberships in NCSC and Banking Group; Domain manager (all entities) in NCSC, Reader in Bank A only: the generated perimeters never include the other tenant's folders, and `is_access_allowed` on the other tenant's folders is false | §5; §13 "memberships in both tenants" | Separate memberships |
| T8 Suspend that user's NCSC membership: NCSC rows removed; Banking Group rows and legacy assignments unchanged; reactivation restores them | §5; §14 "Membership suspension and permission revocation" (Phase 2 part) | Revocation |
| T9 Suspend / archive / reactivate a tenant: generated rows of all its memberships removed and restored | §2 status | Tenant status |
| T10 Membership scoped to Ministry of Finance: perimeter = MoF folder only; scoping to an entity of another tenant is refused by the DB | §5 entity scope; §4; §13 "MoF users cannot access MoH" (membership level only; record-level isolation is Phase 3) | Entity scope |
| T11 Module keys outside the registry refused; membership modules must be a subset of the tenant's | §2, §3, §5 | Modules |
| T12 Drift: a generated RoleAssignment deleted or changed outside the service is restored by `sync_membership` | §5 | Consistency |
| T13 Migration on a restored copy of `before-mt-phase1.dump` (tmpfs container, `--network none` except a private test network to a throwaway backend container): every existing table keeps identical counts and PK sets except the four additive tables; then `migrate tenancy zero` returns the database to identical counts | §12; §14 "Data migration and restoration" (schema part) | Existing data untouched |
| T14 Full existing suite (~22 min; baseline 773 passed + 1 known failure) | §14 "Regression testing of existing GRC functionality" | No regression |

§13/§14 items that need later phases are **not** claimed in Phase 2:
- record-level cross-tenant/cross-entity isolation, object-id manipulation, files, search, exports, background jobs, dashboards, AI: Phases 3, 7 and 8;
- workspace switching: Phase 6;
- administrators overseeing ministries through a UI: Phase 5.

### 6.3 Rollback

| Level | How |
|---|---|
| Code | Phase 2 is a series of local commits on `feature/multi-tenant` after `8f6ba3e`. Rollback = `git revert` of those commits (or reset to `8f6ba3e` with approval). Nothing is pushed. |
| Test DB | `migrate tenancy zero` (reverse of 0003 → 0002 → 0001); proven by T13. The pytest DB is dropped after each run anyway. |
| Live | Not deployed in Phase 2. For a later deployment: a new dump before it, image rollback tags, and no reverse migration on a live DB that holds tenant data (restore from the dump instead). |

Estimate after approval: **5–7 working days** (as in Phase 1 §9), STOP for review at the end.

---

## 7. Effects of D1 (on-premises installation, local AI)

| Topic | Effect on the design |
|---|---|
| Who is the platform administrator | The customer's own IT staff, inside their installation. §2 ("platform admins must not automatically see tenant business records") still applies. F2 stays a Phase 3 item. |
| Tenants per installation | Any number (§2), created at runtime with no code change or reinstall (§3). Matches D1. |
| Module availability | An installation has its own platform feature flags, and possibly licence limits. Proposed: effective module = platform flag **and** tenant module (Q-P2-5). |
| Local AI | One local model serves every tenant of the installation. The model keeps no state between requests, but prompts, AI case data and any AI logs on disk must stay tenant-scoped (Phase 8). Phase 2 adds nothing to the AI path. |
| Backups | Whole-installation `pg_dump` stays the customer's backup. Per-tenant backup/export is not in Phase 2 (Q15 from Phase 1). |
| Identity / SSO / mail | One SSO and one SMTP configuration per installation today. Whether tenants need their own is Q11 (Phase 1). Phase 2 assumes the installation-wide ones. |
| Updates / migrations | Each installation runs the migrations itself, so the additive, reversible migrations of §6.1 matter more. |

---

## 8. Open questions (Phase 2), where the specification is silent

| # | Question | Proposed default if approved |
|---|---|---|
| Q-P2-1 | F2: the platform Administrator still sees every tenant's records in Phase 2. Accept until Phase 3? | Yes, fixed in Phase 3 |
| Q-P2-2 | Tenant/Entity Administrator: reuse Domain manager (§4.4), or create dedicated built-in roles? | Reuse in Phase 2; decide in Phase 3 |
| Q-P2-3 | May a tenant be created directly as `archived`? | No (only active or suspended) |
| Q-P2-4 | Is `archived` reversible, and does anyone keep read access to an archived tenant? | Reversible by a platform admin; no member access while archived |
| Q-P2-5 | Which feature flags are "modules" (Q4), and is the effective module = platform flag AND tenant module? | AND |
| Q-P2-6 | Should provisioning also create the existing default groups for tenant/entity folders? | No |
| Q-P2-7 | Membership statuses beyond active/suspended (e.g. invited, revoked)? | Only active / suspended |
| Q-P2-8 | Which roles may be given in a membership (Third-party respondent? custom roles?) | Built-in except Administrator and Third-party respondent |
| Q-P2-9 | Enforce "entity folder under tenant folder" with a DB trigger now, or in Phase 3 with the other DB constraints? | Phase 3 |
| Q-P2-10 | Per-membership "permissions" separate from roles (§5)? | Through roles only |
| Q-P2-11 | "Engagement or project scope where applicable": which objects (SICO engagements, pmbok collections, …)? | Deferred until answered |
| Q-P2-12 | Tenant and entity folders appear in existing domain screens until Phases 5–7. Acceptable in the test DB? | Yes |
| Q-P2-13 | Initial administrator: allow creating a new user during provisioning, or only existing users? | Both; mail only after commit |
| Q-P2-14 | Default entity name when not given: the tenant name? | Yes |
| Q-P2-15 | Is the tenant name unique across tenants (case-insensitive), beyond the folder sibling rule? | Yes (it is the tenant folder name) |

---

## 9. Decisions recorded on 2026-12-09 (design approval)

### 9.1 Answers

| # | Decision |
|---|---|
| Q-P2-1 | Accepted for now (test DB only). The platform-administrator restriction belongs to Phase 3 (§2, §17). |
| Q-P2-2 | Create **dedicated built-in roles** named as in §6: **"Tenant Administrator"** and **"Entity Administrator"**. Their permissions are based on Domain manager. Domain manager is not reused under its own name. Details in §9.2. |
| Q-P2-4 | An archived tenant can be reactivated **only by a platform administrator**. Every status change is written to the administrative audit history (§2). |
| Q-P2-5 | Tenant modules = the modules listed in §10, mapped to the existing feature flags (§9.3). |
| Other questions | Proposed defaults, except a default that adds something not in the specification (§9.4). |

### 9.2 Dedicated roles (Q-P2-2)

| Role (display name, §6) | Built-in | Permissions | Scope given by the membership |
|---|---|---|---|
| Tenant Administrator | yes, created by the startup sync on every installation | The Domain manager permission list, plus the tenancy membership permissions (`add/change/delete/view_tenantmembership`, `view_tenant`, `view_tenantentity`) | `all_entities = true` (tenant folder, recursive) |
| Entity Administrator | yes | The Domain manager permission list, plus `view_tenant`, `view_tenantentity` | Selected entities (entity folders, recursive) |

Consequences, recorded so they are not surprises:
- Membership permissions act on the tenant folder. An Entity Administrator therefore cannot create or change memberships in Phase 2. "Assign authorized users" per entity (§4) comes with Phases 4/5.
- Built-in roles appear in the existing roles list. They are excluded from `create_default_ug_and_ra` because it only creates groups for non-built-in roles.
- The membership role rule (Q-P2-8) becomes: the two new roles plus the built-in Analyst, Approver, Reader and Auditee. Administrator, Domain manager and Third-party respondent are not allowed.

### 9.3 Tenant modules = §10 modules, mapped to existing feature flags (Q-P2-5)

The registry keys are the §10 modules. "Mapped flags" are the existing feature-flag keys whose features belong to that module. A module with no flag today has none: nothing is invented. Storing a tenant's modules is Phase 2; enforcing them (§6 factor 5) is Phase 3.

| Module key | §10 module | Mapped existing feature flags |
|---|---|---|
| `compliance` | Compliance management, framework libraries and compliance assessments | `compliance` |
| `risk_management` | Risk management | `risk_acceptances`, `inherent_risk`, `ebiosrm`, `quantitative_risk_studies`, `scoring_assistant`, `vulnerabilities` |
| `asset_management` | Asset management | none |
| `policy_management` | Policy and procedure management | none |
| `control_management` | Control management | `exceptions` (security exceptions to controls) |
| `evidence_management` | Evidence management | none |
| `findings_remediation` | Findings and remediation | `follow_up` |
| `audits` | Audits | `auditee_mode` (audits run on compliance assessments; that flag stays under `compliance`) |
| `tasks_projects` | Tasks and projects | `tasks`, `project_management` |
| `business_continuity` | Business continuity | `bia` |
| `third_party_risk` | Third-party risk management | `tprm`, `contracts` |
| `dashboards_reports` | Dashboards and reports | `metrology`, `reports`, `advanced_analytics` |
| `ai_assisted_grc` | AI-assisted GRC functionality | none (the SICO AI module is switched by environment settings, not by a feature flag) |

Existing flags **not** mapped to any §10 module stay platform-wide only, because §10 does not list them as modules:
- `privacy`, `personal_data`, `purposes`, `right_requests`, `data_breaches`;
- `incidents`, `xrays`, `organisation_issues`, `organisation_objectives`;
- `validation_flows`, `terminologies`, `outgoing_webhooks`, `comments`, `experimental`;
- `focus_mode`, `campaigns`.

Whether some of them belong to a §10 module (e.g. `incidents` to business continuity, `validation_flows` to audits) is not stated in the specification. They are left unmapped.

Six §10 modules have no flag today: asset, policy, evidence and AI, plus control and audits apart from their sub-feature flags. Phase 3 must decide how "module disabled" is enforced for them.

### 9.4 Defaults that add something not in the specification: STOP

As instructed, these defaults are **not** applied, and implementation has not started. For each, the strict alternative adds nothing.

| # | Proposed default | What it adds beyond the specification | Strict alternative |
|---|---|---|---|
| X1 (Q-P2-13) | Provisioning may **create a new user** as initial administrator, and sends the platform's **welcome mail** after commit | §3 only says the initial administrator is configured. Creating accounts during provisioning and sending mail are not stated. | The initial administrator must be an **existing user**; no mail is sent by provisioning |
| X2 (Q-P2-14) | When no default-entity name is given, use the **tenant name** | An automatic fallback value | The default-entity name is a **required** provisioning input |
| X3 (design §1.4, §4.1) | `created_by` fields on Tenant and TenantMembership | Not listed in §2/§3/§5. The audit history (django-auditlog) already records who created each row. | Drop the fields; rely on the audit history |

Defaults applied because they add nothing (restrictions or existing behaviour only):
- Q-P2-3: no `archived` at creation.
- Q-P2-6: no default groups.
- Q-P2-7: membership status active/suspended only.
- Q-P2-8: allowed roles as in §9.2.
- Q-P2-9: the DB trigger in Phase 3.
- Q-P2-10: permissions through roles only.
- Q-P2-11: engagement/project scope deferred.
- Q-P2-12: tenant and entity folders visible in existing screens in the test DB.
- Q-P2-15: name uniqueness comes from the existing folder rule (case-insensitive among the root's children, `core/base_models.py:34-70`). No new constraint is added.

### 9.5 Strict alternatives approved (2026-12-09)

| # | Decision |
|---|---|
| X1 | The initial administrator must be an **existing user**. Provisioning creates no user and sends no mail. Design §2.1 step 6 and §3.1 step 10 do not apply. |
| X2 | The default-entity name is a **required** provisioning input. There is no fallback. |
| X3 | No `created_by` fields. The audit history (django-auditlog) records who created or changed each row. |

---

## 10. Implementation: differences from this design (accepted 2026-12-12)

Phase 2 was implemented in commits `818032d`..`ea88840` on `feature/multi-tenant` and accepted on 2026-12-12. Results: T1–T13 pass. T14 (full suite) found no regression: the same 488 failing test ids with and without Phase 2. They come from the environment (library imports, network, sandbox), and the extra 50 passes are the tenancy tests. Three points differ from the text above.

| # | Design text | What was implemented or measured | Decision |
|---|---|---|---|
| 1 | §6.2 T13: after `migrate tenancy zero` the database returns to "identical counts". | T13 on a restored copy of `before-mt-phase1.dump`. Nothing that existed before the migration was removed or changed. These rows remain after the rollback: `auditlog_logentry` +9 (the audit history of the test tenant), `auth_permission` +20, `django_content_type` +5, `iam_role` +2 (the two built-in roles), `iam_role_permissions` +608. Django and the startup sync create them, not the tenancy migrations. | **Keep them as they are.** §12 requires the audit log to stay. A cleanup step is not in this design. |
| 2 | §6.1 migration 0003: the reverse deletes the generated RoleAssignments "per object, with cache invalidation". | The reverse is plain SQL. It deletes the generated RoleAssignments, the tenancy rows and the tenant/entity folders, then bumps the `folders` and `iam.assignments` cache versions in `iam_cacheversion`. The ORM version failed inside a migration state ("Must be Folder instance", found by T13). The effect on running processes is the same: every process rebuilds its RBAC snapshots. The refusal rule is unchanged. The reverse refuses, and changes nothing, while any non-tenancy row still references a tenant or entity folder (every FK to `iam_folder` found in `pg_constraint`). | Accepted. |
| 3 | §5: rows added to four existing tables (`django_content_type` +6, `auth_permission` +~24, `django_migrations` +n, `iam_role_permissions`). | Measured by T13: `django_content_type` +5 (the M2M table `tenantmembership_roles` has no content type), `auth_permission` +20, `django_migrations` +3, `iam_role_permissions` +608. Also `iam_role` +2: the Tenant Administrator and Entity Administrator roles decided in §9.2. Also an updated version counter in `iam_cacheversion`. All of these are additions; no existing row is changed. | Accepted. |

Also measured, not a difference: the platform startup sync rewrites rows in `core_assetcapability`, `core_terminology`, `metrology_builtinmetricsample` and `privacy_processingnature` on every start. A control run without the Phase 2 code shows the same changes.

T4 was extended (commit `e9f38f6`). The service-level test now also refuses provisioning by a platform-wide Reader, as §6.2 T4 names it.
