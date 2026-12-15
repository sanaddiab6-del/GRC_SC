# Multi-tenancy isolated stack (Phase 5, P5-T10)

A throw-away stack for the Phase 5 end-to-end scenario
(`frontend/tests/functional/multi-tenant-admin.test.ts`) and for reviewing the
administration screens by hand. Design: `docs/multi_tenant_phase5_design.md` (Q-P5-7).

It uses its own Docker network (`mt-p5-e2e-net`), a PostgreSQL container whose data
lives in memory (tmpfs, gone on `down`), and the backend image (`sanadcom-backend:local`,
or `E2E_BACKEND_IMAGE`) with this checkout's backend code mounted read-only. The backend
is published on `127.0.0.1:18000` only. No live container, network or volume is used.

Check the available memory before `up` (the stack needs about 1.5 GB, plus Vite and a
browser on the host). With `E2E_LOW_MEMORY=1` set for `up`, the backend runs one gunicorn
worker and PostgreSQL uses small buffers.

## Commands

Run from anywhere (Git Bash on Windows, or bash on Linux):

```
bash frontend/tests/e2e/stack/stack.sh <command>
```

| Command | What it does |
|---|---|
| `up` | Creates the network, the tmpfs database and the backend container. The backend's `startup.sh` migrates a fresh database; it stops at `core 0152` (see `fix`), then gunicorn starts. Wait until `http://127.0.0.1:18000/api/build/` answers (about 4–10 minutes). |
| `fix` | Works around a known pre-existing issue, on this throw-away database only: an empty database cannot pass `core 0152` (design doc, "Known pre-existing issue — not fixed"). Records 0152 as applied, finishes the migrations (startup sync creates the built-in roles), creates the platform administrator. The last line printed is the number of unapplied migrations: expect `0`. |
| `seed` | Creates the three other test accounts (no tenant data). |
| `demo` | Optional, for a manual review: creates the demo tenant data below (`demo.py`, written through the tenancy services, as the screens do). Does nothing if a tenant already exists. Do not run it before the Playwright scenario, which creates its own tenants. |
| `workspaces` | Phase 6 (P6-T15): adds the workspace-scenario data on top of `demo` (`workspaces.py`, below). Run `demo` first. |
| `snapshot` / `reset` | `snapshot` keeps the current database as a template; `reset` returns to it (and restarts the backend, which reloads the mounted code). Used to re-run the scenario on a clean database. |
| `down` | Removes the containers and the network. |

Then run the frontend locally against the stack (from `frontend/`):

```
PUBLIC_BACKEND_API_URL=http://localhost:18000/api pnpm exec vite dev --port 5180 --strictPort
```

and open `http://localhost:5180` (use `localhost`, not `127.0.0.1`: the session cookies
are `secure`, which browsers accept on `http://localhost` only).

## Test accounts

All four have the password `E2e-Pass-2026!x` (override with `E2E_PASSWORD` before `up`,
`fix` and `seed`). They exist only in the throw-away database.

| Account | Role |
|---|---|
| `admin@e2e.test` | Platform administrator (BI-UG-ADM). On first login the existing welcome dialog appears ("Skip for now"). |
| `ncsc-admin@e2e.test` | No membership after `seed`; Tenant Administrator of NCSC after `demo` |
| `bank-admin@e2e.test` | No membership after `seed`; Tenant Administrator of Banking Group after `demo` |
| `mof-user@e2e.test` | No membership after `seed`; Entity Administrator after `demo` |

## Demo data (`demo`)

| Tenant | Entities | Members |
|---|---|---|
| NCSC (`ncsc`) | Ministry of Finance (default), Ministry of Health | `ncsc-admin` Tenant Administrator, all entities; `mof-user` Entity Administrator, Ministry of Finance |
| Banking Group (`banking-group`) | Bank A (default) | `bank-admin` Tenant Administrator, all entities; `mof-user` Entity Administrator, Bank A |

In Ministry of Finance: units Cybersecurity Department and SOC (under it), position
Head of SOC, and `mof-user` assigned as Head of SOC in SOC. Both tenants and all
memberships have the module "Compliance management, framework libraries and compliance
assessments".

## The Playwright scenario (P5-T10)

After `up`, `fix`, `seed` (and `snapshot`), with the Vite server running:

```
E2E_BASE_URL=http://localhost:5180 E2E_PASSWORD='E2e-Pass-2026!x' \
  pnpm exec playwright test tests/functional/multi-tenant-admin.test.ts --project=chromium --workers=1
```

The repository's `playwright.config.ts` starts its own preview server; to use the Vite
server above instead, run with a config that sets `use.baseURL` to `E2E_BASE_URL` and no
`webServer`. The scenario creates its own tenants, so run `reset` before running it again.

## Phase 6: workspace data (`workspaces`) and the scenario (P6-T15)

`workspaces` (after `demo`) gives both tenants the modules `control_management` (applied
controls) and `dashboards_reports` (dashboard counters), and adds:

| Account | Workspaces |
|---|---|
| `multi@e2e.test` | Reader in NCSC (all entities) and in Banking Group (Bank A): sees the selection page with both, and the switcher with the entity choice |
| `mof-only@e2e.test` | Reader in NCSC, Ministry of Finance only: the one workspace opens at once |
| `legacy@e2e.test` | No membership; Domain Manager of the existing domain "Legacy Domain": no change |

and one applied control per entity (`MoF E2E control`, `MoH E2E control`, `Bank A E2E control`,
`Legacy E2E control`). After `demo` alone, `mof-user@e2e.test` also has two workspaces (NCSC and
Banking Group) and sees the selection page.

The scenario (`frontend/tests/functional/multi-tenant-workspace.test.ts`), after `up`, `fix`,
`seed`, `demo`, `workspaces`, with the Vite server running:

```
E2E_BASE_URL=http://localhost:5180 E2E_PASSWORD='E2e-Pass-2026!x' \
  pnpm exec playwright test tests/functional/multi-tenant-workspace.test.ts --project=chromium --workers=1
```

(with a config that uses the Vite server, as for P5-T10). Test 5 suspends and re-activates an
entity, a membership and a tenant, and puts them back as they were.
