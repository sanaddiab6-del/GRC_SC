# Multi-tenancy Phase 4 — Organizational hierarchy (design, Step A)

| | |
|---|---|
| Specification | "Multi-Tenant Architecture Transformation Requirements" v1.0 (7 Dec 2026): §17 phase 4 ("Organizational hierarchy: entities, units, sub-units, positions and assignments"), §2 (entity level, organizational unit level, positions and user assignments), §4 (entity management), §13 (acceptance scenario); also §14 (tests), §15 (reuse), §18 (Silver Wolf mapping: units, positions, user positions) |
| Branch | `feature/multi-tenant` (local, not pushed) |
| Base | Phase 3 accepted on 2026-12-13 (`d9fa71a`; sweep errors recorded in `docs/multi_tenant_phase3_sweep_server_errors.md`) |
| Status | **Approved on 2026-12-13** with the answers in §14; implementation follows §13. |
| Rules | Test DB only; no push, no deploy; no change to live data, containers or volumes. Phase 3 isolation must stay intact. Nothing that is not in the specification; where it is silent, an open question (§12), and any default that adds something is marked **[ADDS]**. |

---

## 1. Scope

### 1.1 In Phase 4 (§17 phase 4)

Backend (models, services, REST API, database constraints, tests) for:

- **Entity management** (§4): create, rename, activate / suspend / archive, entity-specific responsibilities, assigning authorized users, creating organizational units under each entity, one tenant per entity, no cross-tenant relationships or transfers.
- **Organizational units** (§2): parent–child, several levels of sub-units, never a separate entity or tenant.
- **Positions and user assignments** (§2): positions such as CISO, Risk Manager, Compliance Officer, IT Manager, Control Owner, Internal Auditor; users assigned to positions within authorized units; a position grants no permission and no approval authority.

### 1.2 Not in Phase 4 (§17 assigns them elsewhere)

| Item | Phase |
|---|---|
| Screens for all of the above (tenant-level organization management, §9) | 5 (administration interface) |
| Entity selection in the workspace (§8 "select an authorized entity") | 6 |
| "View entity-specific dashboards and GRC records" (§4 last bullet; §11 entity-level reporting). Phase 3 already scopes the dashboard `?folder=` filter to the selected tenant, so an entity folder can be passed; the entity selector and entity dashboards are not built here | 6 and 8 |
| Mapping the existing domains and records to tenants and entities (§12) | 9 |

### 1.3 Principle

The Phase 2 entity (`tenancy.TenantEntity`, one-to-one with a folder) is kept and given the missing §4 operations. Units, positions and assignments are new rows in the `tenancy` app. They are **organization data, not scopes**: no folder is created for a unit, no RoleAssignment is created for a position or an assignment, and the RBAC engine never reads them (§2 "must not automatically be treated as a separate entity or tenant"; "must not automatically grant application permissions or approval authority").

---

## 2. What exists after Phases 2–3, and what is missing

| §4 / §2 requirement | Today | Phase 4 |
|---|---|---|
| Create entities within a tenant | Only the default entity, inside `provision_tenant`. `TenantEntityViewSet` is read-only | `create_entity` service and `POST /api/tenancy/entities/` |
| Rename entities | — | `rename_entity` (entity name and its folder name together, as provisioning names the folder after the entity) |
| Activate, suspend, archive | `TenantEntity.status` is stored (Phase 2 §2: "behaviour comes in Phase 4/5"); nothing reads it | `set_entity_status` and rule **E2** in the engine (§3.3) |
| Entity-specific responsibilities | — (Phase 1 Q10 open) | Positions of the entity and who holds them (§3.4, Q-P4-5) |
| Assign authorized users | Membership entity scope (Phase 2 `create_membership` / `update_membership`) | Reused unchanged; a `?entity=` filter on the membership list (§8) |
| Create organizational units under each entity | — | `OrganizationalUnit` (§4) |
| Every entity in exactly one tenant | `TenantEntity.tenant` NOT NULL; DB-1 (entity folder's parent is the tenant folder) and DB-2 (no folder move across tenants), Phase 3 | Kept; a trigger also refuses changing `tenant_id` (§6, DB-6) |
| No cross-tenant entity relationships | Membership scope: composite FKs (Phase 2 0002) | Same technique for units, positions and assignments (§6) |
| Positions, user assignments | — (Phase 1: "Missing") | `Position`, `PositionAssignment` (§5) |

---

## 3. Entity management (§4)

### 3.1 Operations

| Operation | Service (one transaction, actor in the audit history, tenant id in the entry, as Phase 2/3) | Who may do it (default, Q-P4-2) |
|---|---|---|
| Create | `create_entity(actor, tenant, name)`: creates the entity folder under the tenant folder (`content_type=DOMAIN`, `create_iam_groups=False`, as provisioning step `_step_entity_folder`), then the `TenantEntity`. All-or-nothing; caches cleared on failure (Phase 2 §3.2) | `add_tenantentity` on the tenant folder: Tenant Administrator (tenant-wide membership); platform administrator through B7 (§7) |
| Rename | `rename_entity(actor, entity, name)`: entity name and folder name; case-insensitive unique per tenant (existing constraint) | `change_tenantentity` on the entity's tenant folder |
| Activate / suspend / archive | `set_entity_status(actor, entity, status)` | Same; archived → active: Q-P4-3 |
| Entity-specific responsibilities | Positions defined for the entity and their holders (§5) | Tenant or Entity Administrator (§7) |
| Assign authorized users | Existing membership services: an entity is added to or removed from a membership's entity scope | Tenant Administrator (`change_tenantmembership`, Phase 2) |
| Create organizational units | `create_unit` (§4) | Tenant or Entity Administrator (§7) |
| Delete | **Not offered**: §4 lists no deletion; archiving is the end state (Q-P4-15) | — |

### 3.2 Exactly one tenant; no transfers (§4)

- `tenant` cannot be changed by any API (not an input field) or service.
- Database: DB-1 and DB-2 (Phase 3) already make a different tenant impossible for the entity folder. DB-6 (new) also refuses `UPDATE … SET tenant_id` on `tenancy_tenantentity` outright, so the refusal does not depend on the folder.
- Every row that names an entity (membership scope, unit, position, assignment) carries the tenant and is tied by composite foreign keys to `(entity_id, tenant_id)`, so a link to another tenant's entity cannot be stored (§6).

### 3.3 Entity status (E-rules)

The specification gives the three states but not their effect (Q-P4-1). Proposed, mirroring the tenant states of Phase 2/3 (no new concept):

- **E1** `active`: normal.
- **E2** `suspended` or `archived`: the entity's folder and everything under it are out of reach for every assignment, tenant-wide ones included. The data stays; nothing is deleted. This is the engine's rule B2 (Phase 3 §3) extended from tenants to entities, through the same `tenancy` snapshot cache (entity folder → status; every status change bumps the cache version, so all processes see it at once).
- **E3** The `TenantEntity` row itself stays reachable through B7 for the administrators who manage it, so it can be reactivated.
- **E4** Reactivation restores access; nothing has to be regenerated.
- **E5** (Q-P4-4, decided: strict) No special rule for the default entity: like any entity it may be suspended or archived (§4).

### 3.4 Entity-specific responsibilities (Phase 1 Q10)

§18 maps Silver Wolf "Positions" to "Organizational responsibilities" and "User positions" to "Employee assignments". The proposal therefore adds **no separate responsibility object**: an entity's responsibilities are the positions defined for that entity (each with an optional description of the responsibility) and the users assigned to them in its units (Q-P4-5).

---

## 4. Organizational units (§2)

| Rule | How |
|---|---|
| Belongs to one entity (and through it one tenant) | `entity` and `tenant` NOT NULL; composite FK `(entity_id, tenant_id)` → entity |
| Parent–child, several levels | `parent` → another unit, nullable (top-level unit). No depth limit (the specification gives none) |
| Parent in the same entity | Composite FK `(parent_id, entity_id)` → unit `(id, entity_id)` |
| No cycles | Service check, and trigger DB-7 (walks the parent chain on insert or update) |
| Never a separate entity or tenant | No folder is created for a unit; the unit's `folder` column is its **entity's** folder (composite FK `(entity_id, folder_id)` → entity), used only so the existing engine scopes who may see or edit the unit. A unit cannot be chosen as a record's folder, a membership's scope or a RoleAssignment perimeter, because none of those accept a unit |
| Moves | Within the same entity only (Q-P4-7); a change of `entity` is refused (DB-6 covers units too) |
| Name | No uniqueness rule (Q-P4-8, decided: strict; the specification does not require one) |
| Other operations | Rename; delete only when it has no sub-units and no assignments (Q-P4-7). No status (the specification gives none) |

---

## 5. Positions and assignments (§2)

### 5.1 Position

A position is a title defined **for an entity** (Q-P4-6): name, optional description. The six titles of §2 are examples; they are created by the administrators (and by the §13 test data), not seeded automatically (Q-P4-12).

| Rule | How |
|---|---|
| Belongs to one entity / tenant | Composite FK `(entity_id, tenant_id)`; `folder` = entity folder (composite FK), for engine scoping only |
| Name | No uniqueness rule (Phase 4 review, §15: the specification does not require one, as Q-P4-8) |
| Delete | Only when nobody holds it |

### 5.2 Assignment ("users must be assignable to positions within authorized units")

`PositionAssignment(membership, position, unit)`:

| Rule | How |
|---|---|
| The user is a member of the tenant | The assignment points to the **membership**, not the bare user; composite FK `(membership_id, tenant_id)` → membership (existing Phase 2 target) |
| "Within authorized units": the unit is inside the member's entity scope | Service check (membership `all_entities`, or the unit's entity is in the scope) and trigger DB-8 (same test in SQL) |
| Position and unit of the same entity | Composite FKs `(position_id, entity_id)` and `(unit_id, entity_id)` |
| Same assignment twice | Unique `(membership, position, unit)`; a user may hold several positions, and a position may be held by several users |
| Membership suspended | Assignment kept; it grants nothing anyway (Q-P4-10) |
| Entity removed from a membership's scope, or membership deleted, while assignments exist there | Refused until those assignments are removed (Q-P4-10) |
| Dates, primary flag, other attributes | None (not specified, Q-P4-11) |

### 5.3 "Holding a position must not automatically grant application permissions or approval authority"

- **N1** No RoleAssignment, group membership, or `Team`/`Actor` row is created for a position or an assignment.
- **N2** The RBAC engine (`iam/models.py`), `tenancy/boundary.py`, approver/reviewer choices (`approver_choices`, validation flows, risk acceptance approvers) and notification recipients never read positions or assignments. A test keeps it so (P4-T9: no module outside the `tenancy` organization code imports them).
- **N3** Behavioural test: a member's effective permissions on every folder, and the approver lists they appear in, are identical before and after giving them every position (P4-T9).

---

## 6. Data model and database constraints

New tables in the `tenancy` app; **no ALTER on any existing non-tenancy table** (as Phase 2).

| Table | Columns (besides `id` UUID, `created_at`, `updated_at`) | Constraints |
|---|---|---|
| `tenancy_organizationalunit` | `tenant`, `entity`, `folder`, `parent` (null), `name` | composite FKs `(entity, tenant)`, `(entity, folder)` → entity; `(parent, entity)` → unit; unique `(id, entity)` |
| `tenancy_position` | `tenant`, `entity`, `folder`, `name`, `description` (blank) | composite FKs `(entity, tenant)`, `(entity, folder)`; unique `(id, entity)` |
| `tenancy_positionassignment` | `tenant`, `entity`, `folder`, `membership`, `position`, `unit` | composite FKs `(membership, tenant)`, `(position, entity)`, `(unit, entity)`, `(entity, tenant)`, `(entity, folder)`; unique `(membership, position, unit)` |
| `tenancy_tenantentity` (Phase 2 table) | — | new unique `(id, folder)`, the target of the `(entity, folder)` composite FKs |

Triggers (same style as Phase 3 `tenancy/dbconstraints.py`, ERRCODE 23514):

- **DB-6**: `tenant_id` of an entity, and `entity_id`/`tenant_id` of a unit, position or assignment, never change.
- **DB-7**: a unit's parent chain never contains the unit.
- **DB-8**: an assignment's unit is inside the membership's entity scope. A scope row is not removed while an assignment depends on it.
- The Phase 3 **DB-3** triggers (folder moves and links of direct-folder models) are installed for the three new tables as well, so the Phase 3 database layer stays complete.

---

## 7. Authorization (Phase 3 stays intact)

- The three new models have a direct `folder` (the entity folder), so the existing engine scopes them with **all Phase 3 rules (B1–B4)**. They are **not** added to the B7 exemption: organization structure is tenant data, so the platform administrator does not see it (§2 "must not automatically gain unrestricted access"). They belong to no module, so B4 never switches them off ("platform core", Phase 3 §5.3).
- New permissions `add/view/change/delete` for `organizationalunit`, `position` and `positionassignment` go to the **Entity Administrator** role, and therefore to the Tenant Administrator role, which extends it (Phase 2 `core/startup.py` lists). A tenant-wide Tenant Administrator manages every entity's structure; an Entity Administrator manages only the entities in their scope. Other roles get none (Q-P4-9).
- `add_tenantentity` and `change_tenantentity` go to the Tenant Administrator role, and to the platform Administrator role for the root (Q-P4-2).
- Every write goes through a service that checks the permission on the right folder first (deny by default), as Phase 2.
- The Phase 3 sweep (P3-T2/T3) runs over the new routes automatically. Its record builder is extended with units, positions and assignments for both tenants (P4-T11).

---

## 8. API (backend only; screens are Phase 5)

Under `/api/tenancy/`, same conventions as Phase 2 (`_call` maps service errors to 400/403/404):

| Route | Methods |
|---|---|
| `entities/` | `GET` (existing), `POST` create, `PATCH` rename, `POST {id}/status/` |
| `units/` | `GET` (filters `entity`, `parent`), `POST`, `PATCH` (name, parent), `DELETE` |
| `positions/` | `GET` (filter `entity`), `POST`, `PATCH`, `DELETE` |
| `position-assignments/` | `GET` (filters `entity`, `unit`, `position`, `membership`), `POST`, `DELETE` |
| `memberships/` | existing; new filter `?entity=` (members whose scope covers that entity) |

---

## 9. §13 structure as test data

One pytest fixture in `tenancy/tests` (test DB only; no seed command, no live data):

| Tenant | Entity | Organizational units (§13) | Sub-unit (multi-level test) |
|---|---|---|---|
| NCSC | Ministry of Finance (default) | IT, Cybersecurity, Finance | Cybersecurity → Security Operations |
| NCSC | Ministry of Health | IT, Cybersecurity, Medical Operations | Medical Operations → Clinical Systems |
| Banking Group | Bank A (default) | §13: "as required for testing"; the cover page's illustration is used: IT, Risk, Compliance | — |
| Banking Group | Bank B | IT, Internal Audit (cover page) | — |

The sub-unit names are synthetic, only to test "multiple levels" (Q-P4-13). Positions: the six §2 examples in each entity. Users: NCSC Tenant Administrator (all entities); Ministry of Finance and Ministry of Health users (one entity each); a Banking Group user; a user with memberships in both tenants; the platform administrator. Per entity, synthetic compliance assessment, risk, asset, control, evidence and task records (§13), as in the Phase 3 tests.

Note: the cover page lists Human Resources under the Ministry of Finance, while §13 lists Finance. §13 is followed, as instructed (Q-P4-14).

---

## 10. Tests

| Test | Source | What |
|---|---|---|
| P4-T1 Entity creation | §14 "Entity creation"; §4 | Tenant Administrator creates Ministry of Health: folder under the NCSC folder, `TenantEntity`, audit entry with the tenant id. A failure at any step leaves nothing (atomic). Duplicate name refused. Entity Administrator, Banking Group admin and a Reader are refused |
| P4-T2 Rename | §4 | Entity and folder renamed together; another tenant's entity: 404 |
| P4-T3 Status | §4; E1–E5 | Suspending Ministry of Health removes access to its records for the MoH user **and** the tenant-wide admin (engine, API list, detail, search, counters), with MoF unaffected; reactivation restores access; archive behaves like suspend; the default entity can be suspended and archived like any other (E5); caches see the change in a second process |
| P4-T4 One tenant, no transfer | §4 | No API accepts a tenant change; a raw SQL `UPDATE tenant_id` is refused (DB-6); DB-1/DB-2 still hold |
| P4-T5 Assign authorized users | §4 | Adding MoH to a member's scope gives access to MoH only; a Banking Group user cannot be scoped to an NCSC entity (API and composite FK) |
| P4-T6 Units, sub-units | §14 "Organizational hierarchy management"; §2 | Three levels created; parent in another entity refused (API and raw SQL); cycle refused (service and DB-7); move within an entity works, across entities refused; delete with children or assignments refused |
| P4-T7 A unit is not a scope | §2 | Creating units creates no Folder and no RoleAssignment; a unit id given as a record's folder, a membership scope or a RoleAssignment perimeter is refused |
| P4-T8 Positions and assignments | §2 | Assigning the MoF user as CISO of MoF Cybersecurity works; as CISO of MoH IT is refused (outside scope; service and DB-8); assigning a Banking Group membership to an NCSC position is refused (API and composite FK); duplicate assignment refused; removing MoF from a scope that still has assignments is refused |
| P4-T9 A position grants nothing | §2 | For a member given all six positions: `is_access_allowed` over every permission × every folder, the accessible-id sets of every serialized model, and the approver/reviewer choices are identical before and after; a static check that no module outside the tenancy organization code imports the new models |
| P4-T10 §13 scenario | §13 | NCSC Tenant Administrator sees and manages both ministries' structure; the MoF user sees no MoH unit, position, assignment or record; Banking Group users see no NCSC item and the reverse; the two-tenant user sees each structure only with its tenant selected; the platform administrator sees no unit, position or assignment |
| P4-T11 Sweep | §14 cross-tenant API and object identifiers | P3-T2/T3 rerun with the new routes and records: no leak, no change, no new link, no accepted foreign id |
| P4-T12 Migrations on a restored copy of `before-mt-phase1.dump` | §12, §14 "Data migration and restoration" | The migrations apply; no existing row changes; the reverse migrations remove tables, constraints and triggers and leave the data identical |
| P4-T13 Full suite | §14 regression | The same 488 failing ids as Phases 2–3, no new failure; all Phase 3 tests pass |

---

## 11. Migrations and rollback

| Migration | Content | Reverse |
|---|---|---|
| `tenancy 0006_org_hierarchy` | Creates the three tables; unique `(id, folder)` on entity; composite FKs (RunSQL, as 0002) | **Refuses** while any unit, position or assignment row exists, so organization data is never dropped silently (same approach as Phase 2 `0003`); otherwise drops everything |
| `tenancy 0007_org_constraints` | DB-6, DB-7, DB-8 and the DB-3 triggers for the new tables | Drops them |

- Entity create, rename and status need no schema change.
- No data migration: no existing row is written. P4-T12 proves it.
- Role permission rows added by the startup sync stay after a reverse migration, as recorded for Phase 2 (T13). They are harmless without the tables.
- Code rollback: revert the Phase 4 commits; the Phase 3 state is unchanged (P4-T13).

---

## 12. Open questions (the specification is silent)

Defaults are proposals; **[ADDS]** marks a default that adds something the specification does not state.

| # | Question | Proposed default |
|---|---|---|
| Q-P4-1 | What does suspending or archiving an entity do? | E2: both make the entity's records unreachable for everyone, data kept, reversible, as for tenants. Not chosen: "archived = read-only", which would be a new mode **[ADDS]** |
| Q-P4-2 | Who creates, renames and changes the status of entities? | Tenant Administrator (tenant-wide) in their tenant, and the platform administrator (§9 lists "tenant and entity management" in the platform interface). Entity Administrators cannot |
| Q-P4-3 | Who may bring an archived entity back to active? | As tenants (Q-P2-4): only the platform administrator; Tenant Administrators may suspend, activate a suspended entity and archive |
| Q-P4-4 | May the tenant's default entity be suspended or archived? | No (E5): a restriction not in the specification **[ADDS]**; alternative: allow it |
| Q-P4-5 | What are "entity-specific responsibilities" (Phase 1 Q10)? | The entity's positions (optional description) and their holders (§18 maps positions to "organizational responsibilities"). No separate object |
| Q-P4-6 | Are positions defined per entity or once per tenant? | Per entity: it fits "entity-specific responsibilities" and lets Entity Administrators manage them within their scope. Alternative: one tenant-wide list, managed only by the Tenant Administrator |
| Q-P4-7 | Which unit operations besides "create"? | Rename; move within the same entity; delete when it has no sub-units and no assignments. No unit status |
| Q-P4-8 | Must unit names be unique? | Case-insensitive unique among siblings (a validation rule) **[ADDS]** |
| Q-P4-9 | Who may see the organization structure? | Only Tenant and Entity Administrators, in their scope. Members do not see it, not even their own positions (no change to existing roles). Alternative: let every member see their entity's structure **[ADDS]** |
| Q-P4-10 | What happens to assignments when the membership is suspended, its scope shrinks, or it is deleted? | Suspended: kept (they grant nothing). Scope shrink or deletion: refused until the assignments there are removed. Alternative: remove them automatically |
| Q-P4-11 | Do assignments carry dates, a "primary" flag or other attributes? | No |
| Q-P4-12 | Should the six example positions be created automatically for each entity? | No; administrators create them. Seeding would add data the specification does not require **[ADDS]** |
| Q-P4-13 | Units for Bank A and Bank B ("as required for testing"), and sub-unit names | Cover-page units (Bank A: IT, Risk, Compliance; Bank B: IT, Internal Audit); synthetic sub-units "Security Operations" and "Clinical Systems", in test data only |
| Q-P4-14 | Ministry of Finance: Human Resources (cover page) or Finance (§13)? | §13 (IT, Cybersecurity, Finance), as instructed |
| Q-P4-15 | Can an entity be deleted? | No (§4 lists no deletion); archive instead |

---

## 13. Implementation order after approval (one commit each, tests in the same commit)

1. Models, migration 0006, composite FKs; model-level tests (P4-T7 part).
2. Entity services: create, rename, status; rule E2 in the engine and the cache; API (P4-T1 to P4-T5).
3. Units: services and API (P4-T6, P4-T7).
4. Positions and assignments: services and API (P4-T8, P4-T9).
5. Migration 0007 (DB-6, DB-7, DB-8, DB-3 for the new tables); raw-SQL tests; restored-dump run (P4-T12).
6. §13 fixture and scenario (P4-T10); sweep extension (P4-T11); full suite (P4-T13); STOP and report.

---

## 14. Decisions recorded on 2026-12-13 (design approval)

| Question | Decision |
|---|---|
| Q-P4-4 | **Strict alternative.** No special rule for the default entity; §4 allows suspending or archiving any entity (E5 rewritten). |
| Q-P4-8 | **Strict alternative.** No uniqueness rule for unit names (§4 and §6 updated). |
| Q-P4-12 | As proposed: the §2 positions are examples ("such as") and are not created automatically; the §13 test data creates them. |
| Q-P4-1, Q-P4-9 | Proposed defaults (the alternatives would add something). |
| Any other default marked [ADDS] | Strict alternative, unless it would break existing functionality (§1); then stop and ask. (No other question is marked [ADDS].) |
| All other questions | Proposed defaults: Q-P4-2, Q-P4-3, Q-P4-5, Q-P4-6, Q-P4-7, Q-P4-10, Q-P4-11, Q-P4-13, Q-P4-14, Q-P4-15. |

---

## 15. Corrections after the Phase 4 review (2026-12-13)

| Item | Decision |
|---|---|
| Position names | **No uniqueness rule.** The rule "case-insensitive unique per entity" (§5.1, §6) is removed: the specification does not require it, and it is the same kind of rule as Q-P4-8 (unit names), decided as the strict alternative. Removed from the model, from migration `0006` (not released: never applied outside test databases) and from the service; the tests now check that the same title may be defined twice in an entity. |
