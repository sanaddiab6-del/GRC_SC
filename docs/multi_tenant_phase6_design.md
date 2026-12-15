# Multi-tenancy Phase 6 — Workspace interface (design, Step A)

| | |
|---|---|
| Specification | "Multi-Tenant Architecture Transformation Requirements" v1.0 (7 Dec 2026): §17 phase 6 ("Workspace interface: workspace selection, switching and entity selection"), §8 (workspace selection and switching); also §2 (tenant "workspace"; platform administrator), §5 (suspension), §6 (factor 3 "selected tenant", deny by default, backend enforcement), §7 (no untrusted tenant identifiers), §11 (tenant-level and entity-level reporting), §13, §14 (tests), §16, §18 ("Switch workspace → Tenant context switching") |
| Branch | `feature/multi-tenant`, local; no push in this step |
| Base | Phase 5 accepted, `1fe68f3` (tag `mt-phase5`) |
| Status | **Approved on 2026-12-15** with the answers in §13; implementation follows §10. |
| Rules | Test DB and the isolated e2e stack only; no push, no deploy, no rebuild of live containers, no Docker volume change. Phase 3 isolation must stay intact. Nothing that is not in the specification; where it is silent, an open question (§12); anything not in the specification is marked **NOT IN SPEC** and is not built without approval. |

---

## 1. Scope

### 1.1 The requirements of Phase 6

| # | Text of the specification | Section | Where in this design |
|---|---|---|---|
| R1 | "Workspace interface — Workspace selection, switching and entity selection." | §17 phase 6 | all |
| R2 | "Implement a workspace selection interface after authentication." | §8 | §4.1, §4.2 |
| R3 | "Users with multiple authorized memberships must be able to: View their available workspaces." | §8 | §3.1, §4.2 |
| R4 | "… Open a selected workspace." | §8 | §4.2, §4.3 |
| R5 | "… Switch between authorized workspaces." | §8 | §4.4 |
| R6 | "… Identify the currently selected workspace." | §8 | §4.5 |
| R7 | "… Select an authorized entity where applicable." | §8 | §3.2, §4.6 |
| R8 | "Switching workspaces must refresh all relevant permissions, records, search results, dashboards and cached application state." | §8 | §3.3, §4.4, §4.7 |
| R9 | "Information from the previous workspace must not remain accessible in the newly selected workspace." | §8 | §4.7, §6 |

Sections that govern these directly:

| Text | Section | Effect on Phase 6 |
|---|---|---|
| Each tenant must have its own "Workspace." | §2 | A workspace **is** a tenant. Nothing else (entity, unit, legacy domain) is a workspace. |
| "Switch workspace → Tenant context switching" | §18 | Switching changes the selected tenant (§6 factor 3), nothing more. |
| Authorization must consider "3. Selected tenant." "Access must be denied by default when authorization cannot be established. Permissions must be enforced by the backend, not only by hiding frontend buttons." | §6 | The selection is a request that the backend validates on every call (§5). |
| Tenant ownership "must not rely on untrusted tenant identifiers supplied by the frontend." | §7 | Same: the tenant and entity sent by the frontend are only requests. |
| "Suspending a membership must revoke access to that tenant without unnecessarily affecting authorized memberships elsewhere." | §5 | §7.4 |
| "Platform administrators must not automatically gain unrestricted access to confidential tenant business records." | §2 | §7.6 |
| "Tenant-level reporting: Aggregated GRC information across the entities the user is authorized to oversee." "Entity-level reporting: … the selected entity's …" | §11 | Both views must be reachable: "all authorized entities" and "one entity" (§4.6). The dashboards themselves are Phase 8. |
| "Users with authorized memberships in both tenants can switch between them." | §13 | P6-T15 |
| "Workspace switching." "Membership suspension and permission revocation." "A successful frontend demonstration alone is not sufficient …" | §14 | §9 |
| "… not simply a single-tenant platform with additional folders, workspace names or frontend filters." | §16 | The workspace is enforced by the backend (Phase 3 rule B3); the screens only carry the request. |

### 1.2 Not in Phase 6 (§17 assigns them elsewhere)

| Item | Phase |
|---|---|
| Making every existing module screen tenant- and entity-aware (forms that pick a domain, module-by-module regression inside a workspace) | 7 |
| Scoped dashboards, reports, search and AI as features (entity dashboards, tenant aggregate dashboards) | 8 |
| Mapping the existing domains and data to tenants | 9 |
| Engagement or project scope ("where applicable", §5, §8) | deferred since Q-P2-11; Phase 6 selects **entities** only |

Phase 6 makes the existing screens run **inside** the selected workspace through the backend rules already built. It does not change how each module screen works.

---

## 2. What exists, and what changes

### 2.1 Today (end of Phase 5)

| Piece | Where | State |
|---|---|---|
| Selected tenant carrier `X-Tenant-Id` | `backend/tenancy/middleware.py` (`TenantContextMiddleware`) | Validated on every call: active membership in an active tenant, otherwise **403**; no header = no tenant selected (B3: no tenant folder in scope). Exempt paths are shared with focus mode (`core/focus_middleware.py: _is_path_exempt`), so `/api/iam/current-user/` ignores the header. |
| Who sends `X-Tenant-Id` | `frontend/src/lib/utils/tenancy.ts` `organizationApi` | **Only** the Phase 5 organization screens, with the tenant taken from their URL `/organization/{tenant}/…` (Q-P5-1). Every other screen sends nothing, so a tenant member sees no tenant record anywhere else. |
| Platform administration screens | `platformApi` | Never send a tenant (P5-T7). |
| Focus mode (`X-Focus-Folder-Id`) | `core/focus_middleware.py`; `hooks.server.ts` sends it from the `focus_folder_id` cookie when the `focus_mode` flag is on; engine intersects results with the focus subtree (`iam/models.py`) | Only narrows, never widens, not validated. The flag is off on the live installation, and the selector component (`FocusModeSelector.svelte`) **is not mounted anywhere** in the application (checked: no import). |
| Engine rules | `tenancy/boundary.py` (B1–B7, E2) | B3: with a tenant selected only that tenant's folders and the root are in scope; legacy domains and other tenants are out. Unchanged by Phase 6. |
| Tenants the caller may pick | `GET /api/tenancy/tenants/` | Since 9f9c167 also returns the tenants of the caller's active memberships in active tenants (5 fields). It does **not** return the entities of the caller's scope: `entities/` is filtered by the caller's `view_tenantentity`, which ordinary members do not hold. |
| Current user | `GET /api/iam/current-user/` (`iam/views.py: CurrentUserView`), called by `hooks.server.ts` on every request with the global `fetch` | `permissions` is the union of **all** the user's assignments (`RoleAssignment.get_permissions`, not scope-aware); the sidebar filters its items with it. `accessible_domains` and `domain_permissions` already go through the engine (Scope), but without a tenant selected. |
| Backend calls from the frontend | `hooks.server.ts` `handleFetch` | Every server-side call to the backend made with `event.fetch` passes here (pages, actions, `fe-api` proxies, the AI proxy, the analytics page). The only browser-side backend calls are allauth (login, MFA), which are exempt paths. |
| Client-side state that holds data or ids | `lib/utils/stores.ts` and others | Persisted: `focusMode` (localStorage), `tableStates` (localStorage, page numbers only), `lastAccordionItem` (localStorage), `auditFilters` (localStorage, keyed by assessment id), `hideSuggestions`, `showAllEvents`, `expandedNodes` (sessionStorage; tree nodes with names), the AI onboarding workflow snapshot (`aiOnboardingState.svelte.ts`, localStorage, holds a case reference and step data), Quick Start (localStorage). In memory: `createModalCache`, `tableHandlers`. |
| Backend response caches | `cache_page` in `core/views.py` | After F13 (Phase 3) only static choice lists are cached (checked again: status, severity, content-type lists). No tenant data. The RBAC caches are versioned per process and hold no per-request results. |

### 2.2 Changes, in one sentence each

1. **Backend:** one read endpoint listing the caller's own workspaces and their authorized entities (§3.1); a validated entity request in the same middleware as the tenant (§3.2, Q-P6-1); `current-user` answers for the selected workspace (§3.3); refusals carry a stable code (§3.4).
2. **Frontend:** the selected workspace is kept in a cookie and sent with **every** backend call (`handleFetch`), not only from the organization screens; a selection page after login; a switcher that shows the current workspace and entity; switching clears the client state and reloads (§4).

No migration, no model change, no change to the engine rules (B1–B7, E2) or to any existing endpoint's access rule.

---

## 3. Backend

### 3.1 The caller's workspaces (R3, R7)

`GET /api/tenancy/workspaces/` — read-only list, for the authenticated caller only:

| Field | Content |
|---|---|
| `id`, `identifier`, `name` | of each tenant where the caller has an **active membership** and the tenant is **active** — the same rule as the header (`middleware.tenant_selectable`) |
| `entities` | the **active** entities (E2) of that tenant inside the membership's scope: every active entity when `all_entities`, else the active entities of its scope rows. Each: `id`, `name`. |

- No other user's data; no membership of another user; no roles, modules or folder ids. A suspended membership, a suspended or archived tenant, and suspended or archived entities are not listed.
- No query parameters; no write method (POST/PATCH/DELETE → 405).
- Not exempt from the tenant header: it is called without one (§4.2). With an invalid header it is refused like every other path.
- A platform administrator without memberships gets an empty list (§7.6).

Why a new endpoint and not `tenants/` or `entities/`: `tenants/` has no entity scope, and `entities/` answers by the `view_tenantentity` permission, which an Analyst or Reader does not hold; widening either would change what an existing endpoint returns. Alternative (not recommended): add `entities` to the member rows of `tenants/`.

### 3.2 Entity selection carrier (R7) — Q-P6-1

Proposed (option A): a second request header, **`X-Entity-Id: <entity uuid>`**, read by the same `TenantContextMiddleware`, after the tenant check:

| Condition | Result |
|---|---|
| No `X-Tenant-Id` (or it was refused) | **403** — an entity cannot be selected outside a workspace |
| Malformed id | 403 |
| The entity is not in the selected tenant, is not active (E2), or is not in the caller's membership scope | **403** — never a silent fallback to the whole tenant |
| Valid | The request is narrowed to that entity's folder subtree through the existing focus narrowing (`focus_folder_id_var` set to the entity folder), which the engine already intersects with every result in `is_access_allowed`, `get_accessible_folder_ids` and `get_accessible_object_ids` |

- It can only **narrow**: the focus intersection runs before and in addition to B1–B4, and the entity must already be inside the membership scope.
- Shared catalogues in the root (frameworks, reference controls, matrices) stay reachable through the engine's published inheritance, which the focus intersection does not remove. P6-T2 checks a create flow that references a shared framework with an entity selected; if it fails, it is reported, not widened.
- The existing `X-Focus-Folder-Id` header keeps its meaning for legacy domains (no workspace selected). When `X-Entity-Id` is given it decides the narrowing.
- The SICO AI agent tools already take `focus_folder_id_var` as their default folder (`ai_onboarding/sico_ai_agent_tools.py`), so with an entity selected they default to that entity.

Option B: reuse `X-Focus-Folder-Id` with the entity folder, as Phase 3 §2.1 anticipated. Not recommended: the backend ignores that header unless the `focus_mode` flag is on (off on the live installation), and it is not validated, so a removed or suspended entity gives silently empty pages instead of a refusal.

### 3.3 Current user inside a workspace (R8 "refresh all relevant permissions")

- `TenantContextMiddleware` gets its **own** list of exempt paths: the focus list **minus** `/api/iam/current-user/`. The focus middleware's list is not changed.
- `CurrentUserView`, when a tenant is selected:
  - `accessible_domains`, `domain_permissions`: unchanged code; they already go through the engine, so they now describe the selected workspace (and entity) only;
  - `permissions`: computed from the selected workspace only — the union of the codenames in `domain_permissions` (the engine's scoped view) instead of every assignment of the user. Today's value is kept **unchanged** when no tenant is selected, so legacy users see no difference;
  - two added read fields: `workspaces_available` (number of entries §3.1 would list) and `workspace` (`{tenant: {id, name}, entity: {id, name} | null}` or `null`), so the page that calls it on every request can identify the selection (R6) and decide whether the selection page is needed (§4.1) without a second call.
- The sidebar keeps filtering its items with `permissions`, which now follows the workspace. It stays a convenience; the API decides (§6).

### 3.4 Refusal codes

The two middleware refusals keep status **403** and their message, and add a stable `code`: `tenant_not_selectable` (tenant header refused) and `entity_not_selectable` (entity header refused). The frontend recognises them without reading the message (§4.8). The module refusal (`module_not_enabled`) gets a code too, for the same reason; its behaviour does not change.

### 3.5 Not changed

Engine rules B1–B7 and E2, services, models, migrations, every existing endpoint's access rule, the tenancy views, background jobs (they pass the tenant explicitly), the audit registration.

---

## 4. Frontend

### 4.1 Where the selection is kept

- Two cookies, set **only by the server** (SvelteKit form action of the selection page or the switcher, which has SvelteKit's origin check): `workspace_tenant` and `workspace_entity`; `httpOnly`, `Secure`, `SameSite=Lax`, `path=/`.
- They are only a carrier: the backend validates them on every call (§3, §6). Changing them by hand gives either the same access (another workspace the user is a member of) or a 403.
- Cleared at logout and at login (Q-P6-6).

### 4.2 Selection page after authentication (R2, R3, R4)

New route `/workspaces`:

- Lists the entries of `GET /api/tenancy/workspaces/` exactly as returned: tenant name and identifier, and its authorized entities.
- **Open** = a POST action. It first asks the backend (`current-user` with the requested `X-Tenant-Id`); only if the backend accepts does it set the cookie, then it redirects to `next` (if it is a path inside the app) or to the home page. A refusal is shown as returned.
- Empty list: a message saying that no workspace is available (and the legacy entry of Q-P6-3, if approved).
- One entry (and no legacy access, Q-P6-3): opened at once without showing the list (Q-P6-2).
- The page itself never sends a workspace (it must work when the stored one was revoked).

**When the page is shown** (decided in the `(app)` layout, on every navigation, from the `current-user` answer):

| User | Behaviour |
|---|---|
| No membership (`workspaces_available = 0`): legacy users, a platform administrator without membership | Exactly as today; no selection page, no switcher, no cookie |
| Memberships, no workspace selected | Redirected to `/workspaces?next=<path>`, except on the pages of §4.3 |
| Memberships, a workspace selected and accepted | The page opens in that workspace |
| The stored workspace or entity was refused | §4.8 |

### 4.3 Which calls carry the workspace

`handleFetch` (`hooks.server.ts`) adds `X-Tenant-Id` (and `X-Entity-Id` when an entity is selected) to every call to the backend API, read from the cookies, **except**:

| Exception | Reason |
|---|---|
| Pages under `/workspaces` | They must work with a revoked selection (§4.2) |
| Pages under `/platform-admin` | Platform administration never runs in a tenant (Phase 5 §5, P5-T7 kept) |
| Login, logout, MFA, password reset and the other `(authentication)` pages | No workspace before authentication |
| A request that already carries `X-Tenant-Id` | The organization screens (§5) |

`validateUserSession` (global `fetch`, not `handleFetch`) sends the same headers itself. The legacy focus header is **not** sent while a tenant workspace is selected (entity selection replaces it); without a workspace it behaves as today.

### 4.4 Switching (R5, R8)

A switcher in the sidebar header (next to the user menu) lists the same entries as §4.2 and the entities of the current workspace. Switching is a POST action on `/workspaces` (same validation as §4.2), followed in the browser by:

1. removal of every client-side store that can hold records, names or ids of a workspace: `focusMode`, `tableStates`, `lastAccordionItem`, `auditFilters`, `hideSuggestions`, `showAllEvents`, `expandedNodes`, the AI onboarding workflow snapshot, the Quick Start key, and the in-memory `createModalCache` and `tableHandlers` (the list is kept in one place and tested, P6-T11);
2. a **full page load** of the home page (`window.location.assign`), not a client-side navigation, so no in-memory state of the previous workspace survives;
3. a message to the user's other open tabs (Q-P6-5) so they reload too.

After switching the tenant, the entity selection is reset to "all authorized entities" (Q-P6-4). The page opened after switching is the home page (Q-P6-9): the previous URL usually names a record of the previous workspace.

### 4.5 Identifying the current workspace (R6)

The sidebar header shows on every page the current workspace name and, when one is selected, the entity name (from `current-user.workspace`, §3.3). Without a workspace (legacy users) nothing is shown, as today.

### 4.6 Entity selection (R7)

- In the switcher: "All authorized entities" (no narrowing: the tenant-level view of §11) and the authorized active entities of the workspace (the entity-level view of §11).
- A member whose scope is one entity sees that entity only; nothing to choose.
- Choosing an entity is a POST action like switching (same clearing and reload), because it changes what every list shows.

### 4.7 Nothing of the previous workspace remains (R9)

| Place | Measure |
|---|---|
| Backend results | Every call carries the new workspace; B3 removes the previous tenant's folders, the entity header narrows (§3) |
| Server-rendered pages and SvelteKit data | No server-side cache of page data exists; the full page load re-runs every load with the new cookies |
| Client stores | Cleared (§4.4 step 1) |
| In-memory state | Full page load (§4.4 step 2) |
| Other tabs | Reload on switch (Q-P6-5) |
| Back button (browser page cache) | A page restored from the browser's back-forward cache is reloaded (`pageshow` with `persisted`), so it is rendered again in the current workspace (Q-P6-10) |
| Backend caches | Only static choice lists (§2.1); the RBAC caches hold no results per user or tenant |

### 4.8 Revoked or suspended selection

If the backend refuses the stored selection (`tenant_not_selectable` on `current-user`, §3.4): the cookies are deleted, the user stays logged in, a message says the workspace is no longer available, and the user is sent to `/workspaces`. For `entity_not_selectable` only the entity cookie is deleted and the user stays in the workspace. API calls made in the meantime are refused by the backend anyway (403), so nothing is shown from the revoked workspace.

---

## 5. What changes from the Phase 5 temporary approach (Q-P5-1)

| Phase 5 | Phase 6 |
|---|---|
| Only the organization screens send `X-Tenant-Id`, taken from their URL | Every screen sends the selected workspace (§4.3) |
| A member of two tenants opens either organization screen by URL | The organization screens open in the **selected** workspace. Their routes `/organization/{tenant}/…` are kept (links, tests and the Phase 5 code stay as they are); the layout accepts the URL only when it equals the selected workspace, otherwise it redirects to `/workspaces?next=<path>` — it never switches on a GET (Q-P6-8). `organizationApi` keeps sending the URL tenant, which is then always the selected one. |
| `/organization` lists the member's tenants | Redirects to `/organization/{selected tenant}/`, or to `/workspaces` when none is selected |
| Platform administration sends no tenant | Unchanged (§4.3 exception) |

Existing screens and routes:

- **Legacy users and every user without a membership** (all users of the live installation today): no redirect, no new header, `current-user` unchanged — byte-for-byte the same answer as before Phase 6 (P6-T3).
- **Every existing route** stays; inside a workspace the same pages call the same API with the header, and the engine already scopes them (Phases 3–4). Module-by-module work inside a workspace is Phase 7.
- **Focus mode for legacy domains:** unchanged.
- **The Phase 5 e2e scenario** (`frontend/tests/functional/multi-tenant-admin.test.ts`) is updated to open the workspace before the organization screens; its checks stay the same.

---

## 6. Security

The selected workspace never widens access. The backend stays the only enforcer.

| # | Invariant | How it is kept | Test |
|---|---|---|---|
| S1 | Deny by default (§6) | Tenant header: active membership + active tenant, else 403 (Phase 3, unchanged). Entity header: inside the selected tenant, active, in scope, else 403. No header: no tenant folder in scope (B3). | P6-T2, P3-T1 (re-run) |
| S2 | The selection only narrows | A tenant can be selected only through the caller's own active membership, and inside it the engine still applies the membership's roles, entity scope and modules (B1, B2, B4, E2). The entity narrows by intersection. For every list route: results with an entity ⊆ results with the tenant only ⊆ what the membership grants. | P6-T2, P6-T5 |
| S3 | Membership and scope are checked on **every** request, server-side | The middleware runs on every call; no selection is stored on the server, in the token or in a session; the cookies are only carriers | P6-T2, P6-T7 |
| S4 | No untrusted identifier is trusted (§7) | A tenant or entity id sent by the frontend is validated like any other request; guessing another tenant's id gives 403 | P6-T2, sweep |
| S5 | The frontend decides nothing (§6) | The workspace list comes from the API; opening a workspace asks the backend first; hidden menu items are convenience only | P6-T8–P6-T10 |
| S6 | Phase 3 boundary unchanged | No change to `tenancy/boundary.py` or the engine functions. B1–B7 and E2 keep their tests. | P6-T5, P6-T6 |
| S7 | Phase 5 header rules kept | `X-Tenant-Id` keeps its validation and its 403; the platform administration screens never send it (P5-T7 kept); the organization screens send only the selected workspace | P6-T8, P6-T12 |
| S8 | Platform boundary (§2, §9) | A platform administrator without membership cannot select any tenant (the header is refused, the list is empty); platform screens never run in a tenant | P6-T1, P6-T15 |
| S9 | Selection changes are deliberate | Only by a POST action with SvelteKit's origin check; never on a GET or by a link | P6-T10 |
| S10 | Revocation is immediate | Suspension bumps the `tenancy` cache version (Phase 3), so the next call in any process is refused; the frontend then drops the selection (§4.8) | P6-T7, P6-T15 |

---

## 7. Behaviour by case

| # | Case | Behaviour |
|---|---|---|
| 7.1 | User with **one** workspace | After login the workspace opens at once (Q-P6-2); the switcher shows its name; entity choice as §7.3 |
| 7.2 | User with **several tenants** (e.g. NCSC and Banking Group) | Selection page after login lists both; switcher to change; each switch clears and reloads (§4.4); no NCSC id appears while in Banking Group and the reverse |
| 7.3 | **Several entities** in one tenant (e.g. NCSC Tenant Administrator: Ministry of Finance and Ministry of Health) | Opens with "All authorized entities" (Q-P6-4); choosing Ministry of Finance narrows every list, search and count to it; a Ministry of Finance-only user is offered Ministry of Finance only, and the header for Ministry of Health is refused |
| 7.4 | **Suspended membership** | Not listed; a stored selection is refused on the next request and the user goes to the selection page with a message (§4.8); the other memberships keep working (§5) |
| 7.5 | **Suspended or archived tenant** | As 7.4 for every member. **Suspended or archived entity**: not listed; if it was selected, only the entity selection is dropped (E2 already makes it unreachable) |
| 7.6 | **Platform administrator without memberships** | No selection page, no switcher, no tenant header; platform administration and legacy domains as today; no tenant record anywhere (B1). With a membership (Q-P3-3) they are a member like any other in that workspace, and the platform screens still run without it |
| 7.7 | User with **no membership** (legacy) | Unchanged (§5) |
| 7.8 | User with memberships **and** legacy-domain access (only possible before Phase 9) | Q-P6-3 |

---

## 8. Reuse versus new (§15)

| Reused | For |
|---|---|
| `TenantContextMiddleware`, `tenant_selectable`, the tenancy state cache | Tenant and entity validation |
| Focus narrowing in the engine (`focus_folder_id_var`) | Entity narrowing |
| `current-user` and its call on every request | Identification and the redirect rule, without an extra call |
| `handleFetch` | One place that adds the headers to every backend call |
| Sidebar header, `Form`/superforms actions, flash messages, Paraglide (English and Arabic keys) | Switcher, selection page, messages |
| `organizationApi` and the Phase 5 routes | Organization screens, unchanged except the layout check |

| New | Why |
|---|---|
| `GET /api/tenancy/workspaces/` | §3.1 |
| `X-Entity-Id` handling (if Q-P6-1 A) | §3.2 |
| `/workspaces` route, switcher component, the list of client stores to clear | §4 |

---

## 9. Tests

### 9.1 Backend (pytest, test DB, existing runner)

| Test | Source | What |
|---|---|---|
| P6-T1 Workspaces list | §8 R3, R7; §5; §2 | Each §13 actor gets exactly their active memberships in active tenants, with the active entities of their scope; suspended membership, suspended/archived tenant, suspended/archived entity absent; platform administrator without membership: empty; no data of other users; write methods 405 |
| P6-T2 Entity header | §8 R7; §6; §7 | Valid entity narrows every list to it (Ministry of Health records absent); entity of the other tenant, outside scope, suspended/archived, malformed, or without a tenant header: 403 with `entity_not_selectable`; subset property (S2) over every list route; create with a shared framework works with an entity selected |
| P6-T3 Current user | §8 R8 | With a workspace: `permissions`, `accessible_domains`, `domain_permissions` describe that workspace only; switching changes them; without a workspace: answer identical to the pre-Phase-6 answer for a legacy user and for the platform administrator; `workspace` and `workspaces_available` correct |
| P6-T4 Refusal codes | §6 | Status 403 and messages unchanged, `code` present for tenant, entity and module refusals |
| P6-T5 URL sweep | §14 cross-tenant API and identifiers | The Phase 3–5 sweep (P3-T2/T3, P4-T11, P5-T4) extended with the new route and a pass with `X-Entity-Id`: no leak; the **89 known server errors identical** (same list as `docs/multi_tenant_phase3_sweep_server_errors.md`) |
| P6-T6 Full suite | §14 regression | **The same 488 failing ids** (454 failed + 34 errors), none new, none gone |
| P6-T7 Switching and revocation (backend) | §13, §14, §5 | P3-T13 extended: NCSC → Banking Group → back, and Ministry of Finance → Ministry of Health, over lists, search, counts and notifications; suspension in one process refuses the next call in another |

### 9.2 Frontend (vitest, local Node; baseline measured before the first frontend commit — 205 tests at the end of Phase 5)

| Test | What |
|---|---|
| P6-T8 Headers | `handleFetch` adds the tenant and entity headers from the cookies to backend calls only; not on `/workspaces`, `/platform-admin`, the authentication pages, nor to other hosts; a request that already has `X-Tenant-Id` keeps it; legacy focus header not sent inside a workspace; `validateUserSession` sends the same headers |
| P6-T9 Refused selection | `tenant_not_selectable` → cookies deleted, user not logged out, redirect to `/workspaces` with a message; `entity_not_selectable` → entity cookie only; any other error handled as today |
| P6-T10 Selection page | List shown as returned; open = POST, cookie set only after the backend accepted; refusal shown as returned; one entry opens at once; no GET changes the selection |
| P6-T11 Switching clears | Every store in the clearing list is removed; full page load; other tabs notified; `pageshow` restore reloads |
| P6-T12 Organization screens | URL tenant = selected: as Phase 5; different: redirect to `/workspaces?next=`; `/organization` redirects; P5-T6–P5-T8 still pass |
| P6-T13 Login and logout | Cookies cleared on both |
| P6-T14 Baseline | The existing vitest suite unchanged apart from the new tests |

### 9.3 End to end (§13, §14)

**P6-T15**, Playwright on the isolated stack `frontend/tests/e2e/stack/` (own network, tmpfs database, branch code mounted read-only). **Before `up`, the available memory is checked; if it is not enough, stop and report. Live containers, networks and volumes are never touched, stopped or restarted.**

Scenario (through the screens, with the §13 structure and synthetic records per entity):

1. User with memberships in NCSC and Banking Group logs in → selection page lists exactly these two → opens NCSC → the sidebar shows NCSC → NCSC records visible.
2. Selects Ministry of Finance → Ministry of Health records gone from lists, search and dashboard counts → "All authorized entities" brings them back.
3. Switches to Banking Group → no NCSC name or id in lists, search, dashboard, notifications; back button shows no NCSC page; a second tab reloads into Banking Group.
4. Ministry of Finance-only user: one workspace opens at once; only Ministry of Finance offered.
5. Platform administrator suspends the NCSC membership of the two-tenant user (other session) → that user's next navigation goes to the selection page with a message, Banking Group still works. Same for a suspended tenant and a suspended entity.
6. Platform administrator without memberships: no selection page, platform screens work, no tenant record.
7. Legacy user without membership: no change.
8. The Phase 5 scenario (P5-T10, updated for §5) passes.

The stack is removed at the end.

§14 "A successful frontend demonstration alone is not sufficient": P6-T1–P6-T7 check the backend rules; the screen tests only check that the screens carry the selection and drop it when refused.

---

## 10. Implementation order after approval (one commit each, tests in the same commit)

1. Backend: middleware exempt list of its own, refusal codes, `X-Entity-Id` (per Q-P6-1); P6-T2, P6-T4.
2. Backend: `GET /api/tenancy/workspaces/`, `current-user` in a workspace; P6-T1, P6-T3, P6-T7; sweep extended (P6-T5).
3. Frontend: vitest baseline measured; cookies, `handleFetch`, `validateUserSession`, refused selection, login/logout clearing; P6-T8, P6-T9, P6-T13.
4. Frontend: `/workspaces` page and the layout redirect; P6-T10.
5. Frontend: switcher, current workspace and entity display, entity selection, client-state clearing, other tabs, back-button reload; P6-T11.
6. Frontend: organization screens follow the selected workspace; Phase 5 e2e spec updated; P6-T12.
7. P6-T15 on the isolated stack (memory check first), P6-T6 full suite, sweep; report and STOP.

Estimate: 4–6 working days.

## 11. Rollback

- Code: `git revert` of the Phase 6 commits, or reset to tag `mt-phase5`. Nothing is pushed in this phase.
- Database: no migration and no data written by Phase 6 code; nothing to undo.
- Browsers: the two cookies are ignored by the Phase 5 code; the `X-Entity-Id` header is ignored by the Phase 5 backend. Cleared client stores only lose page numbers and filters.
- Live: nothing deployed.

---

## 12. Questions (the specification does not decide)

| # | Question | Options | Recommendation |
|---|---|---|---|
| Q-P6-1 | How is the selected entity carried to the backend? | **A** a new `X-Entity-Id` header, validated by the middleware (in the selected tenant, active, in scope, else 403), applied through the existing focus narrowing. **B** reuse `X-Focus-Folder-Id` as Phase 3 anticipated: needs the `focus_mode` flag on, not validated, a revoked entity gives silently empty pages. | **A** |
| Q-P6-2 | A user with exactly one workspace: open it at once, or always show the selection page? (§8 lists the choices for "users with multiple authorized memberships"; Q-P3-10 left this to the Phase 6 screen.) | **A** open at once (the backend still validates every call). **B** always show the page. | **A** |
| Q-P6-3 | Before Phase 9, a user can have both tenant memberships and access to existing (legacy) domains. With a workspace selected, B3 hides legacy domains. Should the selection page also offer "Existing domains (no workspace)"? | **A** yes, only to users who have legacy access (keeps existing functionality, §1); it disappears once Phase 9 maps the domains. **B** no: such users see tenant workspaces only and lose the legacy domains until Phase 9. | **A** (affects only test data today: the live installation has no tenant) |
| Q-P6-4 | Which entity is selected when a workspace opens? | **A** none: "All authorized entities" (the tenant-level view of §11). **B** force the user to pick one entity. **C** the tenant's default entity — **NOT IN SPEC** as a rule (Q-P4-4 decided there is no default-entity rule). | **A** |
| Q-P6-5 | Several open tabs: the cookie is shared by the browser, so a switch in one tab changes the next request of the others. | **A** the other tabs reload when one switches (§8 "must not remain accessible"). **B** nothing: the other tabs show their old page until they navigate (backend calls already follow the new workspace). **C** a workspace per tab, in the URL of every page — changes every route; **NOT IN SPEC**. | **A** |
| Q-P6-6 | Remember the last workspace after logout or a new login? | **A** no: cleared at logout and login; the user selects after each login (§8 "after authentication"). **B** remember it — **NOT IN SPEC**. | **A** |
| Q-P6-7 | The legacy focus header inside a tenant workspace | **A** not sent while a tenant is selected (the entity selection replaces it; the focus selector is not mounted anywhere today, so nothing visible changes). **B** sent as today (intersects with the entity; a legacy focus folder gives empty pages inside a workspace). | **A** |
| Q-P6-8 | Organization screens' URL (`/organization/{tenant}/…`, Q-P5-1) | **A** keep the routes; the URL tenant must equal the selected workspace, else redirect to `/workspaces?next=` (never switch on GET). **B** remove the tenant from these URLs (route change, Phase 5 tests rewritten). | **A** |
| Q-P6-9 | Page opened after a switch | **A** the home page. **B** stay on the same path (often a record of the previous workspace → 404). | **A** |
| Q-P6-10 | Back button after a switch (browser back-forward cache) | **A** a restored page reloads, so it is rendered in the current workspace. **B** nothing (the old page can be seen again until reloaded). | **A** |
| Q-P6-11 | `current-user.permissions` inside a workspace (§3.3) | **A** computed for the selected workspace only (§8 "refresh all relevant permissions"); unchanged without a workspace. **B** keep today's union of every assignment (menus of other tenants' roles stay visible; the API still refuses). | **A** |

Not proposed (**NOT IN SPEC**, not built unless you ask): a "default workspace" or "favourite workspace" preference, remembering the last workspace (Q-P6-6 B), a workspace per tab (Q-P6-5 C), workspace logos or colours, search inside the workspace list, engagement/project selection (deferred, Q-P2-11).

---

## 13. Decisions recorded on 2026-12-15 (design approval)

| Question | Decision |
|---|---|
| Q-P6-1 | **A.** A new `X-Entity-Id` header, validated by the backend (in the selected tenant, active, in the membership's scope, otherwise 403), applied through the existing focus narrowing. |
| Q-P6-2 | **A.** A user with exactly one workspace has it opened directly. |
| Q-P6-3 | **A.** "Existing domains (no workspace)" is offered only to users who have access to legacy domains. |
| Q-P6-4 | **A.** A workspace opens with "All authorized entities". The default-entity option (C) is **NOT IN SPEC** and is not implemented. |
| Q-P6-5 | **A.** The other open tabs reload when one tab switches. A workspace per tab (C) is **NOT IN SPEC** and is not implemented. |
| Q-P6-6 | **A.** The last workspace is not remembered after logout; the selection is cleared at logout and login. Remembering it (B) is **NOT IN SPEC**. |
| Q-P6-7 | **A.** The legacy focus header is not sent while a tenant workspace is selected. |
| Q-P6-8 | **A.** The `/organization/{tenant}/…` routes are kept; the URL tenant must equal the selected workspace, otherwise redirect to `/workspaces?next=` (never a switch on GET). |
| Q-P6-9 | **A.** The home page opens after a switch. |
| Q-P6-10 | **A.** A page restored by the back button (back-forward cache) is reloaded. |
| Q-P6-11 | **A.** `current-user.permissions` is computed for the selected workspace only; unchanged without a workspace. |

Anything found during implementation that this design or the specification does not cover is stopped and asked, not decided.

Decisions asked during implementation (2026-12-15):

| Point | Decision |
|---|---|
| `GET /api/tenancy/workspaces/` with a workspace selected (found by the sweep P3-T2: the two-tenant user, with NCSC selected, saw the Banking Group workspace and its entity id in that answer) | **Only the selected workspace** is returned when `X-Tenant-Id` is sent; without it, all of the caller's workspaces. The selection page and the switcher call it without a workspace. The Phase 3 sweep rule stays strict, with no exception. |
| `current-user` new fields (§3.3) versus "answer unchanged" (§5) | `workspaces_available` and `workspace` are added **only** when the user has at least one workspace or one is selected; users without memberships get exactly the old answer. |
| MFA setup page (`/setup-mfa`) | Treated as an authentication page (§4.3): no workspace header, no redirect to the selection page. |
| P6-T15 finding 1: the §4.8 message after a refused entity never appeared. Pre-existing cause: both `(app)/+layout.server.ts` and `(app)/(internal)/+layout.server.ts` called `loadFlash`; the second found the cookie consumed and its `flash: undefined` hid the message on every internal page (any message sent with a server redirect) | The duplicate is removed: the flash message is loaded once, by the `(app)` layout. |
| P6-T15 finding 2: a refused workspace with exactly one workspace left: the message showed on the selection page, then the auto-open (Q-P6-2) left the page at once | Auto-open stays; the message is set again by the accepted auto-open, so it is shown on the page that opens. |
| P6-T15 finding 3: a click on the selection page or the switcher before the page's JavaScript is loaded posts the form without JavaScript: the selection is stored, but the page stays, the browser stores are not cleared and the other tabs are not told | Left as it is (known limitation): the backend validates every call; another click or any navigation continues. |

## 14. Known limitations and follow-ups (recorded at Phase 6 acceptance, 2026-12-15)

Recorded only; none of these is fixed in Phase 6. Each needs its own decision before any change.

| # | Point | Effect today |
|---|---|---|
| L1 | **Click before the page's JavaScript is loaded** (P6-T15 finding 3). A click on the selection page or the workspace switcher before hydration posts the form without JavaScript. | The selection is stored, but the page stays on `/workspaces?/open`, the browser stores are not cleared and other tabs are not told. Opening any page afterwards uses the new workspace. Left as a known limitation by decision. |
| L2 | **Old organization page left in place.** `frontend/src/routes/(app)/(internal)/organization/+page.svelte` (the Phase 5 tenant list) is no longer reachable: its `+page.server.ts` always redirects to `/organization/{selected tenant}/` or to `/workspaces?next=%2Forganization`. | Dead code only, no behaviour. Follow-up: remove the page or keep it, by decision. |
| L3 | **"suspended" status has no translation key.** The platform administration tables translate a status value when a key exists: `active` shows as "Active", `suspended` (no key in `messages/*.json`) shows as raw lowercase "suspended". | Display inconsistency only. Follow-up: add the translation key(s). The P6-T15 scenario compares statuses without regard to letter case (9428324). |
