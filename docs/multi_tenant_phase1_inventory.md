# Multi-tenancy, Phase 1: Architecture and data protection (inventory)

| Item | Value |
|---|---|
| Specification | "Multi-Tenant Architecture Transformation Requirements" v1.0 (7 December 2026) |
| Phase | 1 of 10 (§17): "Inspect existing functionality, identify ownership relationships and verify backups." |
| Branch | `feature/multi-tenant`, local only, created from `feature/sico-grc-45` at `727eb1d` |
| Date | 2026-12-09 |
| Mode | Read-only for code, settings, live database, containers and volumes. This file is the only change in the repository. |

The specification is the only source of requirements. Where it is silent, this report says **Not specified** and lists the point under open questions (§8 of this report). Nothing here is a design decision. Every "reuse candidate" still needs approval before Phase 2.

---

## 1. Summary

- **No tenant concept exists.** The platform is CISO Assistant with the SICO additions. All isolation runs through one folder tree: one `GLOBAL` root folder, with `DOMAIN` folders under it. Folders can nest, and an `ENCLAVE` folder type also exists. RBAC is `RoleAssignment(user or group, role, perimeter folders, recursive)`, served from an in-process cache.
- **Much of the work can reuse existing parts:**
  - folder-scoped querysets in every `BaseModelViewSet`;
  - the backend RBAC object checks;
  - focus mode, a server-validated folder narrowing that is the nearest thing to workspace switching;
  - `tprm.Entity` (owns folders, has a parent entity);
  - `core.Team` (leader, deputies, members);
  - `UserGroup` + `RoleAssignment` per domain, created automatically with each domain;
  - django-auditlog;
  - per-folder notification events;
  - webhooks with target folders.
- **Missing:**
  - the Tenant level itself: identity, status (active/suspended/archived), provisioning, initial admin, module selection;
  - tenant membership, separate from user identity;
  - per-tenant module configuration (feature flags are platform-wide);
  - an organizational-unit hierarchy;
  - positions and user-position assignments;
  - a platform-admin role that does **not** see tenant business records;
  - tenant-scoped audit history;
  - a workspace selection screen after login.
- **Existing data:**
  - 8 domain folders: 7 named organizations plus `test`, and one of the 7 is the seeded "Nawras Pay (DUMMY)";
  - 6 users and 14 evidence files;
  - every business record already sits in exactly one domain;
  - **0 cross-domain links** in the 19 relationship types checked.
- **The data does not say which domains belong to which tenant.** That mapping is the main migration ambiguity (Q1).
- **Backup:** `pg_dump` succeeded, and `pg_restore --list` passed. The restore into an isolated throwaway container passed: 318 tables and 9,539 rows, with every per-table count identical to live. The container was removed.
- **The dump does not contain the evidence files** in `./db/attachments` (14 files, 280 KB) or the Huey queue file. §12 asks for verified backups of files too, and that was not part of this phase's instructions (R1).
- **Six security points need attention before multi-tenancy** (§7). None is a live cross-organization leak today, but several become one as soon as two tenants share the platform. They are not fixed here (read-only phase).

---

## 2. Existing architecture (what was inspected)

| Area | What exists | Code locator |
|---|---|---|
| Stack | Django REST backend; SvelteKit frontend; PostgreSQL 16; Huey worker (SQLite queue file); Caddy; local Ollama for AI | `docker-compose.yml` |
| Folder tree | `Folder` with `content_type` GL/DO/EN and `parent_folder` (tree); `create_iam_groups` flag | `backend/iam/models.py:118-385` |
| Folder FK on records | `FolderMixin`; the default is the **root folder** | `backend/iam/models.py:387-406` |
| Folder resolution | `Folder.get_folder(obj)` walks a fixed list of paths. The code itself says "This list is not complete" and returns `None` when no path matches. | `backend/iam/models.py:245-276` |
| Users | `User` (email identity). Every user sits in the root folder. Flags: `is_superuser`, `is_third_party`, `expiry_date`. | `backend/iam/models.py:581` |
| Groups | `UserGroup` (folder-owned) | `backend/iam/models.py:428` |
| Roles | `Role` (permission set, `tier`); 7 built-in roles | `backend/iam/models.py:853` |
| Role assignment | `RoleAssignment(user or user_group, role, perimeter_folders M2M, is_recursive)` | `backend/iam/models.py:917` |
| Permission checks | `is_access_allowed`, `get_accessible_folder_ids`, `get_accessible_object_ids` (includes "published inheritance" from ancestor folders) | `backend/iam/models.py:958-1260` |
| RBAC cache | Per-process cache states for folders, roles, groups and assignments; versioned by `iam_cacheversion` | `backend/iam/cache_builders.py`, `backend/iam/snapshot_cache.py` |
| Default groups per domain | `create_default_ug_and_ra`: 5 built-in groups (Reader, Approver, Analyst, Domain manager, Auditee) plus one per custom role, all as recursive assignments | `backend/iam/models.py:323-384` |
| DRF permission | `RBACPermissions.has_permission` returns True; checks happen at object level and through scoped querysets | `backend/core/permissions.py:11-61` |
| Queryset scoping | `BaseModelViewSet.get_queryset` → `get_accessible_object_ids(root, user, model)` | `backend/core/views.py:692-745` |
| Write checks | `BaseModelSerializer._check_object_perm`, `validate_folder` (move = add on the target), `_check_m2m_visibility` | `backend/core/serializers.py:78-176` |
| Focus mode | Optional `X-Focus-Folder-Id` header, set from a cookie. It **narrows** (intersects) RBAC results and never widens them. Behind the `focus_mode` feature flag, which is absent from the live flags. | `backend/core/focus_middleware.py`, `backend/core/context.py`, `frontend/src/hooks.server.ts:140-144`, `frontend/src/lib/components/FocusMode/FocusModeSelector.svelte`, `frontend/src/lib/utils/stores.ts:13-28` |
| Authentication | Knox token + SimpleJWT; allauth (SSO), MFA, personal access tokens, registration requests (`assigned_folder`) | `backend/ciso_assistant/settings.py:342-349`, `backend/iam/views.py`, `backend/iam/models.py:1443-1677` |
| Organization objects | `Perimeter` (folder); `Team` (folder, leader, deputies, members); `Actor` (one-to-one to a user, team or entity); `tprm.Entity` (folder, `owned_folders`, `parent_entity`, `builtin`) | `backend/core/models.py:2370, 8616, 8666`, `backend/tprm/models.py:42-180` |
| API surface | core ≈48 viewsets + 8 APIViews + 14 function views; iam 2 + 19; other apps ≈48 viewsets; ai_onboarding 73 APIViews (74 URL paths); serdes 6; notifications 4; integrations 1+3; webhooks 1+1 | `backend/*/views.py`, `backend/*/urls.py` |
| Background jobs | Huey: 25 periodic jobs (reminders, locking, auto-sync, user expiry, audit-log pruning) and 18 on-demand tasks in `core/tasks.py` (22 more test schedules there are commented out); 4 in metrology; 5 in notifications; 1 in webhooks; 2 in integrations (55 in total). The periodic jobs scan **all folders**. | `backend/core/tasks.py`, `backend/*/tasks.py` |
| Files and evidence | `EvidenceRevision.attachment`, local storage `db/attachments` (flat, no folder prefix), or S3 when `USE_S3`. `MEDIA_URL=""`, so files are served only through the API actions `attachment`. | `backend/ciso_assistant/settings.py:149-235`, `backend/core/views.py:9211, 9336` |
| Search | DRF `search_fields` per viewset, on the RBAC-scoped queryset; no global search index | `backend/core/views.py` and the other apps' views |
| Import | `data_wizard` matches folders by **lower-cased folder name** among the folders the user can see | `backend/data_wizard/views.py:98-109, 329-385` |
| Export | `ExportMixin` CSV/XLSX on scoped querysets; domain export/import (`FolderViewSet`) | `backend/core/views.py:372, 7180-7200, 7865-7880` |
| Backup/restore | `serdes`: whole-database export, load, full restore, and attachment batch download/upload; gated by the `backup` permission on the root folder | `backend/serdes/views.py:38-825`, `backend/iam/models.py:775-780` |
| Notifications | `NotificationEvent.folder`; `Notification(user, event)`; `NotificationPreference(user)` with Slack/Teams URLs per user | `backend/notifications/views.py`, `backend/notifications/tasks.py` |
| Caches | RBAC caches (above); `lru_cache` on the framework catalog in AI (shared catalog only); Django cache: default (no `CACHES` setting) | `backend/ai_onboarding/data_loader.py:98`, `backend/ai_onboarding/file_discovery.py:29-39` |
| Integrations / webhooks | `IntegrationConfiguration(folder)`; `WebhookEndpoint(folder, target_folders)`. An endpoint with **no** target folders receives events from every folder. | `backend/integrations/`, `backend/webhooks/service.py:30-38` |
| Settings / modules | `GlobalSettings` rows `general`, `sso`, `feature-flags`: one set for the whole platform | `backend/global_settings/models.py:7` |
| SICO AI module | `Engagement` (`folder_id` as a plain UUID, `created_by_id` as text); `EngagementExecution` (FK engagement); `PreAssessmentAutoNotApplicable` (plain UUIDs). Case access = creator **and** the RBAC-readable domain (`readable_domain`). A shared fail-closed visibility helper exists. | `backend/ai_onboarding/models.py:13-90`, `backend/ai_onboarding/handbook_case.py:69-125`, `backend/ai_onboarding/rbac_context.py` |
| Existing "tenant" work | No Tenant model, migration or branch. In the AI module, "tenant" means the folder/RoleAssignment boundary (comments and fail-closed checks). | `backend/ai_onboarding/sico_ai_agent_tools.py:3`, `backend/ai_onboarding/rbac_context.py` |

---

## 3. Reuse / gap table per specification section (§2–§11)

Legend: **Exists** = present and usable as is; **Partial** = something close that needs extension; **Missing** = absent; **Conflict** = present, but it behaves against the specification.

### §2 Organizational hierarchy

| Requirement | Status | Existing piece (reuse candidate) | Gap | Locator |
|---|---|---|---|---|
| Platform level: create/manage tenants | Missing | Root folder + domain creation (`FolderViewSet.perform_create`) | No Tenant object | `core/views.py:7180-7195` |
| Activate / suspend / archive tenants | Missing | `User.is_active`, `expiry_date` exist only for users | No tenant status | — |
| Provision tenant administrators | Partial | Built-in groups per domain, including Domain manager | No "initial tenant administrator" step | `iam/models.py:323-384` |
| Configure modules per tenant | Missing | `feature-flags` GlobalSettings row (platform-wide) | Per-tenant module availability | `global_settings/models.py:7` |
| Platform-level configuration | Exists | GlobalSettings `general`, `sso`, `feature-flags` | — | same |
| Monitor platform operations | Partial | `/api/health/`, structlog, `metrology` built-in samples | What "monitoring" must show: **Not specified** (Q9) | — |
| Review administrative audit logs | Partial | django-auditlog (843 entries) | No admin-only view or filter; entries carry no folder or tenant | `auditlog_logentry` |
| Platform admins must not automatically see tenant business records | **Conflict** | — | The built-in Administrator role is assigned on the root folder, recursively, so it sees every domain's records | `iam_roleassignment` (BI-RL-ADM) |
| Tenant: unique identifier and name | Partial | `Folder.id` (UUID) and `name` | Name uniqueness is checked per scope only (`fields_to_check=["name"]`) | `iam/models.py:180`, `core/base_models.py:34-111` |
| Tenant: workspace | Partial | Focus mode | No workspace object or selection screen | `core/focus_middleware.py` |
| Tenant: users and memberships | Partial | Group membership + RoleAssignment per folder | No membership object; users live in the root folder | `iam/models.py:581, 917` |
| Tenant: roles and permissions | Partial | Roles (root folder, shared); RoleAssignment perimeter = folders | Tenant-owned roles not modelled | `iam/models.py:853` |
| Tenant: entities and organizational structure | Partial | Sub-folders, `tprm.Entity`, `Team` | See the entity and OU rows below | — |
| Tenant: GRC records | Exists (by folder) | Every business model has a folder (direct or through a parent) | Records still need a tenant association (§7) | §4 of this report |
| Tenant: module configuration | Missing | — | as above | — |
| Tenant: dashboards and reports | Partial | Analytics/metrology on RBAC-scoped querysets | No tenant-level aggregation scope | `metrology/`, `core/views.py` |
| Tenant: notifications and audit history | Partial | `NotificationEvent.folder` | Audit log has no folder or tenant | `notifications/`, `auditlog_logentry` |
| Any number of tenants without code changes | Partial | Domains are created at runtime | Depends on the tenant design | — |
| Entity: multiple entities per tenant | Partial | Nested folders (DOMAIN under DOMAIN), or `tprm.Entity` with `parent_entity` + `owned_folders` | Which one represents an "entity": **Not specified** (Q2) | `tprm/models.py:42-180` |
| Entity: own assessments, risks, assets, policies, controls, evidence, findings, projects/tasks, reports | Exists (by folder) | All of these modules are folder-scoped | — | §4 |
| Tenant admins oversee several entities; entity users see only their scope | Exists (mechanism) | Recursive RoleAssignment on a parent folder vs. non-recursive on one folder | Needs the tenant layer on top | `iam/models.py:958-1077` |
| Organizational units with parent-child and several levels | Partial | `Team` (folder, leader, deputies, members) | No parent/child. Sub-folders would turn a unit into a separate scope, which §2 forbids ("must not automatically be treated as a separate entity") | `core/models.py:8616` |
| Positions (CISO, Risk Manager, …) | Missing | `tprm.Representative.role` is free text for third-party contacts only | Position model | `tprm/models.py` |
| Assign users to positions in authorized units; a position grants no permissions | Missing | — | Assignment model, separate from RoleAssignment | — |

### §3 Tenant creation and provisioning

| Requirement | Status | Existing piece | Gap | Locator |
|---|---|---|---|---|
| Controlled creation workflow in an admin interface | Partial | Domain creation form/API; domain import | Tenant workflow | `core/views.py:7180-7200, 7865-7880` |
| Name, unique identifier, initial admin, status, default entity, modules | Missing | — | All six fields | — |
| Atomic provisioning | **Partial / conflict** | Domain import uses `transaction.atomic()` | `perform_create` saves the folder, then creates groups **outside** one transaction (no `ATOMIC_REQUESTS`; only the custom-role loop is atomic) | `core/views.py:7190-7195`, `iam/models.py:340-378` |
| No separate installation per customer | Exists | Single deployment | — | — |

### §4 Entity management

| Requirement | Status | Existing piece | Gap |
|---|---|---|---|
| Create / rename entities | Partial | Folder or `tprm.Entity` CRUD | Entity–tenant link |
| Activate / suspend / archive | Partial | `tprm.Entity.is_active` exists; folders have no status | Status rules for entity scope |
| Entity-specific responsibilities | Partial | Perimeter `default_assignee`, Team, Actor | Meaning of "responsibilities": **Not specified** (Q10) |
| Assign authorized users | Exists (mechanism) | Groups / RoleAssignment per folder | — |
| Create OUs under each entity | Missing | — | OU model |
| Entity dashboards and records | Partial | Focus mode on a folder | Entity selector |
| Each entity in exactly one tenant; no cross-tenant links or transfers | Missing | `validate_folder` checks "add" on the target folder when an object moves | No tenant boundary, no DB constraint |

### §5 User and membership management

| Requirement | Status | Existing piece | Gap |
|---|---|---|---|
| Identity separate from membership | Partial | `User` is global (email); access comes only from RoleAssignment | No membership object |
| One user in several tenants | Exists (mechanism) | A user can hold assignments on several domains | — |
| Per membership: status, roles, permissions, module capabilities, entity scope, engagement scope | Partial | Roles/permissions/scope through RoleAssignment | Membership status, module capabilities, engagement scope |
| Admin in one tenant ≠ admin in another | **Conflict** | — | The Administrator role is platform-wide (root, recursive) |
| Suspending a membership revokes only that tenant | Missing | `User.is_active` disables the user everywhere | Per-membership suspension |

### §6 Role-based access control

| Requirement | Status | Existing piece | Gap | Locator |
|---|---|---|---|---|
| Centralized scope-aware RBAC | Exists | RoleAssignment + caches | Tenant dimension | `iam/models.py:917-1424` |
| Example roles | Partial | Built-in: Administrator, Domain manager, Analyst, Approver, Reader (auditor-like), Auditee, Third-party respondent | Platform/Tenant/Entity administrator split; Independent Reviewer as a role | `iam_role` |
| Authorization factors 1–8 | Partial | 1 identity ✔, 4 roles ✔, 6 actions ✔, 7 folder scope ✔, 8 workflow (validation flows, approvals) ✔ | 2 active membership, 3 selected tenant, 5 enabled modules per tenant | — |
| Deny by default | **Partial / conflict** | Querysets and RBAC fail closed; `rbac_context.py` fails closed | `_check_object_perm` **returns (allows)** when the folder cannot be resolved; `_check_m2m_visibility` skips models whose RBAC lookup raises `NotImplementedError` | `core/serializers.py:92-95, 165-169` |
| Enforced in the backend | Exists | Querysets + serializer checks | 73 AI views each use their own checks (creator + `readable_domain`); verify them one by one in Phase 3 | `ai_onboarding/*_views.py` |

### §7 Tenant and entity data isolation

| Scope item | Status | Existing piece | Gap / risk |
|---|---|---|---|
| Unambiguous tenant association | Partial | Folder association (direct or derived), §4 | Tenant layer; ambiguous models (§4.3) |
| DB queries and API endpoints | Exists (folder) | Scoped querysets | Tenant filter |
| Object retrieval, creation, modification | Partial | Object permission + `validate_folder` | Fail-open spot above |
| Search, dashboards, reports | Exists (folder) | Scoped querysets | Tenant/entity scope selector |
| File uploads and evidence downloads | Exists (folder) | Download through a scoped API action | Files stored flat (no tenant path); S3 bucket shared |
| Imports and exports | **Partial** | Import resolves folders by **name**; export is scoped | Same folder names in two tenants would be ambiguous; whole-DB backup export crosses all tenants |
| Notifications and background jobs | **Partial** | Events carry a folder | Periodic jobs scan all folders and group by recipient e-mail; Huey payloads carry no tenant |
| Audit logs and cached data | **Missing** | Audit log, RBAC cache | No folder/tenant on audit entries; one RBAC cache for all |
| AI-generated content | Partial | Engagement `folder_id`, fail-closed helpers | `folder_id` is not a FK; AI case JSON (`plan`) holds ids without DB integrity |
| Integrations and webhooks | **Partial / conflict** | `target_folders` filter | An endpoint with no target folders receives every folder's events (0 endpoints today; the flag is off) |
| No access by changing URL/ids/filters | Exists (folder) | Scoped querysets and object checks | Re-test per tenant (Phase 3/10) |
| Server-side tenant validation, not frontend ids | Partial | The focus header only narrows | Tenant context source |
| DB constraints / row-level security | **Missing** | FKs only | No constraint stops cross-folder links; no RLS |

### §8 Workspace selection and switching

| Requirement | Status | Existing piece | Gap |
|---|---|---|---|
| List / open / switch / identify workspaces | Partial | `FocusModeSelector` lists the readable folders and sets a cookie; the header narrows results | No post-login selection screen; behind a flag that is absent from the live flags |
| Select an entity | Partial | Same selector (any folder) | — |
| Switching refreshes permissions, records, search, dashboards and cache; nothing from the old workspace remains | Partial | The focus cookie is applied server-side on every request | The frontend persisted stores (`focusMode` in localStorage, other stores) must be cleared; **not verified** |

### §9 Administration interfaces

| Requirement | Status | Existing piece | Gap |
|---|---|---|---|
| Tenant and entity management | Partial | Folders page, Entities page (TPRM) | Tenant pages |
| User and membership management | Partial | Users, user groups, role assignments pages; registration requests | Membership pages |
| Role and capability management | Partial | Roles exist; custom roles possible | Capability = module entitlement per tenant |
| Module configuration | Partial | Feature-flags settings form (global) | Per tenant |
| Administrative audit history | Missing | Audit log is stored, but no admin view | — |
| Tenant org management: entities, OU hierarchy, positions, user positions, entity permissions | Missing (except entity permissions through RoleAssignment) | — | — |
| Separate platform admin and client authorization boundaries | **Conflict** | One app, one Administrator role over everything | Whether a separate admin app is needed: **Not specified** ("may be introduced if required"), Q8 |

### §10 Integration with existing GRC modules

All listed modules exist and are folder-scoped: compliance and frameworks (`core`), risk (`core`, `crq`, `ebios_rm`), assets, policies (AppliedControl with category policy), controls, evidence, findings, audits (compliance/findings assessments), tasks/projects (`TaskTemplate`/`TaskNode`, `pmbok`), business continuity (`resilience`), third-party risk (`tprm`), dashboards (`metrology`), AI (`ai_onboarding`). **Gap:** each must gain the tenant association (§4). Shared catalogues (libraries, frameworks, reference controls, threats, risk matrices, terminologies, asset classes) sit in the root folder, which §10 allows ("may remain globally available").

### §11 Dashboards and reporting

| Level | Status | Existing piece | Gap |
|---|---|---|---|
| Platform-level (operations only, no business records) | Missing | — | Today the Administrator sees business records |
| Tenant-level aggregation across authorized entities | Partial | RBAC-scoped analytics; recursive assignments | Tenant scope |
| Entity-level dashboards | Partial | Focus mode on one folder | Entity selector |

---

## 4. Ownership mapping (§7, §12)

Below, "folder" means the record's existing folder. **T(folder)** means the tenant that folder will belong to after Phase 2, and **E(folder)** the entity. How folders map to tenants and entities is **not decided** (Q1/Q2). The mapping below works with any choice, as long as every domain folder maps to exactly one tenant and one entity.

### 4.1 Direct: the record has its own `folder` FK (97 tables)

Tenant and entity come from the record's folder.

| App | Models (tables) |
|---|---|
| core (business) | appliedcontrol, asset, campaign, comment, complianceassessment, evidence, evidencerevision, filteringlabel, finding, findingsassessment, flowevent, incident, organisationissue, organisationobjective, perimeter, presetjourney, requirementassessment, requirementassignment, requirementassignmentevent, riskacceptance, riskassessment, riskscenario, securityexception, soaentry, statementofapplicability, tasknode, tasktemplate, team, threat, timelineentry, validationflow, vulnerability, workflowcase, workflowcaseapprovalstep, workflowcaseevent |
| core (catalogue, normally in root) | assetcapability, assetclass, framework, libraryfilteringlabel, loadedlibrary, referencecontrol, requirementmappingset, requirementnode, riskmatrix, storedlibrary, terminology |
| crq | quantitativeriskhypothesis, quantitativeriskscenario, quantitativeriskstudy |
| ebios_rm | attackpath, ebiosrmstudy, elementaryaction, fearedevent, killchain, operatingmode, operationalscenario, roto, stakeholder, strategicscenario |
| privacy | databreach, datacontractor, datarecipient, datasubject, datatransfer, personaldata, processing, processingnature, purpose, rightrequest |
| resilience | assetassessment, businessimpactanalysis, escalationthreshold |
| tprm | contract, entity, entityassessment |
| pmbok | accreditation, genericcollection |
| metrology | custommetricsample, dashboard, dashboardwidget, metricdefinition, metricinstance |
| notifications | notificationevent |
| integrations | integrationconfiguration, integrationprovider, syncmapping |
| webhooks | webhookendpoint (+ `target_folders`) |
| iam | user, usergroup, role, roleassignment (+ `perimeter_folders`) |
| global_settings | globalsettings |
| ai_onboarding | engagement (`folder_id` is a **plain UUID, no FK**) |

### 4.2 Derived: tenant and entity come through a secured parent relationship

| Model | Path to folder | Note |
|---|---|---|
| ≈190 M2M join tables (194 tables with id + 2 FK columns) (e.g. `riskscenario_assets`, `appliedcontrol_evidences`, `*_owner`, `*_authors`, `*_reviewers`, `validationflow_*`, `workflowcase_*`) | Both sides | Both sides must be in the same tenant. Live check: **0 cross-folder rows** in the 19 types checked (§5.4) |
| `ai_onboarding_engagementexecution` | `engagement` → `folder_id` | FK to Engagement; Engagement's folder is not an FK |
| `ai_onboarding_preassessmentautonotapplicable` | `requirement_assessment_id` → folder | Plain UUID, no FK. Live: 202/202 resolve |
| `notifications_notification` | `event` → folder | — |
| `notifications_notificationdeliverylog` | `notification` → `event` → folder | — |
| `integrations_syncevent` | `mapping` → folder | — |
| `core_presetjourneystep` | `journey` → folder | — |
| `tprm_solution` | `provider_entity` → folder | `recipient_entity` may be in another folder |
| `tprm_representative` | `entity` → folder | Its optional `user` is global |
| `tprm_entity_relationship` | `entity` → folder | — |
| `core_requirementmapping` | `mapping_set` → folder | Catalogue |
| `iam_registrationrequest` | `assigned_folder` (nullable) | 0 rows today |

### 4.3 Ambiguous: ownership cannot be determined unambiguously today

| # | Model | Rows | Why it is ambiguous |
|---|---|---|---|
| A1 | `iam_user` | 6 | Every user is in the root folder. A user has no tenant, only RoleAssignments. 5 of 6 users have **no** group and no assignment. |
| A2 | `core_actor` (user actors) | 6 of 14 | Points to a global user; tenant only through the user's assignments. Team and entity actors (4 + 4) derive through their folder. |
| A3 | `auditlog_logentry` | 843 | Generic `content_type` + `object_pk`, no folder. 331 have no actor. 50 are about IAM objects (users, folders, groups), which have no tenant. Entries for deleted objects cannot be resolved through the object. |
| A4 | `core_historicalmetric` | 15 | Generic `model` + `object_id`, no FK. |
| A5 | `metrology_builtinmetricsample` | 220 | Generic `content_type` + `object_id`. 88 are about **folders**, including possibly the root. |
| A6 | `cal_event` | 0 | No folder, no owner. |
| A7 | `notifications_notificationpreference` | 1 | Per user, not per membership (Slack/Teams URLs). |
| A8 | `global_settings_globalsettings` | 3 | Platform-wide. Whether any part (feature flags = modules) becomes per tenant: Q4. |
| A9 | `iam_role` (custom roles) and `iam_usergroup` in the root folder | 7 roles (all built-in); 5 root groups | Built-in groups in the root (admin, global auditor, global approver, …) are platform-level. Their tenant meaning: Q5. |
| A10 | `tprm_entity` "main" entity | 1 | Built-in, in the root, owns the root folder. It represents "the organization". Under multi-tenancy, whether each tenant gets its own: Q6. |
| A11 | Catalogues created in the root without a library URN | assetclass 72, assetcapability 10, processingnature 14 | Seeded by migrations or startup (`core/startup.py`, `privacy/migrations/0001_initial.py`), so platform defaults. A tenant-made custom row placed in the root could not be told apart (no creator/provenance column on assetclass). |
| A12 | `ai_onboarding_engagement` | 4 | Folder is a plain UUID and creator a text id, with no FK integrity. Live: all 4 resolve. The `plan` JSON holds further ids (flows, users, records) with no integrity. |
| A13 | Folder → tenant/entity itself | 8 domains | **The data does not say which domains belong together.** See Q1. |
| A14 | Sessions, tokens, MFA (`django_session` 22, `knox_authtoken` 3, PAT 0, MFA 0) | — | Per user, no tenant. The "selected tenant" has no home yet. |
| A15 | Huey queue (`db/huey.db`) and task arguments | file | Tasks carry e-mails and ids, no tenant. |

---

## 5. Existing data (§12): counts only

Source: the isolated restored copy of the 2026-12-09 07:09 UTC dump, plus read-only `SELECT`s on live for the relationship checks. No personal content is shown.

### 5.1 Folders and where records live

| Folder | Type | Main contents (rows) |
|---|---|---|
| Global (root) | GL | catalogues: storedlibrary 239, loadedlibrary 58, requirementnode 1,287, referencecontrol 187, terminology 53, assetclass 72, framework 6, riskmatrix 1, processingnature 14, assetcapability 10; users 6; roles 7; groups 5; role assignments 40; globalsettings 3; tprm entity 1 (built-in main); integration providers 2 |
| Nawras Pay | DO | compliance assessments 3 (420 requirement assessments), risk assessment 1, risk scenarios 4, assets 5, controls 9, evidence 5 (+5 revisions), findings assessment 1 (5 findings), threats 4, vulnerabilities 4, engagement 1, notification events 296 |
| Nawras Pay (DUMMY) | DO | engagements 3, assets 20, controls 21, evidence 13 (+13 revisions), risk assessment 1, risk scenarios 8, risk acceptance 1, teams 4, validation flows 4, flow events 11, perimeters 4, tprm entities 3, labels 4, vulnerabilities 5, notification events 39; **no default groups** (`create_iam_groups=false`) |
| Petra Online Store | DO | compliance assessment 1 (373 RA), perimeter 1, events 10 |
| Masar Logistics | DO | compliance assessments 2 (280 RA), perimeter 1, events 19 |
| Zaytouna Medical Labs | DO | compliance assessments 2 (280 RA), perimeter 1, events 29 |
| Al-Noor Private University | DO | compliance assessment 1 (148 RA), perimeter 1, events 20 |
| Najd Water Services | DO | compliance assessment 1 (148 RA), perimeter 1, events 11 |
| test | DO | compliance assessments 2 (576 RA), events 9; no perimeter row |

No business record sits in a NULL folder. The root holds catalogues and IAM only, plus the built-in main entity.

### 5.2 Users, permissions, memberships

| Item | Count |
|---|---|
| Users | 6 (6 active, 1 superuser, 0 third-party, 2 have ever logged in, 0 with an expiry date) |
| Users in any group | 1 (the superuser, in the root Administrator group) |
| Direct user RoleAssignments | 0 |
| User groups | 40 (5 root + 5 × 7 domains; DUMMY has none) |
| RoleAssignments | 40, all group-based and recursive |
| Roles | 7 built-in, 0 custom; Role↔permission links 1,092 |
| Teams / team members | 4 / 0 |
| Actors | 14 (6 user, 4 team, 4 entity) |
| Sessions / Knox tokens / PATs / MFA / social accounts | 22 / 3 / 0 / 0 / 0 |
| Registration requests | 0 |

### 5.3 Files, evidence and persistent storage

| Item | Value |
|---|---|
| Evidence / revisions | 18 / 18 (14 with an attachment, 0 with a link, 14 with a hash) |
| Attachment files on disk | `./db/attachments`: 14 files, 280 KB. **Names match the 14 DB rows exactly.** Flat directory, no folder prefix. |
| S3 | Not in use (`USE_S3` not set) |
| PostgreSQL | Docker volume `grc_sc_postgres_data` (DB size 53.2 MB) |
| Bind mount `./db` | attachments, `huey.db` (+ wal/shm, the Huey queue), `django_secret_key` |
| Bind mount `./caddy_data` | Caddy TLS data |
| Other Docker volumes on this machine | `sanadcom_postgres_data`, `sanadcom2_postgres_data`, `grc_project_*`, `iso-chat-*`, one anonymous volume. They do not belong to this compose project and were not touched. |
| Audit log | 843 entries (392 create, 451 update, 0 delete), 21 content types |
| Notifications | events 433, notifications 433 (1 recipient), delivery logs 433 |

### 5.4 Existing cross-folder relationships (read-only check on live)

| Relationship | Rows | Cross-folder |
|---|---|---|
| riskscenario ↔ assets / applied controls / existing controls / threats (non-root) / vulnerabilities | 17 / 5 / 8 / 4 / 4 | 0 / 0 / 0 / 0 / 0 |
| applied control ↔ evidences / assets | 4 / 4 | 0 / 0 |
| requirement assessment ↔ evidences; requirement assessment vs its assessment | 1; 2,225 | 0; 0 |
| evidence revision vs evidence | 18 | 0 |
| finding vs findings assessment; finding ↔ applied controls | 5; 5 | 0; 0 |
| vulnerability ↔ assets | 5 | 0 |
| risk acceptance ↔ scenarios | 1 | 0 |
| compliance / risk assessment vs perimeter | 10 / 2 | 0 / 0 |
| engagement → folder / compliance assessment / risk assessment / creator | 4 → 4 / 1 (same folder) / 1 (same folder) / 4 | — |
| pre-assessment markers → requirement / compliance assessment | 202 → 202 / 202 | — |

Every checked link stays inside one domain, so a 1-domain → 1-entity mapping would create no cross-tenant link. Other join tables were not checked one by one (they have no rows or were not in the list): Phase 9 must check them all.

---

## 6. Backup and isolated restore test (§12)

| Step | Result |
|---|---|
| Dump | `docker exec postgres pg_dump -U ciso-assistantuser -d ciso-assistant -Fc`, written inside the container and copied out with `docker cp`; temporary file removed from the container |
| File | `C:\Users\Eqra\sico-backups\before-mt-phase1.dump`, 10,079,738 bytes |
| SHA-256 | `4a9566529b1391d3ef77e0f010370dcf9ecb2850620e5d2fffc244f8cbcd5783` |
| Archive created | 2026-12-09 07:09:14 UTC, PostgreSQL 16.14, custom format, gzip, 2,939 TOC entries |
| `pg_restore --list` | exit 0; 318 `TABLE DATA` entries |
| Isolated restore | Throwaway container `mt-restore-test` (postgres:16-alpine), `--network none`, data directory on **tmpfs** (no volume), dump bind-mounted **read-only**. Restored into the database `restore_test` with `pg_restore --no-owner --exit-on-error`: exit 0 |
| Verification | Exact `count(*)` for all 318 public tables on live and on the restored copy: **identical** (9,539 rows in total). `django_migrations` 333 = 333; FK constraints 630 = 630 |
| Cleanup | `docker rm -f mt-restore-test`; no container left; Docker volume count unchanged (10) |
| Live system | Only `pg_dump` and `SELECT`s ran on live. No container, volume, setting or code was changed. |
| Not in the dump | `./db/attachments` (14 files), `./db/huey.db`, `./db/django_secret_key`, `./caddy_data`. **No file backup was made** (outside the instructions for this phase), see R1. |

---

## 7. Security findings (§15: stop and report)

None of these is a confirmed exploit today. Phase 1 is read-only and ran no attack tests. Each is a place where the current code does not meet §6/§7 once several tenants exist.

| # | Finding | Evidence | Spec |
|---|---|---|---|
| F1 | **Fail-open write check**: `_check_object_perm` allows the action when `Folder.get_folder()` returns `None`; `get_folder` itself says its path list "is not complete". Which models reach this branch is **not verified**. | `core/serializers.py:92-95`, `iam/models.py:255-276` | §6 deny by default |
| F2 | **Platform admin sees all business records**: Administrator group → role on the root, recursive. | `iam_roleassignment` live; `iam/models.py:1080-1260` | §2, §5, §11 |
| F3 | **Whole-database backup/restore** (`serdes`): export covers every folder; restore replaces everything. Gated only by the `backup` permission on the root. | `serdes/views.py:38, 76, 284` | §7 (exports), §2 |
| F4 | **Cross-folder links are not blocked**: M2M checks visibility only, so a user with rights in two domains can link their objects. No DB constraint exists (live data has 0 such links). | `core/serializers.py:145-176` | §4, §7 ("invalid relationships") |
| F5 | **Published inheritance**: published objects in an ancestor folder are visible to users of any sub-folder. All 6 users are published in the root, so anyone with `view_user` on any domain sees every user. Across tenants this becomes a user-directory leak. | `iam/models.py:1226-1258`; live `iam_user.is_published` = true for 6/6 | §7 |
| F6 | **Webhook endpoint without target folders receives every folder's events** (0 endpoints today; flag off). | `webhooks/service.py:30-38` | §7 (webhooks) |
| F7 | `_check_m2m_visibility` skips a model whose RBAC lookup raises `NotImplementedError` (fail-open for that field). | `core/serializers.py:165-169` | §6 |
| F8 | Non-atomic domain provisioning: folder saved, then groups/assignments created without one transaction. | `core/views.py:7190-7195` | §3 |
| F9 | SICO AI tables keep references as plain UUIDs (folder, assessments, RA markers) with no FK. | `ai_onboarding/models.py:21-27, 77-78` | §7 (DB constraints) |
| F10 | Data import resolves folders by **name**; with tenants, equal names could resolve to the wrong folder for a user with access to both. | `data_wizard/views.py:98-109` | §7 (imports) |

---

## 8. Risks and open questions

### Risks

| # | Risk | Impact | Mitigation in the plan |
|---|---|---|---|
| R1 | The verified backup covers the database only. Evidence files (`./db/attachments`), the Huey queue and the secret key are not backed up. | §12 requires verified backups of files and persistent storage. | Before Phase 9, with approval: copy `./db` (and `./caddy_data`) with checksums, and test a restore. |
| R2 | Unknown folder→tenant/entity mapping (A13). | Wrong reassignment = §12 violation. | Q1 must be answered before Phase 9; dry-run mapping on a restored copy. |
| R3 | Volume of change: ≈97 folder tables, ≈150 viewsets, 73 AI views, 55 Huey tasks. | Regressions in existing modules (§1 "without breaking"). | Phase-by-phase gates; full suite (~22 min) after each phase. |
| R4 | The RBAC cache is per process and shared by all tenants. | Stale or permission data mixed up after switching or suspension. | Phase 3 cache tests (suspension → revocation). |
| R5 | The SICO S3 commits on the base branch are not pushed or verified live as a released state. | Multi-tenant work would sit on unreleased code. | Q12. |
| R6 | The free disk on C: has been an issue before (builds hang below ~10 GB). | Build/restore failures. | Check free space before every build (228 GB free today). |

### Open questions (the specification is silent: "Not specified")

| # | Question |
|---|---|
| Q1 | Which existing domains form which tenant, and which become entities? The 8 domains (7 organization names + `test`) could be 8 tenants, 1 tenant with 8 entities, or a mix. Should `test` and `Nawras Pay (DUMMY)` be migrated at all? |
| Q2 | What represents an Entity: a sub-folder of a tenant folder, `tprm.Entity` with `owned_folders`, or a new model? (§15 asks to extend before replacing.) |
| Q3 | What represents a Tenant: a new model owning a top-level folder, or a top-level folder with extra fields? |
| Q4 | Which current feature flags become per-tenant "modules", and which stay platform-wide? |
| Q5 | What happens to the root-level built-in groups (global auditor, approver, …) and to the superuser? |
| Q6 | Does each tenant get its own "main" entity (today one built-in main entity owns the root)? |
| Q7 | Should row-level security be added ("where appropriate", §7), or only DB constraints? |
| Q8 | Is a separate administration application required (§9 "may be introduced")? |
| Q9 | What does "monitoring platform operations" (§2) and platform-level reporting (§11) contain? |
| Q10 | What are "entity-specific responsibilities" (§4)? |
| Q11 | Are SSO settings per tenant or platform-wide? |
| Q12 | Should Phase 2 start from this branch (with the unpushed S3 commits) or from the pushed state? |
| Q13 | Audit log entries without a resolvable object (A3): keep them platform-level, or assign them by a rule? |
| Q14 | The 5 users with no assignment: which tenant membership do they get? |
| Q15 | Does whole-database backup/restore (serdes) stay a platform-only function, or get a per-tenant version? |
| Q16 | Who is the "Independent Reviewer" (§6/§13) in the current role set? Is it Approver, or a new role? |

---

## 9. Plan for phases 2–10 (as in §17)

The scope of each phase comes from §17. The acceptance tests are taken only from §13 and §14. The estimates are working days for one developer with AI assistance. They include the full test suite (~22 min per run), a frontend image build (~4 min) where a UI changes, and a STOP for review after each phase, as done in earlier work packages. They assume Q1–Q16 are answered before the phase that needs them.

| Phase | Workstream (§17) | Expected work (§17) | Main existing pieces to reuse | Acceptance tests (§13 / §14) | Estimate |
|---|---|---|---|---|---|
| 2 | Multi-tenancy foundation | Tenant models, memberships, provisioning and default entities | Folder tree, `create_default_ug_and_ra`, `transaction.atomic`, GlobalSettings | §14 Tenant creation and provisioning; §14 Entity creation (default entity); §3 atomic: a failed provisioning leaves no tenant, membership or permission | 5–7 days |
| 3 | Security and authorization | Backend isolation, RBAC and database constraints | `get_accessible_object_ids`, `rbac_context.py` (fail-closed), `validate_folder`; fixes for F1, F4–F7, F9 | §14 Cross-tenant API access attempts; Cross-tenant object identifier manipulation; Cross-entity unauthorized access; Membership suspension and permission revocation. §13 Banking Group users cannot access any NCSC records; NCSC users cannot access Banking Group records; Ministry of Finance users cannot access Ministry of Health records unless explicitly authorized | 9–12 days |
| 4 | Organizational hierarchy | Entities, units, sub-units, positions and assignments | `Team` (members, leader, deputies), `tprm.Entity` (`parent_entity`) | §14 Organizational hierarchy management; §14 Entity creation; §2: holding a position grants no permission (test that it does not) | 4–6 days |
| 5 | Administration interface | Tenant creation, entity creation, user and permission management | Folders, users, groups, role-assignment pages; settings form | §14 Tenant creation and provisioning; Entity creation; Membership and permission management. §13 Authorized NCSC administrators can oversee the permitted ministries | 6–8 days |
| 6 | Workspace interface | Workspace selection, switching and entity selection | Focus mode (middleware, cookie, `FocusModeSelector`) | §14 Workspace switching. §13 Users with authorized memberships in both tenants can switch between them | 3–5 days |
| 7 | GRC module integration | Make all existing modules tenant-aware and entity-aware | Folder FK on 97 tables; derived paths in §4.2 | §14 Cross-tenant file and evidence access; Search result isolation; Import and export isolation; Background job isolation; Regression testing of existing GRC functionality. §13 synthetic assessments, risks, assets, controls, evidence and tasks per entity; Independent review and approval requirements remain enforced | 10–15 days |
| 8 | Reporting and AI integration | Scoped dashboards, reports, searches and AI functionality | Scoped analytics/metrology; AI fail-closed helpers, `readable_domain` | §14 Dashboard and reporting isolation; AI generation and retrieval isolation; Search result isolation. §13 All records, dashboards and reports remain correctly scoped | 5–8 days |
| 9 | Migration and validation | Safely migrate existing data in an isolated environment | Restore method from §6 of this report (tmpfs throwaway container) | §14 Data migration and restoration. §12: no record, user, file, assessment, risk, permission or audit entry deleted, overwritten or wrongly reassigned; identifiers and relationships kept (before/after counts and id sets per table) | 3–5 days (after Q1) |
| 10 | Final security verification | Cross-tenant testing, regression testing and deployment readiness | All of the above | Every §14 item, and the full §13 scenario (NCSC → Ministry of Finance / Ministry of Health; Banking Group → Bank A / Bank B). §14: "A successful frontend demonstration alone is not sufficient." | 5–7 days |
| | **Total** | | | | **≈ 50–73 working days (about 10–15 weeks)** |

Notes on the plan:
- Phase order is §17's order. Phase 9 touches the live database only after explicit approval (§15).
- §13's synthetic structure is test data. It is created in a test database, not in the live one, unless the user approves otherwise.
- After each phase: STOP, report, and wait for approval. Nothing is pushed or deployed without approval.

---

## 10. What was not done in Phase 1 (by instruction)

- No code, setting, container, volume or live data was changed. No migration was written.
- No file backup (R1) and no attack tests (the tests start in Phase 3).
- Nothing pushed. The branch `feature/multi-tenant` contains the unpushed S3 commits from `feature/sico-grc-45` plus this report.
