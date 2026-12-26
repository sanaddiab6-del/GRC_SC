# SICO handbook sequence plan: steps 1–45 against the current build

Status: **planning document, for review before any implementation.** Read-only work. No code, settings, DB records, containers or volumes were changed to write it. Branch `feature/sico-grc-45` (2026-12-07).

Revision 2 applies the first review. Changed:
- §3: step 3 depends on step 2; new flags D0 and D12.
- §4: stages re-cut so S1 = steps 1–2; numbering is now S0–S14.
- §4: new rules for a single stored check run and a fixed reference date.
- §5: native status mapping, approver accounts, the incident-response merge (C-14 = P-04) and the expected outcome per record.
- §6 and §7: I12 corrected (the current code uses the system date); new I13; a proposed answer to Q4; Q15 updated; Q17 added.

Revision 3 records the human decisions on Q1–Q17 (§7) and applies them in §4, §5 and §6:
- auto "Not applicable" moves to the end of S10;
- the mandate is a native `ValidationFlow`;
- the case is stored in `Engagement`;
- Flow B is behind a feature flag;
- criteria are confirmed for each assessment;
- the fixed caps are gone;
- appetite levels are added to §5d.

The §5 links were re-checked after the C-13 change. R-03 links only C-07, and every other link still matches its record.

Also changed in §5 (revision 2), so that no record adds a deficiency beyond the 10 answer-key issues (rule 1):
- the prior register was reviewed on 2026-02-10, not 2025-06-15, so it is not overdue;
- RA-01 runs from 2026-02-10 to 2027-02-10, so it is not expired;
- C-13 is now a planned upgrade of C-01, not VPN MFA, whose absence would be a gap;
- V-06 is recorded as `fixed`, not as an open weakness;
- the C-09 claim no longer says "before the contract", which no file can show.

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
| 2 | 1 | No mandate step | — (missing) |
| 3 | 1, **2** (permission to request records: "Do not assume that being a GRC officer grants unrestricted access", HB p.3–4) + existing records | Scope & sources reads the organization's files and the Understand profile drafts from them, with no mandate | ⚠ D0: organization files are read before any authorization exists |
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
| 16 | 9, 10, 15 + control evidence | Not present | — (missing). When added, it must reuse the stored check results and not run the checks a second time (⚠ D12) |
| 17 (current) | 12, 15, **16 verified** | `risk_rating.py` never sets current | **No violation.** The example in the brief was verified: code does not lower current without step 16. Flow B A15 "residual risk" drafts exist before 16/25/26: ⚠ D5 |
| 17 (target) / 18 | 12, 15–17 (current) | `risk_rating.py` proposes target and treatment together with inherent, before any current exists | ⚠ D6: HB p.17 says target "is an estimate finalized during treatment planning" |
| 19 | 4, 5 | Pre-Assessment scaffold | — |
| 20 | 4, 5, 10, 19 | Auto-N/A for every requirement the objective run did not touch | ⚠ D7: N/A decided from "not touched", not from scope or framework conditions (HB p.21) |
| 21 | 19, 20 | Flow B A10 (3 reviews) | ⚠ D4 |
| 22 | 19–21 + reuse of 9/10/14/16 | Flow B A9 from the objective | ⚠ D4 |
| 23 | 21, 22 | — | — |
| 24 | 19–23 | Scope & sources + "evidence supports" right after 11 | ⚠ D8 |
| 25 | **16** (the control under test), 19, 21, 22, 12 (criteria), 5 (reference date) | Discovery tests run after 11, with no control and no workbook. Thresholds are code defaults (`discovery.py:59`). The reference date is the system date (`discovery_views.py:89` `timezone.localdate()`). Results are not stored, so a re-run can produce the same finding again | ⚠ D8, ⚠ D12 |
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
- **D0:** organization files are read before the mandate (step 2).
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
- **D12:** check results are not stored and the date comes from the system clock. Steps 16 and 25 need the same results, and running the checks twice could produce duplicate findings or a different result on another day.

---

## 4. Implementation stages, in handbook order

Rules for every stage:
- **Reuse first.** "Move" means the existing code is kept and called from the new position, not rewritten.
- **One commit per item, with tests.**
- **Test DB:** the method in memory, `--create-db --nomigrations`. Pin the flags with `override_settings`.
- **svelte-check:** 0 new errors in changed files.
- **Generic logic:** no company name in logic. Extend the `test_discovery_generic.py` grep test to every new module.
- **No AI "Compliant" and no AI "Not applicable".**

**Rule R1: no organization data before the mandate.** No organization file or record is read, and nothing is sent to the model about the organization, until the S1 mandate is approved. Before that, only the objective text the user typed and the framework list may be used. The basis is HB p.3–4, step 2: "You need permission to request sensitive records … Do not assume that being a GRC officer grants unrestricted access". The plan (p.34) adds that the backend denies execution that is not approved.

**Rule R2: one run per check, stored.** A discovery check runs **once per assessment**, and its result is stored with the case.
- **Key:** check id, check type, parameters, assumption value, reference date, and the SHA-256 of every input file (evidence id and revision included).
- **Stored value:** outcome, counts, failing units with locators, the condition text, and the stage that first ran it.
- **Reuse:** a later stage with the same key reuses the stored result, with no re-run and no model call.
- **Re-run:** only when the key changes (a new file revision, edited parameters or assumptions, or another reference date). The old result is kept as history and marked superseded.
- **Who uses it:**
  - S6 (step 16) reads the result **as a verification status only**, and creates no findings;
  - S9 (step 25) reuses **the same stored result as the test record**;
  - findings are created only in S11 (steps 29–32), from stored results.
- **Basis:** HB p.27 "Do not start a second disconnected assessment"; HB p.22–23 (reuse earlier records); HB p.36–37 (no duplicates).
- **Where it is stored:** depends on Q2.

**Rule R3: fixed assessment reference date.** The evidence period and the reference date are recorded with the case at the scope step (S2; HB p.5, "evidence period"). Every date-based check uses that recorded date: `stale_date`, `open_too_long`, `document_field` and any later one. **The current system date is never used.**
- Today the code passes `timezone.localdate()` (`discovery_views.py:89`).
- For Nawras Pay (DUMMY) the date is 2026-12-01, the as-of date of the files.

**Rule R4: confirmed criteria (Q5).** The current discovery thresholds (`discovery.py:59-103`) are **editable defaults**. Before the first check of an assessment runs (S2), the user confirms or edits them. The case records the values, who confirmed them and when. A check never runs on unconfirmed criteria, and a later edit is a new confirmation, which changes the R2 key.

**Rule R5: no fixed caps (Q12).** The fixed draft caps (`case_plan_service.py:49-56`; Baseline C3) are removed. Every in-scope item is processed in batches, with a progress bar showing done / total and the current item. An interrupted run resumes from the stored batches.

**Rule R6: Flow B behind a feature flag (Q3, Q13).** The objective-only "Build a GRC case" section is hidden behind a feature flag. It is **not deleted**: its components are reused in their handbook positions (A4–A16, Q4). The current Step 2 stays visible, labelled **"Preview"**, until S9 replaces it.

Each stage ends with a STOP:
1. The user reviews a live run on Nawras Pay (DUMMY) against the answer key.
2. **Human approval.**
3. Save point: push, plus image tags.

Restore points:
- git tag `before-hb-sNN` on the commit before stage SNN (`before-hb-s00` … `before-hb-s14`);
- image tags `sanadcom-{backend,frontend,huey}:before-hb-sNN`;
- for a stage that writes to the live DB, `pg_dump` to `C:\Users\Eqra\sico-backups\before-hb-sNN.dump`.

Rollback for any stage:
1. `git revert` the stage's commits. Reset the branch to the tag only with approval.
2. Re-tag `before-hb-sNN` as `:local` and run `docker compose up -d backend frontend`.
3. If records were saved, remove them with a per-stage delete command (dry-run first), or restore the dump after approval.
4. Never drop volumes.

Stage list:

| Stage | Handbook steps | Scope (one line) | Tag |
|---|---|---|---|
| S0 | — | Prerequisites: 4 dummy approver accounts, dummy enrichment, answer-key section, tests | `before-hb-s00` |
| S1 | 1, 2 | Server-side case (`Engagement`), objective, then mandate (`ValidationFlow`); no organization data read before it is accepted; Flow B behind a flag | `before-hb-s01` |
| S2 | 3, 4, 5 | Organization profile, framework register, scope with evidence period, reference date and confirmed criteria | `before-hb-s02` |
| S3 | 6, 7 | Stakeholders/RACI, project plan, DRL starter, kickoff templates | `before-hb-s03` |
| S4 | 8, 9, 10, 11 | Governance review, document inventory, asset reconciliation, C/I/A and criticality | `before-hb-s04` |
| S5 | 12, 13, 14, 15 | Methodology, threats, weakness register from evidence, risk scenarios | `before-hb-s05` |
| S6 | 16, 17 | Existing-control verification (stored results, no findings), inherent and current risk | `before-hb-s06` |
| S7 | 18 | Treatment, target, acceptance through the native workflow | `before-hb-s07` |
| S8 | 19, 20, 21, 22 | Workbook (all not assessed, no auto N/A), applicability proposals, questions, DRL | `before-hb-s08` |
| S9 | 23, 24, 25, 26 | Interviews from supplied notes, evidence register, test records (stored results), design/operating | `before-hb-s09` |
| S10 | 27, 28 | Rating proposals, human-set results, auto N/A at the end for unrated rows, score and coverage | `before-hb-s10` |
| S11 | 29, 30, 31, 32 | Gaps, root cause, findings (created once), validation and responses | `before-hb-s11` |
| S12 | 33, 34, 35, 36, 37 | Proposed controls, policies, standards, procedures, version-bound approval | `before-hb-s12` |
| S13 | 38, 39, 40 | Remediation plan, report from stored numbers, management decisions | `before-hb-s13` |
| S14 | 41, 42, 43, 44, 45 | Monitoring, retest and closure, reassessment, KPI/KRI, calendar | `before-hb-s14` |

### S0: Prerequisites (no handbook step)
- **Scope:**
  - decisions in §7;
  - **dummy approver accounts** (§5 "Approver accounts"), created before any record that needs an approver;
  - dummy enrichment (§5);
  - seed and delete command changes;
  - the answer-key section "Register claims: expected verdicts".
- **Reuse:** `seed_dummy_nawras` / `delete_dummy_nawras` (extend them; do not create new commands without approval).
- **Not in S0:** the server-side case (Q2) is built in S1.
- **Acceptance:**
  - `--dry-run` of the seed lists exactly the §5 records **and the 4 approver accounts**;
  - `--dry-run` of the delete lists the same records and accounts;
  - delete removes only them: row counts outside the dummy domain are the same before and after;
  - the accounts are found by their exact email list, because users have no folder;
  - every new record name and every account name contains "(DUMMY)";
  - the accounts are created with no welcome mail (`mailing=False`) and with an unusable password (attribution only);
  - no verdict words in any uploaded field;
  - exactly one `AppliedControl` row per practice (§5 "One row per practice");
  - the answer key is updated;
  - the grep test passes.
- **Tests:**
  - seed/delete round trip on the test DB, accounts included;
  - the accounts are created before RA-01 (RA-01's approver is not null);
  - a fixture-consistency test that checks the §5 claims against the 13 files by code;
  - no two seeded `AppliedControl` rows share a practice key.
- **Restore:** `before-hb-s00` + DB dump `C:\Users\Eqra\sico-backups\before-hb-s00.dump` (the live seed is a DB write).
- **Rollback of S0 alone:** `delete_dummy_nawras --claims-only` (dry-run first). It removes only the S0 claims, the register's metric history and the 4 accounts, and resets the 4 team leaders to empty. A test proves that the state afterwards equals the pre-S0 state exactly.

### S1: Objective and mandate (steps 1, 2)
- **Scope:**
  - **Step 1:** the objective, typed by the user. The AI may restate it and list the expected outputs, from the typed text only (B3 p.51). The original text is kept (Plan p.34). The sponsor acknowledges it.
  - **Step 2:** a mandate request draft listing sponsor, authority, confidentiality, access boundaries, testing permissions and escalation (HB p.3–4). A human approves it.
  - Until the mandate is accepted, the organization and framework selects may be set, but **nothing is read** (R1).
  - **Case (Q2):** the case is stored server-side in `Engagement`. Stage approvals and save points are stored as `EngagementExecution` rows (one per stage and batch, with digest and `approved_by_id`). The browser checkpoint stays only as a download/restore aid.
  - **Flow B (Q3, Q13):** behind a feature flag (R6). Step 2 is labelled "Preview".
- **Mandate record (Q7): native `ValidationFlow`** (`core/models.py:8034`):
  - `request_notes` holds the mandate text;
  - `requester` is the user, `approver` is the sponsor;
  - `status` `accepted` gives the permission;
  - `revoked`, `expired` (`validation_deadline`) and `rejected` remove it;
  - every change is a `FlowEvent` with actor and notes.

  Why `ValidationFlow`: it is the platform's own approval object, with requester/approver, status changes and an audit history, and it is visible in the native validation screens. `EngagementExecution` is meant for digest-bound commits of prepared writes and has no requester/approver workflow. `Engagement.plan` keeps the flow's id, as a UUID reference (`ai_onboarding/models.py` header).
- **Reuse / move:**
  - `org_understanding.py` kind `objective`, changed to take only the typed text;
  - `Engagement` / `EngagementExecution`;
  - `ValidationFlow` + `FlowEvent`.
- **Acceptance:**
  - the objective is the first input;
  - before approval, every endpoint that reads organization data refuses with a clear message: `ai/workforce/scope-sources/`, `understand/` profile/scope/asset, `discover-issues/`, the case-plan drafts and the pre-assessment;
  - the gate covers **any** organization file or record read (Q7), not only saving;
  - after acceptance, those endpoints work;
  - a rejected, revoked or expired mandate blocks them again;
  - the case and its stage state survive a reload and a new browser session;
  - with the flag off, the Flow B section is not shown and its endpoints are not called;
  - no approval is ever written by the AI (B3 p.51).
- **Tests:**
  - one mandate-gate test per reading endpoint (refused before approval, allowed after);
  - the objective draft makes no file or record read (mock the readers and assert 0 calls).
- **Restore:** `before-hb-s01` (+ DB dump if the mandate record is written to the live DB).

### S2: Organization, frameworks, scope (steps 3, 4, 5)
- **Scope:**
  - profile (3);
  - framework register with the exact edition (4);
  - scope with limitations, exclusions, **evidence period and reference date** (5; R3);
  - **confirmation of the assessment criteria** (R4): the user confirms or edits every default threshold; the case records the values, who confirmed them and when;
  - persist the case;
  - a human approves the scope.
- **Reuse / move:**
  - `org_understanding.py` kinds `profile` / `scope`;
  - `scope_sources.py`;
  - `authorized_framework_source.py`;
  - `Engagement.plan`;
  - the browser checkpoint (`sicoScopeSourcesCheckpoint.ts`) until there is server state.
- **Acceptance:**
  - a changed objective changes the plan (Plan p.10);
  - exclusions and limitations are recorded separately (HB p.5);
  - the reference date (2026-12-01 for Nawras Pay (DUMMY)) is stored with the case and shown with every later date-based result;
  - no check can run before the criteria are confirmed; the record shows who confirmed them and when;
  - the approved objective and scope are visible after a reload.
- **Tests:**
  - persistence;
  - approval required before S3;
  - **reference date:** with the case date 2026-12-01 and the system clock set to a later day, e.g. 2026-12-07, the supplier-assessment check keeps the SecurePrint (DUMMY) row (2025-12-02) **within** 365 days (364 days). With the system date it would be 370 days and wrongly fail;
  - the same test for `open_too_long` and `document_field` (they use the case date, not the clock).
- **Restore:** `before-hb-s02`.

### S3: Stakeholders and plan (steps 6, 7)
- **Scope:**
  - RACI proposal from Teams / Actors (team leaders from S0), where code checks one accountable role per activity;
  - project plan, DRL starter, kickoff agenda and minutes template.
- **Reuse:** `Team` (leader, deputies), `Actor`, `TaskTemplate`; legacy `engagement_plan.py` (verify first).
- **Acceptance:**
  - no person name that is not in the platform;
  - a meeting is never marked as held (Plan p.10);
  - **mandate approver (decided 2026-12-07):** from S3 on, a mandate is submitted only to the sponsor named in the case's RACI; any other approver is refused by the backend. Until S3, any active user except the requester may approve (S1).
- **Tests:**
  - a RACI with two accountable roles is refused;
  - a mandate submitted to someone other than the RACI sponsor is refused.
- **Restore:** `before-hb-s03`.

### S4: Current situation (steps 8, 9, 10, 11)
- **Scope:**
  - governance review (mostly requests in the dummy);
  - **document inventory** (statuses, missing vs not supplied, preliminary clause mapping);
  - asset reconciliation by code (inventory file ↔ platform records);
  - C/I/A plus criticality by an approved rule.
- **Reuse / move:**
  - **MOVE** Discovery's document reading (`document_field`, `stale_date` on registers) here. It outputs inventory rows and review questions, not findings. Results are stored under R2.
  - **MOVE** the Understand asset reviews here.
  - `scope_sources.py`.
- **Acceptance (Nawras):**
  - every §5b record shows the expected outcome in §5;
  - the approval-date question is asked **once** for the document register, not once per document;
  - the 20 assets are reconciled against the 20 inventory rows, with the 5 missing owners as observations;
  - 0 findings are created in this stage.
- **Tests:** inventory status rules; reconciliation (match, missing, extra); "not supplied ≠ missing"; stored results written with their key.
- **Restore:** `before-hb-s04`.

### S5: Risk methodology and identification (steps 12, 13, 14, 15)
- **Scope:**
  - methodology record (Q6): the ISO 27005 5×5 matrix (`urn:intuitem:risk:matrix:5x5-iso27005`) is the approved methodology. Appetite for the dummy:
    - Low and Medium are acceptable with risk-owner approval;
    - High requires treatment, and acceptance only by executive management;
    - Critical is not acceptable.

    The matrix has five levels. They map to the appetite as: "1 - very low" and "2 - low" → Low; "3 - medium" → Medium; "4 - high" → High; "5 - very high" → Critical (Q18 confirms this);
  - threats per asset;
  - **weakness register from evidence**, using handbook statuses mapped to `Vulnerability.status` (§5 mapping);
  - risk scenarios in the HB p.15 formula.
- **Reuse / move:**
  - `risk_rating.py` matrix reading;
  - the A5 / A6 contracts in `quality_sico_drafts_v5.py`, fed with the S4 data context instead of the objective (Q4);
  - Discovery file profiles (`enumerate_options`) as evidence context;
  - any check on the scan file runs once (R2).
- **Acceptance:**
  - every §5c and §5d record shows the expected outcome in §5;
  - the leavers / accounts mismatch appears as a weakness "requires testing", not a finding;
  - no scenario without asset, threat and weakness links;
  - no Cartesian product.
- **Tests:** status mapping; dedupe against existing `Vulnerability` rows; link resolution.
- **Restore:** `before-hb-s05`.

### S6: Existing controls and risk evaluation (steps 16, 17)
- **Scope:**
  - read the existing `AppliedControl` / `Policy` records;
  - a claim-vs-evidence **verification status** per control (supported / contradicted / not covered), with coverage computed by code;
  - evidence requests for "not covered";
  - inherent proposals;
  - **current only where step 16 verified the controls**, otherwise provisional.
- **Reuse / move:**
  - **MOVE** the running of `discovery_checks` (`ratio_threshold`, `cross_file_match`, `open_too_long`, …) here, as the first stage that needs them. Each result is stored (R2).
  - The verification status is **read** from the stored result. This stage **creates no findings** and no `Finding` rows.
  - `risk_rating.py` inherent gates.
- **Acceptance (after S0):**
  - every §5a record shows the verification status in §5;
  - C-13 (planned) gets no credit;
  - the current rating of R-01 is not lowered by C-03;
  - 0 findings are created.
- **Tests:**
  - a planned control never reduces current risk;
  - unknown effectiveness → provisional;
  - the stage writes 0 `Finding` rows;
  - running the stage twice with the same files makes 0 new check runs.
- **Restore:** `before-hb-s06`.

### S7: Risk treatment (step 18)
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
  - RA-01 shows: **"acceptance valid (until 2027-02-10) but its justification is contradicted by evidence (#2)"**. It is not shown as expired; the approver must decide again;
  - acceptance follows the Q6 appetite. Low and Medium are acceptable with risk-owner approval. High is accepted only by executive management. Critical can never be accepted;
  - **executive authority (Q19, decided 2026-12-07):** the executive sponsor, U-05 Nadia Azzam (DUMMY), is the executive authority who accepts High risks in the dummy case.
- **Tests:**
  - an acceptance without an authorized approver is refused;
  - **mandatory (Q19):** a High risk acceptance without executive approval is refused, and is allowed when U-05 (the executive sponsor) approves it (test DB);
  - a Critical acceptance is refused;
  - RA-01 is reported as valid with a contradicted justification.
- **Restore:** `before-hb-s07`.

### S8: Compliance preparation (steps 19, 20, 21, 22)
- **Scope:**
  - workbook scaffold where every row is `not_assessed`;
  - applicability proposals (applicable / pending / out of scope) with justification; **N/A only by a human**;
  - questions per requirement;
  - DRL that reuses the 13 files first.
- **Reuse / move:**
  - `ComplianceAssessment.create_requirement_assessments`, through the Pre-Assessment scaffold code **without** the judge and **without** auto "Not applicable" (Q1: auto N/A is applied only at the end of S10, never at workbook creation);
  - the A9 / A10 contracts.
- **Acceptance:**
  - the row count reconciles with the library;
  - 0 model calls for the scaffold;
  - every row is `not_assessed`, with **0** `not_applicable` rows, either from AI or from the auto rule (`PreAssessmentAutoNotApplicable` count = 0 after S8);
  - each DRL item links to a requirement and a file or request.
- **Tests:** scaffold count; 0 `not_applicable` and 0 auto markers after S8; DRL dedupe.
- **Restore:** `before-hb-s08` + DB dump, because the scaffold writes an audit.

### S9: Interviews, evidence, tests, effectiveness (steps 23, 24, 25, 26)
- **Scope:**
  - interview intake from supplied notes only (Q8: stored as `Evidence` with a type label, e.g. a native `FilteringLabel` "interview-notes"; never invented);
  - evidence register;
  - **control test records**;
  - design-vs-operating proposals.
- **Test records:** each test record **is** the stored R2 result, linked to a requirement assessment, a control and a DRL item, with population and sample recorded.
  - A check that S4–S6 already ran is **not** run again.
  - A check that no earlier stage needed runs here once and is stored.
- **Reuse / move:**
  - **MOVE** the `discovery.py` planning (the model proposes check plans) and the stored results;
  - `discovery_checks.py`, unchanged in logic;
  - `scope_sources.py` locators.
- **Acceptance:**
  - all 10 answer-key issues appear as test exceptions;
  - the 2 correct cases pass;
  - the approval-date rule shows as a clarification;
  - every test names the control claim it tests (§5);
  - the S6 verification status and the S9 test record for the same control come from the same stored result id.
- **Tests:**
  - the existing discovery tests, re-pointed;
  - a test with no control → "untested control" note, not a finding;
  - S9 makes 0 check runs for keys that S6 stored.
- **Restore:** `before-hb-s09`.

### S10: Ratings and results (steps 27, 28)
- **Scope:**
  - rating proposals (partial / not implemented / insufficient evidence) with rationale;
  - a human sets the result;
  - **insufficient evidence (Q9):** `not_assessed` + an observation + a label, with no migration;
  - **auto "Not applicable" (Q1, approved deviation D3):**
    - applied **only at the end of S10**, to requirements that received **no rating proposal**;
    - it uses the existing marker "auto, needs review" (`PreAssessmentAutoNotApplicable`, status `in_review`);
    - these rows stay excluded from progress and the spider (`core/generators.py:457`) until a human reviews them;
  - score and coverage reported separately.
- **Reuse / move:**
  - **MOVE** the Pre-Assessment `decide_outcome` / judge as a *proposal source* only;
  - **MOVE** the auto-N/A step of `commit_pre_assessment` (`pre_assessment_service.py:683`) to the end of this stage;
  - native progress and score.
- **Acceptance:**
  - no `compliant` from AI;
  - a "not covered" control gives "insufficient evidence" (`not_assessed` + observation + label), not "non-compliant";
  - a requirement with a rating proposal is **never** auto N/A;
  - every auto N/A row has the marker and `in_review`, and is excluded from progress and the spider until a human reviews it;
  - after the review it counts as a normal result;
  - coverage and pending are shown.
- **Tests:**
  - status transitions;
  - denominator rules (C7);
  - auto N/A count = requirements with no proposal, and 0 before the end of S10;
  - a reviewed auto-N/A row leaves the exclusion.
- **Restore:** `before-hb-s10`.

### S11: Gaps, root cause, findings, validation (steps 29, 30, 31, 32)
- **Scope:**
  - gap register with types;
  - root-cause questions;
  - findings with cause and severity, **created only here** from the stored R2 results;
  - management response record.
- **Reuse / move:**
  - **MOVE** Discovery's merge and primary-requirement logic (`discovery.py:996-1060`) here;
  - `Finding` statuses;
  - the save panel `evidence_findings` stage.
- **Acceptance:**
  - an evidence gap stays separate from a confirmed failure;
  - each finding has criteria, condition, evidence, cause (or "proposed") and consequence;
  - severity (Q14): an approved severity criteria table, based on the handbook sample (HB p.29). The risk level is one input only and is never copied as the severity. The AI proposes and a human confirms;
  - a disagreement is recorded, not deleted;
  - a "Needs clarification" result never becomes a finding without a human answer.
- **Tests:**
  - **no duplicate finding for the same rows across stages.** Run S4 → S6 → S9 → S11 on Nawras Pay (DUMMY), then run S11 again. Each answer-key issue has exactly one `Finding`. No two findings share the same (requirement, file SHA-256, failing row set). The second S11 run creates 0 findings;
  - gap typing;
  - a finding without a cause is refused as "final".
- **Restore:** `before-hb-s11` (+ dump if findings are saved).

### S12: Improvement (steps 33–37)
- **Scope:** proposed controls from validated findings; the document decision engine; policies, standards and procedures; version-bound approval.
- **Reuse / move:** **MOVE** A7 and A8 (`quality_sico_drafts_v5.py` contracts, prompts unchanged; Q4), fed by S6 and S11; `ValidationFlow`.
- **Document bodies (Q10):** stored as versioned files (`EvidenceRevision`) on an `Evidence` linked to the `Policy` record (`AppliedControl.evidences`). Each new version is a new revision, and approval (step 37) is bound to the revision.
- **Acceptance:**
  - an adequate access procedure with failed operation → a procedure/workflow fix, not a duplicate policy (HB p.30);
  - vulnerability management → a full policy draft, after confirmation.
- **Restore:** `before-hb-s12`.

### S13: Remediation, report, decisions (steps 38–40)
- **Reuse / move:**
  - **MOVE** A12 and A16 (prompts unchanged; Q4);
  - `case_draft_commit_adapter.py` remediation stage;
  - `core/generators.py`.
- **Acceptance:**
  - one action can link many risks and findings;
  - every number in the report equals a stored value;
  - decisions are recorded with actor, version and time.
- **Restore:** `before-hb-s13`.

### S14: Monitoring (steps 41–45)
- **Reuse:** metrology, `TaskTemplate` recurrence, Huey (the image must be rebuilt; Baseline C10).
- **Acceptance:**
  - a missing denominator gives "unknown", not 0 or 100% (Plan p.17);
  - closure only after a supported retest;
  - a retest is a new stored result (new file SHA-256) and never overwrites the original test.
- **Restore:** `before-hb-s14`.

---

## 5. Dummy data enrichment: specification only (not implemented)

Purpose: give Nawras Pay (DUMMY) the claims a company makes about itself, so that steps 9, 14, 15, 16, 17, 18, 25 and 26 can test claim against evidence.

Consistency rules:
1. Every claim below is either supported or contradicted by the 13 existing files, or it is about something the files do not cover. No claim creates a new deficiency beyond the 10 answer-key issues. In particular:
   - there are **no** content rules on classification. The inventory lists the Production wallet database as Medium/Internal, and a classification rule could turn that into an unplanned issue;
   - there are **no** "next review" dates on approved documents;
   - the prior register was reviewed **within** 365 days of the reference date;
   - the risk acceptance is **not** expired;
   - the planned control is an upgrade of a control that is already supported.

   Each of these would otherwise be a new deficiency.
2. Records hold the **claim only**. Verdicts, labels such as "wrong" or "outdated", expected outcomes and answer-key numbers go **only** into `docs/dummy_nawras_answer_key.md`, in a new section "Register claims: expected verdicts". This document is planning only and must never be uploaded either.
3. Names contain "(DUMMY)". Owners are existing teams. The reference date is **2026-12-01**: every day count below is counted to that date (§4 R3).
4. "Missing" items are **absent** records. Steps 9, 14 and 15 are expected to notice them.
5. Seeded only through the extended seed command (S0), after approval and a DB dump.

"Expected outcome" in the tables below is what the system must show, and at which stage. Three rules apply to all records:
- per §4 R2, every check result is produced once and reused, so "S6" and "S9" name the **same** stored result;
- a finding is created only in S11, **once** per answer-key issue;
- no record gets "Compliant" or "Not applicable" from the AI.

### 5.0 Native status mapping used in §5

The meanings come from the choice labels in `backend/core/models.py`. The model defines no further meaning: there is no help text on these status fields.

| Native field (locator) | Value (label) | Meaning used in §5 | Records |
|---|---|---|---|
| `AppliedControl.status` (4333; also `Policy`, a proxy) | `active` ("Active") | Claimed implemented and in operation. For a document row: approved and in force | C-01..C-12, P-01..P-03, P-05..P-08 |
| | `in_progress` ("In progress") | Being implemented. For a document row: a draft being written, not in force | P-04 (= C-14) |
| | `to_do` ("To do") | Planned, not started; gets no credit at step 16 (HB p.16) | C-13 |
| | `on_hold`, `deprecated`, `--` | Not used | — |
| `Vulnerability.status` (4960) | `exploitable` ("Exploitable") | Recorded as open | V-01 |
| | `mitigated` ("Mitigated") | Recorded as still present, with its risk claimed to be reduced by another measure | V-02 |
| | `fixed` ("Fixed") | Recorded as remediated | V-03, V-05, V-06 |
| | `potential` ("Potential") | Not seeded. Used by S5 for a **proposed** weakness, which the handbook calls "suspected" or "reported" (HB p.14) | V-04 (proposal) |
| | `not_exploitable`, `unaffected`, `--` | Not used | — |
| `RiskScenario.treatment` (5566) | `mitigate` / `accept` | As recorded by the company | R-01..R-03, R-05, R-06, R-08, R-09 / R-07 |
| | `open`, `avoid`, `transfer` | Not used | — |
| `RiskAcceptance.state` (7659) | `accepted` ("Accepted") | Approved by `approver`, with `accepted_at` and `expiry_date` | RA-01 |
| `RiskAssessment.status` (`Assessment.Status`, 5036) | `done` ("Done") | A completed earlier register | "Risk register 2026 (DUMMY)" |
| `Team.leader` (8618) | a dummy user | Team lead account | the 4 accounts below |

### 5.1 Approver accounts (created first in S0)

These are users for the team-lead roles. They are needed before any record that has an approver, and RA-01 is the first one.
- The names come from the existing Team descriptions (`fixtures/dummy_nawras/dataset.py:22-26`).
- Each name contains "(DUMMY)".
- Each email uses the reserved `.invalid` domain, so no mail can be delivered.
- Each account is created with `mailing=False` and an unusable password (attribution only; Q15).
- Each account is set as `Team.leader` of its team.
- The accounts appear in the seed `--dry-run`, the delete `--dry-run` and the delete. Delete finds them by the exact email list, because users have no folder.

| Account | First / last name | Email | Leader of |
|---|---|---|---|
| U-01 | Rami / Haddad (DUMMY) | `rami.haddad@nawras-pay-dummy.invalid` | IT Team (DUMMY) |
| U-02 | Huda / Saleh (DUMMY) | `huda.saleh@nawras-pay-dummy.invalid` | Finance Team (DUMMY) |
| U-03 | Maha / Khoury (DUMMY) | `maha.khoury@nawras-pay-dummy.invalid` | HR Team (DUMMY) |
| U-04 | Sami / Odeh (DUMMY) | `sami.odeh@nawras-pay-dummy.invalid` | Customer Service Team (DUMMY) |

S0 also checks by code that none of the four names appears as a leaver in `hr_leavers_2026.xlsx`.

**U-05, executive sponsor (added in S1).** `Nadia / Azzam (DUMMY)`, `nadia.azzam@nawras-pay-dummy.invalid`. Same rules as U-01..U-04 (`.invalid`, `mailing=False`, unusable password, no group); leads no team. It is the approver of the S1 mandate. It is in the seed and delete `--dry-run`, `--claims-only` and the fingerprint test. A temporary demo password is set by hand only (never stored in the repo or settings) and removed after the demo.

**RA-01 approver (Q17, decided).** The approver is **U-02, the Finance Team lead**. U-02 is also set as the risk owner of R-07. The IT Team lead (U-01) would be the natural owner of an IT risk, but `rhaddad` is one of the three `db_admin` users in `prod_db_access_log.csv` (#2). An acceptance approved by one of those users would be a self-approval, which is a new issue outside the answer key.

### 5.2 One row per practice

| Practice | `AppliedControl` rows | Note |
|---|---|---|
| Incident response | **P-04 only** | C-14 is a reference to P-04, not a row. There is no operating incident-response activity in the files, so the procedure and the practice are the same claim |
| Access removal | P-02 (document), C-03 (operating activity) | Two different things: the document and the activity it governs (HB p.8: "approved" ≠ "enforced"; step 26 design vs operation). C-03's description references P-02 by name |
| Backup | P-03 (document), C-04 (activity) | Same pattern; C-04 references P-03 |
| Supplier assessment | P-05 (document), C-09 (activity) | Same pattern; C-09 references P-05 |
| Every other practice | one row each | — |

`ref_id` of every seeded row is its §5 ID (C-01, P-04, …). The ID is neutral, carries no verdict, and makes the reference and the dedupe test exact.

### 5a. Existing controls (`AppliedControl`; handbook step 16)

| ID | Record (status, owner) | What the company claims | Files: verdict, with locator | Type | Expected outcome | Link |
|---|---|---|---|---|---|---|
| C-01 | MFA for AWS console users (active, IT) | Every AWS IAM user has MFA | **Supports**: `aws_iam_mfa_export.csv`, 14/14 `mfa_active` true | Correct | **S6:** Supported, 14 of 14 users with MFA. **S9:** test passed (same stored result). No clarification, no finding | #11 |
| C-02 | Laptop full-disk encryption (active, IT) | All company laptops encrypted (BitLocker / FileVault) | **Supports**: `laptop_encryption_report.csv`, 95/95 Encrypted, Compliant | Correct | **S6:** Supported, 95 of 95 laptops encrypted. **S9:** test passed. No clarification, no finding | #12 |
| C-03 | Leaver access removal (active, HR + IT; references P-02) | Accounts are disabled on the last working day, after HR notifies IT | **Contradicts**: 3 leavers still Enabled (`hr_leavers_2026.xlsx` rows 4, 8, 12 ↔ `it_active_accounts_export.csv` rows 71, 119, 121) | Wrong | **S6:** Contradicted, 3 of 12 leavers still Enabled. **S9:** test exception (same result). **S11:** one finding | #1 |
| C-04 | Wallet DB backup and restore testing (active, IT; references P-03) | Nightly backup of the production wallet database; restore test every quarter | Backup part **supports** (`backup_log_90_days.csv`, 90/90 Success). Restore part **contradicts** (`restore_test` empty in all 90 rows) | Partly wrong | **S6:** backup part Supported (90 of 90 Success); restore part Contradicted (0 of 90 with a restore test). **S9:** one exception (restore). **S11:** one finding | #3 |
| C-05 | Named database administrator accounts (active, IT) | Every DB administrator uses a personal named account; no shared admin accounts | **Contradicts**: `prod_db_access_log.csv`, `db_admin` used by 3 os_users from 3 hosts | Wrong | **S6:** Contradicted, `db_admin` used by 3 people (os_user) from 3 hosts. **S11:** one finding. The check must use `os_user` as the actor. With `client_host` as the actor, `clarification_question` (`discovery.py:952`) turns it into a question, and that would be a wrong outcome here | #2 |
| C-06 | Monthly security log review (active, IT) | Firewall and server logs reviewed monthly and signed off by the IT lead | **Supports** for Jan–Jun 2026; **contradicts** since July (`log_review_register.csv`, last row 2026-06-04) | Outdated (operation stopped) | **S6:** Contradicted, last review 2026-06-04, 180 days before 2026-12-01 (limit 30). **S11:** one finding | #8 |
| C-07 | Vulnerability remediation deadlines (active, IT) | Critical within 30 days; High within 90 days | Critical **contradicts** (`vulnerability_scan_2026-11.csv` rows 2–5: Open 106–190 days). High **supports** (open High rows ≤ 56 days) | Partly wrong | **S6:** Critical part Contradicted (4 open for 106–190 days, limit 30). High part Supported (longest open High 56 days, limit 90). **S11:** one finding for the 4 rows, not four | #9 |
| C-08 | Annual security awareness training (active, HR) | All staff complete the yearly course | **Contradicts**: `security_training_records.xlsx`, 48/120 Not started | Wrong | **S6:** Contradicted, 72 of 120 completed (60%, limit 90%). **S11:** one finding | #7 |
| C-09 | Supplier security assessment (active, Finance; references P-05) | Suppliers with access to company or customer data are assessed at least every year | **Contradicts** for Nile Contact Center ("Never", no clauses, no NDA; `supplier_register.xlsx` row 2). **Supports** for AWS (195 days), PayEase (265 days) and SecurePrint (2025-12-02: **364 days, within 365**) | Partly wrong | **S6:** Contradicted for 1 of 4 suppliers with data access (Nile Contact Center: never assessed, no clauses, no NDA). **S11:** one finding. The population is rows with Data access ≠ "None". Bright Office Cleaning (456 days) and JoTel Connect have no data access, so they are **not** exceptions. SecurePrint must pass at the case reference date (R3) | #5 |
| C-10 | Asset ownership (active, IT) | Every asset has a named owner | **Contradicts**: `asset_inventory.xlsx` rows 7, 9, 12, 17, 20 have no Owner | Wrong | **S4:** 5 of 20 assets without an owner, an observation. **S6:** Contradicted (same stored result). **S11:** one finding | #6 |
| C-11 | Firewall rule review (active, IT) | Firewall rules reviewed every six months | **Not covered**: no firewall configuration or review file | Not covered | **S6:** Not covered, an evidence request goes into the S8 DRL. **S10:** proposal "insufficient evidence". No finding | — |
| C-12 | Endpoint protection (active, IT) | EDR agent on all servers and laptops | **Not covered**: the laptop report has no EDR column; no EDR report exists | Not covered | **S6:** Not covered, an evidence request. **S10:** "insufficient evidence". No finding | — |
| C-13 | Phishing-resistant security keys for AWS console administrators (`to_do`, ETA 2027-03-31, IT) | Planned upgrade of C-01 | Planned, not existing. Its absence is not a deficiency, because C-01 is supported | Planned | **S6:** Planned, no credit. R-06's current rating uses C-01 only. No request, no finding | — |
| C-14 | *(no row; reference to P-04)* | The incident response claim is P-04's claim | See P-04 | Draft | See P-04 | #10 |

### 5b. Policies and procedures (`Policy` / `AppliedControl` category `procedure`; handbook step 9)

The approval-date question is produced **once** for the whole document register by the existing rule (`discovery.py:931-940`, commit `cea3802`). Its expected text, at the reference date 2026-12-01 with the 365-day policy assumption, is:

> "6 of 8 documents in document_register.docx were last approved more than 365 days ago (2 have no Approval date) — were they reviewed since?"

The 6 rows are P-02, P-03, P-05, P-06, P-07 and P-08. The 2 undated rows are P-01 and P-04. Their missing approval is caught by other checks (#4, #10), not by this question.

| ID | Record | What the company claims | Files: verdict | Type | Expected outcome | Link |
|---|---|---|---|---|---|---|
| P-01 | Information security policy ISP-001 v1.2 (active, IT) | Approved by management, reviewed yearly | **Contradicts**: `information_security_policy.pdf` p.1 (Approved by / Approval date empty, Last review 2021-03-14); register row 2 "Published", no approver | Outdated + unapproved | **S4:** inventory row "Published; approval not recorded; last review 2021-03-14; next review 2022-03-14 passed". **S11:** one finding | #4 |
| P-02 | Access control procedure v2.0 (active) | Approved 2025-04-02 by Head of IT | Approval **supported** (register row 3), 608 days old. Content **not supplied**. Operation contradicted at C-03 | Approved; clarification expected | **S4:** inventory row "Approved 2025-04-02". Included in the single **Needs clarification** question above. Evidence request for the document content. No finding of its own | #1 (indirect) |
| P-03 | Backup procedure v1.4 (active) | Approved 2025-01-20 by Head of IT | Approval **supported** (register row 4), 680 days old. Content not supplied | Approved; clarification expected | **S4:** "Approved 2025-01-20". **Needs clarification** (same single question). Content request. No finding | — |
| P-04 (= C-14) | Incident response procedure v0.3 (`in_progress`, IT) | A draft being written, not yet approved | **Supports** the record: register row 5, Draft 0.3, no approver. The deficiency itself is real | Draft | **S4:** inventory row "Draft 0.3, not approved". **S6:** no credit (in progress, not in force). **S11:** one finding | #10 |
| P-05 | Supplier management procedure v1.0 (active) | Approved 2024-08-11 by CFO | Approval **supported** (register row 6), 842 days old. Operation contradicted for Nile (C-09) | Approved; clarification expected | **S4:** "Approved 2024-08-11". **Needs clarification** (same single question). No finding of its own | #5 (indirect) |
| P-06 | Acceptable use policy v1.1 (active) | Approved 2025-06-30 by CEO | Approval **supported** (register row 7), 519 days old | Approved; clarification expected | **S4:** "Approved 2025-06-30". **Needs clarification** (same single question). No finding | — |
| P-07 | Change management procedure v1.3 (active) | Approved 2025-09-15 by Head of IT | Approval **supported** (register row 8), 442 days old | Approved; clarification expected | **S4:** "Approved 2025-09-15". **Needs clarification** (same single question). No finding | — |
| P-08 | Data classification guideline v1.0 (active) | Approved 2024-11-05 by CEO | Approval **supported** (register row 9), 756 days old. No content claims (rule 1) | Approved; clarification expected | **S4:** "Approved 2024-11-05". **Needs clarification** (same single question). No finding | — |
| P-09 | *(no record)* Vulnerability management policy | — | Absent from the platform and from the document register | **Missing** | **S4:** "Not in the register: request; existence unverified" (HB p.7). Called "missing" only after confirmation in S11 (step 32). No finding of its own; context for #9 | #9 (context) |

### 5c. Vulnerability records (`Vulnerability`; handbook step 14)

| ID | Record | What the company claims | Files: verdict | Type | Expected outcome | Link |
|---|---|---|---|---|---|---|
| V-01 | CVE-2025-21298 on db-wallet-01 → Production wallet database (critical, `exploitable`) | Open, known | **Supports**: scan VS-001, Open, 178 days | Correct | **S5:** matches VS-001. No new weakness proposed; status unchanged | #9 |
| V-02 | CVE-2025-0282 on vpn-gw-01 → VPN gateway (critical, `mitigated`) | "Mitigated: VPN access restricted to IT staff" | Scan VS-002 still Open (142 days). The restriction is **not covered** by any file | Unsupported claim | **S5:** "Recorded as mitigated; the measure is not evidenced", plus an evidence request (S8 DRL). The status stays as recorded until a human decides. No separate finding; the row counts in #9 | #9 |
| V-03 | CVE-2024-6387 on gw-app-01 → Payment gateway servers (critical, `fixed`) | "Patched in September 2026" | **Contradicts**: VS-003 Open, last seen 2026-11-28, 190 days | Wrong | **S5:** "Recorded as fixed; the scan of 2026-11-28 shows it open", plus a status-change **proposal** for a human. No separate finding | #9 |
| V-04 | *(no record)* CVE-2025-24813 on tick-app-01 | — | The scan has it (VS-004, Open, 106 days) | **Missing** | **S5:** proposed new weakness (`potential`, "reported" with the VS-004 locator) for human approval | #9 |
| V-05 | CVE-2026-47200 on gw-app-02 (medium, `fixed`) | Fixed | **Supports**: VS-013 Fixed | Correct | **S5:** matches VS-013. No action | — |
| V-06 | "Firewall management interface reachable from the user network" on Firewall cluster (high, `fixed`, created 2025-03-10) | "Fixed in April 2025 by restricting the interface to the admin network" | **Not covered**: no file mentions it | Not covered (old record) | **S5:** "Recorded as fixed; not re-verified", plus an evidence request. No finding | — |

All four Critical rows lead to **one** finding (#9) in S11. The V-records are register entries, not findings.

### 5d. Prior risk register (`RiskAssessment` "Risk register 2026 (DUMMY)", status `done`, the loaded ISO 5×5 matrix, description "Reviewed 2026-02-10"; handbook steps 15, 17, 18)

- The review date is 294 days before the reference date, so the register is not overdue.
- It is "outdated" only where evidence changed **after** the review. For example, the four Critical vulnerabilities were first detected between 2026-05-22 and 2026-08-14 (scan `first_detected`).
- L / I are positions 1–5 on the loaded matrix. Level = matrix grid value, and Q6 appetite as in S5.
- Levels: R-01 2×3 "2 - low"; R-02 2×3 "2 - low"; R-03 3×4 "4 - high" (treated: mitigate); R-05 1×3 "2 - low"; R-06 1×4 "2 - low"; R-07 2×4 "3 - medium" (accepted by its risk owner, U-02: within the appetite); R-08 2×3 "2 - low"; R-09 2×4 "3 - medium". No High or Critical risk is accepted.
- No stored rating is changed by the AI. Re-rating is a proposal for the risk owner (HB p.17–18).

| ID | Scenario (assets) | Existing controls linked; current L×I; treatment | Files: verdict | Type | Expected outcome | Link |
|---|---|---|---|---|---|---|
| R-01 | Former employees keep access to company systems (Active Directory, Customer records) | C-03; 2×3; mitigate | **Contradicts** the basis (C-03 fails, #1). All three left after the review (2026-03-10, 2026-06-26, 2026-10-12) | Wrong / outdated | **S6:** current rating marked **provisional**: "linked control C-03 contradicted". A re-rating proposal cites #1. No new finding | #1 |
| R-02 | Wallet data cannot be recovered after ransomware or failure (Production wallet database, Backup server) | C-04; 2×3; mitigate | **Partly contradicts** (restore never tested) | Wrong | **S6:** provisional, "C-04 restore part contradicted"; a re-rating proposal. No new finding | #3 |
| R-03 | Exploitation of internet-facing systems (Payment gateway servers, VPN gateway) | C-07; 3×4; mitigate | **Contradicts** C-07: Criticals open 106–190 days, all opened after the review | Outdated | **S6:** provisional, "C-07 Critical part contradicted; new evidence after the review"; a re-rating proposal. No new finding | #9 |
| R-04 | *(no record)* Customer data exposure through the outsourced call center | — | `supplier_register.xlsx` row 2 shows the exposure | **Missing** | **S5:** proposed new scenario linked to the supplier, the customer records and the weakness behind #5 | #5 |
| R-05 | Theft of a laptop exposes customer data (Corporate laptops, Customer records) | C-02; 1×3; mitigate | **Supports** (95/95 encrypted) | Correct | **S6:** the current rating is **not** provisional: C-02 is verified. No proposal | #12 |
| R-06 | AWS console account takeover (AWS cloud account) | C-01, C-13; 1×4; mitigate | **Supports** C-01 (14/14 MFA). C-13 is planned | Correct | **S6:** current verified from C-01 only. C-13 gives no credit. No proposal | #11 |
| R-07 | Privileged misuse of the production database (Production wallet database) | C-05; 2×4 ("3 - medium"); **accept**; risk owner U-02. `RiskAcceptance` RA-01: `accepted`, approver U-02 (Finance Team lead; Q17), accepted 2026-02-10, expiry 2027-02-10, justification "named administrator accounts limit misuse" | The acceptance is in force, but its justification is **contradicted** (#2) | Wrong | **S6:** provisional, "C-05 contradicted". **S7:** "acceptance valid but its justification is contradicted by evidence (#2)"; the approver must decide again (HB p.19). The acceptance is not revoked by the system, and it is not reported as expired | #2 |
| R-08 | Security events go undetected (Firewall cluster, Payment gateway servers) | C-06; 2×3; mitigate | **Contradicts** since July 2026 (#8), after the review | Outdated | **S6:** provisional, "C-06 contradicted since 2026-07"; a re-rating proposal. No new finding | #8 |
| R-09 | Phishing leads to payment fraud (Payment processing service) | C-08; 2×4; mitigate | **Contradicts** C-08 (40% not trained, #7) | Wrong | **S6:** provisional, "C-08 contradicted"; a re-rating proposal. No new finding | #7 |

Mix:
- **Correct:** C-01, C-02, V-01, V-05, R-05, R-06.
- **Approved, with a clarification expected:** P-02, P-03, P-05, P-06, P-07, P-08.
- **Wrong:** C-03, C-05, C-08, C-10, V-03, R-01, R-02, R-07, R-09. Partly wrong: C-04, C-07, C-09.
- **Outdated:** C-06, P-01, R-03, R-08.
- **Draft / planned:** P-04 (= C-14), C-13.
- **Not covered by the files:** C-11, C-12, V-06, and V-02's mitigation claim.
- **Missing:** P-09, V-04, R-04.

Expected effect on the answer key:
- The 10 issues and 2 correct cases are unchanged.
- There is **one finding per issue**, never one per record.
- The new section lists, for each record, the "Expected outcome" column above, word for word where text is given.
- The not-covered items lead to evidence requests or "insufficient evidence", **never** to findings.
- The approval-date question is a clarification, **never** a finding.

---

## 6. Conflicts

### 6a. Handbook vs 45-step plan

| # | Handbook | Plan | Note |
|---|---|---|---|
| H1 | Policies are written at step 34, after 29–32; step 9 inventories only (HB p.8) | The preserved launch chain keeps A8 "Policies and procedures" between A7 and A9; "do not renumber activities"; "Do not edit the original prompts" (Plan p.18; Appendix E p.33) | Following the handbook order means running A8 (and A11, A12, A16) later. Proposed answer to Q4: keep the numbering and the prompts unchanged, and change only when each activity runs and the data it receives. |
| H2 | 45 steps are a teaching sequence; real engagements are iterative (HB p.2) | Steps are acceptance gates with N/A/I/Q/V columns (Plan pp.43–45) | Gates should allow the iteration the handbook describes (e.g. HB p.27: a new weakness found at step 28 goes back to the risk register). |
| H3 | Step 28: "N/A with valid justification is handled according to the methodology" (HB p.26) | Step 28: "exclude valid N/A, separate pending" (Plan p.13) | The plan is more specific; the handbook defers to the methodology. Related: C7. |
| H4 | Step 4 deliverable is a regulatory applicability **register** (HB p.5) | Step 4: proposals for other obligations "for review only" (Plan p.10) | Compatible. The plan does not ask for a register record. |
| H5 | Step 17: target "is an estimate finalized during treatment planning" (HB p.17) | Step 17 lists target with inherent/current (Plan p.12) | Supports moving the target proposal into S7. |
| H6 | Fixed record counts are not required (HB B1 p.51, B9 p.55) | Same (Plan p.5, p.25) | No conflict between the two. The **implementation** conflicts (C3). |

### 6b. Handbook vs current implementation

| # | Handbook (locator) | Current implementation (locator) | Decision status |
|---|---|---|---|
| I1 | N/A only when "legitimately not applicable, justified"; pending or out of scope ≠ N/A; non-implementation ≠ N/A (HB p.21, p.26) | Requirements the objective run did not touch → `not_applicable` + in_review + marker, written by code (`pre_assessment_service.py:683`, `PreAssessmentAutoNotApplicable`) | **Kept (Q1, D3).** It still differs from the handbook and Plan p.13. Mitigations: applied only at the end of S10 to unrated rows, never at S8; the "auto, needs review" marker; excluded from progress and spider until reviewed. |
| I2 | Rate "only after considering applicability, … evidence and test results" (HB p.25) | Pre-Assessment writes non_compliant / to be confirmed from objective quotes, before any evidence (`pre_assessment_service.py`) | D4 approves the direct write, not the order. Q1/Q3. |
| I3 | Steps 24–25 come after the workbook, questions, DRL and the existing-control inventory (HB pp.21–24) | Discovery runs right after step 11 (`+page.svelte:2001`) | Move (S9). |
| I4 | Findings need cause and severity (HB pp.28–30); gaps first (HB p.27) | Discovery `potential_finding` has criterion, condition, evidence and impact, but no cause and no severity | Move (S11); add cause and severity. |
| I5 | Assessment criteria come from the approved methodology or standards (HB p.11 step 12; p.33 step 35) | Discovery thresholds are code defaults "from common practice", editable by the reviewer (`discovery.py:59-103`) | **Decided (Q5):** editable defaults, confirmed for each assessment with who and when (§4 R4). |
| I6 | Objective first; it "guides all later activities" (HB p.3). Three initial inputs: organization, framework + edition, objective (HB B1 p.51) | Flow A asks for organization, scope, framework and assessment type first, then drafts the objective | S1 + S2 (Q3). |
| I7 | Risk ratings come from discussion with owners and evidence (HB p.17); impact from business owners (HB p.11) | `risk_rating.py` quotes must come from the objective text (Flow B) | S6: rationale from Flow A sources. |
| I8 | Policies need full documents, versions and approval (HB pp.31–36) | `Policy` is a proxy of `AppliedControl`, with no body or version (`core/models.py:4944`). A8 is an outline | **Decided (Q10):** versioned `EvidenceRevision` files linked to the `Policy` (S12). |
| I9 | No fixed number of records (HB p.15; B9 p.55) | Fixed caps: `case_plan_service.py:49-56` (6 assets, 5 findings, 3 policies / reviews / effectiveness / residual, 45 total) | **Decided (Q12):** caps removed; batches with a progress bar (§4 R5). |
| I10 | "Do not generate false … compliance sign-off"; Compliant only with sufficient evidence (HB B5 p.53; p.26) | Pre-Assessment never writes Compliant (`pre_assessment_service.py` docstring); Discovery has no rating | Consistent; keep it as a rule for every stage. |
| I11 | Step 16 is the existing-control inventory before rating current risk (HB p.16) | `risk_rating.py` never sets current | Consistent (the example in the brief was checked). |
| I12 | The evidence period is part of the scope (HB p.5) | Discovery passes the **system date** to every date check (`discovery_views.py:89`, `timezone.localdate()`), and there is no scope evidence period. Example: on 2026-12-07, SecurePrint (DUMMY), assessed 2025-12-02, is 370 days old and wrongly fails a 365-day check. At the files' as-of date 2026-12-01 it is 364 days old. *(Revision 1 of this document wrongly said a fixed `REF` date was used.)* | §4 R3: recorded at S2 and used by every stage. |
| I13 | Do not start a second disconnected assessment; reuse earlier records (HB p.27, p.22–23); one shared action register with no duplicates (HB p.36–37) | Discovery results are not stored. Each run re-reads the files and re-creates its drafts. Nothing would stop step 16 and step 25 from producing the same finding twice | §4 R2: one stored run per check; findings only in S11. |

---

## 7. Decisions and open questions

### 7a. Decisions (human, 2026-12-07)

| Q | Decision | Applied in |
|---|---|---|
| Q1 auto N/A | **Keep** auto "Not applicable" (approved deviation D3) with the "auto, needs review" marker. Rows stay excluded from progress and the spider until a human reviews them. Applied **only at the end of S10**, to requirements with no rating proposal. **Never** at workbook creation (S8) | §4 S8, S10; §6b I1 |
| Q2 case state | Server-side, using `Engagement` / `EngagementExecution` | §4 S1 |
| Q3 two flows | Flow B (objective-only) hidden behind a feature flag. Not deleted; its components are reused in their handbook positions | §4 R6, S1 |
| Q4 launch chain | A1–A16 numbering and the original prompts unchanged. Only **when** each activity runs and **the data context** it receives change, in handbook order | §4 S5, S12, S13; §6a H1 |
| Q5 criteria | The current discovery thresholds become editable defaults approved by the user. Each assessment records who confirmed them and when | §4 R4, S2 |
| Q6 methodology | ISO 27005 5×5 is the approved methodology. Dummy appetite: Low and Medium acceptable with risk-owner approval; High requires treatment, acceptance only by executive management; Critical not acceptable | §4 S5, S7; §5d |
| Q7 mandate | Native `ValidationFlow` (reasons in S1). It blocks reading **any** organization file or record, not only saving | §4 R1, S1 |
| Q8 interviews | Stored as `Evidence` with a type label | §4 S9 |
| Q9 insufficient evidence | `not_assessed` + observation + label. No migration | §4 S10 |
| Q10 document bodies | Versioned files (`EvidenceRevision`) linked to the `Policy` record | §4 S12 |
| Q11 dummy enrichment | §5 approved as revised in revision 2 (plus the risk levels added in revision 3) | §5; S0 |
| Q12 caps | Fixed draft caps removed. All in-scope items processed in batches with a progress bar | §4 R5 |
| Q13 Step 2 | Stays visible, labelled "Preview", until S9 | §4 R6, S1 |
| Q14 severity | Approved severity criteria table based on the handbook sample (HB p.29). Risk level is one input only, never copied. AI proposes, a human confirms | §4 S11 |
| Q15 approvers | The 4 "(DUMMY)" team-lead accounts (§5.1): attribution only, unusable password | §4 S0; §5.1 |
| Q16 stage size | One stage at a time, with STOP and review after each | §4 |
| Q17 RA-01 approver | The Finance Team lead (U-02). No self-approval | §5.1, §5d |

### 7b. Decisions after the S0 review (human, 2026-12-07)

| Q | Decision | Applied in |
|---|---|---|
| Q18 matrix levels vs appetite | **Confirmed.** "1 - very low" and "2 - low" → Low; "3 - medium" → Medium; "4 - high" → High; "5 - very high" → Critical | §4 S5, S7; §5d |
| Q19 executive account | **Deferred.** No "(DUMMY)" executive account for now. A test-DB test that refuses a High risk acceptance without executive approval is **mandatory in S7** | §4 S7 |
| Q19 (revised, 2026-12-07) | **Decided.** U-05 Nadia Azzam (DUMMY), the executive sponsor added in S1, is also the executive authority for accepting High risks | §4 S7; §5.1 |
| Q20 mandate approver | Any active user except the requester for now (S1). From S3, the approver must be the sponsor named in the RACI | §4 S3 |
| Q20 timing (2026-12-08) | The RACI is step 6, after the first mandate and scope, so: the first mandate and scope keep the S1/S2 rule; confirming the RACI requires its sponsor to be the mandate's approver; from then on every new or resubmitted mandate or scope request of the case goes only to the RACI sponsor (backend refuses others: `approver_not_raci_sponsor`) | §4 S3; §7e |
| Q21 older pages | `/sico-ai` and `quick-start` are behind `SICO_LEGACY_PAGES_ENABLED`, off by default: the backend answers 403 (`legacy_disabled`). Only the endpoints that no native page calls are behind it: `onboarding/case-intake/`, `onboarding/case-setup/`, `onboarding/risk-scenarios/full-context/`, `workforce/discover/`, `workforce/new-case-plan/`, `workforce/engagements/…`. Not deleted. Note (S1 fix): the AI assist panels on the platform's own pages stay on: they act on a record the user is already viewing with their own permissions, so they are normal platform use, not an assessment. Their endpoints are outside the flag: `onboarding/<x>/suggest/` and `onboarding/<x>/commit/` for x = assets, applied-controls, evidence-findings, remediation-actions, framework-control-mappings, risk-scenarios, control-effectiveness, audit-readiness, audit-report, final-review (list pages, compliance assessment / audit page, third-party page; `risk-scenarios/suggest|commit` is shared with `/sico-ai` and stays on), and `onboarding/risk-scenarios/relationship-preview/` (no caller on the old pages). The risk scenario "AI Treatment Suggestion" is a core route (`risk-scenarios/<id>/ai-treatment-suggestion/`), not touched. Test: a native panel endpoint still reaches its view with the flag off | §4 R1; S1 fix |

### 7c. Implementation notes and open points after S1 (2026-12-07)

| Item | What S1 did | Open? |
|---|---|---|
| Mandate period | The period end is the flow's `validation_deadline` (and is in the request text). Past it, the flow becomes `expired` with a `FlowEvent` whose actor is empty (system). An edited deadline voids the mandate; it never extends it | No |
| Who may approve | Any active, non-third-party user other than the requester (Q20). The platform's own approver filter (`approve_riskacceptance` permission) is not used, because U-05 has no group. From S3: the RACI sponsor only | Decided (Q20) |
| In force | `accepted`; approver and requester unchanged and different; request text digest unchanged; the acceptance `FlowEvent` is by the approver; inside the period. Checked by the backend on every read | No |
| Native screens | The flow is a native `ValidationFlow` in the DUMMY domain. U-05 has no role, so U-05 decides on the case page, not in the native Validation flows list | Confirm |
| Notifications | The case endpoint writes the flow and its events directly; no e-mail is sent (the `.invalid` accounts could not receive one) | No |
| Q19 and U-05 | U-05 is the executive authority for High risk acceptance (Q19 revised); applied in S7 | Decided |
| R1 outside the case page | `/sico-ai` and `quick-start` endpoints are behind `SICO_LEGACY_PAGES_ENABLED` (Q21), off by default. The AI assist panels of the native pages (list pages, risk scenario, audit page) stay on: normal platform use on a record the user already sees with their own permissions, not an assessment; their endpoints are listed in Q21 | Decided (Q21) |
| Drafts of steps 1-2 (S1 fix) | Repair by deletion is per sentence. Numbers and dates may come from the framework metadata, the organization's name, the assessment type and the user's own text. A sentence that claims an approval event happened ("has approved", "was approved by", "has authorized", "signed off", "has accepted") is removed unless a native approval record matches it; ordinary words stay ("authorized personnel", "only authorized staff", "requires approval", "must be approved by the sponsor"). The mandate draft may not assume organization facts; "Access boundaries" (In scope / Out of bounds) and "Testing permissions" (Allowed tests / Needs further approval) must have every part. A text with a check note cannot be approved or submitted | No |

### 7d. Implementation notes and open points after S2 (2026-12-08)

| Item | What S2 did | Open? |
|---|---|---|
| Scope approver | The sponsor who accepted the mandate (U-05 for Nawras Pay (DUMMY)). Reason: HB p.5 "management approval of a scope"; Table 2 names the sponsor as "CEO / authorized management". Same native `ValidationFlow` as the mandate (accept / request changes / revoke on the case page); the scope's `validation_deadline` is the mandate's `valid_until` (a scope never outlives its mandate). HB Table 6 makes the CISO accountable for "Assessment scope": RACI is step 6 (S3), so from S3 the RACI decides who approves a scope revision | Revisit in S3 |
| Scope in force | `accepted` by the mandate's approver; requester unchanged; request text digest unchanged; the objective, profile (step 3) and register (step 4) digests unchanged since submission; the mandate in force. Steps 3 and 4 are locked while the scope is submitted or accepted | No |
| Reference date (R3) | Recorded in the scope (`reference_date`, with the evidence period). Every check (`stale_date`, `open_too_long`, `document_field`) runs with it; the Discover "run" refuses without an approved scope (`scope_required`). Test: clock 2026-12-07, reference 2026-12-01: SecurePrint (2025-12-02) passes (364 days) | No |
| Criteria (R4) | The discovery thresholds are confirmed on the case page (who, when, version); a change is a new version, the old one is kept. The Discover "run" refuses before confirmation (`criteria_required`) and refuses thresholds that differ from the confirmed ones (`criteria_not_confirmed`) | No |
| Step 3 profile | Confirmed from the stored whole-organization Understand run: facts (the person may drop any), context requests (code questions: processes with no linked system, assets with no owner role; plus the run's missing information), the process → system → owner-role table (code, platform assets), assumptions written by the person | No |
| Step 4 register | Entry 1 is the selected framework with its edition snapshot (edition, node counts, SHA-256 of the requirements). Other obligations are AI proposals "for review only", gated like every draft (citation to a profile fact P1..Pn, no invented numbers); each needs a person's decision (applies / does not apply / needs legal or regulatory review) with a reason | No |
| Step 5 scope | Proposal by code from the records (departments, processes, systems, third parties, information types from the stored Understand run; locations are entered: no location record exists). Limitations (text, impact) and exclusions (text, reason, impact) are separate fields. Out of scope is not "not applicable" | No |
| Fix A stored results | Understand, Discover and Scope & sources results are stored in the case (`plan.handbook.work`) and returned with it; every endpoint takes `case_id` and refuses another case (409 `other_case`). The browser checkpoint is never restored into a case (download only) | No |
| Fix B change requests | After "Request changes", the requester's form is prefilled with the previous request and the approver's note is shown (mandate and scope) | No |
| Fix C boundaries | **Removed (2026-12-08)**: not in the handbook. The word match between the mandate's "Out of bounds" text and the sources, the per-source hold and the Read / Do not read decisions are gone; nothing replaces them. After an accepted mandate the sources are read exactly as in S1 (R1 unchanged). Step 5 covers the scope content HB p.5 requires (systems, information, third parties, limitations, exclusions, management approval) | No |
| Fix D assumed facts | The mandate check also removes "the organization's governance structure", "organizational structure", "reporting lines", "org chart" and similar | No |
| Observation (Part 0) | The native "AI Treatment Suggestion" for R-07 (DUMMY) works and does not change the record; its rationale says the ratings are missing although R-07 is rated 2×4 (the native endpoint's own input). Not changed: native feature, outside this plan | Confirm |

### 7e. Implementation notes and open points after S3 (2026-12-08)

| Item | What S3 did | Open? |
|---|---|---|
| S2 live check | Before S3, the live DB held no step 3-5 record for any Nawras case (no profile, register, scope, criteria, stored run; no scope flow). S2 stays unpushed until the browser test is redone and verified (decided 2026-12-08). S3 is built and tested locally, not deployed | Redo S2 browser test |
| Step 6 stakeholders | Code proposal (no AI) from platform records: the mandate's approver (sponsor), the case owner (assessment lead), every Team of the organization with its leader (deputies and members as alternatives). A person is always a platform user; the stored name is read from the user record, never from page text (HB p.6 "confirm actual named owners"). A person on a team row must be its leader, deputy or member; other stakeholders may be added with a platform user | No |
| RACI check | Code refuses an activity with zero or several accountable roles (A or A/R), and an accountable role that names no person (HB p.5; Plan p.34). The RACI's sponsor must be the mandate's approver. A new confirmation is a new version | No |
| Why no AI in step 6-7 | Plan p.10 says AI proposes roles and drafts the plan, agenda and minutes template. Every item here comes from records or approved texts (users, Teams, objective, scope, mandate, register), so a code proposal says the same without the risk of an invented person or claim. An AI proposal can be added later if wanted | Decided (human, 2026-12-08) |
| Step 7 plan | Proposal by code: the handbook's illustrative 8-week schedule (HB p.6; not a mandatory duration) from a start date the person chooses, one-week tasks in sequence with dependencies, milestones at the kickoff and the final report; the initial DRL from the step 3 context requests; the kickoff agenda from the approved case texts (objective, scope, framework edition, confidentiality, escalation, testing limits, expected outputs, "not a certification"). Code checks owners (RACI stakeholders), dates, dependencies (no cycle; a task never starts or ends before a task it depends on) and at least one milestone | No |
| Meeting never held | The kickoff is always `planned`; the minutes are a template built from the case (HB p.7 fields). The backend refuses any status other than planned and any held / minutes / decisions field (`meeting_not_held`). Actual minutes are recorded later, from what the participants confirm (not in S3) | Later stage |
| Native records | Nothing is written outside the case: no `TaskTemplate` / `TaskNode`, no calendar event (test: GRC rows unchanged). The legacy `engagement_plan.py` was checked: it is the old pages' whole-engagement backlog (case intake, workforce), not a project plan; not reused | Decided (human, 2026-12-08) |
| Plan vs RACI / mandate | A plan rests on a RACI version: a new RACI marks the plan "not current". A plan that ends after the mandate period is flagged (not refused): later tasks need a new mandate | No |
| S3 push | S3 pushed on 2026-12-09 without its browser test; the browser test and live deployment are done when the handbook work resumes, before S4. | Yes |

### 7f. S3 status (2026-12-16)

**S3 is DONE.** It was browser-tested on the live stack on 2026-12-16 (Nawras Pay (DUMMY), case `a8d06710`) and accepted by the human after the screenshot review.

| Item | Value |
|---|---|
| Commits | `678d752..a52cc1f`. The review fixes are `c451b59` (page), `98f4417` (agenda lines not cut mid-word) and `a52cc1f` (DRL owners follow the RACI) |
| Images | backend `6bc4ac7f92d1`, frontend `05f014081887`; huey unchanged |
| Rollback | image tags `sanadcom-{backend,frontend}:before-s3-fixes`; dump `C:\Users\Eqra\sico-backups\before-s3-fixes-build.dump` |
| The "S3 push" row in 7e | Closed: the browser test and the live deployment are done |

Open item, to fix with the next change: the kickoff minutes template shows "Agreed scope" as "proposed: …", although scope VAL.000004 is accepted.

### 7g. S4 design and decisions (2026-12-17)

S4 (handbook steps 8–11) is built and tested locally on `feature/sico-grc-45` (commits C0 `709118f` to C6, restore tag `before-hb-s04`). It is not built, deployed or pushed. The open item of 7f is fixed by `709118f`: once the scope is accepted, the minutes template says "agreed: scope <ref> accepted by <sponsor> on <date>: …"; the confirmed plan v2 changes only at its next confirmation.

**Decisions (human, 2026-12-17):**

| # | Question | Decision |
|---|---|---|
| 1 | Where S4 writes | Case JSON only (`plan.handbook`). No write to platform records; a platform save comes later, as its own step, after human confirmation |
| 2 | Criticality rule | The handbook's illustrative rule (HB p.10–11: highest of C, I and A; 5 Critical, 4 High, 3 Medium, 1–2 Low) as an editable default, confirmed per assessment like the criteria (R4) |
| 3 | Owner approval (step 11) | The Assessment lead confirms on behalf of the owner and records the owner's name, how it was confirmed (meeting / email / other) and the date. Shown as "confirmed on behalf of <owner>", never as the owner's own approval. No ValidationFlow for this now |
| 4 | Step 8 | Code checklist and requests; the AI only summarizes documents actually supplied, with sources. On Nawras: requests only |
| 5 | S4 requests | They stay S4-stage requests, visible on the page, until step 22. Not added to the DRL; no new plan version |
| 6 | Discovery document checks | Stay where they are (preview) until S9; not moved now |
| 7 | Reconciliation key | Asset ID first; with no ID match, an exact name match marked "match by name — confirm". No fuzzy matching |

Also approved: R2 stored results keyed by SHA, the approval-date question once per register, answer-key acceptance tests. The Understand asset reviews are reused, not moved: Step 1 keeps working unchanged. Moving the document checks: rejected for now.

**Design as built:**

| Step | What code does | What the AI does | What the person confirms |
|---|---|---|---|
| Gate | Steps 8–11 need the approved scope (step 5) and the confirmed RACI (step 6). Each confirmation is a version (`EngagementExecution` `hb08_governance`, `hb09_documents`, `hb10_assets`, `hb11_rule`, `hb11_classify`) | — | — |
| 8 Governance (HB p.7) | The six "item to request → what to assess" rows; an item with no supplied document is a request | Only when the person picks supplied documents: statements per item, each with a word-for-word quote (checked); no claim that anything operates or is effective | Statements kept, observations, unknowns, preliminary gaps |
| 9 Documents (HB p.7–8) | Inventory from the register (found by its column words), the document texts' control lines and the Policy / procedure records, matched by name. Statuses in the handbook's words; not supplied = request, existence unverified; the areas HB p.8 lists with no document become requests. The approval-date question once per register, at the reference date with the confirmed criterion | Preliminary clause → requirement mapping of the supplied texts; a row is kept only when the quote is in the cited unit and the requirement is in the framework | Mapping rows kept, observations |
| 10 Assets (HB p.9–10) | Inventory ↔ platform by Asset ID, then exact name ("match by name — confirm"); one side only is never "missing"; field differences; one observation per asset without an owner | Candidates of other assets named in files the person picks; the name must be in a checked quote; they stay "candidate" | Each match by name (same / not the same), candidates kept, observations |
| 11 Classify (HB p.10–11) | Criticality by the confirmed rule once C, I and A are rated; compared with the file's criticality; information classification shown apart, as stated in the file | Reused: the stored Understand asset reviews (C/I/A with cited sources) | The rule; levels (a change needs a reason); owner validation recorded on behalf of the owner |

Stored results (R2): the step 8 summary, the step 9 inventory and mapping and the step 10 reconciliation and candidates are stored under `plan.handbook.results[<step>:<sha256 of inputs>]` (file SHA-256, rule version, reference date, criterion, records); the same inputs reuse the stored result, with no new model call.

**Answer key (§5) in the tests (`test_handbook_current.py`):** P-01 "Published; approval not recorded; last review 2021-03-14; next review 2022-03-14 passed"; P-02, P-03, P-05..P-08 "Approved <date>"; P-04 "Draft 0.3, not approved"; P-09 "Not in the register: request; existence unverified"; the approval-date question once, with the expected text and the six rows; 20 of 20 assets matched by Asset ID with 5 owner observations; 0 findings; no platform record changed; the confirmed plan and its DRL unchanged.

**Open points:**

| Item | Note |
|---|---|
| Two more "not in the register" rows | Besides vulnerability management (P-09), HB p.8's list also gives risk management and asset management requests on Nawras. They are requests, not deficiencies; the answer key does not list them |
| Criticality on the platform scale | The platform scale is 1–4, so the handbook default gives at most High; "Critical" needs an edited rule |
| Owner validations | Recorded by the lead on behalf of the owner; a native approval by the owner (ValidationFlow) is not built |
| Live (2026-12-17) | Built and deployed from `9eb6d63` (backend `2bbadecfb8db`, frontend `3d09f232ba6d`; rollback tags `sanadcom-{backend,frontend}:before-s4`, dump `before-s4-build.dump`). Browser test a–g FAILED: the page's server action (`+page.server.ts`, `HANDBOOK_ACTIONS`) does not list the S4 actions, so each one is answered "Unknown request." and never reaches the backend. Nothing was written. Fix pending approval |
| Criticality rule basis | The basis text is fixed by code; the page has no field to record an assessment's own basis (e.g. "adapted to the platform's 1–4 scale — assessment decision"). Only `edited: true` shows the change |
| Intermittent test | `test_handbook_case.py::test_the_objective_draft_removes_only_the_offending_sentence_and_allows_framework_numbers` failed once in a combined run (`removed` reasons `invented_name` ×2 instead of `invented_name` + `invented_number`); it passed alone, on HEAD before S4 and in later combined runs. Cause not found |

### 7h. S4 status (2026-12-17)

**S4 is DONE.** It was browser-tested on the live stack on 2026-12-17 (Nawras Pay (DUMMY), case `a8d06710`) and accepted by the human after the screenshot review. Checks b–g passed. Check a failed only on the script's label check; the page behaved correctly.

| Item | Value |
|---|---|
| Commits | `709118f..3508d9d`. The fixes after the first live test are `5b90854` (the page's server action lists the S4 actions; a vitest compares that list with the backend's) and `3508d9d` (optional basis for the criticality rule, stored with the confirmed rule) |
| Images | backend `5cbe63ae1b7a`, frontend `1c2ba2b17377`; huey unchanged |
| Rollback | image tags `sanadcom-{backend,frontend}:before-s4`; dump `C:\Users\Eqra\sico-backups\before-s4-build.dump` |
| The "Live" and "Criticality rule basis" rows in 7g | Closed by `5b90854` and `3508d9d` |

**Open items:**

| Item | Note |
|---|---|
| (a) Browser-test label check | The test script expects "no AI" in the step 8 button label. The label is "Prepare the governance review (code: requests only)". This is a script issue only |
| (b) Intermittent test | `test_handbook_case.py::test_the_objective_draft_removes_only_the_offending_sentence_and_allows_framework_numbers` (see 7g) |
| (c) Production wallet database | The AI-proposed C/I/A is 3/3/3, so its criticality is High. The owner's review may raise it. This is a human decision, not a code change |
| (d) Unrated assets at step 11 | Step 11 was confirmed while 4 of 20 assets had C/I/A "not rated" and no criticality: AWS cloud account, Firewall cluster, HR information system and Call recording archive. Proposal: keep confirmation allowed, but show a clear warning next to it: "N of 20 assets not rated — criticality pending". The handbook does not state this as a rule. Decision pending (human) |
| (e) Date inputs | Date inputs show mm/dd/yyyy (browser locale). Cosmetic |

### 7i. S5 decisions and live changes (2026-12-19)

**Decisions (human, 2026-12-19):** S5 covers handbook steps 12–15 (HB p.11–16). Q1: the methodology is approved through a native `ValidationFlow` to the RACI sponsor (U-05), because HB p.11 requires approval "before relying on formal ratings". Q2: a scan host with no known asset is marked "asset to confirm"; the AI never guesses the host → asset link. Q3: the 28 non-critical open scan rows become one "reported" weakness per asset, and the row list is kept as evidence. Q4: a new code comparison leavers ↔ accounts, stored under R2 and reused by S6 and S9; the Discovery preview is unchanged (decision 6). Q5: threats come only from a loaded threat catalogue, with a verbatim quote; anything else is a clearly marked "candidate". Q6: the assets that are not rated get threats and scenarios marked "criticality pending". Q7: date pickers stay and the ISO value is shown next to them. Q8: links between R-01..R-09 and threats/weaknesses are proposed and stored in the case only after a person confirms them. Appetite and authority have **no** default values; the lead enters them and the sponsor approves them with the methodology. Added from the handbook: step 12 assessment period, review frequency, treatment options and the uncertainty/controls rule (HB p.11); step 13 threat agent / event / outcome (HB p.13); step 15 scenario owner from the RACI, related requirements, and the "six questions" raised as requests to the owners (HB p.16). Writes: case JSON only, plus the methodology's `ValidationFlow`; no `Threat`, `Vulnerability`, `RiskScenario` or `RiskAssessment` row.

**Live change: threat catalogue loaded (approved, 2026-12-19).** Before: no loaded library had threats (Q5 read-only check).
- Backup: `C:\Users\Eqra\sico-backups\before-threat-catalog.dump` (10.1 MB; `pg_restore -l` lists the 318 tables).
- Loaded: `urn:intuitem:risk:library:intuitem-common-catalog` (version 2, locale en) with `StoredLibrary.load()`, the same way as the ISO matrix. No other library.
- Row counts of all 318 tables, before → after: `core_loadedlibrary` 58 → 59, `core_threat` 4 → 27 (the catalogue's 23 threats, folder Global), `auditlog_logentry` 843 → 866 (23 "create" entries, all `core.threat`). The `StoredLibrary` row changed `is_loaded` to true. Nothing else changed.
- Rollback: while no record refers to its threats (S5 writes none), unload the library on the platform's Libraries page (or `LoadedLibrary.objects.get(urn=...).delete()` in `manage.py shell`): its threats are removed with it (`Threat.library` is `on_delete=CASCADE`), and set `StoredLibrary.is_loaded` back to false. If anything else must be undone, restore the dump (after approval).

**Open item:** 4 older `Threat` records with no library, in the folder "Nawras Pay" (not the DUMMY domain), are left from the old Flow B saves. They are not used by S5. They are to be cleaned later, with the human's approval.

**S5 as built (C0–C6, local commits on `feature/sico-grc-45`; not pushed, not built).** Module `backend/ai_onboarding/handbook_risk.py`; page section steps 12–15 in `sico-ai-next`. Every step stores a draft and a confirmed version in `plan.handbook` (one `EngagementExecution` row per confirmation). No finding anywhere in S5.

| Step | Action(s) | AI / code / person | Stored | Gates |
|---|---|---|---|---|
| 11 (C0) | — | code | — | "N of M assets not rated — criticality pending" next to the confirmation and in the summary; the ISO value (YYYY-MM-DD) next to every date picker (Q7) |
| 12 (C1) | `methodology_draft`, `submit_methodology`, `decide` | code shows the loaded matrix and the existing registers; the lead writes period, review frequency, treatment options, uncertainty/controls rule, appetite and authority per level (no defaults); the RACI sponsor accepts | `hb.methodology` + `ValidationFlow` (kind `methodology`, stage `hb12_methodology`) | the approver must be the RACI sponsor; a new RACI or a revocation takes it out of force |
| 13 (C2) | `threats_draft` (batches, R5), `confirm_threats` | AI picks catalogue threats per asset, agent / event / outcome, quote; code checks | `hb.threats` (T-001…), R2 `hb13` per asset | quote word for word in the asset's units; ref in the catalogue (else "candidate", dropped unless kept); no "it happened"; no duplicate; criticality pending kept (Q6) |
| 14 (C3) | `weaknesses_draft`, `confirm_weaknesses` | code: report ↔ records by CVE, departures ↔ accounts | `hb.weaknesses` (W-001…), R2 `hb14scan`, `hb14leavers` (for S6, S9) | recorded statuses never changed: proposals + requests (W14-n); unknown host "asset to confirm" (Q2); 28 rows grouped per asset (Q3) |
| 14 (C4) | `propose_weaknesses` | AI hypotheses from chosen files and steps 8–10 observations; code sets reported / suspected | inside the draft, R2 `hb14ai` | quote in the unit; asset in the register; no "verified/confirmed"; no "it happened"; each one a request |
| 15 (C5) | `scenarios_draft`, `confirm_scenarios` | AI links asset + one of its threats + one weakness + consequence; code writes the HB formula, owner from the RACI | `hb.scenarios` (RS-001…), R2 `hb15` | keys resolve; threat of that asset; weakness of that asset or of none; no duplicate; no full threats × weaknesses product; existing scenarios shown, links kept only when accepted (Q8); requirements of the case framework, "preliminary"; six questions → R15-n requests; not rated (step 17) |

**Answer key (test `HandbookS5AnswerKeyTests`, test DB, fake model):** methodology accepted by U-05; 23 catalogue threats offered, no candidate kept; V-01 "Matches VS-001; status unchanged", V-02 "Recorded as mitigated; the measure is not evidenced" + request, V-03 "Recorded as fixed; the scan of 2026-11-28 shows it open" + proposal "exploitable", V-04 new potential record on "asset to confirm (host tick-app-01)", V-05 "Matches VS-013; no action", V-06 "Recorded as fixed; not re-verified: no supplied file covers it" + request; departures 3 of 12 "Requires testing"; the Nile Contact Center hypothesis on Customer records "reported"; R-04 proposed as RS-001 (Customer records, Third-Party / Supply Chain Attacks, the supplier weakness); R-01..R-09 shown as existing (8 records, R-04 has none), the R-01 link kept only when accepted. `grc_state()` and Threat / Vulnerability / RiskScenario / RiskAssessment unchanged; one more `ValidationFlow`.

**Not in the handbook (design choices, marked):** the "criticality pending" label (Q6); "candidate" for a threat outside the catalogue (Q5); the R2 keys and batches (rules R2, R5); grouping the non-critical scan rows per asset (Q3); the "full product" test (HB p.16 only says "do not mechanically generate" it; code removes an asset's set when it is every threat × every weakness with at least 2 of each); RS-/T-/W-/R15-/W14- numbering (HB p.16 only asks for stable unique IDs); one six-questions request per asset (HB p.16 lists the questions, not how to ask them); a scenario needs a confirmed weakness record (an exposure with no record is raised first as a step 14 hypothesis).

**Open items after S5:** (a) the 4 old `Threat` rows in "Nawras Pay" (above); (b) step 15 runs one model call for all assets (no batches): fine for 20 assets, to batch if a case has many more; (c) scenario owners come from the RACI's "Provide the records and evidence of <team>" activity: the risk owner is agreed at the kickoff when the RACI names none (owner note shown); (d) a weakness linked to no asset (e.g. departures ↔ accounts) can be linked to any asset's scenario: the person checks it.

### 7j. S5 status (2026-12-21)

**S5 is DONE.** It was browser-tested on the live stack on 2026-12-20 (Nawras Pay (DUMMY), case `a8d06710`) and accepted by the human after the screenshot review. Steps 12–15 are confirmed on live: methodology VAL.000005 accepted, threats v2, weaknesses v2, scenarios v5.

| Item | Value |
|---|---|
| Commits | `fa2d1a7..826808a` (C0–C6, then the AI fixes: one asset per call, retry then "needs review", server log, schema enforced at generation for steps 13–15 only, asset-less weaknesses wait, requirements from existing links or the lead's picker, the lead adds a catalogue threat, the lead adds or drops a scenario, "Prepare again" keeps the lead's work) |
| Images | backend `f9bb84b5700a`, frontend `89c9fcb9e2c0`; huey unchanged |
| Rollback | image tags `sanadcom-{backend,frontend}:before-s5`, `before-s5-ai-fix`, `before-s5-pickers`, `sanadcom-frontend:before-s5-step13-fix`, `sanadcom-{backend,frontend}:before-s5-manual` |
| Backups | `C:\Users\Eqra\sico-backups\before-threat-catalog.dump`, `C:\Users\Eqra\sico-backups\before-s5-manual.dump` |
| Library | `intuitem-common-catalog` loaded (7i) |

**Open items:**

| Item | Note |
|---|---|
| (a) Old threats | 4 old `Threat` rows with no library in the folder "Nawras Pay" (not DUMMY): to clean later, with the human's approval |
| (b) Weaknesses waiting for an asset | W-004, W-006, W-009, W-013 |
| (c) Requirements | 14 scenarios are "to be linked" to requirements (human work) |
| (d) Step 13 time | About 11 minutes for 20 assets on this laptop: prepare the results before any live demo |
| (e) Browser-test script | The script failed to read the v5 result (a script issue); the product was verified from the DB |
| (f) Scenario plausibility | Several AI scenarios pair a threat with an unrelated weakness (e.g. physical access or shadow IT + a CVE weakness on Payment gateway servers; physical access + the ownership weakness on Backup server; physical access T-032 + the supplier weakness W-019 on Customer records). HB p.15 requires a real "because of": the lead must review and drop these before the S6 rating. A later plausibility check is a proposal (not in the handbook; decision pending, human) |
| (g) Cosmetic | Missing space in "(DUMMY)criticality pending" in step 15 |
| (h) Accepted links to existing scenarios | A ticked "link to an existing scenario" must be ticked again before a re-confirm (it is not kept from the last version). The live case has none |

**Draft-sync fix (2026-12-21):** commit `780159e`. The step 15 page now shows the last confirmed version: confirmed drops, the lead's requirement links and the scenarios added by hand. A re-confirm never undoes them. The stored draft is not rewritten.

| Item | Value |
|---|---|
| Images | backend `ebc233d10b61`, frontend `a11b3aec519d`; huey unchanged |
| Rollback | image tags `sanadcom-{backend,frontend}:before-s5-draft-sync` (`f9bb84b5700a` / `89c9fcb9e2c0`) |
| Backup | `C:\Users\Eqra\sico-backups\before-s5-draft-sync.dump` |
| Live case | On 2026-12-21 the lead dropped 8 implausible AI scenarios (open item (f)). Scenarios are now v7 (a re-confirm, identical to v6): 8 active, 9 dropped |
| Browser test | `docs/s5_browser_test_6/` (untracked): reload, re-confirm and reload all PASS; platform records unchanged |

### 7k. S6 status (2026-12-21)

**S6 DONE:** handbook steps 16–17 (existing controls, inherent and current risk). Browser-tested on 2026-12-21 and accepted by the project owner.

| Item | Value |
|---|---|
| Commits | `2b87a54..abc5b3a` |
| Images | backend `f13a194fc129`, frontend `58276a2ba7d3`; huey unchanged |
| Rollback | image tags `sanadcom-{backend,frontend}:before-s6` and `:before-s6-inherent` |
| Backups | `C:\Users\Eqra\sico-backups\before-s6-build.dump` and `before-s6-inherent.dump` |
| Live case | Methodology v2 `VAL.000006` in force, controls v3, ratings v4 |
| Browser tests | `docs/s6_browser_test/`, `_2/` and `_3/` (untracked). There were 0 findings, and the platform records were unchanged apart from the methodology v2 approval |

**Open items:**

| Item | Note |
|---|---|
| (a) Check plan | The AI picked no check for C-03 ("not directly testable"), so the lead set F5/O4 (3 of 12). C-04 needed review, and the lead set its plan |
| (b) Stored leavers result | The S5 leavers comparison (`hb14leavers`) is not offered as a step 16 option. The alternative fix, reusing it as a stored R2 option, was not done |
| (c) Control effects | Five effects (R-01←C-03, R-03←C-07, R-06←C-01, R-06←C-13, R-09←C-08) were first set to "likelihood" by the test script. The lead then reviewed and accepted them |
| (d) AI duration | Each AI step takes about 8 minutes (13–16 calls of about 30 s each). Prepare the results before any live demo |
| (e) Owner validation | 4 R17 owner-validation requests are still open. The methodology v2 approval and Rami Haddad's confirmations were simulated on dummy accounts |
| (f) Inherent ratings | Most of the 16 risks cluster at "very likely × critical", so there is little differentiation. The owners and the lead must review them before any report. A calibration approach is only a proposal: it is not in the handbook, and the project owner's decision is pending |

### 7l. S7 status (2026-12-26)

**S7 DONE:** handbook step 18 (risk treatment and acceptance). Browser-tested on 2026-12-22 and accepted by the project owner after the screenshot review.

| Item | Value |
|---|---|
| Commits | `32a2baa..0cea7e0` |
| Images | backend `a1d3ceba036a`, frontend `8f33f52a87dc`; huey unchanged |
| Rollback | image tags `sanadcom-{backend,frontend}:before-s7` and `:before-s7-fix` |
| Backups | `C:\Users\Eqra\sico-backups\before-s7-build.dump` and `before-s7-fix.dump` |
| Live case | Methodology v3 `VAL.000007` in force; treatment plan v1 with 16 RTP and 25 actions |
| Browser tests | `docs/s7_browser_test/` and `_2/` (untracked) |

**Open items:**

| Item | Note |
|---|---|
| (a) Target vs inherent | `risk_rating.py` still compares the target with the inherent rating. Not changed |
| (b) Expiry message | The acceptance expiry message reuses the mandate wording |
| (c) Action lists | The lead can edit action lists on the page only in a minimal way |
| (d) Test inputs | The test script's inputs on live are NOT management decisions: R-06 "accept", the basis texts, and the action persons and dates |
| (e) Due dates | 12 actions are due after the mandate end (2027-01-08). They are flagged |
| (f) AI duration | Treatment AI calls take about 46 s on average (target 45 s). During S7 the model ran CPU-only (`size_vram` 0) |
| (g) Target quality | Several "mitigate" plans have target = current (e.g. R-02, RS-003..RS-008 stay 4×4), and about 10 of 16 targets are still High, above the appetite. The owners and the lead must review them. A warning such as "mitigation with no expected reduction" or "target still above appetite → needs acceptance by the authority" is a proposal only; the project owner's decision is pending |
| (h) R-06 acceptance request | The pending request `VAL.000008` carries the wrong test text: its "Remaining risk" describes customer data exposure through service desk tools, which is unrelated to R-06 (AWS console account takeover). It must be withdrawn or replaced before any demo. Decision pending (project owner); not changed now |

**Ollama fix (2026-12-26):** the Ollama auto-update 0.40.24 → 0.40.25 on 2026-12-20 18:28 stopped part-way. `lib\ollama\cuda_v13` was missing and `cuda_v12` had no `ggml-cuda.dll`, so GPU discovery found only the CPU (`total_vram 0`). This is why the model ran CPU-only during S7 (open item (f)). Ollama 0.40.26 (the setup already downloaded by the app, signed by Ollama Inc.) was installed on 2026-12-26. Results:

| Check | Result |
|---|---|
| GPU discovery | `server.log`: `inference compute … library=CUDA … NVIDIA GeForce RTX 3050 Laptop GPU`, total 4.0 GiB, available 3.2 GiB |
| Offload | 22 of 37 layers on the GPU (the same as on 19–20 Dec). `ollama ps`: 34%/66% CPU/GPU at context 4096, 42%/58% at context 7168 |
| Speed (small prompts) | prompt about 960 tokens/s (737-token prompt); output 13–14.5 tokens/s. A full-size step 18 call is not re-measured yet |
| Model | `qwen3:4b-instruct` `0edcdef34593`, unchanged. The server reads `C:\Users\Eqra\.ollama\models` (the app's setting), as on 19 Dec, not the user variable `OLLAMA_MODELS` |
| Constrained output | One call from the backend container through `LocalAiProvider` with the step 13 `_threat_schema` and `constrain_output=True`: valid JSON within the schema |
| Platform | `/login` 200, API health 200, backend → Ollama 200; images unchanged |

Ollama auto-update (`auto_update_enabled` = 1) is to be turned off before any demo.

Auto-update was turned off on 2026-12-26 (`auto_update_enabled` = 0). The models are read from `C:\Users\Eqra\.ollama\models` (the app's setting), not from the OneDrive `OLLAMA_MODELS` path.
