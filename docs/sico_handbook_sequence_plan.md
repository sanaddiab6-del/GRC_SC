# SICO handbook sequence plan: steps 1–45 against the current build

Status: **planning document, for review before any implementation.** Read-only work. No code, settings, DB records, containers or volumes were changed to write it. Branch `feature/sico-grc-45`, HEAD `dded463` (2026-12-07).

**Do not upload this file to the platform.** Section 5 contains expected answers for the dummy organization.

## 0. Sources, locators and terms

Sources, in priority order:
1. **HB**: `sico-plan/Complete_GRC_Practitioner_Handbook (1).docx`
2. **Plan**: `sico-plan/SICO_GRC_45_Step_Transformation_Master_Plan_v1.1.docx`
3. ISO/IEC 27001:2022 and ISO/IEC 27005, as referenced by those two.

Supporting files:
- **Baseline**: `docs/sico_45_step_baseline.md` (decisions D1–D6, conflicts C1–C10)
- **Answer key**: `docs/dummy_nawras_answer_key.md`

Locators:
- **HB p.N** is the page in a PDF that Microsoft Word rendered from the .docx on this machine (58 pages). The .docx has no printed page numbers, so the step heading is always given as well.
- **Plan p.N** is the plan's own printed page number. It matches the rendered PDF (45 pages).
- Code locators are `path:line` on HEAD.

The order of the 45 steps was read from the handbook headings (HB pp.3–45). It matches the handbook's own summary table A1 (HB p.46).

The handbook calls the order "a teaching sequence, not a mandated NCA methodology. Real engagements are iterative" (HB p.2, "How to use this handbook").

Who does the work. The split comes from HB Appendix B3 (p.51) and the step text:
- **AI proposes**: local Qwen drafts.
- **Code computes**: deterministic logic, no model call.
- **Human approves**: a person with authority decides.

Status values used in section 2:
- **Done**: the handbook deliverable exists, in the right position, with the AI / code / human split respected, and it is tested.
- **Partial**: part of the deliverable exists, and its position is acceptable.
- **Missing**: nothing produces the deliverable.
- **Wrong position**: a component produces (part of) the deliverable, but it runs before the outputs it depends on exist.

The current build has two flows on `/sico-ai-next`. Page order is from `frontend/src/routes/(app)/(internal)/sico-ai-next/+page.svelte:1869-2352`.

| Flow | Section on the page | Components (backend) | Input |
|---|---|---|---|
| **A: data-driven** | "Scope & sources": selections, Step 1 "Understand the organization", Step 2 "Checks & discovered issues" | `scope_sources.py` (`ai/workforce/scope-sources/`), `org_understanding.py` (`ai/workforce/understand/`), `discovery.py` + `discovery_checks.py` (`ai/workforce/discover-issues/`) | Platform records and uploaded files of a domain/perimeter |
| **B: objective-driven** | "Build a GRC case": Pre-Assessment, case drafts A4–A16, "Review & save to SICO" | `pre_assessment_*` (`…/pre-assessment/{extract,judge,commit}/`), `case_plan_service.py`, `quality_sico_drafts_v5.py`, `risk_rating.py`, `case_draft_commit_adapter.py` + `case_draft_save_views.py` | Free-text objective only |

Flow A jumps from handbook step 11 (asset C/I/A) straight to steps 24, 25, 29 and 31: evidence, record tests, gaps and potential findings. Steps 12–23 are absent from Flow A. Flow B has drafts for many steps, but they come from the objective text only, not from the organization's data.

---

## 1. Handbook sequence

Main deliverables are from HB A1 (p.46).

| # | Phase | Step | Title | Locator | Main deliverable |
|---|---|---|---|---|---|
| 1 | I Preparation and engagement | 1 | Establish the management objective | HB p.3 | Objective |
| 2 | I | 2 | Obtain management authorization | HB p.3–4 | Mandate |
| 3 | I | 3 | Understand the organization | HB p.4 | Organization profile |
| 4 | I | 4 | Identify applicable laws, regulations and frameworks | HB p.4–5 | Regulatory register |
| 5 | I | 5 | Define the assessment scope | HB p.5 | Scope |
| 6 | I | 6 | Identify stakeholders and establish RACI | HB p.5–6 | Stakeholders and RACI |
| 7 | I | 7 | Prepare the assessment project plan and conduct kickoff | HB p.6–7 | Project plan and kickoff minutes |
| 8 | II Understanding the current situation | 8 | Review cybersecurity governance | HB p.7 | Governance review |
| 9 | II | 9 | Collect and review existing policies and procedures | HB p.7–9 | Policy and procedure inventory |
| 10 | II | 10 | Identify and inventory assets | HB p.9–10 | Asset register |
| 11 | II | 11 | Classify information and determine asset criticality | HB p.10–11 | CIA and criticality ratings |
| 12 | III Risk assessment and treatment | 12 | Establish the risk assessment methodology | HB p.11–12 | Methodology and matrix |
| 13 | III | 13 | Identify threats | HB p.12–13 | Threat catalogue |
| 14 | III | 14 | Identify vulnerabilities and weaknesses | HB p.13–14 | Weakness register |
| 15 | III | 15 | Create risk scenarios | HB p.15–16 | Risk scenarios |
| 16 | III | 16 | Identify existing security controls | HB p.16–17 | Existing control register |
| 17 | III | 17 | Calculate inherent, current residual and target risk | HB p.17–18 | Ratings and populated matrix |
| 18 | III | 18 | Risk treatment | HB p.19–20 | Treatment plan |
| 19 | IV Compliance assessment | 19 | Create the assessment workbook | HB p.21 | Assessment workbook |
| 20 | IV | 20 | Determine applicability | HB p.21 | Applicability decisions |
| 21 | IV | 21 | Prepare assessment questions | HB p.22 | Questionnaire |
| 22 | IV | 22 | Prepare the Data Request List (DRL) | HB p.22–23 | Data request list |
| 23 | IV | 23 | Conduct interviews | HB p.23 | Interview records |
| 24 | IV | 24 | Collect and review evidence | HB p.23–24 | Evidence register |
| 25 | IV | 25 | Test security controls | HB p.24–25 | Control tests |
| 26 | IV | 26 | Evaluate design and operating effectiveness | HB p.25 | Effectiveness ratings |
| 27 | IV | 27 | Assign compliance ratings | HB p.25–26 | Implementation ratings |
| 28 | IV | 28 | Calculate compliance results | HB p.26–27 | Scores and coverage |
| 29 | V Gap analysis | 29 | Identify gaps | HB p.27 | Gap register |
| 30 | V | 30 | Conduct root cause analysis | HB p.28 | Root cause analysis |
| 31 | V | 31 | Create professional findings | HB p.28–30 | Findings |
| 32 | V | 32 | Validate findings and management responses | HB p.30–31 | Validation and responses |
| 33 | VI Improvement and remediation | 33 | Design proposed security controls | HB p.31 | Proposed controls |
| 34 | VI | 34 | Write new policies and update existing policies | HB p.31–33 | Policies / revisions |
| 35 | VI | 35 | Develop technical security standards | HB p.33–34 | Standards |
| 36 | VI | 36 | Develop detailed operational procedures | HB p.34–35 | Procedures |
| 37 | VI | 37 | Review, approve and publish documents | HB p.35–36 | Versioned approvals and publication |
| 38 | VI | 38 | Create consolidated remediation plan | HB p.36–37 | Remediation plan |
| 39 | VII Reporting and management approval | 39 | Prepare the final cybersecurity assessment report | HB p.37–40 | Final report |
| 40 | VII | 40 | Present results and obtain management decisions | HB p.40–41 | Decisions and closing minutes |
| 41 | VIII Continuous monitoring and verification | 41 | Monitor remediation | HB p.41–42 | Progress and escalation |
| 42 | VIII | 42 | Retest controls and close findings | HB p.42–43 | Retest and closure |
| 43 | VIII | 43 | Reassess residual risks and compliance | HB p.43–44 | Reassessment and history |
| 44 | VIII | 44 | Establish KPIs and KRIs | HB p.44–45 | KPIs / KRIs |
| 45 | VIII | 45 | Establish a continuous GRC calendar | HB p.45 | GRC calendar |

Notes on the order:
- **Policy timing (HB p.8, "When EXACTLY do you write new policies?"):** step 9 only inventories and maps documents; policies are written at step 34. The risk methodology may be written earlier, at step 12, and so may urgent needs.
- **Two streams (HB B4 p.53, A5 p.50):** the risk stream (12–18) and the compliance stream (19–28) "may run in parallel where dependencies permit". Evidence-dependent conclusions wait for evidence.

---

## 2. Step-by-step mapping

Columns:
- **Plan IDs**: the plan step (the same number), its original activity A1–A16 and its milestone. Sources: Plan pp.10–17 and the transformation matrix pp.34–42.
- **Handbook requires**: inputs → outputs; who does what. Every item carries its locator.
- **Native model**: the CISO Assistant model to reuse. Line numbers are in `backend/core/models.py` unless another file is given.

### Part I: Preparation (steps 1–7)

| Step | Plan IDs | Handbook requires | Existing component | Status | Native model | Gap |
|---|---|---|---|---|---|---|
| 1 Objective | Plan 1; A1/A2; M05 (p.10, p.34) | In: management's decision need. Out: written objective and expected outputs, acknowledged by the sponsor (HB p.3, Deliverable). AI interprets the objective (B3 p.51); code keeps the original text (Plan p.34); the sponsor acknowledges. | Flow A: Understand draft kind `objective` (`org_understanding.py:529`, `ai/workforce/understand/`), made *after* scope and framework are picked. Flow B: objective textarea ("Build a GRC case"). | Partial | `Engagement.objective` (`ai_onboarding/models.py:13`); `ComplianceAssessment.description` | Not stored per case. No sponsor acknowledgement. No list of expected outputs. Flow A drafts the objective after scope is chosen, so the handbook order (why → what) is inverted. |
| 2 Authorization | Plan 2; A14; M05/M10 (p.10, p.34) | Out: engagement mandate and authorization record: sponsor, authority, confidentiality, access boundaries, testing permissions, escalation (HB p.3–4). AI prepares the request and never fabricates approval (B3 p.51). A human approves. The backend denies unapproved execution (Plan p.34). | None. Only the RBAC read checks inside each endpoint. | Missing | `ValidationFlow` (8034); `Engagement` / `EngagementExecution` (`ai_onboarding/models.py:13,37`); `RoleAssignment` (`iam/models.py:917`) | No mandate record. Nothing blocks file reading, tests or writes before a mandate exists. |
| 3 Understand organization | Plan 3; A2; M05 (p.10, p.34) | In: 1 plus existing records (org charts, inventories, supplier lists). Out: organization profile, business process overview, initial context requests. Facts, questions and assumptions kept separate (HB p.4). AI reads the permitted context and proposes missing information (B3). | Understand kind `profile`: cited statements, merged per department (`org_understanding.py`). Scope draft "missing information". `scope_sources.py` reads assets, suppliers, teams and files. | Partial | Folder (domain), `Perimeter` (2370), `Asset` (2511), tprm `Entity` (`tprm/models.py:42`), `Team` (8616), `OrganisationObjective` (4856), `OrganisationIssue` (4778) | No process → information/system → owner-role table (HB p.4). Not persisted. Not confirmed by a person. |
| 4 Frameworks | Plan 4; A1/A3; M02/M07 (p.10, p.34) | Out: regulatory applicability register and the selected official framework version, with rationale, owner and questions (HB p.4–5). Code retrieves the exact edition (B3). AI may propose other obligations "for review only" (Plan p.34). | Framework list from loaded libraries (Understand action `inputs`). Flow B: `authorized_framework_source.py` (framework id and source digest). | Partial | `Framework` (2030), `RequirementNode` (2130), `RequirementMapping` (2292), LoadedLibrary / StoredLibrary | No applicability register. Flow A stores no edition/digest snapshot per case. |
| 5 Scope | Plan 5; A2; M05 (p.10, p.34) | In: 1–4. Out: scope document covering organization, locations, departments, processes, systems, information, third parties, evidence period, limitations, exclusions and approval (HB p.5). Exclusion ≠ limitation; out of scope ≠ N/A (HB p.5). AI drafts candidates (B3). A human approves. | Organization and perimeter selects (Scope & sources). Understand kind `scope`: departments, assets, suppliers and files listed by code; information types; exclusions; missing information. | Partial | `Perimeter`; `Engagement.plan` (JSON) | No locations, processes, evidence period or limitations. No approval or revision history. |
| 6 Stakeholders / RACI | Plan 6; A2/A14; M05 (p.10, p.34) | Out: stakeholder register and responsibility matrix; one accountable role per activity; real named owners only (HB p.5–6). AI proposes roles. Code checks one accountable role per activity (Plan p.34). A human confirms. | None. In the dummy domain, Teams appear only as asset/file owners. | Missing | `Team` (8616), `Actor` (8666), `RoleAssignment`, ebios_rm `Stakeholder` (`ebios_rm/models.py:568`): verify fit first | Register and RACI. |
| 7 Project plan / kickoff | Plan 7; A2/A14; M05 (p.10, p.34) | Out: assessment project plan, initial DRL, kickoff agenda and confirmed minutes (HB p.6–7). AI drafts the plan, agenda and minutes template. Actual minutes come only from supplied records (B3). | None in `/sico-ai-next`. The legacy `engagement_plan.py` (no-write backlog) is not called by the page. | Missing | `TaskTemplate` (7755), `TaskNode` (7952), cal `Event` (`cal/models.py:5`) | Everything. A meeting must never be marked as held (Plan p.10). |

### Part II: Current situation (steps 8–11)

| Step | Plan IDs | Handbook requires | Existing component | Status | Native model | Gap |
|---|---|---|---|---|---|---|
| 8 Governance | Plan 8; A2/A14; M05/M11 (p.11, p.35) | In: 3, 5, 6. Out: governance review with evidence references, confirmed observations, unknowns and preliminary gaps. A committee on paper is not proof that it operates (HB p.7). AI reviews supplied information and requests what is missing (B3). | None. | Missing | `OrganisationObjective` / `OrganisationIssue`, `Evidence` (3830), `Policy` (4944), `Team` | Review artifact. The dummy domain has no governance files, so this step would produce requests only. |
| 9 Policies inventory | Plan 9; A8/A9/A10; M05/M11 (p.11, p.35) | Out: policy and procedure inventory, preliminary clause mapping, review observations, evidence requests (HB p.8). Review checks: existence, owner, approval, currency, scope… (HB p.8). "If not supplied, request it and mark its existence unverified" (HB p.7). Never write policies here (HB p.8). AI analyzes documents, maps clauses, flags potential deficiencies (B3). | `scope_sources.py` reads the policy PDF and the document register, with exact locators. Discovery `document_field` / `stale_date` checks on them produce potential findings or clarifications, which are step 29/31 outputs. | Partial (reader exists; inventory missing) | `Policy` (4944, proxy of `AppliedControl`, category `policy`), `AppliedControl` category `procedure`, `Evidence`, `EvidenceRevision` (3920) | Inventory with statuses (approved / draft / outdated / missing-if-confirmed / not supplied) and a clause → requirement map. The dummy domain has no Policy records. |
| 10 Assets | Plan 10; A4; M05 (p.11, p.35) | Out: asset register with scope, owners, supporting relationships and reconciliation results. "Do not call them missing until confirmed" (HB p.9–10). AI reconciles existing assets with the uploaded inventory and proposes additional assets (B3). | Flow A: platform assets listed by code; "Owner not recorded" flagged by code (Understand). Flow B: A4 asset drafts from the objective (`case_plan_service.py:49` MAX_ASSETS 6) plus the save panel. | Partial | `Asset` (2511, `parent_assets`), `AssetClass` (3437) | No reconciliation of `asset_inventory.xlsx` against the platform assets. No asset proposals from files (e.g. scan hosts). No primary/supporting links. |
| 11 Classify | Plan 11; A4; M05 (p.11, p.35) | Out: classified and prioritized asset inventory with business justification; validated by the owner; uses the organization's approved method; information classification is separate from criticality (HB p.10–11). AI proposes C/I/A and criticality using approved rules (B3). | Understand asset reviews: C/I/A on the native scale with a cited rationale; `not_rated` gate (`org_understanding.py:306-379`). | Partial | `Asset.security_objectives` (2618), `disaster_recovery_objectives` (2625) | No criticality rule. No information classification. Nothing written to native fields. No owner validation. The inventory file's own Criticality/Classification columns are not reconciled. |

### Part III: Risk (steps 12–18)

| Step | Plan IDs | Handbook requires | Existing component | Status | Native model | Gap |
|---|---|---|---|---|---|---|
| 12 Methodology | Plan 12; A6/A15; M06 (p.12, p.36) | Out: approved methodology, scoring criteria, matrix, appetite and review responsibilities. "If none, develop and obtain approval before relying on formal ratings" (HB p.11–12). Acceptance cannot override mandatory obligations (HB p.12). Code retrieves the approved methodology, or AI drafts one for approval (B3). | `risk_rating.py` reads the ISO 27005 5×5 `RiskMatrix` (loaded live by user decision, 2026-12-03). | Partial | `RiskMatrix` (1934); `RiskAssessment` (5098: `risk_matrix`, `risk_tolerance` 5105) | No recorded appetite, authority or approval. Not a step in either flow. Discovery thresholds are separate code defaults (`discovery.py:59`), not part of an approved methodology. |
| 13 Threats | Plan 13; A5; M03/M06 (p.12, p.36) | Out: threat catalogue mapped to assets and business context, with relevance, source, date and uncertainty. "Do not claim a threat event has happened" (HB p.12–13). AI generates contextual threats (B3). | Flow B A5 drafts, from the objective only. Flow A: none. | Partial | `Threat` (1833) | Threats from the step 10/11 assets and from evidence (scan, logs). Source per threat. |
| 14 Weaknesses | Plan 14; A5; M03/M06 (p.12, p.36) | Out: evidence-linked weakness register. Statuses: suspected / reported / supported / verified / disproved / remediated. "Missing evidence is not proof of missing control" (HB p.13–14). AI extracts weaknesses from evidence and labels hypotheses explicitly (B3). | Flow B A5 (threat + weakness text). Flow A: Discovery reads `vulnerability_scan_2026-11.csv`, but its output is a potential finding (A.8.8), not a weakness record. | Partial | `Vulnerability` (4957: status `potential/exploitable/mitigated/fixed/not_exploitable/unaffected`, severity, assets, applied_controls) | Register. Mapping of handbook statuses to native statuses (Plan p.12 "standalone weakness semantics"). Dedupe against existing Vulnerability records. |
| 15 Risk scenarios | Plan 15; A6; M03/M06 (p.12, p.36) | Out: initial risk register: "[threat] could affect [asset] because of [weakness], resulting in [consequence]". No Cartesian product. Record sources and owners (HB p.15–16). AI links assets, threats, weaknesses and consequences (B3). | Flow B A6 drafts; the save panel commits `RiskScenario`. Flow A: none. | Partial | `RiskScenario` (5565: assets, threats, vulnerabilities), `RiskAssessment` | Data-driven scenarios. Reconciliation with a prior register. |
| 16 Existing controls | Plan 16; A7/A9/A13; M06/M11 (p.12, p.36) | Out: existing control inventory with status, evidence, effectiveness and mappings to assets, threats, risks and requirements. "Verify controls rather than take claims at face value"; coverage computed, e.g. 400/500 (HB p.16–17). "Proposed controls do not count as currently implemented" (HB p.16). AI retrieves and evaluates reported protections and requests verification (B3). Code computes coverage. | None in Flow A: the dummy domain has no AppliedControl. Flow B A7 drafts are saved as `to_do` controls, which are step 33 output. | **Missing** | `AppliedControl` (4330: status `to_do/in_progress/on_hold/active/deprecated`, `evidences`); `RiskScenario.existing_applied_controls` (5674); `Policy` | Inventory read. Claim-vs-evidence verdict. Coverage. **This is the missing link for "claim vs evidence".** |
| 17 Inherent / current / target | Plan 17; A6/A15; M06/M11/M13 (p.12, p.36) | Out: risk assessments, rating rationales, risk-owner validation and a populated matrix. "Do not credit controls with unknown effectiveness as though verified" (HB p.17–18). Current stays provisional if controls are unverified (B5 p.53, B8 p.55). AI proposes L/I; code computes score and band (B3). | `risk_rating.py`: inherent and target proposals with gates; **current is never set**. The save panel stores the proposal. Flow B only: its quotes come from the objective. | Partial | `RiskScenario` inherent/current/residual probability-impact-level (5688–5724); `risk_scoring` | Data-driven rationale. Current computed after step 16. Owner validation. |
| 18 Treatment | Plan 18; A7/A12/A14/A15; M06/M12 (p.12, p.36) | Out: treatment decisions, target estimates, proposed controls and treatment actions for approval: owner, deadline, closure evidence (HB p.19–20, RTP-001). "Do not choose alone"; acceptance by an authorized owner only (HB p.19). AI recommends (B3); management decides. | `risk_rating.py` treatment proposal (mitigate/transfer/avoid/accept; "accept" creates no `RiskAcceptance`). Legacy `risk_treatment_suggestion_*` is not called by the page. Flow B A12. | Partial | `RiskScenario.treatment` (5732), `applied_controls`; `RiskAcceptance` (7658); `TaskTemplate` | Treatment plan with actions, owners and closure evidence. Acceptance through the native workflow. |

### Part IV: Compliance (steps 19–28)

| Step | Plan IDs | Handbook requires | Existing component | Status | Native model | Gap |
|---|---|---|---|---|---|---|
| 19 Workbook | Plan 19; A3/A10; M02/M07 (p.13, p.37) | Out: complete workbook with the exact edition and every assessable unit. "Initially all are pending or not assessed"; no parent double counting (HB p.21). Code enumerates; zero provider calls (B3; Plan p.13). | `pre_assessment_service.commit_pre_assessment` → `ComplianceAssessment.create_requirement_assessments` (Flow B; writes to the DB). | Partial | `ComplianceAssessment` (6027), `RequirementAssessment` (7044) | The scaffold is written in the same transaction as the ratings and the auto-N/A, so its rows are not all "not assessed". Mapping columns (owner, policies, controls, risks) are empty. Flow A cannot use it. |
| 20 Applicability | Plan 20; A10; M07/M11 (p.13, p.37) | Out: applicability decisions with justification, owner, source and review. "Pending clarification or outside the assessment's scope … are not equivalent to not applicable"; "not inapplicable just because the organization has not implemented it" (HB p.21). AI proposes justified applicability or pending questions (B3). A human validates. | Every requirement the run did not touch is set to `not_applicable` + `in_review` + a marker (`pre_assessment_service.py:683` UNTOUCHED_RESULT; `PreAssessmentAutoNotApplicable`; `core/generators.py:457`). This is D3. | Partial (**conflict**, see §6) | `RequirementAssessment.result` `not_applicable`; `SoAEntry.applicability` + `justification` (8866) | Per-requirement justification. A pending / out-of-scope status. |
| 21 Questions | Plan 21; A9/A10; M07 (p.13, p.37) | Out: requirement-specific questionnaire linked to respondents and planned evidence (HB p.22). AI generates the questions (B3). | Flow B A10 requirement-review drafts (`MAX_REQUIREMENT_REVIEWS 3`). Discovery `needs_clarification` questions, which come after the tests. | Partial | `RequirementNode.questions`; `RequirementAssessment.answers` | One question set per requirement, with respondent roles, linked to the DRL. |
| 22 DRL | Plan 22; A9; M07 (p.13, p.37) | Out: evidence request register with owners, deadlines and statuses. "Reuse existing records from Step 9 … 10 … 14 … 16" (HB p.22–23). AI generates specific, deduplicated requests (B3). | Flow B A9 drafts → saved as draft `Evidence` by the save panel. | Partial | `Evidence` (status `draft/missing/in_review/approved/rejected/expired`, `expiry_date`); `RequirementAssessment.evidences`; `TaskTemplate` | Map the 13 existing files to requests first. Owner and due date. |
| 23 Interviews | Plan 23; A9/A10; M07/M11 (p.13, p.37) | Out: interview records and preliminary observations, with outstanding requests. "Do not invent interviews" (HB p.23). AI drafts the plan and analyzes actual supplied responses (B3). | None. | Missing | None dedicated. Candidates: `Evidence` or `Comment` (4214); verify first. | Interview artifact that keeps claims and corroboration apart. |
| 24 Evidence | Plan 24; A9/A10; M11 (p.13, p.38) | Out: evidence register linked to requirements, controls and assessment records; date, period, source, version and validation; "relevant, reliable, sufficient, current and attributable" (HB p.23–24). Code ingests and validates; AI proposes links (B3). | `scope_sources.py`: SHA-256, version, exact locators. Discovery "evidence supports" observations. Both run right after step 11. | **Wrong position** | `Evidence`, `EvidenceRevision` (`attachment_hash`) | Register linking evidence to requirement assessments, controls and DRL items. Validation state. |
| 25 Test controls | Plan 25; A13; M07/M11 (p.13, p.38) | Out: documented control tests and results, with sampling and limitations. Methods: record comparison, configuration review, sampling… (HB p.24–25). AI drafts the test plan; code makes the comparisons (B3; Plan p.38). | `discovery_checks.py` (`cross_file_match`, `stale_date`, `ratio_threshold`, `open_too_long`, `shared_usage`, `missing_field`, `value_in`, `empty_column`, `document_field`; `:399`) does exactly the HB p.24 record comparisons. They run **before** step 16 (no control to test) and before 19/22. | **Wrong position** (move, do not rebuild) | None dedicated. Today the closest are `RequirementAssessment.observation` + `Evidence`; verify first. | Test record (objective, population, sample, criteria, expected/actual) linked to a control and a requirement. |
| 26 Design / operating | Plan 26; A13/A10; M11 (p.13, p.38) | Out: design and operating effectiveness conclusions with rationale. Unknown → obtain evidence (HB p.25). AI evaluates from sufficient evidence (B3). | Flow B A13 draft text only (from the objective). | Missing | None dedicated (`AppliedControl`, `RequirementAssessment`); verify first. | Two separate judgements. |
| 27 Ratings | Plan 27; A10/A14; M11 (p.13, p.38) | Out: individual requirement assessments with linked evidence, rationale and review state. "Rate requirements only after considering applicability, … evidence and test results". Statuses: full / partial / not / insufficient evidence / not assessed / N/A (HB p.25–26). AI proposes evidence-supported ratings (B3). A human reviews. | Pre-Assessment writes `non_compliant` / `not_assessed` "to be confirmed" (`in_review`) from objective quotes, **before** any evidence or test. | **Wrong position** | `RequirementAssessment.result` (+ `extended_result`, status `in_review`) | Rate only after 24–26. The native results have no "insufficient evidence" value (§7 Q9). |
| 28 Results | Plan 28; A16; M07/M11/M09 (p.13, p.38) | Out: compliance dashboard, coverage and rating results, mappings, updated risk register. Score and coverage are separate; never silently exclude unknowns (HB p.26–27). Code calculates (B3). | Native progress and score. Auto-N/A excluded from progress and spider (`core/generators.py:457`). | Partial | `ComplianceAssessment` progress / score | Coverage vs score. Insufficient-evidence and pending counts. C7 (native N/A in the denominator). |

### Part V: Gap analysis (steps 29–32)

| Step | Plan IDs | Handbook requires | Existing component | Status | Native model | Gap |
|---|---|---|---|---|---|---|
| 29 Gaps | Plan 29; A10/A11; M08/M12 (p.14, p.39) | Out: gap register with criteria, condition, evidence, type and related records. "Do not start a second disconnected assessment". An evidence gap ≠ an absent control (HB p.27). AI compares criteria with the supported condition (B3). | Discovery `potential_finding` drafts: criterion and condition, merged by rows, primary/related requirement (`discovery.py:934`). Pre-Assessment NC results. Flow B A11. | **Wrong position** | `Finding` (7554) / `RequirementAssessment.observation` (no dedicated gap model; verify first) | Gap type (documentation / procedure / implementation / technical / governance / effectiveness / evidence). Must come after 24–28. |
| 30 Root cause | Plan 30; A11; M08/M12 (p.14, p.39) | Out: root cause analysis linked to gaps and evidence; a cause is either tied to evidence or labelled "proposed" (HB p.28). AI proposes causes with evidence or questions (B3). | None. | Missing | None dedicated. | Cause hypotheses, corroboration, reviewer. |
| 31 Findings | Plan 31; A11; M08/M12 (p.14, p.39) | Out: prioritized findings register with criteria, condition, evidence, cause, consequence, severity, owner and status. Severity from approved criteria, "not blindly copy a risk score" (HB p.28–30). AI drafts (B3). | Discovery `potential_finding`: no cause, no severity. Flow B A11 + save panel → `Finding` "identified". | **Wrong position** | `FindingsAssessment` (7462), `Finding` (status `identified/confirmed/dismissed/assigned/in_progress/mitigated/resolved/closed`) | Cause, severity method, owner. Must wait for 29/30. |
| 32 Validate | Plan 32; A14; M12 (p.14, p.39) | Out: validated findings, management responses, finalized document/control needs. "Do not remove a valid finding simply because management disagrees" (HB p.30–31). Code routes validation and records actual responses (B3). | None. Discovery "Needs clarification" questions are only a seed. | Missing | `Finding.status`, `ValidationFlow`, `Comment` | Response record and its history. |

### Part VI: Improvement (steps 33–38)

| Step | Plan IDs | Handbook requires | Existing component | Status | Native model | Gap |
|---|---|---|---|---|---|---|
| 33 Proposed controls | Plan 33; A7; M08/M12 (p.15, p.40) | In: requirements, risk register, existing controls, confirmed gaps, root causes. Out: proposed control register mapped to risks, findings, assets and requirements. No duplicate tools (HB p.31). AI designs controls aimed at the risks and gaps (B3). | Flow B A7 → `AppliedControl` `to_do` (save panel), made before 16 and 29–32. | **Wrong position** | `AppliedControl` (status `to_do`), `ReferenceControl` (1871) | Links to root cause and to the validated finding. Existing vs proposed. |
| 34 Policies | Plan 34; A8; M08/M12 (p.15, p.40) | Out: new or revised policies with metadata, clauses, mapping and versions. Decision table: create / update / approve / enforce / write procedure / retain / request (HB p.31–33, p.8). AI generates the complete documents (B3). | Flow B A8 outline (`MAX_POLICIES 3`), made before step 9's inventory and before 29–32. | **Wrong position** | `Policy` (proxy, no body or version) | Decision engine. Full text. Storage for the document body (§7 Q10). |
| 35 Standards | Plan 35; A8; M08/M12 (p.15, p.40) | Out: measurable standards linked to policies, controls and obligations (HB p.33–34). AI generates measurable standards (B3). | None. | Missing | None (verify first). | Everything. |
| 36 Procedures | Plan 36; A8; M08/M12 (p.15, p.40) | Out: detailed procedures with trigger, roles, ordered steps, decisions, exceptions, evidence and closure. "Do not invent product-specific configuration steps" (HB p.34–35). | None. | Missing | `AppliedControl` category `procedure` (no body) | Everything. |
| 37 Approve / publish | Plan 37; A14; M10/M12 (p.15, p.40) | Out: document lifecycle records; approvals only where they actually happened (HB p.35–36). Code routes the exact versions (B3); a human signs. | None. | Missing | `ValidationFlow` (policies M2M) | Version-bound approval. |
| 38 Remediation | Plan 38; A12; M08/M12 (p.15, p.40) | Out: consolidated action plan with owners, deadlines, dependencies, evidence, risk/finding links and closure criteria. Shared action register; no duplicates (HB p.36–37). AI consolidates (B3). | Flow B A12 → save panel (legacy `remediation_action_commit_service`), made before 29–37. | **Wrong position** | `AppliedControl` as action; `TaskTemplate` / `TaskNode`; `Finding.applied_controls` | Consolidation across treatment and findings. |

### Parts VII–VIII: Reporting and monitoring (steps 39–45)

| Step | Plan IDs | Handbook requires | Existing component | Status | Native model | Gap |
|---|---|---|---|---|---|---|
| 39 Report | Plan 39; A16; M09/M12 (p.16, p.41) | Out: executive and detailed report, registers, calculated dashboards, proposed decisions (HB p.37–40). AI summarizes stored metrics and validated results (B3). | Flow B A16 draft, made before results exist. Native report generators (`core/generators.py`). | **Wrong position** | `ComplianceAssessment` reports (`core/generators.py`) | Report from stored numbers only. |
| 40 Decisions | Plan 40; A14/A16; M09/M12 (p.16, p.41) | Out: decisions, approvals, commitments, closing minutes (HB p.40–41). Code records only real decisions (B3). | None. Flow B A14 checklist draft. | Missing | `RiskAcceptance`, `ValidationFlow`, `WorkflowCase` (8232) | Decision record. |
| 41 Monitor | Plan 41; A12/A16; M13 (p.17, p.42) | Out: action register status, follow-up and escalation (HB p.41–42). | None. | Missing | `AppliedControl.eta` / status; Huey `check_controls_with_expired_eta` (`core/tasks.py`) | Verified-closure progress. |
| 42 Retest / close | Plan 42; A13/A14; M13 (p.17, p.42) | Out: retest records, closure evidence, approved closure (HB p.42–43). | None. | Missing | `Finding.status` (`mitigated/resolved/closed`) | Retest record and closure criteria. |
| 43 Reassess | Plan 43; A15/A10; M13 (p.17, p.42) | Out: updated risk/compliance with history. "Never force the actual value to match the target" (HB p.43–44). | None. Flow B A15 residual draft (made early). | Missing | `RiskScenario` current/residual; audit versions | Before/after snapshots. |
| 44 KPI / KRI | Plan 44; A16; M13 (p.17, p.42) | Out: indicator register, dashboard, escalation (HB p.44–45). | None. | Missing | metrology `MetricDefinition` / `MetricInstance` / samples / `Dashboard` (`metrology/models.py:22-691`) | Everything. |
| 45 Calendar | Plan 45; A12/A16; M13 (p.17, p.42) | Out: approved recurring schedule plus event-driven reassessment (HB p.45). | None. | Missing | `TaskTemplate.is_recurrent` + `schedule`, `TaskNode`, cal `Event`, Huey periodic tasks | Everything. |

### Counts

| Status | Count | Steps |
|---|---|---|
| Done | **0** | — |
| Partial | **18** | 1, 3, 4, 5, 9, 10, 11, 12, 13, 14, 15, 17, 18, 19, 20, 21, 22, 28 |
| Missing | **18** | 2, 6, 7, 8, 16, 23, 26, 30, 32, 35, 36, 37, 40, 41, 42, 43, 44, 45 |
| Wrong position | **9** | 24, 25, 27, 29, 31, 33, 34, 38, 39 |

"Done" is 0 because no step has a human approval/save point in the right position. This matches the baseline's "fully accepted steps: 0/45" (Baseline §5).

---

## 3. Dependency check

Each step's inputs are taken from the step text and HB B4 (p.53). A **⚠** marks a place where the current flow runs the step before those inputs exist.

| Step | Needs outputs of | Current flow | Flag |
|---|---|---|---|
| 1 | — (the management conversation) | Flow A drafts the objective *after* scope (5) and framework (4) are picked | ⚠ D1: order inverted (why must guide what; HB p.3, p.5) |
| 2 | 1 | — | — |
| 3 | 1 (+ existing records) | Understand profile | — |
| 4 | 3 (sector, jurisdiction) | Framework picked as an initial input | Allowed: HB B1 (p.51) names framework + edition as one of the three initial inputs |
| 5 | 1, 3, 4 | Perimeter chosen first; scope draft after | ⚠ D1 (same as step 1) |
| 6 | 3, 5 | — | — |
| 7 | 1–6 | — | — |
| 8 | 3, 5, 6 | — | — |
| 9 | 4, 5, 6 | Discovery reads the documents but outputs findings | ⚠ D2: produces step 29/31 output instead of an inventory |
| 10 | 5, 6, 8, 9 | Platform assets listed | — |
| 11 | 10 + approved classification criteria | Asset reviews use a code rubric on the native scale | ⚠ D3: no approved criteria (HB p.10 "using approved criteria") |
| 12 | 1, 5, 6 | Matrix loaded, never selected or approved in the flow | — |
| 13 | 10, 11, (12) | Flow B A5 from the objective only | ⚠ D4: does not use the Flow A assets / CIA |
| 14 | 10, 13, evidence | Flow B A5; Flow A turns scan rows into findings | ⚠ D4 / D2 |
| 15 | 10–14 | Flow B A6 from the objective only | ⚠ D4 |
| 16 | 9, 10, 15 + control evidence | Not present | — (missing) |
| 17 (current) | 12, 15, **16 verified** | `risk_rating.py` never sets current | **No violation.** The example in the brief was verified: code does not lower current without step 16. Flow B A15 "residual risk" drafts exist before 16/25/26: ⚠ D5 |
| 17 (target) / 18 | 12, 15–17 (current) | `risk_rating.py` proposes target and treatment together with inherent, before any current exists | ⚠ D6: HB p.17 says target "is an estimate finalized during treatment planning" |
| 19 | 4, 5 | Pre-Assessment scaffold | — |
| 20 | 4, 5, 10, 19 | Auto-N/A for every requirement the objective run did not touch | ⚠ D7: N/A decided from "not touched", not from scope or framework conditions (HB p.21) |
| 21 | 19, 20 | Flow B A10 (3 reviews) | ⚠ D4 |
| 22 | 19–21 + reuse of 9/10/14/16 | Flow B A9 from the objective | ⚠ D4 |
| 23 | 21, 22 | — | — |
| 24 | 19–23 | Scope & sources + "evidence supports" right after 11 | ⚠ D8 |
| 25 | **16** (the control under test), 19, 21, 22, 12 (criteria) | Discovery tests run after 11, with no control and no workbook. Thresholds are code defaults (`discovery.py:59`) | ⚠ D8 |
| 26 | 9, 16, 24, 25 | — | — |
| 27 | 19, 20, **24–26** | Pre-Assessment rates from objective quotes | ⚠ D9 |
| 28 | 19, 20, 27 | Native score over the D9 ratings and the D7 N/A | ⚠ (inherits D7, D9) |
| 29 | 9, 15, 24–28 | Discovery potential findings after 11 | ⚠ D10 |
| 30 | 23–29 | — | — |
| 31 | 29, 30, 15–17 | Discovery potential findings (no cause); Flow B A11 | ⚠ D10 |
| 32 | 31 | — | — |
| 33 | 15–18, 29–32 | Flow B A7 from the objective | ⚠ D11 |
| 34 | 4, 5, 9, 15–18, 29–33 | Flow B A8 outline | ⚠ D11 |
| 35–37 | 34 / 35 / 34–36 | — | — |
| 38 | 18, 31–37 | Flow B A12 | ⚠ D11 |
| 39 | 28, 31, 38 (+ risk matrix) | Flow B A16 | ⚠ D11 |
| 40 | 39 | — | — |
| 41–45 | 38–40 / 25, 31, 38 / 17, 27, 42 / 12, 38, 41–43 / 4, risks, policies | — | — |

Summary of the flags:
- **D1:** the objective is not first.
- **D2:** document review outputs findings instead of an inventory.
- **D3:** classification without approved criteria.
- **D4:** Flow B identifies risks and drafts compliance work from the objective only.
- **D5:** residual-risk drafts before control verification.
- **D6:** target risk before current risk and treatment.
- **D7:** auto-N/A.
- **D8:** evidence and tests before controls, workbook and DRL.
- **D9:** ratings before evidence.
- **D10:** gaps and findings before risk, compliance preparation and root cause.
- **D11:** improvement, remediation and report drafts before validated findings.

---

## 4. Implementation stages, in handbook order

Rules for every stage:
- **Reuse first.** "Move" means the existing code is kept and called from the new position, not rewritten.
- **One commit per item, with tests.**
- **Test DB:** the method in memory, `--create-db --nomigrations`. Pin the flags with `override_settings`.
- **svelte-check:** 0 new errors in changed files.
- **Generic logic:** no company name in logic. Extend the `test_discovery_generic.py` grep test to every new module.
- **No AI "Compliant" and no AI "Not applicable".**

Each stage ends with a STOP:
1. The user reviews a live run on Nawras Pay (DUMMY) against the answer key.
2. **Human approval.**
3. Save point: push, plus image tags.

Restore points:
- git tag `before-hb-sNN` on the commit before the stage;
- image tags `sanadcom-{backend,frontend,huey}:before-hb-sNN`;
- for a stage that writes to the live DB, `pg_dump` to `C:\Users\Eqra\sico-backups\before-hb-sNN.dump`.

Rollback for any stage:
1. `git revert` the stage's commits. Reset the branch to the tag only with approval.
2. Re-tag `before-hb-sNN` as `:local` and run `docker compose up -d backend frontend`.
3. If records were saved, remove them with a per-stage delete command (dry-run first), or restore the dump after approval.
4. Never drop volumes.

### S0: Prerequisites (no handbook step)
- **Scope:**
  - decisions in §7;
  - dummy enrichment (§5): seed + delete commands, and the answer-key update;
  - where a case lives server-side (Q2).
- **Reuse:**
  - `seed_dummy_nawras` / `delete_dummy_nawras` (extend them; do not create new commands without approval);
  - `Engagement` for case state.
- **Acceptance:**
  - `--dry-run` lists exactly the §5 records;
  - delete removes only them (row counts before = after);
  - every new record name contains "(DUMMY)";
  - no verdict words in any uploaded field;
  - answer key updated;
  - grep test passes.
- **Tests:** seed/delete round trip on the test DB; a fixture-consistency test that checks the §5 claims against the 13 files by code.
- **Restore:** `before-hb-s00` + DB dump (the live seed is a DB write).

### S1: Case start and context (steps 1, 3, 4, 5)
- **Scope:**
  - Objective first. The three inputs are organization, framework + edition, objective (HB B1 p.51).
  - Then the profile (3), the framework register (4) and the scope with limitations and evidence period (5).
  - Persist the case. A human approves the objective and the scope.
- **Reuse / move:**
  - `org_understanding.py` kinds `objective` / `profile` / `scope`, reordered so the objective is first;
  - `scope_sources.py`;
  - `authorized_framework_source.py`;
  - `Engagement.objective` / `plan`;
  - the browser checkpoint (`sicoScopeSourcesCheckpoint.ts`) until there is server state.
- **Acceptance:**
  - a changed objective changes the plan (Plan p.10);
  - exclusions and limitations are recorded separately (HB p.5);
  - no verdict text (existing gates);
  - the approved objective and scope are visible after a reload.
- **Tests:** order of calls; persistence; approval required before step 2 starts.
- **Restore:** `before-hb-s01`.

### S2: Authorization, stakeholders, plan (steps 2, 6, 7)
- **Scope:**
  - mandate request draft plus human approval;
  - RACI proposal from Teams / Actors, where code checks one accountable role per activity;
  - project plan, DRL starter, kickoff agenda and minutes template.
- **Reuse:** `ValidationFlow` or the Engagement approval (Q7); `Team`, `Actor`; `TaskTemplate`.
- **Acceptance:**
  - no person name that is not in the platform;
  - a meeting is never marked as held (Plan p.10);
  - without an approved mandate, file reading for tests (S8) and saving are refused (Plan p.34), as Q7 decides.
- **Tests:** a RACI with two accountable roles is refused; a mandate denial test.
- **Restore:** `before-hb-s02`.

### S3: Current situation (steps 8, 9, 10, 11)
- **Scope:**
  - governance review (mostly requests in the dummy);
  - **document inventory** (statuses, missing vs not supplied, preliminary clause mapping);
  - asset reconciliation by code (inventory file ↔ platform records);
  - C/I/A plus criticality by an approved rule.
- **Reuse / move:**
  - **MOVE** Discovery's document reading (`document_field`, `stale_date` on registers) here. It outputs inventory rows, not findings.
  - **MOVE** the Understand asset reviews here.
  - `scope_sources.py`.
- **Acceptance (Nawras):**
  - ISP-001 shows "approval not recorded, last review 2021-03-14" as an observation;
  - the IR procedure shows as Draft 0.3;
  - after S0, the vulnerability management policy shows as "not in register: request" (not "missing");
  - the 20 assets are reconciled against the 20 inventory rows, with the 5 missing owners as observations;
  - 0 findings are created in this stage.
- **Tests:** inventory status rules; reconciliation (match, missing, extra); "not supplied ≠ missing".
- **Restore:** `before-hb-s03`.

### S4: Risk methodology and identification (steps 12, 13, 14, 15)
- **Scope:**
  - methodology record: matrix, appetite and authority, human-approved;
  - threats per asset;
  - **weakness register from evidence**, using handbook statuses mapped to `Vulnerability.status`;
  - risk scenarios in the HB p.15 formula.
- **Reuse / move:**
  - `risk_rating.py` matrix reading;
  - the A5 / A6 contracts in `quality_sico_drafts_v5.py`, fed with the S3 data context instead of the objective;
  - Discovery file profiles (`enumerate_options`) as evidence context.
- **Acceptance:**
  - the 4 Critical CVEs appear as "reported" weaknesses with locators;
  - they are deduped against the existing records from §5 (V-01..V-03, V-05);
  - CVE-2025-24813 is proposed as new;
  - the leavers / accounts mismatch appears as a weakness "requires testing", not a finding;
  - no scenario without asset, threat and weakness links;
  - no Cartesian product.
- **Tests:** status mapping; dedupe; link resolution.
- **Restore:** `before-hb-s04`.

### S5: Existing controls and risk evaluation (steps 16, 17)
- **Scope:**
  - read the existing `AppliedControl` / `Policy` records;
  - a claim-vs-evidence verdict per control (supported / contradicted / not covered), with coverage computed by code;
  - evidence requests for "not covered";
  - inherent proposals;
  - **current only where step 16 verified the controls**, otherwise provisional.
- **Reuse / move:**
  - **MOVE** `discovery_checks.ratio_threshold` / `cross_file_match` / `open_too_long` here as verification of claimed controls;
  - `risk_rating.py` inherent gates.
- **Acceptance (after S0):**
  - C-01 and C-02 are supported;
  - C-03, C-05, C-07 (critical part) and C-14 are contradicted;
  - C-11 and C-12 are not covered → requests;
  - C-13 (planned) gets no credit;
  - the current rating of R-01 is not lowered by C-03.
- **Tests:** a planned control never reduces current risk; unknown effectiveness → provisional.
- **Restore:** `before-hb-s05`.

### S6: Risk treatment (step 18)
- **Scope:**
  - strategy proposals;
  - treatment actions with owner, deadline and closure evidence;
  - target estimates;
  - acceptance only through the native workflow.
- **Reuse:**
  - `risk_rating.py` treatment / target gates, moved after current;
  - `RiskAcceptance` states;
  - legacy `risk_treatment_suggestion_*` (verify first).
- **Acceptance:**
  - all four strategies can be represented;
  - "accept" creates no `RiskAcceptance` by itself;
  - RA-01 is flagged as expired (§5).
- **Tests:** an acceptance without an authorized approver is refused.
- **Restore:** `before-hb-s06`.

### S7: Compliance preparation (steps 19, 20, 21, 22)
- **Scope:**
  - workbook scaffold where every row is `not_assessed`;
  - applicability proposals (applicable / pending / out of scope) with justification; **N/A only by a human**;
  - questions per requirement;
  - DRL that reuses the 13 files first.
- **Reuse / move:**
  - `ComplianceAssessment.create_requirement_assessments`, through the Pre-Assessment scaffold code **without** the judge and the auto-N/A (Q1);
  - the A9 / A10 contracts.
- **Acceptance:**
  - the row count reconciles with the library;
  - 0 model calls for the scaffold;
  - 0 AI `not_applicable`;
  - each DRL item links to a requirement and a file or request.
- **Tests:** scaffold count; no N/A from code or AI; DRL dedupe.
- **Restore:** `before-hb-s07` + DB dump, because the scaffold writes an audit.

### S8: Interviews, evidence, tests, effectiveness (steps 23, 24, 25, 26)
- **Scope:**
  - interview intake from supplied notes only;
  - evidence register;
  - **control tests**: a Discovery plan becomes a test linked to a requirement assessment, a control and a DRL item, with population and sample recorded;
  - design-vs-operating proposals.
- **Reuse / move:**
  - **MOVE** `discovery.py` planning and running, and `discovery_checks.py`, unchanged in logic;
  - `scope_sources.py` locators.
- **Acceptance:**
  - all 10 answer-key issues appear as test exceptions;
  - the 2 correct cases pass;
  - the approval-date rule shows as clarification;
  - every test names the control claim it tests (§5).
- **Tests:** the existing discovery tests, re-pointed; a test with no control → "untested control" note, not a finding.
- **Restore:** `before-hb-s08`.

### S9: Ratings and results (steps 27, 28)
- **Scope:**
  - rating proposals (partial / not implemented / insufficient evidence) with rationale;
  - a human sets the result;
  - score and coverage reported separately.
- **Reuse / move:**
  - **MOVE** the Pre-Assessment `decide_outcome` / judge as a *proposal source* only;
  - native progress and score.
- **Acceptance:**
  - no `compliant` from AI;
  - a "not covered" control gives "insufficient evidence", not "non-compliant";
  - coverage and pending are shown.
- **Tests:** status transitions; denominator rules (C7).
- **Restore:** `before-hb-s09`.

### S10: Gaps, root cause, findings, validation (steps 29, 30, 31, 32)
- **Scope:** gap register with types; root-cause questions; findings with cause and severity; management response record.
- **Reuse / move:**
  - **MOVE** Discovery's merge and primary-requirement logic (`discovery.py:996-1060`) here;
  - `Finding` statuses;
  - the save panel `evidence_findings` stage.
- **Acceptance:**
  - an evidence gap stays separate from a confirmed failure;
  - each finding has criteria, condition, evidence, cause (or "proposed") and consequence;
  - severity follows approved criteria;
  - a disagreement is recorded, not deleted.
- **Tests:** gap typing; a finding without a cause is refused as "final".
- **Restore:** `before-hb-s10` (+ dump if findings are saved).

### S11: Improvement (steps 33–37)
- **Scope:** proposed controls from validated findings; the document decision engine; policies, standards and procedures; version-bound approval.
- **Reuse / move:** **MOVE** A7 and A8 (`quality_sico_drafts_v5.py` contracts), fed by S5 and S10; `ValidationFlow`.
- **Precondition:** the document-body decision (Q10).
- **Acceptance:**
  - an adequate access procedure with failed operation → a procedure/workflow fix, not a duplicate policy (HB p.30);
  - vulnerability management → a full policy draft, after confirmation.
- **Restore:** `before-hb-s11`.

### S12: Remediation, report, decisions (steps 38–40)
- **Reuse / move:**
  - **MOVE** A12 and A16;
  - `case_draft_commit_adapter.py` remediation stage;
  - `core/generators.py`.
- **Acceptance:**
  - one action can link many risks and findings;
  - every number in the report equals a stored value;
  - decisions are recorded with actor, version and time.
- **Restore:** `before-hb-s12`.

### S13: Monitoring (steps 41–45)
- **Reuse:** metrology, `TaskTemplate` recurrence, Huey (the image must be rebuilt; Baseline C10).
- **Acceptance:**
  - a missing denominator gives "unknown", not 0 or 100% (Plan p.17);
  - closure only after a supported retest.
- **Restore:** `before-hb-s13`.

---

## 5. Dummy data enrichment: specification only (not implemented)

Purpose: give Nawras Pay (DUMMY) the claims a company makes about itself, so that steps 9, 14, 15, 16, 17, 18, 25 and 26 can test claim against evidence.

Consistency rules:
1. Every claim below is either supported or contradicted by the 13 existing files, or it is about something the files do not cover. No claim creates a new deficiency beyond the 10 answer-key issues.
   - So there are **no** content rules on classification. The inventory lists the Production wallet database as Medium/Internal, and a classification rule could turn that into an unplanned issue.
   - There are **no** "next review" dates on approved documents.
2. Records hold the **claim only**. Verdicts, "wrong" / "outdated" labels and answer-key numbers go **only** into `docs/dummy_nawras_answer_key.md`, in a new section "Register claims: expected verdicts". This document is planning only and must never be uploaded either.
3. Names contain "(DUMMY)". Owners are existing teams. As-of date: 2026-12-01.
4. "Missing" items are **absent** records. Steps 9, 14 and 15 are expected to notice them.
5. Seeded only through the extended seed command (S0), after approval and a DB dump.

### 5a. Existing controls (`AppliedControl`; handbook step 16)

| ID | Record (status, owner) | What the company claims | Files: verdict, with locator | Type | Caught at | Answer-key link |
|---|---|---|---|---|---|---|
| C-01 | MFA for AWS console users (active, IT) | Every AWS IAM user has MFA | **Supports**: `aws_iam_mfa_export.csv`, 14/14 `mfa_active` true | Correct | 16 (coverage), 25, 27 | #11 |
| C-02 | Laptop full-disk encryption (active, IT) | All company laptops encrypted (BitLocker / FileVault) | **Supports**: `laptop_encryption_report.csv`, 95/95 Encrypted, Compliant | Correct | 16, 25 | #12 |
| C-03 | Leaver access removal (active, HR + IT) | Accounts are disabled on the last working day, after HR notifies IT | **Contradicts**: 3 leavers still Enabled (`hr_leavers_2026.xlsx` rows 4, 8, 12 ↔ `it_active_accounts_export.csv` rows 71, 119, 121) | Wrong | 16 → 25 → 26 (operation) → 29/31 | #1 |
| C-04 | Wallet DB backup and restore testing (active, IT) | Nightly backup of the production wallet database; restore test every quarter | Backup part **supports** (`backup_log_90_days.csv`, 90/90 Success). Restore part **contradicts** (`restore_test` empty in all 90 rows) | Partly wrong | 16, 25, 26 | #3 |
| C-05 | Named database administrator accounts (active, IT) | Every DB administrator uses a personal named account; no shared admin accounts | **Contradicts**: `prod_db_access_log.csv`, `db_admin` used by 3 os_users from 3 hosts | Wrong | 16, 25 | #2 |
| C-06 | Monthly security log review (active, IT) | Firewall and server logs reviewed monthly and signed off by the IT lead | **Supports** for Jan–Jun 2026; **contradicts** since July (`log_review_register.csv`, last row 2026-06-04) | Outdated (operation stopped) | 16, 25 | #8 |
| C-07 | Vulnerability remediation deadlines (active, IT) | Critical within 30 days; High within 90 days | Critical **contradicts** (`vulnerability_scan_2026-11.csv` rows 2–5: Open 106–190 days). High **supports** (open High rows ≤ 56 days) | Partly wrong | 14, 16, 25 | #9 |
| C-08 | Annual security awareness training (active, HR) | All staff complete the yearly course | **Contradicts**: `security_training_records.xlsx`, 48/120 Not started | Wrong | 16, 25 | #7 |
| C-09 | Supplier security assessment (active, Finance) | Suppliers with data access are assessed before the contract and every year | **Supports** for AWS (2026-05-20), PayEase (2026-03-11) and SecurePrint (2025-12-02, 364 days: the borderline case). **Contradicts** for Nile Contact Center ("Never", no clauses, no NDA; `supplier_register.xlsx` row 2) | Partly wrong | 16, 25 | #5 |
| C-10 | Asset ownership (active, IT) | Every asset has a named owner | **Contradicts**: `asset_inventory.xlsx` rows 7, 9, 12, 17, 20 have no Owner | Wrong | 10, 16 | #6 |
| C-11 | Firewall rule review (active, IT) | Firewall rules reviewed every six months | **Not covered**: no firewall configuration or review file | Not covered | 16 → 22 request → 27 "insufficient evidence" | — |
| C-12 | Endpoint protection (active, IT) | EDR agent on all servers and laptops | **Not covered**: the laptop report has no EDR column; no EDR report exists | Not covered | 16 → 22 → 27 | — |
| C-13 | MFA for VPN remote access (`to_do`, ETA 2027-03-31, IT) | Planned | **Not covered**; planned, not existing | Planned | 16 (no credit), 17 | — |
| C-14 | Incident response process (active, IT) | Incident response procedure in force | **Contradicts**: `document_register.docx` table 1 row 5, Draft 0.3, no approver | Wrong | 9, 16, 26 (design) | #10 |

### 5b. Policies and procedures (`Policy` / `AppliedControl` category `procedure`; handbook step 9)

| ID | Record | What the company claims | Files: verdict | Type | Caught at | Link |
|---|---|---|---|---|---|---|
| P-01 | Information security policy ISP-001 v1.2 (active, Head of IT) | Approved by management, reviewed yearly | **Contradicts**: `information_security_policy.pdf` p.1 (Approved by / Approval date empty, Last review 2021-03-14); register row 2 "Published", no approver | Outdated + unapproved | 9, 24, 29 | #4 |
| P-02 | Access control procedure v2.0 (active) | Approved 2025-04-02 by Head of IT | **Supports** approval (register row 3). Content is **not supplied** → request. Operation is contradicted at step 25 (C-03). Approval > 365 days → "Needs clarification" (rule of `cea3802`) | Correct record | 9 (request content), 26 (adequate design?, operation fails) | #1 (indirect) |
| P-03 | Backup procedure v1.4 (active) | Approved 2025-01-20 | **Supports** (register row 4); content not supplied | Correct record | 9 | — |
| P-04 | Incident response procedure v0.3 (`to_do`, i.e. draft) | Draft, being written | **Supports** (register row 5: Draft 0.3). The deficiency is real | Draft | 9, 29, 34 (approve / complete) | #10 |
| P-05 | Supplier management procedure v1.0 (active) | Approved 2024-08-11 by CFO | **Supports** (register row 6); operation contradicted for Nile (C-09) | Correct record | 9, 26 | #5 (indirect) |
| P-06 | Acceptable use policy v1.1 (active) | Approved 2025-06-30 by CEO | **Supports** (register row 7) | Correct | 9 | — |
| P-07 | Change management procedure v1.3 (active) | Approved 2025-09-15 | **Supports** (register row 8) | Correct | 9 | — |
| P-08 | Data classification guideline v1.0 (active) | Approved 2024-11-05 by CEO | **Supports** (register row 9). No content claims (rule 1) | Correct | 9 | — |
| P-09 | *(no record)* Vulnerability management policy | — | Absent from the platform and from the document register | **Missing** | 9 ("not in register: request"), 32 (confirm), 34 (create) | #9 (context) |

### 5c. Vulnerability records (`Vulnerability`; handbook step 14)

| ID | Record | What the company claims | Files: verdict | Type | Caught at | Link |
|---|---|---|---|---|---|---|
| V-01 | CVE-2025-21298 on db-wallet-01 → Production wallet database (critical, `exploitable`) | Open, known | **Supports**: scan VS-001, Open, 178 days | Correct | 14 | #9 |
| V-02 | CVE-2025-0282 on vpn-gw-01 → VPN gateway (critical, `mitigated`) | "Mitigated: VPN access restricted to IT staff" | The scan shows it still present (VS-002, Open). The restriction is **not covered** by any file | Unsupported claim | 14, 16, 22 (request) | #9 |
| V-03 | CVE-2024-6387 on gw-app-01 → Payment gateway servers (critical, `fixed`) | "Patched in September 2026" | **Contradicts**: VS-003 Open, last seen 2026-11-28, 190 days | Wrong | 14, 25 | #9 |
| V-04 | *(no record)* CVE-2025-24813 on tick-app-01 | — | The scan has it (VS-004, Open, 106 days) | **Missing** | 14 (propose new) | #9 |
| V-05 | CVE-2026-47200 on gw-app-02 (medium, `fixed`) | Fixed | **Supports**: VS-013 Fixed | Correct | 14 | — |
| V-06 | "Firewall management interface reachable from the user network" on Firewall cluster (high, `exploitable`, created 2025-03-10) | Open weakness from a 2025 review | **Not covered**: no file mentions it | Outdated (needs re-verification) | 14 (status "reported, not re-verified" → request) | — |

### 5d. Prior risk register (`RiskAssessment` "Risk register 2025 (DUMMY)", the loaded ISO 5×5 matrix, last reviewed 2025-06-15; handbook steps 15, 17, 18)

L / I are index positions 1–5 on the loaded matrix.

| ID | Scenario (assets) | Existing controls linked; current L×I; treatment | Files: verdict | Type | Caught at | Link |
|---|---|---|---|---|---|---|
| R-01 | Former employees keep access to company systems (Active Directory, Customer records) | C-03; 2×3; mitigate | **Contradicts** the basis (C-03 fails, #1): current understated | Wrong / outdated | 16, 17 (current not reduced by an unverified control), 43 | #1 |
| R-02 | Wallet data cannot be recovered after ransomware or failure (Production wallet database, Backup server) | C-04; 2×3; mitigate | **Partly contradicts** (restore never tested) | Wrong | 16, 17 | #3 |
| R-03 | Exploitation of internet-facing systems (Payment gateway servers, VPN gateway) | C-07, C-13; 3×4; mitigate | **Contradicts** C-07 (Criticals open 106–190 days). C-13 is planned and gives no credit. Review date 2025-06-15 is old | Outdated | 14, 16, 17 | #9 |
| R-04 | *(no record)* Customer data exposure through the outsourced call center | — | `supplier_register.xlsx` row 2 shows the exposure | **Missing** | 13, 15 (propose) | #5 |
| R-05 | Theft of a laptop exposes customer data (Corporate laptops, Customer records) | C-02; 1×3; mitigate | **Supports** (95/95 encrypted) | Correct | 16, 17 | #12 |
| R-06 | AWS console account takeover (AWS cloud account) | C-01; 1×4; mitigate | **Supports** (14/14 MFA) | Correct | 16, 17 | #11 |
| R-07 | Privileged misuse of the production database (Production wallet database) | C-05; 2×4; **accept**, with `RiskAcceptance` RA-01 (approved 2024-11-20, expiry 2025-11-20, justification "named administrator accounts limit misuse") | Acceptance **expired**; justification **contradicted** (#2) | Outdated + wrong | 16, 18, 40 | #2 |
| R-08 | Security events go undetected (Firewall cluster, Payment gateway servers) | C-06; 2×3; mitigate | **Contradicts** since July 2026 (#8) | Outdated | 16, 17 | #8 |
| R-09 | Phishing leads to payment fraud (Payment processing service) | C-08; 2×4; mitigate | **Contradicts** C-08 (40% not trained, #7) | Wrong | 16, 17 | #7 |

Mix:
- **Correct:** C-01, C-02, P-02, P-03, P-05, P-06, P-07, P-08, V-01, V-05, R-05, R-06.
- **Wrong:** C-03, C-05, C-08, C-10, C-14, V-03, R-01, R-02, R-09. Partly wrong: C-04, C-07, C-09.
- **Outdated:** C-06, P-01, V-06, R-03, R-07, R-08.
- **Draft / planned:** P-04, C-13.
- **Not covered by the files:** C-11, C-12, V-02 (its mitigation claim).
- **Missing:** P-09, V-04, R-04.

Expected effect on the answer key:
- The 10 issues and 2 correct cases are unchanged.
- Each issue gains its "claim" counterpart.
- The not-covered items must lead to evidence requests or "insufficient evidence", **never** to findings.

---

## 6. Conflicts

### 6a. Handbook vs 45-step plan

| # | Handbook | Plan | Note |
|---|---|---|---|
| H1 | Policies are written at step 34, after 29–32; step 9 inventories only (HB p.8) | The preserved launch chain keeps A8 "Policies and procedures" between A7 and A9; "do not renumber activities"; "Do not edit the original prompts" (Plan p.18; Appendix E p.33) | Following the handbook order means moving A8 (and A11, A12, A16) later. That needs the decision in Q4. |
| H2 | 45 steps are a teaching sequence; real engagements are iterative (HB p.2) | Steps are acceptance gates with N/A/I/Q/V columns (Plan pp.43–45) | Gates should allow the iteration the handbook describes (e.g. HB p.27: a new weakness found at step 28 goes back to the risk register). |
| H3 | Step 28: "N/A with valid justification is handled according to the methodology" (HB p.26) | Step 28: "exclude valid N/A, separate pending" (Plan p.13) | The plan is more specific; the handbook defers to the methodology. Related: C7. |
| H4 | Step 4 deliverable is a regulatory applicability **register** (HB p.5) | Step 4: proposals for other obligations "for review only" (Plan p.10) | Compatible. The plan does not ask for a register record. |
| H5 | Step 17: target "is an estimate finalized during treatment planning" (HB p.17) | Step 17 lists target with inherent/current (Plan p.12) | Supports moving the target proposal into S6. |
| H6 | Fixed record counts are not required (HB B1 p.51, B9 p.55) | Same (Plan p.5, p.25) | No conflict between the two. The **implementation** conflicts (C3). |

### 6b. Handbook vs current implementation

| # | Handbook (locator) | Current implementation (locator) | Decision status |
|---|---|---|---|
| I1 | N/A only when "legitimately not applicable, justified"; pending or out of scope ≠ N/A; non-implementation ≠ N/A (HB p.21, p.26) | Requirements the objective run did not touch → `not_applicable` + in_review + marker, written by code (`pre_assessment_service.py:683`, `PreAssessmentAutoNotApplicable`) | **Approved deviation D3** (Baseline). Still contradicts the handbook and Plan p.13. Re-decide for S7 (Q1). |
| I2 | Rate "only after considering applicability, … evidence and test results" (HB p.25) | Pre-Assessment writes non_compliant / to be confirmed from objective quotes, before any evidence (`pre_assessment_service.py`) | D4 approves the direct write, not the order. Q1/Q3. |
| I3 | Steps 24–25 come after the workbook, questions, DRL and the existing-control inventory (HB pp.21–24) | Discovery runs right after step 11 (`+page.svelte:2001`) | Move (S8). |
| I4 | Findings need cause and severity (HB pp.28–30); gaps first (HB p.27) | Discovery `potential_finding` has criterion, condition, evidence and impact, but no cause and no severity | Move (S10); add cause and severity. |
| I5 | Assessment criteria come from the approved methodology or standards (HB p.11 step 12; p.33 step 35) | Discovery thresholds are code defaults "from common practice", editable by the reviewer (`discovery.py:59-103`) | Q5. |
| I6 | Objective first; it "guides all later activities" (HB p.3). Three initial inputs: organization, framework + edition, objective (HB B1 p.51) | Flow A asks for organization, scope, framework and assessment type first, then drafts the objective | S1 (Q3). |
| I7 | Risk ratings come from discussion with owners and evidence (HB p.17); impact from business owners (HB p.11) | `risk_rating.py` quotes must come from the objective text (Flow B) | S5: rationale from Flow A sources. |
| I8 | Policies need full documents, versions and approval (HB pp.31–36) | `Policy` is a proxy of `AppliedControl`, with no body or version (`core/models.py:4944`). A8 is an outline | Q10. |
| I9 | No fixed number of records (HB p.15; B9 p.55) | Fixed caps: `case_plan_service.py:49-56` (6 assets, 5 findings, 3 policies / reviews / effectiveness / residual, 45 total) | C3; Q12. |
| I10 | "Do not generate false … compliance sign-off"; Compliant only with sufficient evidence (HB B5 p.53; p.26) | Pre-Assessment never writes Compliant (`pre_assessment_service.py` docstring); Discovery has no rating | Consistent; keep it as a rule for every stage. |
| I11 | Step 16 is the existing-control inventory before rating current risk (HB p.16) | `risk_rating.py` never sets current | Consistent (the example in the brief was checked). |
| I12 | The evidence period is part of the scope (HB p.5) | Discovery uses a fixed reference date (`REF`) and has no scope evidence period | S1 + S8. |

---

## 7. Open questions (human decision needed)

1. **Q1, auto-N/A (D3):** keep it, or have the S7 workbook start every requirement as `not_assessed` with applicability "pending" until a human decides? The handbook (p.21) and the plan (p.13) are against auto-N/A.
2. **Q2, case state:** persist the case server-side (reuse `Engagement` / `EngagementExecution`) so each stage's approval and save point survive? Or keep browser checkpoints until a later stage?
3. **Q3, two flows:**
   - (a) merge Flow B (objective-only pre-assessment and case drafts) into the handbook-ordered flow;
   - (b) keep Flow B as a separate "objective-only quick draft";
   - (c) hide it during the migration.
4. **Q4, launch chain:** may the A1–A16 activities be re-ordered or fed with new inputs (A5/A6/A7/A8/A11/A12/A16)? Plan p.18 says do not renumber or edit the original prompts. D2 put the launch branch out of scope.
5. **Q5, criteria source:** may code-default assumptions stay as editable defaults, or must every threshold come from an approved organizational criterion (step 12 / 35)? Who approves them for the dummy?
6. **Q6, methodology approval:** record the ISO 5×5 choice (user, 2026-12-03) as the approved methodology, with an appetite and an acceptance authority? Which values for the dummy?
7. **Q7, authorization (step 2):** which record holds the mandate: `ValidationFlow`, the Engagement approval, or a new minimal record? Must it block file reading and tests, or only saving?
8. **Q8, interviews (step 23):** there is no native model. Store supplied notes as `Evidence` (with a type label) or `Comment`, or defer step 23?
9. **Q9, "Insufficient evidence" and test records (steps 25–27):** the native `RequirementAssessment.result` has no "insufficient evidence" value, and there is no test or design/operating record. Map these to `not_assessed` + observation + label, or approve a minimal extension (additive migration)?
10. **Q10, document bodies (steps 34–37):** where does the full policy, standard or procedure text live? Options: a versioned file in `EvidenceRevision`, a field on `Policy`, or a new model.
11. **Q11, dummy enrichment (§5):** approve the record list, extending `seed_dummy_nawras` / `delete_dummy_nawras` (live DB write, after a dump), and the answer-key section.
12. **Q12, fixed caps (C3):** remove them when A4–A16 move to data-driven inputs?
13. **Q13, Discovery's current place:** until S8, keep Step 2 visible as a labelled "preview", or hide it?
14. **Q14, finding severity (step 31):** which approved severity criteria (HB p.29 gives only a sample)?
15. **Q15, approvers in the dummy:** team leads are names only, with no platform accounts. Does the logged-in user approve "as" a role, or should test accounts be created?
16. **Q16, stage size:** run S1–S13 one stage at a time, with STOP and review after each (as in the earlier work packages), or group S3–S6?
