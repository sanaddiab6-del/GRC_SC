# SICO 45-step transformation — M00 baseline reconciliation

Date: 2026-12-03. Work package M00, read-only. No code, migration, build, deploy, Qwen run or DB write was made for this file. This file is not committed.

Tags: **[VERIFIED-SOURCE]** read in source or git now · **[RAN-REAL]** a real command or run output exists · **[REPORTED]** stated by the plan or an earlier report, not re-checked · **[UNKNOWN]** not established.

## Decisions (M00 review, 2026-12-03)

| ID | Decision |
|---|---|
| D1 | Model: **qwen3:4b-instruct** is the approved model (resolves C4). |
| D2 | Base: `feature/sico-ai-pre-assessment` is the base. Work continues on `feature/sico-grc-45` (tag `start-grc-45` = 5c948fc). `origin/sico-ai-next-launch` is out of scope for now (may be revisited later with Sanad): do not read, merge or cherry-pick from it (resolves C5/C6 for now). |
| D3 | Auto Not applicable stays as implemented (company decision): excluded from progress/spider until human review. **Approved deviation** from plan steps 20/28 (C1, C7). |
| D4 | Pre-Assessment direct write stays as an **approved exception** (all results in_review) (C2). |
| D5 | Tenancy is out of scope for now (M01, T0–T11). |
| D6 | Steps 19 and 28: gates N/A downgraded from P to **W** until a GRC reviewer decision exists. |

Inputs: `sico-plan/SICO_GRC_45_Step_Transformation_Master_Plan_v1.1.docx` (45 pages) and `sico-plan/Complete_GRC_Practitioner_Handbook (1).docx`. Both were read in full. `sico-plan/` is excluded through `.git/info/exclude` [VERIFIED-SOURCE].

---

## 1. Real environment

### Repository
| Item | Value | Tag |
|---|---|---|
| Repo path | `C:/Users/Eqra/Downloads/GRC_10_20/GRC_SC` | [RAN-REAL] |
| Current branch | `feature/sico-ai-pre-assessment` | [RAN-REAL] |
| HEAD | `5c948fc2b915a77809ebf5274bd079b15bf08396`, "auto N/A not counted by audit progress or report spider until reviewed"; tree clean; pushed to origin (fast-forward 1a0bd59..5c948fc) | [RAN-REAL] |
| Git identity | aalassi-source | [RAN-REAL] |

### Local branches [RAN-REAL]
| Branch | Head |
|---|---|
| main | 9589fcc (2026-11-22) |
| feature/sico-ai-pre-assessment | 5c948fc |
| fix/sico-ai-quality | 1f8e604 |
| fix/ai-draft-rejections | 9b5ee9d |
| fix/ai-requirement-ref | e0fb64f |
| feat/pin-ai-model | 896073e |
| local/integration | 91c1198 |

Tags: before-pre-assessment, before-activity-counts, before-batch-fixes, before-masar-fixes, before-nawras-fixes, before-final-step [RAN-REAL].

### Remote branches of interest
These come from `git branch -r` and `git log` [RAN-REAL].
- **origin/sico-ai-next-launch**
  - Head 40d138b. It is 5 ahead of and 2 behind origin/main.
  - Its 5 own commits are all by *sanad diab* (2026-11-25/26):
    - 927a0ed "complete development progress"
    - 5eb8239 "baseline snapshot before SICO AI Next launch work"
    - d5db7cb "add SICO AI Next standing rules"
    - c89da2d "Checkpoint: add SICO planner call accounting"
    - 40d138b "Save … complete development progress"
- **origin/test/colleague-docker-1206211:** head efe2408 (sanaddiab6-del, "CI: build colleague Docker images"). It branches from our commit 1206211.
- **Others:** origin/AmroBranchAI, copilot/*, feature/step*.
- **No `sico-tenancy` branch exists, locally or on origin** [RAN-REAL].

### Ancestry [RAN-REAL]
- **HEAD vs main:** HEAD is **62 ahead / 0 behind** main (merge-base 9589fcc). All 62 commits are by aalassi-source; the first is 9b5ee9d (2026-11-23).
- **HEAD vs origin/sico-ai-next-launch:** merge-base ba901db (2026-11-22). HEAD is **64 ahead / 5 behind**. The 5 launch commits (5eb8239, d5db7cb, c89da2d, 927a0ed, 40d138b) are **not** ancestors of HEAD; they exist only on origin/sico-ai-next-launch.
- **Plan commit 1206211d6ffa…** (the plan's "tenancy T0 baseline") is **our** commit on this branch: aalassi-source, 2026-11-25, "pre-assessment anchor treats audits and reviews as a subject".
- **Plan commit 9253ffc** (T0): **not found** in any ref.

### Appendix A paths [VERIFIED-SOURCE]
| Where found | Paths |
|---|---|
| On HEAD | `backend/ai_onboarding/quality_sico_drafts_v5.py`, `sico_ai_case_quality_views.py`, `llm_provider.py`, `sico_ai_sixteen_generate_views.py`, `frontend/src/routes/(app)/(internal)/sico-ai-next/+page.svelte` |
| Only on origin/sico-ai-next-launch | `AGENTS.md`, `backend/ai_onboarding/sico_case_coverage.py`, `sico_batch_contract.py`, `frontend/src/lib/utils/sicoGenerationPlan.ts`, `docs/sico_ai_pipeline_map.md`, `scripts/sico_batch_probe.py`, `scripts/sico_bundle_probe.py`, `.sico-scope-generation/activation-20261124T122220Z/*` |
| In no git ref | `.sico-launch/probe-assets.json`, `.sico-launch/probe-bundles.json`, `docs/tenancy_map.md`, `scripts/check_additive_only.py`, `.sico-launch/tenancy-baseline.txt`, `.sico-launch/baseline-tests.txt` |

### Runtime
Read with `docker ps`, `docker volume ls` and `docker exec env` [RAN-REAL].

**Containers (compose project grc_sc):**
| Service | Image | Notes |
|---|---|---|
| backend | sanadcom-backend:local 516eb8be60c1 | healthy |
| frontend | sanadcom-frontend:local dfb9a5bad400 | |
| huey | sanadcom-huey:local affd41b1fb2a | **built ~11 days ago and not rebuilt with the later backend code** |
| caddy | | `0.0.0.0:8443` |
| postgres | postgres:16-alpine | volume `grc_sc_postgres_data` |

**Volumes:**
- grc_sc_postgres_data, sanadcom_postgres_data, sanadcom2_postgres_data, grc_project_*, iso-chat-*.
- **No grc_amro_test volume and no amro-* containers.**

**Rollback images:** sanadcom-backend:before-final-step (18d1d9aebfe8) and sanadcom-frontend:before-final-step (9048eb6fcb79) [RAN-REAL].

**AI configuration:**
- Backend env: `AI_PROVIDER=local`, `LOCAL_AI_MODEL_DEFAULT=qwen3:4b-instruct` [RAN-REAL].
- Compose: `LOCAL_AI_API_STYLE=ollama`, base URL `http://192.168.65.254:11434`, timeout 180 s [VERIFIED-SOURCE].
- `PINNED_MODEL = "qwen3:4b-instruct"` (backend/ai_onboarding/llm_config.py:75) [VERIFIED-SOURCE].
- `DEFAULT_CONTEXT_WINDOW_MAX = 16384` (llm_config.py:84) [VERIFIED-SOURCE].

**Ollama installed models:** only `qwen3:4b-instruct` (4.0B); nothing loaded [RAN-REAL].

**Huey worker:**
- Command: `run_huey -w 2 --scheduler-interval 60` [VERIFIED-SOURCE].
- Its only scheduled jobs are the core notification checks in backend/core/tasks.py:35–290 (controls, audits, evidence and validation-flow deadlines). **No AI job uses Huey** [VERIFIED-SOURCE].

---

## 2. Plan baseline vs reality

| # | Plan claim (page) | Reality | Evidence |
|---|---|---|---|
| 1 | AI branch is `sico-ai-next-launch` (p3, p28) | AI work happens on `feature/sico-ai-pre-assessment`; launch exists only on origin; HEAD is 64 ahead / 5 behind it [RAN-REAL] | git merge-base / rev-list |
| 2 | `feature/sico-ai-pre-assessment` = colleague tenancy branch; `sico-tenancy` active (p3) | `feature/sico-ai-pre-assessment` is ours (62 commits, all aalassi-source). `sico-tenancy` does not exist in this repo or on origin. A colleague repo named SICO_Colleague_PreAssessment was not found in the Downloads, Desktop or Documents folders [RAN-REAL] | git log --format=%an; ls |
| 3 | T0 baseline 1206211d…; commit 9253ffc; 39/39 tests (p5, p19) | 1206211 is our pre-assessment commit. 9253ffc is not found. No tenancy test artifacts are in this repo [RAN-REAL] | git cat-file |
| 4 | T1 `docs/tenancy_map.md` (1,592 lines) (p5) | Not in any git ref [RAN-REAL]. Its contents are [UNKNOWN] | git log --all -- path |
| 5 | Model Ollama qwen2.5:3b, context 5120 (p3) | Installed: only qwen3:4b-instruct. Pinned in code to qwen3:4b-instruct. Context max 16384 [RAN-REAL]/[VERIFIED-SOURCE] | ollama list; llm_config.py:75,84 |
| 6 | Page https://localhost:9443/sico-ai-next (p3) | Caddy publishes 8443 [RAN-REAL] | docker ps |
| 7 | Protected data includes grc_amro_test and amro containers (p3) | Neither exists on this machine. Present: grc_sc, sanadcom and sanadcom2 volumes [RAN-REAL] | docker volume ls |
| 8 | Session 6: 1 real request 186.6 s, **0 accepted**, BLOCKED (p4, p18) | The S6 artifacts (`probe-bundles.json`, `sico_bundle_probe.py` run output) are not in any ref, so the S6 result itself is [UNKNOWN]. Separately, HEAD's case-plan pipeline produced real accepted linked drafts with qwen3:4b-instruct (row 9). The Session 6 bundle contract was **not** used [RAN-REAL] | scratchpad nawras/cp_nawras.log |
| 9 | M03 "Genuine local AI" BLOCKED (p21, App. D) | Real Nawras case plan, 2026-12-03: **32/44 accepted** in 933.8 s; DB before = after. Per activity: A4 6/6, A5 2/5, A6 2/5, A7 2/5, A8 1/1, A9 2/5, A10 3/3, A11 5/5, A12 5/5, A13 1/1, A14 1/1, A15 1/1, A16 1/1. The 12 rejected drafts come from parent_not_accepted cascades plus one false rejection. No GRC reviewer decision exists, so M03 is not PASS [RAN-REAL] | cp_nawras.log CPCASE/CPEVAL_DB lines |
| 10 | Session 5 asset probe: compact attempt 148.5 s, both rejected (p4) | `probe-assets.json` not in any ref [UNKNOWN]. HEAD asset drafts accepted 6/6 for Nawras [RAN-REAL] | as above |
| 11 | Sessions 0–3: guardrails, pipeline map, accounting c89da2d (p4, p18) | They exist only on origin/sico-ai-next-launch (AGENTS.md, docs/sico_ai_pipeline_map.md, c89da2d). They are not in HEAD [VERIFIED-SOURCE] | git show origin/sico-ai-next-launch:… |
| 12 | Session 4 batch contract `{records:[{local_id, record_type, …}]}` "retain" (p8) | `sico_batch_contract.py` exists only on launch. HEAD uses per-activity contracts in `quality_sico_drafts_v5.CONTRACTS` (16 entries, asserted equal to `DRAFT_ACTIVITIES`) [VERIFIED-SOURCE] | quality_sico_drafts_v5.py:42 |
| 13 | Session 3: 106 not_assessed scaffolds, zero provider calls (p18) | HEAD scaffolds through native `ComplianceAssessment.create_requirement_assessments()`, called by `commit_pre_assessment` with no model call. The test exists [VERIFIED-SOURCE]. The 106-count fixture is [UNKNOWN] on HEAD | ai_onboarding/tests/test_pre_assessment_commit.py |
| 14 | Orchestrator should be resumable; "use Huey only after verifying" (p6) | The checkpoint is browser `sessionStorage` key `sico-ai-quality-draft-v7`. There is no server-side run state for case drafts, and no AI job in Huey [VERIFIED-SOURCE] | sico-ai-next/+page.svelte:353,398; core/tasks.py |
| 15 | "Weakness hypothesis … standalone weakness unresolved" (p5, step 14 GAP) | A native `Vulnerability` model exists (status, severity, assets, applied_controls), and `RiskScenario.vulnerabilities` is an M2M [VERIFIED-SOURCE] | core/models.py:4957, 5626 |
| 16 | Risk matrix, three stages and four treatments are GAP (p5, steps 17–18) | Native: `RiskScenario` inherent/current/residual proba, impact and level, computed by `risk_scoring` on save. `TREATMENT_OPTIONS` = open, mitigate, accept, avoid, transfer. `RiskAcceptance` states run created → submitted → accepted/rejected/revoked [VERIFIED-SOURCE] | core/models.py:5566, 5688–5724, 5950–5966, 7658 |
| 17 | Questionnaire GAP (step 21) | Native `RequirementNode.questions` (JSON) and `RequirementAssessment.answers` exist [VERIFIED-SOURCE] | core/models.py:2168, 7044+ |
| 18 | KPIs/KRIs GAP (step 44) | Native metrology app: `MetricDefinition` (unit, higher_is_better, default_target), `MetricInstance`, `CustomMetricSample`, `BuiltinMetricSample`, `Dashboard`, `DashboardWidget` [VERIFIED-SOURCE] | metrology/models.py:22–691 |
| 19 | Calendar/recurrence GAP (step 45) | Native `TaskTemplate.is_recurrent` with a `schedule` JSON (interval/frequency) and `get_next_occurrence`; `TaskNode` occurrences; `cal.Event`; Huey periodic notifications [VERIFIED-SOURCE] | core/models.py:7755–7952; cal/models.py:5 |
| 20 | Approval foundation "partial" (steps 2, 32, 37, 40) | Native `ValidationFlow` (submitted/accepted/rejected/revoked/expired/dropped/change_requested) over audits, risk assessments, findings, evidence, policies and more; `WorkflowCase` and its approval steps; `StatementOfApplicability` with approved_by and approval_date [VERIFIED-SOURCE] | core/models.py:8034, 8232, 8820 |
| 21 | Native execution via prepare/approve/commit with fingerprint (p7, M10 "not proved") | The Engagement prepare/approve/commit path exists: `Engagement`, `EngagementExecution` with prepared/committed digest and approved_by, plus 10 `*_commit_service.py` files that write native records. All are gated by `SICO_ENGAGEMENT_COMMITS_ENABLED`, which is **not defined** in settings, compose or the runtime env, so commits are off [VERIFIED-SOURCE]/[RAN-REAL] | ai_onboarding/models.py:13,37; sico_ai_lifecycle_views.py:537 |
| 22 | Policies need full documents (p5, step 34) | Native `Policy` is a **proxy of `AppliedControl`** with category=policy. It has no clause body and no document versioning. Evidence has revisions (`EvidenceRevision` with attachment_hash). HEAD A8 drafts are outlines (Nawras 1/1) [VERIFIED-SOURCE]/[RAN-REAL] | core/models.py:4944, 3920 |
| 23 | Dynamic depth, no arbitrary cap (p5) | HEAD case plan has fixed caps: MAX_ASSETS 6, MAX_FINDINGS 5, MAX_POLICIES 3, MAX_REQUIREMENT_REVIEWS 3, MAX_EFFECTIVENESS 3, MAX_RESIDUAL 3, MAX_TOTAL_DRAFTS 45. Pre-assessment has MAX_FACTS 13 and MAX_RESULTS_PER_RUN 30 [VERIFIED-SOURCE] | case_plan_service.py:49–56; pre_assessment_service.py:54–69 |
| 24 | Huey worker supports the platform (p3) | The huey container runs an image ~11 days old that was not rebuilt with later backend code, including migration 0002 [RAN-REAL]. Effect on notifications: [UNKNOWN] | docker images |

---

## 3. Mapping: our A1–A16 + Pre-Assessment → 45 steps

Activity codes on HEAD come from `DRAFT_ACTIVITIES` (backend/ai_onboarding/sico_ai_case_draft_views.py:26–59). The case plan covers A4–A16; A1–A3 have contracts in `quality_sico_drafts_v5` but are not planned by the case plan [VERIFIED-SOURCE].

| Ours | HEAD target model | Main plan steps | Current state |
|---|---|---|---|
| A1 framework_scope | Framework / Perimeter | 1, 4 | contract only (quality-one route) |
| A2 business_scope | Perimeter | 3, 5, 6 | contract only |
| A3 compliance_assessment | ComplianceAssessment | 19 | contract only; real scaffold done by Pre-Assessment |
| A4 assets | Asset | 10 (11 partial) | draft, real Qwen 6/6 Nawras |
| A5 threats | Threat / Vulnerability | 13, 14 | draft 2/5 |
| A6 risk_scenarios | RiskScenario | 15 (17 no ratings) | draft 2/5 |
| A7 applied_controls | AppliedControl | 16, 33 | draft 2/5 |
| A8 policies | Policy | 9, 34 (35, 36 none) | draft outline 1/1 |
| A9 evidence_requests | Evidence | 22, 24 | draft 2/5 |
| A10 requirement_reviews | RequirementAssessment | 21, 27 | draft 3/3 |
| A11 audit_findings | Finding | 29, 31 | draft 5/5 |
| A12 remediation | TaskNode | 18 (partial), 38 | draft 5/5 |
| A13 control_effectiveness | AppliedControl / Evidence | 25, 26 | draft 1/1 |
| A14 human_review | ComplianceAssessment | 2, 32, 37, 40 | draft 1/1 (checklist) |
| A15 residual_risk | RiskAcceptance | 17, 18, 43 | draft 1/1 |
| A16 reports | ComplianceAssessment / Finding | 39, 40 | draft 1/1 |
| **Pre-Assessment** | Folder, Perimeter, ComplianceAssessment, RequirementAssessment | 1, 4, 5, 19, 20, 27, 28, 29 | **writes to DB**: new audit with scaffolds; judge results (non_compliant / not_assessed "to be confirmed"); untouched → not_applicable + in_review + marker |

Notes:
- The per-activity counts are from cp_nawras.log [RAN-REAL].
- The Pre-Assessment flow is: routes `workforce/assistant/pre-assessment/{extract,judge,commit}/` → `commit_pre_assessment` in one `transaction.atomic` [VERIFIED-SOURCE].
- No step in 7, 8, 12, 23, 30, 35, 36 or 41–45 has any current AI coverage [VERIFIED-SOURCE: no activity or route maps to them].

---

## 4. 45-step capability matrix

The Decision column uses the plan's Appendix E terms, decided from source.

Native-reference legend (all `core/models.py` unless stated):

| Model | Line | Model | Line |
|---|---|---|---|
| Threat | 1833 | ReferenceControl | 1871 |
| RiskMatrix | 1934 | Framework | 2030 |
| RequirementNode | 2130 | Perimeter | 2370 |
| SecurityException | 2422 | Asset | 2511 |
| AssetClass | 3437 | Evidence | 3830 |
| EvidenceRevision | 3920 | Incident | 4049 |
| AppliedControl | 4330 | OrganisationIssue | 4778 |
| OrganisationObjective | 4856 | Policy | 4944 |
| Vulnerability | 4957 | RiskAssessment | 5098 |
| RiskScenario | 5565 | Campaign | 5981 |
| ComplianceAssessment | 6027 | RequirementAssessment | 7044 |
| FindingsAssessment | 7462 | Finding | 7554 |
| RiskAcceptance | 7658 | TaskTemplate | 7755 |
| TaskNode | 7952 | ValidationFlow | 8034 |
| WorkflowCase | 8232 | Team | 8616 |
| Actor | 8666 | StatementOfApplicability / SoAEntry | 8820 / 8866 |

Outside `core/models.py`: Engagement in ai_onboarding/models.py.

All rows in this table are [VERIFIED-SOURCE] unless tagged otherwise.

| Step | Native capability | Decision | AI coverage now | Evidence (file:function) | Main missing piece |
|---|---|---|---|---|---|
| 1 Objective | `Engagement.objective` (4000 chars), `plan` JSON; audit description stores objective sentences | EXTEND | writes to DB (Pre-Assessment audit description); draft (A1 contract) | ai_onboarding/models.py:13; pre_assessment_service.audit_description | Verbatim objective persisted per case/version; plan change on objective change |
| 2 Authorization | RBAC `RoleAssignment`, `ValidationFlow`, Engagement approve stage | VERIFY FIRST | none (RBAC permission check only) | pre_assessment_service._allowed; engagement_approval_views | Engagement mandate record bound to case and enforced before writes |
| 3 Understand org | Folder (domain), `OrganisationObjective`, `OrganisationIssue`, tprm Entity | EXTEND | draft (A2 contract only) | core/models.py:4778,4856 | Source-backed business profile and missing-info requests |
| 4 Frameworks | Framework, StoredLibrary/LoadedLibrary, RequirementNode, RequirementMapping | REUSE | writes to DB (pre-assessment uses authorized framework) | pre_assessment_views.readable_framework, load_authorized_candidates; authorized_framework_source | Edition/checksum snapshot per case; "other obligations" proposals |
| 5 Scope | Perimeter; SoA | EXTEND | writes to DB (Perimeter name/description from objective) | pre_assessment_service.perimeter_name/perimeter_description | Structured scope (locations, processes, exclusions, evidence period), revisions |
| 6 Stakeholders/RACI | Team (leader/deputies/members), Actor, RoleAssignment, ebios Stakeholder; owner M2M on many models | VERIFY FIRST | none | core/models.py:8616,8666 | No RACI construct found (grep "raci" only hits a topic word); register and one-accountable check |
| 7 Project plan/kickoff | TaskTemplate/TaskNode, cal.Event, Engagement.plan | EXTEND | none (engagement plan advisory) | engagement_plan.py | Dependency schedule, DRL starter, kickoff agenda/minutes template |
| 8 Governance review | OrganisationObjective/Issue, Policy, ValidationFlow | VERIFY FIRST | none | — | Governance review artifact citing sources |
| 9 Policies review | Policy (proxy AppliedControl), Evidence + EvidenceRevision | EXTEND | draft (A8 outline) | core/models.py:4944 | Inventory of existing docs, clause mapping, missing vs not-provided |
| 10 Assets | Asset (parent_assets, type, business_value, asset_class, owner) | REUSE+EXTEND | draft (A4, real 6/6); legacy asset_commit_service writes (flag off) | case_plan_service.plan_case; asset_commit_service | Inventory reconciliation/dedupe vs existing; dynamic count; native commit wiring |
| 11 Classify | Asset.security_objectives / disaster_recovery_objectives JSON, AssetClass, DORA criticality fields | EXTEND | none (A4 text only) | core/models.py:2511+ (fields at ~2618–2700) | CIA/criticality proposals into native fields with rationale |
| 12 Methodology | RiskMatrix (JSON scales), RiskAssessment.risk_matrix, risk_tolerance | REUSE | none | core/models.py:1934, 5098 | Select/lock approved matrix per case |
| 13 Threats | Threat (library + custom) | REUSE+EXTEND | draft (A5 2/5) | quality_sico_drafts_v5 CONTRACTS['threats'] | Map drafts to native Threat; chain cuts |
| 14 Vulnerabilities | Vulnerability (status, severity, assets, controls) | REUSE | draft (inside A5) | core/models.py:4957 | Confirmed vs hypothesis status mapped to Vulnerability.status |
| 15 Risk scenarios | RiskScenario (assets, threats, vulnerabilities, controls) | REUSE | draft (A6 2/5); legacy risk_scenario_commit_service writes (flag off) | risk_scenario_commit_service | Native commit of case drafts; quality |
| 16 Existing controls | AppliedControl.status, existing_applied_controls on RiskScenario | REUSE | draft (A7 2/5) | core/models.py:5674 | Retrieve actual controls; existing vs proposed separation |
| 17 Inherent/current/target | RiskScenario inherent/current/residual proba-impact-level via risk_scoring | REUSE | none (A6/A15 forbid numbers) | core/models.py:5688–5724, 5950 | L/I proposals with rationale; backend scoring; current unknown rule |
| 18 Treatment | RiskScenario.treatment (4 strategies + open), RiskAcceptance lifecycle, AppliedControl cost/effort | REUSE+EXTEND | suggestion service only (risk_treatment_suggestion_*); A15 draft | core/models.py:5566, 7658 | Strategy per risk, obligations, linked tasks |
| 19 Workbook | ComplianceAssessment.create_requirement_assessments | REUSE | writes to DB, zero-call scaffold | pre_assessment_service.commit_pre_assessment; tests/test_pre_assessment_commit.py | Parent double-count check per plan |
| 20 Applicability | RequirementAssessment.result not_applicable, `selected`; SoAEntry.applicability + justification | REUSE+EXTEND | **writes to DB**: untouched → not_applicable (code, not judge) + in_review + marker | pre_assessment_service.commit_pre_assessment; ai_onboarding/models.PreAssessmentAutoNotApplicable | Justified per-requirement applicability; see conflict C1 |
| 21 Questionnaire | RequirementNode.questions, RequirementAssessment.answers | REUSE | draft (A10 method) | core/models.py:2168 | Generate role-specific questions into native answers path |
| 22 DRL | Evidence (owner, status, expiry_date), TaskTemplate | REUSE+EXTEND | draft (A9 2/5) | CONTRACTS['evidence_requests'] | Native request record with owner/due/criteria, dedupe |
| 23 Interviews | none found (Evidence/Comment could hold notes) | GAP (verify design) | none | grep "interview" in models: none | Interview artifact; claim vs corroboration |
| 24 Evidence | Evidence + EvidenceRevision (attachment, attachment_hash, version, link) | REUSE | none (legacy evidence_finding_commit, flag off) | core/models.py:3830,3920 | Extraction/citations; many-to-many mapping |
| 25 Test controls | none dedicated; RequirementAssessment / AppliedControl + Evidence | GAP / EXTEND | draft (A13 1/1) | — | Test record (method, population, sample, result) |
| 26 Design/operating | none dedicated | GAP | draft text only | — | Two-dimension assessment |
| 27 Ratings | RequirementAssessment.result (+ extended_result, score, status in_review) | REUSE | **writes to DB** (non_compliant / not_assessed + observation, in_review) | pre_assessment_service.decide_outcome, plan_fact_results | Evidence-backed ratings; reviewer transition |
| 28 Results | ComplianceAssessment.progress, get_global_score, donut, core/generators.gen_audit_context spider | REUSE | deterministic; auto-N/A excluded from progress/spider | core/models.py ComplianceAssessment.progress; core/serializers.get_progress; core/generators.auto_na_count; tests/test_pre_assessment_auto_na.py | Plan's denominator rules vs native N/A handling (C7) |
| 29 Gaps | Finding / RequirementAssessment observation | EXTEND | writes to DB (NC results from stated weaknesses); draft (A11) | pre_assessment_service | Gap type (documentation/design/implementation/evidence) |
| 30 Root cause | none dedicated | GAP | none | — | Cause hypotheses + corroboration |
| 31 Findings | FindingsAssessment + Finding (severity, priority, status identified→closed, links) | REUSE | draft (A11 5/5); legacy evidence_finding_commit (flag off) | core/models.py:7462,7554 | Criteria/condition/cause/consequence structure into Finding |
| 32 Validate findings | Finding.status (identified/confirmed/dismissed…), ValidationFlow, Comment | REUSE+EXTEND | draft (A14 checklist) | core/models.py:7555 | Management response record and history |
| 33 Proposed controls | AppliedControl (status, owner, eta, effort, cost, reference_control) | REUSE | draft (A7); legacy applied_control_commit (flag off) | applied_control_commit_service | Native commit + test criteria |
| 34 Policies | Policy = AppliedControl proxy (no body/version) | EXTEND (or GAP for document body) | draft outline (A8 1/1) | core/models.py:4944 | Full policy text, clause mapping, versions |
| 35 Standards | none | GAP | none | — | Measurable standard document type |
| 36 Procedures | none | GAP | none | — | Procedure document type |
| 37 Approve/publish | ValidationFlow (policies M2M), Policy.is_published | REUSE+EXTEND | draft (A14) | core/models.py:8034 | Version-specific sign-off on document content |
| 38 Remediation | AppliedControl as action, TaskTemplate/TaskNode, Finding.applied_controls | REUSE | draft (A12 5/5); legacy remediation_action_commit (flag off) | remediation_action_commit_service | Consolidation/dedupe across risks and findings |
| 39 Report | core/generators (executive report), audit_report_commit_service (flag off) | REUSE | draft (A16 1/1) | core/generators.gen_audit_context | Case snapshot report reconciling counts |
| 40 Decisions | RiskAcceptance, ValidationFlow, WorkflowCase | VERIFY FIRST | draft (A14/A16) | — | Decision record (actor/version/time) |
| 41 Monitor remediation | AppliedControl eta/status/progress_field; Huey eta-expiry notifications | REUSE | none | core/tasks.py check_controls_with_expired_eta | Verified-closure progress |
| 42 Retest/close | Finding status mitigated/resolved/closed | EXTEND | none | — | Retest record + closure criteria |
| 43 Reassess | RiskScenario current/residual; audit versions (next_version) | REUSE+EXTEND | draft (A15) | — | Before/after snapshots |
| 44 KPI/KRI | metrology MetricDefinition / MetricInstance / samples / Dashboard | REUSE | none | metrology/models.py | AI proposals of definitions; unknown-denominator rule |
| 45 Calendar | TaskTemplate.is_recurrent + schedule, TaskNode, cal.Event, Huey periodic tasks | REUSE | none | core/models.py:7755,7897 | Change-triggered reassessment |

"Legacy … (flag off)" means the native writer exists (authored 2026-07/08 by amroabdalahh229-dotcom, present in main) but `SICO_ENGAGEMENT_COMMITS_ENABLED` is undefined. The sico-ai-next page calls `workflow/commit` and `lifecycle/commit`, which refuse when the flag is off. Whether those paths are reachable in practice is [UNKNOWN] (not exercised).

---

## 5. Appendix F gates

Gate values:
- **P** only where a concrete artifact exists.
- **W** where work and a real artifact exist but the gate is not accepted.
- **U** otherwise.

Q (GRC reviewer acceptance) is U everywhere, because no reviewer decision exists for any step. V (authenticated end-to-end journey on a release candidate plus reviewer decision) is U everywhere for the same reason. Native existence alone (section 4) is **not** a P: no isolated CRUD proof was run in M00.

| Step | N | A | I | Q | V | Evidence for P/W |
|---|---|---|---|---|---|---|
| 1 Objective | U | W | U | U | U | Pre-Assessment audit description (live run SICO-AUD-2026-0009/0010) [RAN-REAL] |
| 2 Authorization | U | U | U | U | U | — |
| 3 Organization | U | U | U | U | U | — |
| 4 Frameworks | U | W | U | U | U | test_pre_assessment_endpoints / retrieval (authorized framework) [VERIFIED-SOURCE] |
| 5 Scope | U | W | U | U | U | Perimeter from objective (live audits 0009/0010) [RAN-REAL] |
| 6 RACI | U | U | U | U | U | — |
| 7 Project plan | U | U | U | U | U | — |
| 8 Governance | U | U | U | U | U | — |
| 9 Policy review | U | U | U | U | U | — |
| 10 Assets | U | W | U | U | U | Nawras A4 6/6, cp_nawras.log [RAN-REAL] |
| 11 Classify | U | U | U | U | U | — |
| 12 Methodology | U | U | U | U | U | — |
| 13 Threats | U | W | U | U | U | A5 2/5 [RAN-REAL] |
| 14 Vulnerabilities | U | W | U | U | U | A5 2/5 [RAN-REAL] |
| 15 Risk scenarios | U | W | U | U | U | A6 2/5 [RAN-REAL] |
| 16 Existing controls | U | W | U | U | U | A7 2/5 [RAN-REAL] |
| 17 I/C/T risks | U | U | U | U | U | — |
| 18 Treatment | U | U | U | U | U | — |
| 19 Workbook | W | W | W | U | U | test_pre_assessment_commit (native scaffold, no model call); ran 2026-12-03 during P1 verification, before this M00 package; not re-run in M00 [RAN-REAL]. Was P, downgraded by D6 |
| 20 Applicability | U | W | W | U | U | auto N/A by code; test_pre_assessment_auto_na.py; conflict C1 |
| 21 Questionnaire | U | W | U | U | U | A10 3/3 [RAN-REAL] |
| 22 DRL | U | W | U | U | U | A9 2/5 [RAN-REAL] |
| 23 Interviews | U | U | U | U | U | — |
| 24 Evidence | U | U | U | U | U | — |
| 25 Test controls | U | W | U | U | U | A13 1/1 [RAN-REAL] |
| 26 Design/operating | U | U | U | U | U | — |
| 27 Ratings | U | W | W | U | U | Pre-Assessment writes NC / to-be-confirmed (in_review); Nawras/gold replays [RAN-REAL] |
| 28 Results | W | W | W | U | U | test_pre_assessment_auto_na.py, 7 tests (progress 25/50, spider) ran 2026-12-03 during P1; live Nawras progress 90% → 8% [RAN-REAL]. Was P, downgraded by D6 |
| 29 Gaps | U | W | U | U | U | Pre-Assessment NC from stated weaknesses; A11 [RAN-REAL] |
| 30 Root cause | U | U | U | U | U | — |
| 31 Findings | U | W | U | U | U | A11 5/5 [RAN-REAL] |
| 32 Validate findings | U | U | U | U | U | — |
| 33 Proposed controls | U | W | U | U | U | A7 2/5 [RAN-REAL] |
| 34 Policies | U | W | U | U | U | A8 outline 1/1 [RAN-REAL] |
| 35 Standards | U | U | U | U | U | — |
| 36 Procedures | U | U | U | U | U | — |
| 37 Approve/publish | U | U | U | U | U | — |
| 38 Remediation | U | W | U | U | U | A12 5/5 [RAN-REAL] |
| 39 Report | U | W | U | U | U | A16 1/1 [RAN-REAL] |
| 40 Decisions | U | U | U | U | U | — |
| 41–45 | U | U | U | U | U | — |

Notes:
- **Steps 19 and 28:** N and A were first marked P (test artifacts exist). Per D6 they are W until a GRC reviewer decision exists, because the plan says "a pass requires a referenced artifact and review decision".
- **Fully accepted steps: 0/45.** Per the plan's p44, this does not mean 0% implementation.

---

## 6. Milestone ledger M00–M14

| ID | Plan status | Updated status | Evidence / blocker |
|---|---|---|---|
| M00 Baseline | PARTIAL | **Reviewed 2026-12-03 (decisions D1–D6)** | Branch/SHA/runtime verified [RAN-REAL]. The S5 contradiction **cannot** be resolved here, because probe-assets/probe-bundles are not in any ref [UNKNOWN] |
| M01 Tenant safety | PARTIAL | **Out of scope for now (D5)**; UNKNOWN in this repo | No sico-tenancy branch, T0/T1 artifacts, tenancy tests or colleague repo found on this machine [RAN-REAL] |
| M02 Deterministic planning | REPORTED partial | PARTIAL | HEAD: zero-call native scaffold with test (step 19). Launch-branch accounting c89da2d is not in HEAD [VERIFIED-SOURCE] |
| M03 Real local AI | BLOCKED | **PARTIAL by a different path** | Real qwen3:4b-instruct case plan 32/44 accepted, DB unchanged [RAN-REAL]. The original S5/S6 gates themselves are [UNKNOWN]. No reviewer acceptance |
| M04 Coordinator | NOT PROVED | NOT PROVED | Browser sessionStorage checkpoint; no server run state; no Huey AI job [VERIFIED-SOURCE] |
| M05 Engagement + assets | NOT PROVED | NOT PROVED (pieces: objective, perimeter, asset drafts) | sections 3–4 |
| M06 Risk engine | NOT PROVED | NOT PROVED; native matrix, 3 stages and 4 treatments **exist** | core/models.py:5566–5966 |
| M07 Compliance prep | NOT PROVED | NOT PROVED (scaffold + pre-assessment results exist) | step 19/20/27 rows |
| M08 Findings + docs | NOT PROVED | NOT PROVED; no document body model for policy/standard/procedure | core/models.py:4944 |
| M09 Unified draft results | NOT PROVED | NOT PROVED | — |
| M10 Native execution | NOT PROVED | NOT PROVED; Engagement prepare/approve/commit with digests exists, flag off. Pre-Assessment writes without that path | ai_onboarding/models.py:37; lifecycle_views.py:537 |
| M11 Evidence + assessment | NOT PROVED | NOT PROVED | — |
| M12 Validated improvements | NOT PROVED | NOT PROVED | — |
| M13 Continuous lifecycle | NOT PROVED | NOT PROVED; native recurrence + metrology exist | core/models.py:7755; metrology |
| M14 Release assurance | NOT PROVED | NOT PROVED | — |

---

## 7. Conflicts: plan vs current decisions/rules

Listed only; not resolved.

| # | Plan says | Current decision / code |
|---|---|---|
| C1 | Steps 20/28: N/A only with a justified, reviewed applicability decision; "nonimplementation cannot justify N/A" | Company decision (2026-12-02): every requirement the run did not touch is saved by code as **not_applicable + in_review** with a marker. It is excluded from progress/spider until a reviewer changes the status or result [VERIFIED-SOURCE] |
| C2 | M10 / R2 gate / p7: approve the exact fingerprinted record group, then commit; "No direct model write to the database" | Pre-Assessment `commit` creates folder/perimeter/audit/results in one transaction right after the run. There is no separate approval of an exact fingerprint. The judge output goes through deterministic code, not raw model writes [VERIFIED-SOURCE] |
| C3 | p5 "Dynamic depth … no arbitrary cap"; p25 "no fixed one-record limit" | Fixed caps: 6 assets, 5 findings, 3 policies/reviews/effectiveness/residual, total 45 (user, 2026-11-30); pre-assessment 13 facts / 30 results [VERIFIED-SOURCE] |
| C4 | Model qwen2.5:3b; S10: "stronger installed model only, no pull/default change without approval" | Pinned qwen3:4b-instruct (feat/pin-ai-model, llm_config.py:75). The plan does not record that approval [VERIFIED-SOURCE] |
| C5 | p18/p28: continue on sico-ai-next-launch through S5→S6→S7; do not renumber activities or skip gates | Work continued on feature/sico-ai-pre-assessment with a different pipeline (case plan + quality gates). The launch commits are not merged. Memory rules say a single cumulative PR on fix/sico-ai-quality and pre-assessment on its own branch |
| C6 | p8: keep Session 4 batch contract `{records:[…]}` until an approved change | HEAD uses per-activity `quality_sico_drafts_v5.CONTRACTS`; `sico_batch_contract.py` is absent on HEAD |
| C7 | Step 28: exclude valid N/A from the denominator; pending shown separately | Native CISO Assistant counts N/A in tree/donut denominators and as OK in the report spider. Our P1 change excludes only *auto* N/A. Manual N/A keeps native behaviour (user: "do not change the calculation yourself") |
| C8 | p21: "Do not run … new organization tests"; p70 "do not test another organization simply to see the same failure" | Practice: gold scenarios (Nawras, Masar, Petra, Najd, ISO CITY) replayed for every fix |
| C9 | p3/p9: protected data includes grc_amro_test | Not present on this machine. The protected list should be restated for this host |
| C10 | p6: use Huey only after verifying the worker | The Huey image is stale relative to the backend. AI runs synchronously in request/page flow |

---

## Top 5 gaps blocking R1

1. **No server-side case run.** Drafts live in browser sessionStorage. There is no resumable background run, persisted accepted IDs or checkpoint (M04).
2. **Draft quality and coverage not accepted.** Nawras is 32/44, with parent_not_accepted cascades on A5–A9 (2/5 each). There is no GRC reviewer rubric decision on any output (Q = U for all 45).
3. **Mandatory draft content missing.**
   - No L/I proposals for the native 3-stage matrix.
   - No treatment strategy per risk.
   - A8 is an outline only, and there are no standards or procedures.
   - Fixed caps instead of scope-driven depth (C3).
4. **Drafts not linked to native records or an approval path.** The legacy prepare/approve/commit writers exist but are off and not wired to case-plan drafts. Pre-Assessment bypasses approval (C2).
5. **Baseline split.**
   - 5 launch-branch commits (AGENTS.md, coverage planner, batch contract) are outside HEAD.
   - The S5/S6 evidence and tenancy T0–T2 artifacts are absent from this repo.
   - The Huey image is stale.

## Proposed next work packages (in order)

1. **M00-review:** owner reviews this file and decides C1–C10. No code.
2. **WP-branch:** read-only diff of the 5 sico-ai-next-launch commits vs HEAD. Decide adopt / port / drop for AGENTS.md, sico_case_coverage, sico_batch_contract.
3. **WP-tenancy-locate:** find the colleague repo / sico-tenancy and its T0/T1 artifacts, then run T2 there, separately.
4. **WP-chain-cuts:** fix the parent_not_accepted cascade and the 05-04 false rejection; GRC rubric review of the Nawras and Masar raw drafts (M03 quality).
5. **WP-case-run:** server-side case run state and checkpoint, reusing Engagement/EngagementExecution (M04).
6. **WP-risk-engine:** L/I proposals scored by the native RiskMatrix/risk_scoring, 4 treatments, RiskAcceptance gate (M06).
7. **WP-depth:** replace the fixed caps with scope-driven quantities (after the C3 decision).
8. **WP-A8-docs:** full policy / standard / procedure content, plus a document-body storage decision (M08).
9. **WP-native-commit:** approve-then-commit of case drafts through the existing engagement commit services behind the flag (M10, R2).
10. **WP-ops:** rebuild the Huey image together with the backend (needs deployment approval).
