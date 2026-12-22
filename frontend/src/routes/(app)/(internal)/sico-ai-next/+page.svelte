<!-- SICO-CLEAR-REPORT-V2: no nested JSON in primary report -->
<script lang="ts">
    import { enhance, deserialize, applyAction } from '$app/forms';
    import { onMount } from 'svelte';
    import type { ActionData } from './$types';
    import {
        applyFrameworkBatch, validateCheckpoint, scopeKey,
        type ReviewCheckpoint, type ReviewScope
    } from '$lib/utils/sicoFrameworkReviewV3';
    import {
        SCOPE_SOURCES_KEY, SCOPE_SOURCES_SCHEMA, SCOPE_CLEAR_MESSAGE, hasScopeResults, type ScopeSourcesState
    } from '$lib/utils/sicoScopeSourcesCheckpoint';
    import { criticalityPending, flowLabel, isoDay } from '$lib/utils/sicoHandbookView';

    let { form }: { form: ActionData | null } = $props();
    let instruction = $state('');
    let organization = $state('');
    let busy = $state(false);
    let lastAgentRun = $state<Record<string, any> | null>(null);
    let eligibleOptions = $state<Record<string, any> | null>(null);
    let preparedWorkflow = $state<Record<string, any> | null>(null);
    let recordedApproval = $state<Record<string, any> | null>(null);
    let activeEngagement = $state('');
    let generatedAssessment = $state<Record<string, any> | null>(null);
    let generationError = $state('');
    let generatedSixteen = $state<Record<string, any>[]>([]);
    let generatedFor = $state('');
    let sixteenBusy = $state(false);
    let sixteenError = $state('');
    let caseSaveNotice = $state('');
    let controlProgress = $state<Record<string, any> | null>(null);
    let controlBusy = $state(false);
    let controlError = $state('');
    let controlNotice = $state('');
    let lastControlCaseLoaded = '';
    let lifecycleProgress = $state<Record<string, any> | null>(null);
    let lifecycleProposal = $state<Record<string, any> | null>(null);
    let lifecycleApproval = $state<Record<string, any> | null>(null);
    let evidenceContext = $state('');
    let selectedFolder = $state('');
    let selectedPerimeter = $state('__new__');
    let frameworkSearch = $state('');
    let frameworkConfirmation = $state('');
    let organizationConfirmation = $state('');
    let proposedAssessment = $state('Cybersecurity compliance assessment');
    let proposedPerimeter = $state('SICO cybersecurity assessment perimeter');
    let selectedFramework = $state('');
    let selectedRiskMatrix = $state('');
    // Unified Build a GRC case uses full-framework batches; legacy draft handlers remain unused by this page.
    // Creation-first: the main button uses SICO's existing three-input lifecycle
    // intake, real case-setup serializer and dry-run. No AI-side business writes.
    // New creation-first *drafting* mode: never calls GRC writers.
    let draftedCaseStages = $state<Record<string, any>[]>([]);
    let draftedCaseScope = $state('');
    let draftedCaseBusy = $state(false);
    let draftedCaseError = $state('');
    let draftedCaseNotice = $state('');
    let stopAfterPhase = $state(false);
    let authorizedFrameworkSource = $state<Record<string, any> | null>(null);
    let authorizedSourceRows = $state<Record<string, any>[]>([]);
    let frameworkSourceSummary = $state('');
    // SICO AI Pre-Assessment: a new audit with preliminary results from the objective only.
    let preAssessBusy = $state(false);
    let preAssessError = $state('');
    let preAssessStep = $state(0);
    let preAssessSteps = $state(0);
    let preAssessResult = $state<Record<string, any> | null>(null);
    // Review & save to SICO: the accepted case drafts become native records, stage by stage,
    // through preview (dry-run) -> approval of the exact digest -> commit. Flags are read only.
    // Scope & sources (read-only, deterministic code): organization + scope, records and files.
    let ssOrgs = $state<Record<string, any>[]>([]);
    let ssDomainId = $state('');
    let ssPerimeterId = $state('');
    let ssResult = $state<Record<string, any> | null>(null);
    let ssPreview = $state<Record<string, any> | null>(null);
    let ssBusy = $state(false);
    let ssError = $state('');
    // Step 1 "Understand the organization" (drafts only, not saved).
    let unFrameworks = $state<Record<string, any>[]>([]);
    let unTypes = $state<Record<string, any>[]>([]);
    let unFrameworkId = $state('');
    let unType = $state('compliance_gap');
    let unCustomType = $state('');
    let unPurpose = $state('');
    let unDrafts = $state<Record<string, any>[]>([]);
    let unBusy = $state(false);
    let unProgress = $state('');
    let unStep = $state(0);
    let unTotal = $state(0);
    let unError = $state('');
    // Step 2 "Checks & discovered issues": the model chooses checks per file, the code runs them (drafts only).
    let dsAssumptions = $state<Record<string, any>[]>([]);
    let dsEdits = $state<Record<string, string>>({});
    let dsPlans = $state<Record<string, any>[]>([]);
    let dsPlanned = $state<Record<string, any>[]>([]);
    let dsResult = $state<Record<string, any> | null>(null);
    let dsBusy = $state(false);
    let dsProgress = $state('');
    let dsStep = $state(0);
    let dsTotal = $state(0);
    let dsError = $state('');
    let dsOpenUnit = $state('');
    // S2 fix A: the section's results are stored in the case (server side) and shown from there; the old
    // browser checkpoint of this section is never restored into a case.
    let ssNotice = $state('');
    let ssCommitted = { domain: '', perimeter: '', framework: '' };  // the selections the results belong to
    // Handbook steps 1-2 (server-side case): objective, then mandate (native validation flow). Until the
    // mandate is in force the backend refuses every organization read (rule R1); the page also hides them.
    let hbChoices = $state<Record<string, any>>({});
    let hbCase = $state<Record<string, any> | null>(null);
    let flowBEnabled = $state(false);
    let hbBusy = $state(false);
    let hbError = $state('');
    let hbNotice = $state('');
    let hbDomainId = $state('');
    let hbFrameworkId = $state('');
    let hbType = $state('compliance_gap');
    let hbCustomType = $state('');
    let hbObjectiveText = $state('');
    let hbObjective = $state('');
    let hbOutputs = $state('');
    let hbApproverId = $state('');
    let hbSponsorRole = $state('');
    let hbFields = $state<Record<string, string>>({});
    let hbValidUntil = $state('');
    let hbNotes = $state('');
    let hbDecisionNotes = $state<Record<string, string>>({});
    let hbRemovedObjective = $state<Record<string, any>[]>([]);  // shown in a separate, collapsed box
    let hbRemovedMandate = $state<Record<string, any>[]>([]);
    let hbPrefilled = '';  // fix B: the change request whose previous text was put back in the form
    // Handbook steps 3-5 (S2): profile, register, scope and criteria.
    const SCOPE_LISTS = ['locations', 'departments', 'processes', 'systems', 'information', 'third_parties'];
    let s2Error = $state('');
    let s2Notice = $state('');
    let pfAssumptions = $state('');
    let pfDrop = $state<number[]>([]);
    let rgRationale = $state('');
    let rgOwner = $state('');
    let rgQuestions = $state('');
    let rgDecisions = $state<Record<string, { decision: string, note: string }>>({});
    let scFields = $state<Record<string, string>>({});
    let scNotes = $state('');
    let scPrefilled = '';
    let crEdits = $state<Record<string, string>>({});
    // Handbook steps 6-7 (S3): stakeholders / RACI and the project plan (kickoff planned, minutes a template).
    const RACI_CODES = ['', 'R', 'A', 'C', 'I', 'A/R'];
    let rcStakeholders = $state<Record<string, any>[]>([]);
    let rcActivities = $state<Record<string, any>[]>([]);
    let rcNewRole = $state('');
    let rcNewUser = $state('');
    let plStart = $state('');
    let plForm = $state<Record<string, any> | null>(null);
    // Handbook steps 8-11 (S4): case JSON only; S4 requests stay on this page until step 22 (not in the DRL).
    const CRITICALITY = ['Critical', 'High', 'Medium', 'Low'];
    const DIMENSIONS = ['confidentiality', 'integrity', 'availability'];
    let gvPick = $state<string[]>([]);
    let gvDrop = $state<string[]>([]);
    let gvObs = $state(''); let gvUnknowns = $state(''); let gvGaps = $state('');
    let dcDrop = $state<string[]>([]);
    let dcObs = $state('');
    let asDecisions = $state<Record<string, string>>({});
    let asPick = $state<string[]>([]);
    let asKeep = $state<string[]>([]);
    let asObs = $state('');
    let clRule = $state<Record<string, string>>({});
    let clBasis = $state<string | null>(null);
    let clEdits = $state<Record<string, Record<string, any>>>({});
    // S5 (handbook steps 12-15)
    let mtFields = $state<Record<string, any>>({});
    let mtNotes = $state('');
    let ctProgress = $state(''); // step 16 (S6)
    let ctEditKey = $state(''); // Q4: the control whose check plan the lead is editing
    let ctParts = $state<Record<string, any>[]>([]);
    let ctLinkProgress = $state('');
    let ctLinks = $state<Record<string, Record<string, any>[]>>({}); // scenarios whose links the lead edited
    let ctAddControl = $state<Record<string, string>>({});
    let ctReqs = $state<Record<string, string[]>>({}); // controls whose requirement picks the lead changed (Q7)
    let ctReqText = $state<Record<string, string>>({});
    let ctOverrides = $state<Record<string, Record<string, any>>>({});
    let rtProgress = $state(''); // step 17 (S6)
    let rtEdits = $state<Record<string, Record<string, any>>>({}); // ratings the lead sets (with a reason)
    let rtOwner = $state<Record<string, Record<string, any>>>({}); // Q6: confirmed on behalf of the risk owner
    let trProgress = $state(''); // step 18 (S7)
    let trDecisions = $state<Record<string, Record<string, any>>>({}); // treatments the lead sets (with a reason)
    let trAssign = $state<Record<string, Record<string, Record<string, string>>>>({}); // Q8: person and date per action
    let trBasis = $state<Record<string, Record<string, string>>>({}); // HB p.19: feasibility, cost, business need, effectiveness
    let trOwner = $state<Record<string, Record<string, any>>>({}); // Q6: treatment confirmed on behalf of the risk owner
    let acFields = $state<Record<string, Record<string, string>>>({}); // acceptance request fields (HB p.19, p.47)
    let mtNew = $state(false); // S6 Q5: a new version of the approved methodology
    let thDrop = $state<string[]>([]);
    let thKeep = $state<string[]>([]);
    let thRel = $state<Record<string, string>>({});
    let thAdd = $state<{ asset_id: string; threat: string }[]>([]);
    let thAddAsset = $state('');
    let thAddThreat = $state('');
    let thProgress = $state('');
    let wkDrop = $state<string[]>([]);
    let wkStates = $state<Record<string, string>>({});
    let wkNotes = $state<Record<string, string>>({});
    let wkAssets = $state<Record<string, string>>({});
    let wkPick = $state<string[]>([]);
    let scDrop = $state<Record<string, string>>({});
    let wkProgress = $state('');
    let scProgress = $state('');
    let scAccept = $state<string[]>([]);
    let scReqs = $state<Record<string, string[]>>({});
    let scReqText = $state<Record<string, string>>({});
    let scAdd = $state<{ asset_id: string; threat: string; weakness: string; consequence: string; requirements: string[] }[]>([]);
    let scAddAsset = $state('');
    let scAddThreat = $state('');
    let scAddWeakness = $state('');
    let scAddConsequence = $state('');
    let scAddReq = $state('');
    let scRestore = $state<string[]>([]);
    let scUnlink = $state<Record<string, string[]>>({});
    // Notes the checks write; a text a person approves may not contain them (the backend refuses it too).
    const CHECK_CODES = ['inline_citation_not_accepted', 'unknown_source', 'no_citation', 'quote_not_in_source',
        'invented_number', 'invented_name', 'verdict_not_allowed', 'objective_used_as_evidence',
        'unsupported_qualifier', 'approval_claimed', 'approval_claimed_by_ai', 'assumed_organization_fact'];
    const REMOVED_REASONS: Record<string, string> = {
        invented_number: 'a number or date that is not in your inputs', invented_name: 'a name that is not in your inputs',
        approval_claimed: 'claims an approval that no SICO record shows', approval_claimed_by_ai: 'claims an approval',
        assumed_organization_fact: 'assumes a fact about the organization (nothing has been read yet)',
        verdict_not_allowed: 'a compliance verdict', unsupported_qualifier: 'an unsupported qualifier',
        inline_citation_not_accepted: 'an inline citation', quote_not_in_source: 'a quote not in the inputs'
    };
    const MANDATE_PARTS: Record<string, string[]> = {
        access_boundaries: ['In scope:', 'Out of bounds:'], testing_permissions: ['Allowed tests:', 'Needs further approval:']
    };
    const mandateInForce = $derived(Boolean(hbCase?.mandate_in_force));
    let resolveHandbookLoaded: () => void = () => {};
    const handbookLoaded = new Promise<void>((resolve) => { resolveHandbookLoaded = resolve; });
    const MANDATE_REOPEN = ['rejected', 'revoked', 'expired', 'dropped', 'change_requested'];
    let saveScope = $state<Record<string, any> | null>(null);
    let saveDomainId = $state('');
    let saveRiskAssessmentId = $state('');
    let saveAuditId = $state('');
    let savePlan = $state<Record<string, any> | null>(null);
    let savePreview = $state<Record<string, any> | null>(null);
    let saveConfirmed = $state(false);
    let saveBusy = $state(false);
    let saveError = $state('');
    let saveNotice = $state('');
    // Case plan: how many drafts each activity gets, decided by the backend from the
    // objective (assets with verified quotes, stated deficiencies). Without a plan (older
    // checkpoints, or the plan could not be read) the page makes one draft per activity.
    type PlanSlot = { activity: number; index: number; draft_reference: string; subject: string | null;
        quote: string | null; parent_reference: string | null; requirement_reference: string | null };
    // weaknesses: what the model read as a weakness (checked by the backend), sent back with
    // each draft request and checked again there.
    type PlanWeakness = { sentence: string; subject_words: string; weakness_type: string };
    type CasePlan = { counts: Record<string, number>; total: number; slots: PlanSlot[];
        assets: { name: string; quote: string }[]; weaknesses: PlanWeakness[] };
    let casePlan = $state<CasePlan | null>(null);
    let casePlanNote = $state('');
    const ACTIVITY_LABELS: Record<number, string> = {
        4: 'Assets', 5: 'Threats', 6: 'Risk scenarios', 7: 'Applied controls', 8: 'Policies',
        9: 'Evidence requests', 10: 'Requirement reviews', 11: 'Audit findings', 12: 'Remediation',
        13: 'Control tests', 14: 'Human review', 15: 'Residual risk', 16: 'Reports'
    };
    // A safety bound for a plan from the backend; the real limit is MAX_TOTAL_DRAFTS there.
    const CASE_PLAN_MAX_SLOTS = 80;
    const PLAN_REF = /^draft-(?:0[1-9]|1[0-6])-(?:0[1-9]|1[0-2])$/;
    // A checkpoint file is untrusted: keep a plan only if every slot is well formed.
    function safeCasePlan(source: any): CasePlan | null {
        if (!source || !Array.isArray(source.slots) || !Array.isArray(source.assets) ||
            typeof source.counts !== 'object' || source.slots.length > CASE_PLAN_MAX_SLOTS) return null;
        const slots: PlanSlot[] = source.slots.map((s: any) => ({
            activity: Number(s?.activity), index: Number(s?.index), draft_reference: String(s?.draft_reference ?? ''),
            subject: s?.subject ? String(s.subject).slice(0, 120) : null,
            quote: s?.quote ? String(s.quote).slice(0, 600) : null,
            parent_reference: s?.parent_reference ? String(s.parent_reference) : null,
            requirement_reference: s?.requirement_reference ? String(s.requirement_reference).slice(0, 100) : null
        }));
        const ok = slots.every((s) => Number.isInteger(s.activity) && s.activity >= 4 && s.activity <= 16 &&
            Number.isInteger(s.index) && s.index >= 1 && s.index <= 12 &&
            s.draft_reference === `draft-${String(s.activity).padStart(2, '0')}-${String(s.index).padStart(2, '0')}` &&
            (s.parent_reference === null || PLAN_REF.test(s.parent_reference)));
        if (!ok) return null;
        const counts: Record<string, number> = {};
        for (let n = 4; n <= 16; n++) counts[String(n)] = slots.filter((s) => s.activity === n).length;
        return { counts, total: slots.length, slots,
            assets: source.assets.slice(0, 6).map((a: any) => ({ name: String(a?.name ?? '').slice(0, 80),
                quote: String(a?.quote ?? '').slice(0, 300) })),
            weaknesses: (Array.isArray(source.weaknesses) ? source.weaknesses : []).slice(0, 12).map((w: any) => ({
                sentence: String(w?.sentence ?? '').slice(0, 600), subject_words: String(w?.subject_words ?? '').slice(0, 200),
                weakness_type: String(w?.weakness_type ?? '').slice(0, 40) })) };
    }
    function planDoneCount(): number {
        if (!casePlan) return 0;
        const done = new Set(qualityDrafts.map((r) => r.draft.draft_reference));
        return casePlan.slots.filter((s) => done.has(s.draft_reference)).length;
    }
    async function loadCasePlan() {
        casePlanNote = '';
        try {
            const response = await sicoPostAction('case_plan_assets', {
                framework_id: String(authorizedFrameworkSource?.framework_id ?? ''),
                organization_name: organization.trim(), objective: instruction.trim()
            });
            casePlan = safeCasePlan((response.data as Record<string, any>)?.case_plan);
            if (!casePlan) throw new Error('The draft plan could not be verified.');
        } catch (error) {
            if ((error as { sessionExpired?: boolean })?.sessionExpired) throw error;
            casePlan = null;
            casePlanNote = 'The number of drafts could not be read from the objective, so one draft per activity is made.';
        }
    }

    // Framework picker: lists every framework in SICO's Libraries and narrows the
    // list on every keystroke. Picking a loaded framework only fills the field with
    // its exact name; the backend still accepts exact names only and never guesses.
    // A framework that is not loaded yet links to Libraries; nothing is loaded here.
    type FrameworkChoice = { name: string; reference: string; loaded: boolean; library_id: string; locale: string };
    let frameworkChoices = $state<FrameworkChoice[]>([]);
    let frameworkChoicesLoading = false;
    let frameworkPickerOpen = $state(false);
    let frameworkPickerIndex = $state(-1);
    let frameworkNotLoaded = $state<FrameworkChoice | null>(null);
    // The list stays hidden until the user types, or asks for every framework.
    let frameworkShowAll = $state(false);

    function frameworkSearchWords(name: string, reference: string): string[] {
        const nameWords = name.toLowerCase().match(/[a-z0-9]+/g) ?? [];
        const words = [...nameWords, ...(reference.toLowerCase().match(/[a-z0-9]+/g) ?? [])];
        const initials = nameWords.filter((w) => /^[a-z]/.test(w)).map((w) => w[0]).join('');
        if (initials.length > 1) words.push(initials); // "Essential Cybersecurity Controls" -> "ecc"
        return words;
    }
    // Same rule as the backend suggestions: every typed word starts a framework word.
    function frameworkMatches(query: string, choice: { name: string; reference: string }): boolean {
        const typed = query.toLowerCase().match(/[a-z0-9]+/g) ?? [];
        const words = frameworkSearchWords(choice.name, choice.reference);
        return typed.every((t) => words.some((w) => w.startsWith(t)));
    }
    const frameworkMatchesShown = $derived(
        frameworkShowAll ? frameworkChoices
            : frameworkSearch.trim() ? frameworkChoices.filter((choice) => frameworkMatches(frameworkSearch, choice))
            : []
    );

    async function openFrameworkPicker() {
        if (!frameworkPickerOpen) frameworkShowAll = false;
        frameworkPickerOpen = true;
        // Refreshed on every open, so a library loaded meanwhile shows as available.
        if (frameworkChoicesLoading) return;
        frameworkChoicesLoading = true;
        try {
            const response = await sicoPostAction('framework_choices', {});
            const list = (response.data as Record<string, any>)?.framework_choices;
            if (Array.isArray(list)) frameworkChoices = list;
        } catch {
            // Typing the exact name still works; the list is retried on the next open.
        } finally {
            frameworkChoicesLoading = false;
        }
    }
    function pickFramework(choice: FrameworkChoice) {
        frameworkPickerOpen = false;
        frameworkPickerIndex = -1;
        if (!choice.loaded) {
            frameworkNotLoaded = choice; // Cannot be used until it is loaded from Libraries.
            return;
        }
        frameworkNotLoaded = null;
        frameworkSearch = choice.name;
    }
    function frameworkPickerKey(event: KeyboardEvent) {
        if (event.key === 'Escape') { frameworkPickerOpen = false; return; }
        if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
            event.preventDefault();
            frameworkPickerOpen = true;
            const count = frameworkMatchesShown.length;
            if (!count) return;
            const step = event.key === 'ArrowDown' ? 1 : -1;
            frameworkPickerIndex = (frameworkPickerIndex + step + count) % count;
            return;
        }
        if (event.key === 'Enter' && frameworkPickerOpen && frameworkPickerIndex >= 0 &&
            frameworkPickerIndex < frameworkMatchesShown.length) {
            event.preventDefault(); // Choose the highlighted name instead of submitting the form.
            pickFramework(frameworkMatchesShown[frameworkPickerIndex]);
        }
    }

    async function loadSicoAuthorizedFrameworkSource() {
        let cursor = '';
        let sourceDigest = '';
        let selectedFrameworkId = '';
        const rows: Record<string, any>[] = [];
        for (let page = 0; page < 200; page++) {
            const response = await sicoPostAction('framework_source_page', {
                framework_name: frameworkSearch.trim(), cursor
            });
            const part = (response.data as Record<string, any>)?.framework_source_page;
            if (!part) throw new Error('No authorized framework source was returned.');
            if (part.status !== 'partial' && part.status !== 'complete') {
                const candidates = Array.isArray(part.candidates) ? part.candidates.join(', ') : '';
                const suggestions = Array.isArray(part.suggestions) ? part.suggestions.map(String) : [];
                const typed = frameworkSearch.trim().toLowerCase();
                const notLoaded = frameworkChoices.find((c) => !c.loaded &&
                    (c.name.toLowerCase() === typed || c.reference.toLowerCase() === typed));
                if (!candidates && notLoaded) {
                    frameworkNotLoaded = notLoaded;
                    throw new Error(`"${notLoaded.name}" is in SICO's Libraries but is not loaded yet. Load it from Libraries first, then select it in the Framework field.`);
                }
                if (!candidates && suggestions.length) {
                    // Suggestions only: the user still has to choose the exact name.
                    throw new Error(`Framework "${frameworkSearch.trim()}" was not found in your SICO library. Did you mean: ${suggestions.join(' or ')}? Select it from the Framework list, then build again.`);
                }
                throw new Error('The exact selected framework could not be resolved using your SICO permissions.' + (candidates ? ` Authorized matches: ${candidates}` : ''));
            }
            if (!part.framework_id || !part.source_digest || !Array.isArray(part.requirements)) {
                throw new Error('Framework catalog did not include verified SICO source identifiers.');
            }
            if (sourceDigest && sourceDigest !== part.source_digest) {
                throw new Error('Framework library changed during retrieval; restart the draft.');
            }
            if (selectedFrameworkId && selectedFrameworkId !== part.framework_id) {
                throw new Error('The resolved framework changed during retrieval.');
            }
            sourceDigest = part.source_digest;
            selectedFrameworkId = part.framework_id;
            rows.push(...part.requirements);
            frameworkSourceSummary = `SICO authorized framework: ${rows.length}/${part.coverage.accessible_total} requirements loaded`;
            if (part.status === 'complete') {
                if (part.coverage.accessible_total === 0) {
                    throw new Error('The selected SICO framework has no requirements readable to this user.');
                }
                if (!part.coverage.complete || rows.length !== part.coverage.accessible_total) {
                    throw new Error('Framework source count mismatch. No coverage can be claimed.');
                }
                authorizedSourceRows = rows;
                authorizedFrameworkSource = {
                    framework_id: selectedFrameworkId,
                    matched_framework: part.matched_framework,
                    source_digest: sourceDigest,
                    accessible_total: rows.length,
                    complete_source_snapshot: true,
                    edition_independently_verified: false
                };
                return;
            }
            if (!part.next_cursor || part.next_cursor === cursor) {
                throw new Error('Framework source pagination did not advance.');
            }
            cursor = part.next_cursor;
        }
        throw new Error('Framework source is too large to load safely in one run.');
    }


    function draftScopeKey() {
        return JSON.stringify([organization.trim(), frameworkSearch.trim(), instruction.trim()]);
    }

    // One Qwen record per request: the same proven approach as the HTML runner.
    // No server-side GRC case/asset/risk writers are ever called by this path.
    const generationOrder = [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16];
    let qualityDrafts = $state<Record<string, any>[]>([]);
    let qualityIssues = $state<string[]>([]);
    let loadedOlderCheckpoint = $state(false);
    let targetDraftsPerActivity = $state(1);
    let currentGeneratingActivity = $state(0);
    let localCheckpointInfo = $state('');
    // UX-only generation diagnostics: the API and stored draft schema remain unchanged.
    type DraftAttempt = { activity: number; index: number; elapsed_seconds: number; outcome: 'accepted' | 'rejected'; detail: string };
    let attemptHistory = $state<DraftAttempt[]>([]);
    let nextAttemptBySlot = $state<Record<string, number>>({});
    // Last rejection code per slot; the next Resume sends it so the model learns why.
    let lastRejectionBySlot = $state<Record<string, unknown>>({});
    let lastAttemptInfo = $state('');

    // Only block a clearly conflicting explicit framework name in the objective.
    // An objective with no named framework, or multiple mentioned frameworks,
    // remains legal (e.g., a genuine cross-framework comparison).
    function frameworkNames(text: string): string[] {
        const value = text.toLowerCase();
        const detected: string[] = [];
        const tests: [string, RegExp][] = [
            ['NCA ECC', /\b(?:nca\s+)?ecc\b|essential cybersecurity controls/i],
            ['NCA CCC', /\b(?:nca\s+)?ccc\b|cloud cybersecurity controls/i],
            ['NIST CSF', /\bnist\s*(?:csf|cybersecurity framework)\b/i],
            ['ISO 27001', /\b(?:iso\s*(?:\/\s*iec)?\s*)?27001\b/i],
            ['CyberFundamentals', /cyber\s*fundamentals|\bcyfun\b/i],
            ['PDPL', /\bpdpl\b/i],
            ['SAMA CSF', /\bsama\s*(?:csf|cybersecurity framework)\b/i]
        ];
        for (const [label, pattern] of tests) if (pattern.test(value)) detected.push(label);
        return detected;
    }
    function explicitFrameworkConflict(): string {
        const selected = frameworkNames(frameworkSearch);
        const requested = frameworkNames(instruction);
        if (selected.length !== 1 || requested.length !== 1 || selected[0] === requested[0]) return '';
        return `Framework mismatch: you selected ${frameworkSearch.trim()}, but the objective names ${requested[0]}. Correct the framework or objective before generating.`;
    }
    function slotAttemptKey(step: number, index: number) {
        return `draft-${String(step).padStart(2, '0')}-${String(index).padStart(2, '0')}`;
    }
    function safeAttemptCounters(source: unknown): Record<string, number> {
        const result: Record<string, number> = {};
        if (!source || typeof source !== 'object' || Array.isArray(source)) return result;
        for (const [key, value] of Object.entries(source)) {
            if (/^draft-(?:0[1-9]|1[0-6])-(?:0[1-9]|1[0-2])$/.test(key) &&
                Number.isInteger(value) && Number(value) >= 0 && Number(value) <= 30) result[key] = Number(value);
        }
        return result;
    }
    function safeAttemptHistory(source: unknown): DraftAttempt[] {
        if (!Array.isArray(source)) return [];
        return source.slice(-20).filter((entry: any) =>
            Number.isInteger(entry?.activity) && entry.activity >= 1 && entry.activity <= 16 &&
            Number.isInteger(entry?.index) && entry.index >= 1 && entry.index <= 12 &&
            typeof entry?.elapsed_seconds === 'number' && entry.elapsed_seconds >= 0 && entry.elapsed_seconds < 3600 &&
            (entry?.outcome === 'accepted' || entry?.outcome === 'rejected') && typeof entry?.detail === 'string'
        ).map((entry: DraftAttempt) => ({ ...entry, detail: entry.detail.slice(0, 180) }));
    }
    function recordDraftAttempt(activity: number, index: number, elapsed_seconds: number,
        outcome: 'accepted' | 'rejected', detail: string) {
        const event = { activity, index, elapsed_seconds, outcome, detail: detail.slice(0, 180) };
        attemptHistory = [...attemptHistory.slice(-19), event];
        // Rejections stay in the request history for the reviewer; the status line stays calm.
        if (outcome === 'accepted') lastAttemptInfo = `Activity ${activity}, draft ${index}: accepted after ${elapsed_seconds}s.`;
    }
    // Fixed first pass: one substantive draft in each of the 13 AI work areas.
    // Framework, scope and setup are displayed separately as source-backed
    // scaffolds; they MUST NOT be counted as AI generated or assessed.
    const firstPassTarget = generationOrder.length;
    onMount(() => {
        // Same-tab recovery only. Nothing is stored in SICO business tables.
        try {
            const raw = sessionStorage.getItem('sico-ai-quality-draft-v7');
            if (!raw) return;
            const cp = JSON.parse(raw);
            if (cp?.schema !== 'sico-authenticated-quality-drafts-v7' || !Array.isArray(cp.items)) return;
            if (cp.items.length > 200 || cp.items.some((r: any) => !r?.draft?.draft_reference)) return;
            organization = String(cp.scope?.organization ?? '').slice(0, 150);
            frameworkSearch = String(cp.scope?.framework ?? '').slice(0, 150);
            instruction = String(cp.scope?.objective ?? '').slice(0, 4000);
            if (organization.length < 2 || frameworkSearch.length < 2 || instruction.length < 20) return;
            qualityDrafts = cp.items;
            qualityIssues = Array.isArray(cp.issues) ? cp.issues.slice(-30) : [];
            nextAttemptBySlot = safeAttemptCounters(cp.attempt_counters);
            attemptHistory = safeAttemptHistory(cp.attempt_history);
            if (attemptHistory.length) { const last = attemptHistory[attemptHistory.length - 1]; lastAttemptInfo = `Last request: activity ${last.activity}, ${last.outcome} after ${last.elapsed_seconds}s.`; }
            targetDraftsPerActivity = Math.max(1, Math.min(12, ...generationOrder.map(step =>
                cp.items.filter((r: any) => r.activity_number === step).length)));
            casePlan = safeCasePlan(cp.case_plan);
            draftedCaseScope = qualityScopeKey();
            lastRejectionBySlot = safeRejections(cp.rejections);
            // The selected framework (id and digest only): the save panel and the pre-assessment
            // show again. Its requirement rows are loaded again before any new generation.
            const source = cp.source;
            if (source && UUID_RE.test(String(source.framework_id ?? '')) && /^[0-9a-f]{64}$/.test(String(source.source_digest ?? ''))) {
                authorizedFrameworkSource = { ...source, complete_source_snapshot: false };
                frameworkSourceSummary = 'Framework restored from this tab; its requirements load again before generating.';
            }
            localCheckpointInfo = 'Recovered drafts from this browser tab. No model was called.';
            // The save panel: same scope again, then its plan and record links from SICO (no model call).
            const panel = cp.save_panel;
            if (authorizedFrameworkSource && panel && UUID_RE.test(String(panel.domain_id ?? ''))) {
                // Flow B endpoint: called only when the flag is on (handbook rule R6).
                void handbookLoaded.then(() => {
                    if (flowBEnabled) void restoreCaseSave(String(panel.domain_id), String(panel.risk_assessment_id ?? ''), String(panel.audit_id ?? ''));
                });
            }
        } catch { /* A corrupt or unavailable tab checkpoint is ignored. */ }
    });
    onMount(() => {
        // S2 fix A: the results live in the case; an old copy kept by this browser is removed, never restored.
        try { sessionStorage.removeItem(SCOPE_SOURCES_KEY); } catch { /* nothing kept */ }
        void loadHandbookCase(); void loadScopeOrganizations(); void loadUnderstandInputs();
    });
    const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
    function safeRejections(source: unknown): Record<string, unknown> {
        const out: Record<string, unknown> = {};
        if (!source || typeof source !== 'object') return out;
        for (const [ref, value] of Object.entries(source as Record<string, any>).slice(0, 80)) {
            const code = value?.failure_reason;
            if (/^draft-(?:0[1-9]|1[0-6])-(?:0[1-9]|1[0-2])$/.test(ref) && typeof code === 'string' && /^[a-z][a-z0-9_]{1,63}$/.test(code)) {
                out[ref] = { failure_reason: code };
            }
        }
        return out;
    }

    function qualityScopeKey() {
        return JSON.stringify([organization.trim(), frameworkSearch.trim(), instruction.trim()]);
    }
    function checkpointPayload(withScopeSources = false) {
        return {
            schema: 'sico-authenticated-quality-drafts-v7',
            ...(withScopeSources ? { scope_sources: scopeSourcesState() } : {}),
            scope: { organization: organization.trim(), framework: frameworkSearch.trim(), objective: instruction.trim() },
            source: authorizedFrameworkSource,
            items: qualityDrafts,
            target_per_activity: targetDraftsPerActivity,
            case_plan: casePlan,
            issues: qualityIssues,
            attempt_counters: nextAttemptBySlot,
            attempt_history: attemptHistory.slice(-20),
            rejections: lastRejectionBySlot,
            save_panel: saveScope && saveDomainId
                ? { domain_id: saveDomainId, risk_assessment_id: saveRiskAssessmentId, audit_id: saveAuditId } : null,
            business_records_written: false,
            full_framework_assessed: false,
            saved_in_browser_only: true
        };
    }
    function saveLocalDraftCheckpoint() {
        try {
            // sessionStorage keeps this draft in the current browser session;
            // users can download a JSON checkpoint for longer-term storage.
            sessionStorage.setItem('sico-ai-quality-draft-v7', JSON.stringify(checkpointPayload()));
            localCheckpointInfo = 'Progress saved in this browser session. Download a checkpoint to resume another day.';
        } catch { localCheckpointInfo = 'Browser storage is unavailable; download a checkpoint before leaving.'; }
    }
    function downloadQualityCheckpoint() {
        const url = URL.createObjectURL(new Blob([JSON.stringify(checkpointPayload(true), null, 2)], { type: 'application/json' }));
        try { const link = document.createElement('a'); link.href=url; link.download='SICO-AI-quality-case-checkpoint.json'; link.click(); }
        finally { URL.revokeObjectURL(url); }
    }
    async function importQualityCheckpoint(event: Event) {
        const input = event.currentTarget as HTMLInputElement;
        const file = input.files?.[0];
        if (!file || draftedCaseBusy) return;
        try {
            if (file.size > 3000000) throw new Error('Checkpoint file is too large.');
            const parsed = JSON.parse(await file.text());
            let items: Record<string, any>[];
            if (parsed?.schema === 'sico-authenticated-quality-drafts-v7' && Array.isArray(parsed?.items)) {
                // S2 fix A: Scope & sources results are kept in the case; a checkpoint's copy is never restored.
                if (!parsed.items.length && parsed.scope_sources !== undefined) {
                    draftedCaseNotice = 'Scope & sources results are kept in the case, not restored from a file. The checkpoint had no case drafts.';
                    draftedCaseError = '';
                    return;
                }
                if (parsed?.scope?.organization !== organization.trim() ||
                    parsed?.scope?.framework !== frameworkSearch.trim() ||
                    parsed?.scope?.objective !== instruction.trim()) {
                    throw new Error('The checkpoint belongs to different case inputs. Use those original inputs first.');
                }
                items = parsed.items;
            } else if (String(parsed?.schema ?? '').startsWith('sico-quality') && Array.isArray(parsed?.generated_items)) {
                // Existing HTML-runner v5 checkpoint: show it here without
                // claiming imported draft content passed this v7 generation.
                if (parsed.organization !== organization.trim() || parsed.framework !== frameworkSearch.trim())
                    throw new Error('HTML checkpoint organization/framework do not match the form.');
                items = parsed.generated_items.map((item: any) => ({ ...item, provenance: 'imported_html_review_required' }));
                loadedOlderCheckpoint = true;
            } else {
                throw new Error('Unsupported checkpoint. Select a SICO quality generator JSON checkpoint.');
            }
            if (items.length > 200 || items.some((r: any) =>
                !/^draft-(?:0[1-9]|1[0-6])-(?:0[1-9]|1[0-2])$/.test(r?.draft?.draft_reference ?? '') ||
                !r?.draft?.title || !r?.draft?.record_type || !r?.activity_number)) {
                throw new Error('Checkpoint contains invalid draft references or content.');
            }
            if (new Set(items.map((r: any) => r.draft.draft_reference)).size !== items.length)
                throw new Error('Checkpoint contains duplicate draft references.');
            qualityDrafts = items;
            // Older checkpoints have no plan and keep one draft per activity.
            casePlan = parsed?.schema === 'sico-authenticated-quality-drafts-v7' ? safeCasePlan(parsed.case_plan) : null;
            casePlanNote = '';
            targetDraftsPerActivity = parsed?.schema === 'sico-authenticated-quality-drafts-v7'
                ? Math.max(1, Math.min(12, Number(parsed.target_per_activity) || 1))
                : Math.max(1, Math.min(12, ...generationOrder.map(step => items.filter(r => r.activity_number === step).length)));
            qualityIssues = [];
            nextAttemptBySlot = parsed?.schema === 'sico-authenticated-quality-drafts-v7'
                ? safeAttemptCounters(parsed.attempt_counters) : {};
            attemptHistory = parsed?.schema === 'sico-authenticated-quality-drafts-v7'
                ? safeAttemptHistory(parsed.attempt_history) : [];
            lastAttemptInfo = attemptHistory.length
                ? `Previous request: ${attemptHistory[attemptHistory.length - 1].outcome} after ${attemptHistory[attemptHistory.length - 1].elapsed_seconds}s.` : '';
            draftedCaseScope = qualityScopeKey();
            draftedCaseStages = [];
            draftedCaseNotice = `Loaded ${items.length} drafts, not saved yet. Imported drafts require review before saving.`;
            draftedCaseError = '';
            saveLocalDraftCheckpoint();
        } catch (error) { draftedCaseError = error instanceof Error ? error.message : 'Checkpoint could not be loaded.'; }
        finally { input.value = ''; }
    }
    // A draft the quality gates reject is tried again at once, each time with the rejection
    // reason and a different focus; the gates never relax. After this many attempts in one run
    // it is set aside quietly ("needs review") and the run goes on; only the drafts that need
    // it as parent wait. Every attempt stays in the request history for the reviewer.
    const MAX_QUALITY_ATTEMPTS = 3;
    // A technical failure (timeout, model busy or down) is not about the draft: the same
    // request is sent again after a short wait, then the run stops with a plain message.
    const TECHNICAL_RETRY_DELAYS_MS = [5000, 15000];
    const MODEL_UNAVAILABLE_MESSAGE = 'The AI model is not answering right now, so generation is paused. All accepted drafts are kept. Choose "Resume automatic generation" in a few minutes.';
    function isContentRejection(error: unknown): boolean {
        const reason = (error as { rejection?: { failure_reason?: unknown } })?.rejection?.failure_reason;
        return typeof reason === 'string' && !/^(?:ai_)?provider_|timeout/.test(reason);
    }
    function waitMs(ms: number) { return new Promise<void>((resolve) => setTimeout(resolve, ms)); }
    // The calm end-of-run line: how many drafts are ready, how many need a reviewer.
    function runSummary(needsReview: Set<string>): string {
        const ready = casePlan ? planDoneCount() : qualityDrafts.length;
        const total = casePlan ? casePlan.total : Math.max(ready + needsReview.size, generationOrder.length * targetDraftsPerActivity);
        const waiting = Math.max(0, total - ready - needsReview.size);
        if (!needsReview.size && !waiting) return `${ready} of ${total} drafts ready. Review the drafts; framework assessment is not complete.`;
        return `${ready} of ${total} drafts ready, ${needsReview.size} need review` +
            (needsReview.size ? ` (${[...needsReview].sort().join(', ')})` : '') +
            (waiting ? `, ${waiting} wait for a draft that needs review` : '') +
            '. "Resume automatic generation" tries them again.';
    }
    function nextQualitySlot(skip: Set<string> = new Set()): { step: number, index: number, plan?: PlanSlot } | null {
        if (casePlan) {
            // Follow the plan in order; a draft waits until its parent draft exists.
            const done = new Set(qualityDrafts.map((r) => r.draft.draft_reference));
            for (const plan of casePlan.slots) {
                if (done.has(plan.draft_reference) || skip.has(plan.draft_reference)) continue;
                if (plan.parent_reference && !done.has(plan.parent_reference)) continue;
                return { step: plan.activity, index: plan.index, plan };
            }
            return null;
        }
        for (const step of generationOrder) {
            const existing = qualityDrafts.filter((r) => r.activity_number === step);
            if (existing.length < targetDraftsPerActivity) {
                const used = new Set(existing.map(r => r.draft.draft_reference));
                for (let index = 1; index <= targetDraftsPerActivity; index++) {
                    const ref = `draft-${String(step).padStart(2, '0')}-${String(index).padStart(2, '0')}`;
                    if (!used.has(ref) && !skip.has(ref))
                        return { step, index };
                }
            }
        }
        return null;
    }
    async function generateNewCaseDrafts(restart = false) {
        if (draftedCaseBusy) return;
        if (organization.trim().length < 2 || frameworkSearch.trim().length < 2 || instruction.trim().length < 20) {
            draftedCaseError = 'Enter organization, exact framework and assessment objective.';
            return;
        }
        const frameworkConflict = explicitFrameworkConflict();
        if (frameworkConflict) { draftedCaseError = frameworkConflict; return; }
        if (restart) {
            qualityDrafts = []; qualityIssues = []; loadedOlderCheckpoint = false; targetDraftsPerActivity = 1;
            nextAttemptBySlot = {}; lastRejectionBySlot = {}; attemptHistory = []; lastAttemptInfo = '';
            draftedCaseStages = []; draftedCaseScope = qualityScopeKey();
            authorizedFrameworkSource = null; authorizedSourceRows = []; frameworkSourceSummary = '';
            preAssessResult = null; preAssessError = '';
            saveScope = null; savePlan = null; savePreview = null; saveError = ''; saveNotice = ''; saveConfirmed = false;
            casePlan = null; casePlanNote = '';
        } else if (draftedCaseScope !== qualityScopeKey()) {
            draftedCaseError = 'The three inputs changed. Restore original inputs or start a new draft case.';
            return;
        }
        draftedCaseBusy = true; draftedCaseError=''; draftedCaseNotice=''; stopAfterPhase=false;
        try {
            if (!authorizedFrameworkSource || !authorizedSourceRows.length) await loadSicoAuthorizedFrameworkSource();
            // A new case reads its plan once; a case that already has drafts without a plan
            // (an older checkpoint) keeps one draft per activity.
            if (!casePlan && qualityDrafts.length === 0) {
                draftedCaseNotice = 'Reading the objective to plan how many drafts each activity needs…';
                await loadCasePlan();
                saveLocalDraftCheckpoint();
            }
            const rejectionsThisRun: Record<string, number> = {};
            const technicalFailures: Record<string, number> = {};
            const needsReview = new Set<string>();
            while (!stopAfterPhase && qualityScopeKey() === draftedCaseScope) {
                const slot = nextQualitySlot(needsReview);
                if (!slot) {
                    draftedCaseNotice = runSummary(needsReview);
                    break;
                }
                currentGeneratingActivity = slot.step;
                const dependencyMap: Record<number, number[]> = {
                    4: [2, 3], 5: [4], 6: [4, 5], 7: [3, 4, 6], 8: [2, 7],
                    9: [3, 4, 7], 10: [1, 3, 7, 9], 11: [9, 10], 12: [6, 7, 11],
                    13: [7, 9, 12], 14: [3, 10, 11, 13], 15: [6, 12, 14], 16: [3, 6, 10, 11, 12, 15]
                };
                const allowedActivities = new Set([slot.step, ...(dependencyMap[slot.step] ?? [])]);
                // Risk rating (2026-12-03): an asset draft also sends its classification and business
                // purpose (the anchors of the A6 impact rating) and its case-plan sentence.
                const assetProfile = (r: any) => r.activity_number === 4 ? {
                    proposed_attributes: (r.draft.proposed_attributes ?? [])
                        .filter((a: any) => ['information_classification', 'business_purpose'].includes(a?.field))
                        .map((a: any) => ({ field: a.field, proposed_value: String(a.proposed_value ?? '').slice(0, 180) })),
                    // The case plan's sentence for this asset: the preferred A6 impact source.
                    planned_quote: String(r.planned?.quote ?? '').slice(0, 600)
                } : {};
                const previous = qualityDrafts.filter((r) => allowedActivities.has(r.activity_number) &&
                    r?.draft?.status === 'new_unsaved_ai_draft_pending_verification').slice(-45).map((r) => ({
                    draft_reference: r.draft.draft_reference,
                    title: r.draft.title,
                    record_type: r.draft.record_type,
                    content: String(r.draft.content || '').slice(0, 220),
                    ...assetProfile(r)
                }));
                // A planned draft always sends its parent, even if it is older than the last 45.
                const parentRef = slot.plan?.parent_reference ?? '';
                if (parentRef && !previous.some((p) => p.draft_reference === parentRef)) {
                    const parent = qualityDrafts.find((r) => r.draft.draft_reference === parentRef);
                    if (parent) {
                        if (previous.length >= 45) previous.shift();
                        previous.push({ draft_reference: parent.draft.draft_reference, title: parent.draft.title,
                            record_type: parent.draft.record_type, content: String(parent.draft.content || '').slice(0, 220) });
                    }
                }
                // Only a source-backed SICO reference is selected; the backend
                // independently rechecks authorization before using it.
                // A planned review uses the requirement the backend search chose for its weakness;
                // without a plan, the framework's requirements in turn (unchanged).
                const plannedRef = slot.plan?.requirement_reference ?? '';
                const chosenRef = slot.step === 10
                    ? (plannedRef || String(authorizedSourceRows[(slot.index - 1) % authorizedSourceRows.length]?.reference ?? ''))
                    : '';
                const key = slotAttemptKey(slot.step, slot.index);
                // One model request at a time; each attempt of a slot uses the next focus.
                const attempt = Math.min(30, nextAttemptBySlot[key] ?? 0);
                const started = Date.now();
                draftedCaseNotice = casePlan
                    ? `Generating draft ${planDoneCount() + 1} of ${casePlan.total} (${ACTIVITY_LABELS[slot.step] ?? 'activity ' + slot.step}${slot.plan?.subject ? ': ' + slot.plan.subject : ''}). One request at a time; accepted drafts are preserved.`
                    : `Generating activity ${slot.step} of 16, draft ${slot.index}. One request at a time; accepted drafts are preserved.`;
                try {
                    const response = await sicoPostAction('quality_draft_one', {
                        organization_name: organization.trim(), framework_name: frameworkSearch.trim(),
                        problem: instruction.trim(), activity_number: String(slot.step),
                        draft_index: String(slot.index), source_digest: String(authorizedFrameworkSource?.source_digest ?? ''),
                        requirement_reference: chosenRef, previous_drafts: JSON.stringify(previous),
                        focus_attempt: String(attempt),
                        previous_rejection: JSON.stringify(lastRejectionBySlot[key] ?? null),
                        planned_subject: slot.plan?.subject ?? '',
                        planned_quote: slot.plan?.quote ?? '',
                        parent_reference: parentRef,
                        criterion_reference: slot.step === 11 ? plannedRef : '',
                        in_case_plan: slot.plan ? 'true' : '',
                        stated_weaknesses: JSON.stringify(slot.plan ? casePlan?.weaknesses ?? [] : [])
                    });
                    const item = (response.data as Record<string, any>)?.quality_draft_one;
                    if (!item || item.quality_contract_checked !== true || item.business_records_written !== false ||
                        item.activity_number !== slot.step || !item.draft?.draft_reference ||
                        item.draft.draft_reference !== key) {
                        throw new Error('The generated draft failed validation; previous drafts are preserved.');
                    }
                    const elapsed = Math.round((Date.now() - started) / 1000);
                    nextAttemptBySlot = { ...nextAttemptBySlot, [key]: Math.min(30, attempt + 1) };
                    const { [key]: _accepted, ...remainingRejections } = lastRejectionBySlot;
                    lastRejectionBySlot = remainingRejections;
                    recordDraftAttempt(slot.step, slot.index, elapsed, 'accepted', 'Draft validated');
                    technicalFailures[key] = 0;
                    qualityDrafts = [...qualityDrafts, item];
                    draftedCaseNotice = `Generated ${qualityDrafts.filter(r => r.provenance === 'qwen_quality_single_authenticated_v7').length} new quality-checked drafts. Last request: ${elapsed}s. Source: ${authorizedSourceRows.length} authorized requirements. Not saved yet: review, then save from “Review & save to SICO”.`;
                    saveLocalDraftCheckpoint();
                } catch (error) {
                    const elapsed = Math.round((Date.now() - started) / 1000);
                    const message = error instanceof Error ? error.message : 'Draft generation request failed.';
                    if ((error as { sessionExpired?: boolean })?.sessionExpired) {
                        // Not a model rejection: keep this slot's focus and attempt count, so
                        // Resume after signing in retries the same request.
                        draftedCaseError = message;
                        saveLocalDraftCheckpoint();
                        break;
                    }
                    if (!isContentRejection(error)) {
                        // Technical: same request again after a short wait (same focus, the
                        // draft was not judged); then a plain message instead of an error code.
                        recordDraftAttempt(slot.step, slot.index, elapsed, 'rejected', `Technical: ${message}`);
                        const failures = (technicalFailures[key] ?? 0) + 1;
                        technicalFailures[key] = failures;
                        saveLocalDraftCheckpoint();
                        if (failures > TECHNICAL_RETRY_DELAYS_MS.length) {
                            draftedCaseNotice = MODEL_UNAVAILABLE_MESSAGE;
                            break;
                        }
                        draftedCaseNotice = 'The AI model is busy. Trying again in a few seconds…';
                        await waitMs(TECHNICAL_RETRY_DELAYS_MS[failures - 1]);
                        continue;
                    }
                    // The quality gates rejected the draft: the next attempt gets the reason and
                    // a different focus. Logged for the reviewer, not shown as an error.
                    nextAttemptBySlot = { ...nextAttemptBySlot, [key]: Math.min(30, attempt + 1) };
                    const rejection = (error as { rejection?: unknown })?.rejection;
                    if (rejection) lastRejectionBySlot = { ...lastRejectionBySlot, [key]: rejection };
                    recordDraftAttempt(slot.step, slot.index, elapsed, 'rejected', message);
                    qualityIssues = [...qualityIssues.slice(-29), `Activity ${slot.step}: ${message} (${elapsed}s)`];
                    rejectionsThisRun[key] = (rejectionsThisRun[key] ?? 0) + 1;
                    if (rejectionsThisRun[key] >= MAX_QUALITY_ATTEMPTS) needsReview.add(key);
                    saveLocalDraftCheckpoint();
                }
            }
        } catch (error) {
            draftedCaseError = error instanceof Error ? error.message : 'Generation failed; previous drafts remain.';
        } finally { draftedCaseBusy = false; currentGeneratingActivity = 0; saveLocalDraftCheckpoint(); }
    }

    function downloadAuthorizedRequirementSource() {
        if (!authorizedFrameworkSource?.complete_source_snapshot || !authorizedSourceRows.length) return;
        const payload = {
            schema: 'sico-user-exported-authorized-framework-requirements-v1',
            source_status: 'read_from_SICO_under_current_logged_in_user',
            source: authorizedFrameworkSource,
            requirements: authorizedSourceRows,
            official_edition_independently_verified: false,
            compliance_assessment_completed: false,
            business_records_written: false
        };
        const url = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' }));
        try {
            const a = document.createElement('a');
            a.href = url; a.download = 'SICO-authorized-framework-source-READ-ONLY.json'; a.click();
        } finally { URL.revokeObjectURL(url); }
    }

    function downloadCaseDraft() {
        if (!draftedCaseStages.length) return;
        const caseDraft = {
            schema: 'sico-unsaved-case-drafts-v1', organization_name: organization.trim(),
            framework_name: frameworkSearch.trim(), objective: instruction.trim(),
            generated_activity_count: draftedCaseStages.length,
            authorized_framework_source: authorizedFrameworkSource,
            authorized_requirements: authorizedFrameworkSource?.complete_source_snapshot ? authorizedSourceRows : [],
            authorized_requirements_not_compliance_verdict: true,
            business_records_written: false,
            note: 'Unverified hypothetical drafts. No GRC database records created.',
            activities: draftedCaseStages
        };
        const url = URL.createObjectURL(new Blob([JSON.stringify(caseDraft, null, 2)], { type: 'application/json' }));
        try {
            const a = document.createElement('a');
            a.href = url; a.download = 'SICO-new-GRC-case-DRAFT.json'; a.click();
        } finally { URL.revokeObjectURL(url); }
    }

    let creationBusy = $state(false);
    let creationError = $state('');
    let creationNotice = $state('');
    let creationChoices = $state<Record<string, any> | null>(null);
    let confirmCaseCreation = $state(false);
    let caseSaved = $state(false);
    let stageBusy = $state(false);
    let stageNotice = $state('');
    let stageError = $state('');
    let stageConfirmed = $state(false);
    let stageHumanFacts = $state('');
    let frameworkBusinessContext = $state('');
    let frameworkBatchSize = $state(2);
    let fullReview = $state<ReviewCheckpoint | null>(null);
    let fullReviewBusy = $state(false);
    let fullReviewAutomatic = $state(false);
    let fullReviewPause = $state(false);
    let fullReviewError = $state('');
    let fullReviewNotice = $state('');
    let fullReviewCandidates = $state<string[]>([]);
    let fullReviewShown = $state(8);
    const fullReviewPercent = $derived(fullReview?.coverage.accessible_total
        ? Math.round(fullReview.coverage.reviewed_through * 10000 / fullReview.coverage.accessible_total) / 100 : 0);
    const visibleFrameworkReviews = $derived(fullReview?.requirement_reviews.slice(0, fullReviewShown) ?? []);

    function currentFrameworkScope(): ReviewScope {
        return {
            organization_name: organization.trim(), framework_name: frameworkSearch.trim(),
            problem: instruction.trim(), business_context: frameworkBusinessContext.trim()
        };
    }

    function changedFrameworkInputs() {
        // A running model request is allowed to finish, but later batches will
        // not silently mix updated inputs with an earlier signed cursor.
        fullReviewPause = true;
        if (fullReview) fullReviewNotice = 'Inputs changed. Restore the original inputs to resume, or explicitly start a new review.';
    }

    async function runFullFrameworkReview(automatic: boolean, restart = false) {
        if (fullReviewBusy) return;
        const scope = currentFrameworkScope();
        if (scope.organization_name.length < 2 || scope.organization_name.length > 150 ||
            scope.framework_name.length < 2 || scope.framework_name.length > 150 ||
            scope.problem.length < 20 || scope.problem.length > 4000 ||
            scope.business_context.length > 1200) {
            fullReviewError = 'Enter the organization, exact framework and assessment objective in the three fields above.';
            return;
        }
        if (restart) {
            fullReview = null;
            fullReviewCandidates = [];
            fullReviewShown = 8;
        } else if (fullReview && scopeKey(fullReview.scope) !== scopeKey(scope)) {
            fullReviewError = 'These inputs differ from the existing checkpoint. Restore them, or click Start new review.';
            return;
        }
        if (fullReview?.coverage.complete) return;
        fullReviewBusy = true;
        fullReviewAutomatic = automatic;
        fullReviewPause = false;
        fullReviewError = '';
        fullReviewNotice = '';
        try {
            do {
                if (fullReviewPause || scopeKey(currentFrameworkScope()) !== scopeKey(scope)) break;
                const result = await sicoPostAction('ai_framework_batch', {
                    organization_name: scope.organization_name,
                    framework_name: scope.framework_name,
                    problem: scope.problem,
                    framework_business_context: scope.business_context,
                    framework_batch_size: String(frameworkBatchSize),
                    framework_cursor: fullReview?.next_cursor ?? ''
                });
                const response = (result.data as Record<string, any>)?.ai_framework_batch;
                const batch = response?.framework_batch;
                if (!batch) throw new Error('No framework review was returned.');
                if (batch.status !== 'partial' && batch.status !== 'complete') {
                    fullReviewCandidates = Array.isArray(batch.candidate_frameworks)
                        ? batch.candidate_frameworks.map(String).slice(0, 8) : [];
                    throw new Error('An exact authorized framework and accessible requirement list could not be found. Check the name and edition.');
                }
                if (scopeKey(currentFrameworkScope()) !== scopeKey(scope)) {
                    throw new Error('Inputs changed during generation. This batch was not appended. Return to the original inputs and retry.');
                }
                fullReview = applyFrameworkBatch(fullReview, scope, batch);
            } while (automatic && !fullReviewPause && !fullReview?.coverage.complete);
            if (fullReview?.coverage.complete) {
                fullReviewNotice = 'All accessible assessable requirements have provisional reviews. Export the checkpoint and arrange evidence-based human verification.';
            } else if (fullReviewPause) {
                fullReviewNotice = 'Paused after the current batch. Export the checkpoint before refreshing the page.';
            } else if (fullReview) {
                fullReviewNotice = 'Batch completed. Continue when ready, or export a checkpoint.';
            }
        } catch (error) {
            fullReviewError = error instanceof Error ? error.message : 'The current generation batch failed. Earlier reviews are preserved.';
        } finally {
            fullReviewBusy = false;
            fullReviewAutomatic = false;
        }
    }


    async function prepareNewGrcCase() {
        if (creationBusy || preparedWorkflow || caseSaved) return;
        if (organization.trim().length < 2 || frameworkSearch.trim().length < 2 || instruction.trim().length < 20) {
            creationError = 'Enter an organization, exact loaded framework and objective of at least 20 characters.';
            return;
        }
        creationBusy = true;
        creationError = '';
        creationNotice = '';
        try {
            // This already exists in +page.server.ts and invokes the authenticated,
            // permission-checked Django lifecycle intake. No parallel GRC writer.
            const response = await sicoPostAction('lifecycle_intake', {
                organization_name: organization.trim(),
                framework_name: frameworkSearch.trim(),
                problem: instruction.trim(),
                skip_legacy_generation: 'yes',
                selected_framework_id: frameworkConfirmation,
                selected_organization_id: organizationConfirmation
            });
            const data = response.data as Record<string, any>;
            if (data?.lifecycle_choices) {
                creationChoices = data.lifecycle_choices;
                creationNotice = 'Choose the exact authorized organization/framework record before creating a case.';
                return;
            }
            const prepared = data?.workflow_prepared;
            if (!prepared?.engagement_id || !prepared?.prepared_digest || !prepared?.review?.operation_payload) {
                throw new Error('The original SICO case-setup service did not provide a verified review.');
            }
            preparedWorkflow = prepared;
            activeEngagement = String(prepared.engagement_id);
            lifecycleProgress = prepared.lifecycle ?? null;
            recordedApproval = null;
            confirmCaseCreation = false;
            creationChoices = null;
            creationNotice = 'New assessment, scope and optional risk assessment are PREPARED through SICO. Review the exact creation plan before approving.';
        } catch (err) {
            creationError = err instanceof Error ? err.message : 'Unable to prepare this new GRC case.';
        } finally {
            creationBusy = false;
        }
    }

    async function approveAndCreateCase() {
        if (creationBusy || caseSaved || !confirmCaseCreation || !preparedWorkflow?.engagement_id || !preparedWorkflow?.prepared_digest) return;
        creationBusy = true;
        creationError = '';
        try {
            // The existing SvelteKit action independently obtains server-side approval.
            // If its restricted case writer is enabled, it commits the SAME reviewed
            // payload through the existing atomic GRC service. Otherwise no case is saved.
            const response = await sicoPostAction('workflow_approve', {
                engagement_id: String(preparedWorkflow.engagement_id),
                prepared_digest: String(preparedWorkflow.prepared_digest),
                confirm_reviewed: 'yes'
            });
            const data = response.data as Record<string, any>;
            recordedApproval = data?.workflow_approved ?? null;
            if (data?.workflow_committed?.business_records_written === true) {
                caseSaved = true;
                lifecycleProgress = data.workflow_committed.lifecycle ?? lifecycleProgress;
                creationNotice = 'SICO confirmed new assessment records were created through its original GRC service.';
            } else {
                creationError = String(data?.workflow_error ?? 'Approval recorded, but the GRC case writer is disabled or saving was not independently verified. No case is claimed to be created.');
            }
        } catch (err) {
            creationError = err instanceof Error ? err.message : 'Case creation could not be verified; do not submit a duplicate.';
        } finally {
            creationBusy = false;
        }
    }

    async function prepareNextRealGrcStage() {
        if (stageBusy || !caseSaved || !activeEngagement || lifecycleProposal) return;
        stageBusy = true;
        stageError = '';
        stageNotice = '';
        try {
            const response = await sicoPostAction('lifecycle_next', {
                engagement_id: activeEngagement,
                human_facts: stageHumanFacts.trim().slice(0, 1200)
            });
            const result = (response.data as Record<string, any>)?.lifecycle_next;
            if (!result) throw new Error('No verified lifecycle result was returned.');
            lifecycleProgress = result.lifecycle ?? lifecycleProgress;
            if (result.status === 'prepared_for_human_review' && result.review?.operation_payload) {
                lifecycleProposal = result;
                stageConfirmed = false;
                lifecycleApproval = null;
                stageNotice = `The ${result.stage} operation is prepared using SICO's existing GRC service. Nothing has been saved yet.`;
            } else {
                stageError = String(result.reason ?? result.questions?.join(' ') ?? 'More information or permission is needed before a new record can be prepared.');
            }
        } catch (err) {
            stageError = err instanceof Error ? err.message : 'The GRC stage could not be prepared.';
        } finally {
            stageBusy = false;
        }
    }

    async function approveNextRealGrcStage() {
        if (stageBusy || !stageConfirmed || !lifecycleProposal?.prepared_digest || !activeEngagement) return;
        stageBusy = true;
        stageError = '';
        try {
            const response = await sicoPostAction('lifecycle_stage_approve', {
                engagement_id: activeEngagement,
                stage: String(lifecycleProposal.stage),
                prepared_digest: String(lifecycleProposal.prepared_digest),
                confirm_reviewed: 'yes'
            });
            lifecycleApproval = (response.data as Record<string, any>)?.lifecycle_stage_approved ?? null;
            stageNotice = lifecycleApproval?.commit_enabled === true
                ? 'Human approval recorded. A separate click is required to create this new GRC record.'
                : 'Approval recorded, but this GRC writer is disabled. No business records were created.';
        } catch (err) {
            stageError = err instanceof Error ? err.message : 'Stage approval failed.';
        } finally {
            stageBusy = false;
        }
    }

    async function commitNextRealGrcStage() {
        if (stageBusy || !lifecycleApproval?.approved || lifecycleApproval?.commit_enabled !== true || !lifecycleProposal || !activeEngagement) return;
        stageBusy = true;
        stageError = '';
        try {
            const response = await sicoPostAction('lifecycle_stage_commit', {
                engagement_id: activeEngagement,
                stage: String(lifecycleProposal.stage),
                prepared_digest: String(lifecycleProposal.prepared_digest),
                confirm_reviewed: 'yes'
            });
            const result = (response.data as Record<string, any>)?.lifecycle_stage_committed;
            if (result?.business_records_written !== true) throw new Error('Original SICO service did not verify that the record was saved.');
            lifecycleProgress = result.lifecycle ?? lifecycleProgress;
            stageNotice = `New ${lifecycleProposal.stage} records were saved through SICO's existing GRC service.`;
            lifecycleProposal = null;
            lifecycleApproval = null;
            stageConfirmed = false;
        } catch (err) {
            stageError = err instanceof Error ? err.message : 'Stage save could not be verified; do not repeat blindly.';
        } finally {
            stageBusy = false;
        }
    }

    function downloadFullReview() {
        if (!fullReview || fullReviewBusy) return;
        const blob = new Blob([JSON.stringify(fullReview, null, 2)], { type: 'application/json' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `SICO_Activity1_v3_checkpoint_${new Date().toISOString().replace(/[:.]/g, '-')}.json`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
        fullReviewNotice = 'Checkpoint exported to your device. Keep it private: it contains your assessment context and draft responses.';
    }

    async function importFullReview(event: Event) {
        if (fullReviewBusy) return;
        const field = event.currentTarget as HTMLInputElement;
        const file = field.files?.[0];
        if (!file) return;
        try {
            if (file.size > 6 * 1024 * 1024) throw new Error('Checkpoint exceeds the 6 MB import limit.');
            const parsed = validateCheckpoint(JSON.parse(await file.text()));
            // Restore the exact previous inputs before allowing a signed-cursor continuation.
            organization = parsed.scope.organization_name;
            frameworkSearch = parsed.scope.framework_name;
            instruction = parsed.scope.problem;
            frameworkBusinessContext = parsed.scope.business_context;
            fullReview = parsed;
            fullReviewShown = 8;
            fullReviewCandidates = [];
            fullReviewError = '';
            fullReviewNotice = 'Imported an unverified, client-held draft. The backend will re-check the signed cursor, permissions and framework inventory on the next batch.';
        } catch (error) {
            fullReviewError = error instanceof Error ? error.message : 'Checkpoint could not be imported.';
        } finally {
            field.value = '';
        }
    }

    function clearStaleCase() {
        generatedSixteen = [];
        generatedFor = '';
        sixteenError = '';
        caseSaveNotice = '';
        preparedWorkflow = null;
        recordedApproval = null;
        lifecycleProgress = null;
        activeEngagement = '';
    }

    async function sicoPostAction(action: string, data: Record<string, string>) {
        const payload = new FormData();
        for (const [key, value] of Object.entries(data)) payload.set(key, value);
        const res = await fetch(`?/${action}`, {
            method: 'POST', body: payload, headers: { accept: 'application/json' }
        });
        const parsed = deserialize(await res.text());
        // An expired session arrives in two ways: the server hooks redirect this action to
        // /login, or another request found it first, the cookie is gone and the action
        // answers 401. Both get one clear message; accepted drafts stay in this tab's
        // sessionStorage checkpoint.
        if ((parsed.type === 'redirect' && parsed.location.startsWith('/login')) ||
            (parsed.type === 'failure' && parsed.status === 401)) {
            throw Object.assign(new Error('Your SICO session has expired. Sign in again, then open SICO AI and choose "Resume automatic generation". Accepted drafts are kept in this browser tab.'), { sessionExpired: true });
        }
        if (parsed.type !== 'success') {
            const body = parsed.type === 'failure' ? (parsed.data as Record<string, any>) : null;
            const failure = new Error(String(body?.case_draft_error ?? body?.source_error ?? body?.framework_batch_error ?? body?.control_error ?? body?.ai_sixteen_error ?? body?.lifecycle_error ?? body?.workflow_error ?? body?.pre_assessment_error ?? body?.case_save_error ?? body?.scope_sources_error ?? body?.understand_error ?? body?.discover_error ?? body?.handbook_error ?? 'The requested operation could not finish.'));
            // Allowlisted rejection codes only (quality_draft_one); unused by other actions.
            if (body?.rejection) Object.assign(failure, { rejection: body.rejection });
            throw failure;
        }
        return parsed;
    }

    // ---- Scope & sources (read-only) --------------------------------------------------------
    async function scopeSourcesCall(fields: Record<string, string>) {
        const response = await sicoPostAction('scope_sources', fields);
        return (response.data as Record<string, any>)?.scope_sources ?? null;
    }
    async function scopeSourcesRun(task: () => Promise<void>) {
        if (ssBusy) return;
        ssBusy = true; ssError = '';
        try { await task(); } catch (error) {
            ssError = error instanceof Error ? error.message : 'The scope could not be read.';
        } finally { ssBusy = false; }
    }
    function loadScopeOrganizations() {
        return scopeSourcesRun(async () => {
            ssOrgs = (await scopeSourcesCall({ action: 'organizations' }))?.organizations ?? [];
        });
    }
    function scopeDepartments(): Record<string, any>[] {
        return ssOrgs.find((o) => o.id === ssDomainId)?.departments ?? [];
    }
    // ---- Section checkpoint (browser only, no model call) ---------------------------------------
    function scopeSourcesState(): ScopeSourcesState {
        return {
            schema: SCOPE_SOURCES_SCHEMA, domain_id: ssDomainId, perimeter_id: ssPerimeterId, framework_id: unFrameworkId,
            assessment_type: unType, custom_type: unCustomType, purpose: unPurpose,
            scope_result: ssResult, scope_preview: ssPreview,
            understand_drafts: unDrafts, understand_progress: unProgress, understand_step: unStep, understand_total: unTotal,
            assumptions: dsAssumptions, assumption_edits: dsEdits, plans: dsPlans, planned: dsPlanned,
            discovery_result: dsResult, discovery_progress: dsProgress, discovery_step: dsStep, discovery_total: dsTotal,
            busy: unBusy || dsBusy
        };
    }
    function scopeHasResults(): boolean {
        return hasScopeResults({ understand_drafts: unDrafts, plans: dsPlans, planned: dsPlanned, discovery_result: dsResult });
    }
    function clearScopeResults() {
        ssPreview = null; unDrafts = []; unProgress = ''; unStep = 0; unTotal = 0; unError = '';
        dsPlans = []; dsPlanned = []; dsResult = null; dsProgress = ''; dsStep = 0; dsTotal = 0; dsError = ''; dsOpenUnit = '';
        ssNotice = '';
    }
    // A change of organization, scope or framework clears the results of the old selection: asked first.
    // bind:value has already set the new value when this runs; cancelling puts the old one back.
    function changeScopeSelection(field: 'domain' | 'perimeter' | 'framework', event: Event) {
        const select = event.currentTarget as HTMLSelectElement;
        const before = ssCommitted[field];
        if (select.value === before) return;
        if (scopeHasResults() && !confirm(SCOPE_CLEAR_MESSAGE)) {
            select.value = before;
            if (field === 'domain') ssDomainId = before; else if (field === 'perimeter') ssPerimeterId = before; else unFrameworkId = before;
            return;
        }
        clearScopeResults();
        if (field === 'domain') ssPerimeterId = '';
        ssCommitted = { domain: ssDomainId, perimeter: ssPerimeterId, framework: unFrameworkId };
        if (field !== 'framework') resolveScopeSources();
    }
    // The file list of the case's scope is read again (code, no model) when the page has none.
    function resolveFilesQuietly() {
        if (ssResult || !ssDomainId) return;
        void scopeSourcesRun(async () => {
            ssResult = await scopeSourcesCall({ action: 'resolve', domain_id: ssDomainId, perimeter_id: ssPerimeterId, case_id: hbCase?.id ?? '' });
        });
    }
    function resolveScopeSources() {
        ssResult = null; ssPreview = null;
        dsResult = null; dsPlans = []; dsPlanned = []; dsProgress = '';  // checks of another scope are not shown
        if (!ssDomainId) return;
        void scopeSourcesRun(async () => {
            ssResult = await scopeSourcesCall({ action: 'resolve', domain_id: ssDomainId, perimeter_id: ssPerimeterId, case_id: hbCase?.id ?? '' });
        });
    }
    function previewScopeFile(evidenceId: string) {
        void scopeSourcesRun(async () => {
            ssPreview = await scopeSourcesCall({ action: 'preview', domain_id: ssDomainId, perimeter_id: ssPerimeterId,
                evidence_id: evidenceId, case_id: hbCase?.id ?? '' });
        });
    }
    // ---- Handbook steps 1-2: case, objective, mandate ------------------------------------------
    async function handbookCall(payload: Record<string, unknown>) {
        const response = await sicoPostAction('handbook_case', { payload: JSON.stringify(payload) });
        return ((response.data as Record<string, any>)?.handbook_case ?? {}) as Record<string, any>;
    }
    async function handbookRun(task: () => Promise<void>) {
        if (hbBusy) return;
        hbBusy = true; hbError = ''; hbNotice = '';
        try { await task(); } catch (error) {
            hbError = error instanceof Error ? error.message : 'The case could not be updated.';
        } finally { hbBusy = false; }
    }
    function applyHandbookCase(c: Record<string, any> | null) {
        const wasInForce = mandateInForce;
        hbCase = c;
        if (!c) return;
        // S2 fix B: after "Request changes" the form holds the previous request (not an older AI draft).
        const sent = c.mandate;
        if (sent?.status === 'change_requested' && hbPrefilled !== `${sent.flow_id}:${sent.events.length}`) {
            hbPrefilled = `${sent.flow_id}:${sent.events.length}`;
            hbFields = { ...(sent.fields ?? {}) };
            hbApproverId = sent.approver_id ?? hbApproverId;
            hbValidUntil = sent.valid_until ?? hbValidUntil;
        }
        applyStepsState(c);
        if (!c.objective && c.objective_draft && !hbObjective) {
            hbObjective = c.objective_draft.objective ?? '';
            hbOutputs = (c.objective_draft.expected_outputs ?? []).join('\n');
            hbRemovedObjective = c.objective_draft.removed ?? [];
        }
        if (c.mandate_draft && !hbRemovedMandate.length && !c.mandate) hbRemovedMandate = c.mandate_draft.removed ?? [];
        if (c.mandate_draft && !Object.values(hbFields).some((v) => v)) hbFields = { ...(c.mandate_draft.fields ?? {}) };
        if (c.mandate?.approver_id && !hbApproverId) hbApproverId = c.mandate.approver_id;
        if (c.mandate?.fields && !Object.values(hbFields).some((v) => v)) hbFields = { ...c.mandate.fields };
        for (const [name, labels] of Object.entries(MANDATE_PARTS)) {  // the two concrete fields start as their parts
            if (!(hbFields[name] ?? '').trim()) hbFields = { ...hbFields, [name]: labels.map((l) => `${l} `).join('\n') };
        }
        if (c.mandate_in_force) {
            // Scope & sources reads the case's organization and framework only.
            const org = c.inputs.organization.id, fw = c.inputs.framework.id;
            if (ssDomainId !== org || unFrameworkId !== fw) {
                clearScopeResults(); ssResult = null; ssDomainId = org; ssPerimeterId = ''; unFrameworkId = fw;
                ssCommitted = { domain: org, perimeter: '', framework: fw };
            }
            unType = c.inputs.assessment_type.id;
            unCustomType = c.inputs.assessment_type.id === 'custom' ? c.inputs.assessment_type.label : '';
            unPurpose = c.inputs.objective_text ?? '';  // the user's own text (never evidence)
            if (!wasInForce) void loadScopeOrganizations();  // departments are listed only under the mandate
        }
    }
    async function loadHandbookCase() {
        try {
            await handbookRun(async () => {
                const data = await handbookCall({ action: 'get' });
                hbChoices = data;
                flowBEnabled = Boolean(data.flow_b_enabled);
                applyHandbookCase(data.case ?? null);
            });
        } finally { resolveHandbookLoaded(); }
    }
    function startHandbookCase() {
        void handbookRun(async () => {
            const data = await handbookCall({ action: 'start', domain_id: hbDomainId, framework_id: hbFrameworkId,
                assessment_type: hbType, custom_type: hbCustomType.trim(), objective_text: hbObjectiveText.trim() });
            hbObjective = ''; hbOutputs = ''; hbFields = {}; hbApproverId = ''; hbRemovedObjective = []; hbRemovedMandate = [];
            resetStepForms();
            applyHandbookCase(data.case);
            hbNotice = 'Case started and saved in SICO. Nothing about the organization was read.';
        });
    }
    function startNewHandbookCase() {
        if (hbBusy || !confirm('Start a new case? The current case stays saved in SICO; the page switches to a new one, which needs its own objective and mandate.')) return;
        hbCase = null; hbObjective = ''; hbOutputs = ''; hbFields = {}; hbApproverId = ''; hbSponsorRole = '';
        hbValidUntil = ''; hbNotes = ''; hbRemovedObjective = []; hbRemovedMandate = []; hbNotice = '';
        resetStepForms();
    }
    // Forms of steps 3-7 belong to one case: a new case starts them empty.
    function resetStepForms() {
        pfAssumptions = ''; pfDrop = []; rgRationale = ''; rgOwner = ''; rgQuestions = ''; rgDecisions = {};
        scFields = {}; scNotes = ''; scPrefilled = ''; crEdits = {}; s2Error = ''; s2Notice = '';
        gvPick = []; gvDrop = []; gvObs = ''; gvUnknowns = ''; gvGaps = ''; dcDrop = []; dcObs = '';
        asDecisions = {}; asPick = []; asKeep = []; asObs = ''; clRule = {}; clBasis = null; clEdits = {};
        rcStakeholders = []; rcActivities = []; rcNewRole = ''; rcNewUser = ''; plStart = ''; plForm = null;
        unDrafts = []; unProgress = ''; dsPlans = []; dsPlanned = []; dsResult = null; dsProgress = '';
    }
    function draftHandbookObjective() {
        void handbookRun(async () => {
            const data = await handbookCall({ action: 'draft_objective', case_id: hbCase?.id });
            hbObjective = data.draft?.objective ?? '';
            hbOutputs = (data.draft?.expected_outputs ?? []).join('\n');
            hbRemovedObjective = data.draft?.removed ?? [];
            applyHandbookCase(data.case);
            hbNotice = 'AI draft from your inputs only. Edit it, then approve it: a draft is not an approval.';
        });
    }
    function approveHandbookObjective() {
        void handbookRun(async () => {
            const outputs = hbOutputs.split('\n').map((x) => x.trim()).filter(Boolean);
            const data = await handbookCall({ action: 'approve_objective', case_id: hbCase?.id, text: hbObjective.trim(),
                expected_outputs: outputs });
            hbRemovedObjective = [];
            applyHandbookCase(data.case);
            hbNotice = 'Objective approved by you and saved in SICO.';
        });
    }
    function draftHandbookMandate() {
        void handbookRun(async () => {
            const data = await handbookCall({ action: 'draft_mandate', case_id: hbCase?.id, approver_id: hbApproverId,
                sponsor_role: hbSponsorRole.trim() });
            hbFields = { ...(data.draft?.fields ?? {}) };
            hbRemovedMandate = data.draft?.removed ?? [];
            applyHandbookCase(data.case);
            hbNotice = 'AI draft of the request. Complete and check every field; only the approver can accept it.';
        });
    }
    function submitHandbookMandate() {
        void handbookRun(async () => {
            const data = await handbookCall({ action: 'submit_mandate', case_id: hbCase?.id, approver_id: hbApproverId,
                fields: hbFields, valid_until: hbValidUntil, notes: hbNotes.trim() });
            hbRemovedMandate = []; hbNotes = '';
            applyHandbookCase(data.case);
            hbNotice = `Mandate request ${data.case?.mandate?.ref_id ?? ''} submitted. The approver decides it when signed in to SICO.`;
        });
    }
    function decideHandbookMandate(flowId: string, decision: string) {
        if (decision === 'revoke' && !confirm('Revoke this mandate? Reading the organization\'s records stops at once.')) return;
        void handbookRun(async () => {
            const data = await handbookCall({ action: 'decide', flow_id: flowId, decision, notes: (hbDecisionNotes[flowId] ?? '').trim() });
            hbChoices = { ...hbChoices, approvals: data.approvals ?? [] };
            hbDecisionNotes = { ...hbDecisionNotes, [flowId]: '' };
            if (hbCase?.mandate?.flow_id === flowId) await loadHandbookCaseQuietly();
            hbNotice = `${flowLabel(data.mandate?.kind)} ${data.mandate?.ref_id ?? ''}: ${data.mandate?.status ?? decision}.`;
        });
    }
    async function loadHandbookCaseQuietly() {
        const data = await handbookCall({ action: 'get', case_id: hbCase?.id });
        hbChoices = data;
        applyHandbookCase(data.case ?? null);
    }
    // ---- Handbook steps 3-5 (S2): profile, register, scope, criteria -----------------------------
    function lines(text: string): string[] {
        return text.split('\n').map((x) => x.trim()).filter(Boolean);
    }
    function parts(text: string, names: string[]): Record<string, string>[] {
        return lines(text).map((line) => {
            const cut = line.split('|').map((x) => x.trim());
            return Object.fromEntries(names.map((n, i) => [n, i === names.length - 1 ? cut.slice(i).join(' | ') : (cut[i] ?? '')]));
        });
    }
    function scopeFormFrom(f: Record<string, any>) {
        scFields = {
            locations: (f.locations ?? []).join('\n'), departments: (f.departments ?? []).join('\n'),
            processes: (f.processes ?? []).join('\n'), systems: (f.systems ?? []).join('\n'),
            information: (f.information ?? []).join('\n'), third_parties: (f.third_parties ?? []).join('\n'),
            evidence_from: f.evidence_from ?? '', evidence_to: f.evidence_to ?? '', reference_date: f.reference_date ?? '',
            limitations: (f.limitations ?? []).map((l: Record<string, string>) => `${l.text} | ${l.impact ?? ''}`).join('\n'),
            exclusions: (f.exclusions ?? []).map((e: Record<string, string>) => `${e.text} | ${e.reason ?? ''} | ${e.impact ?? ''}`).join('\n'),
            rationale: f.rationale ?? ''
        };
    }
    function scopeFieldsOut(): Record<string, unknown> {
        const out: Record<string, unknown> = {};
        for (const name of SCOPE_LISTS) out[name] = lines(scFields[name] ?? '');
        out.evidence_from = scFields.evidence_from; out.evidence_to = scFields.evidence_to;
        out.reference_date = scFields.reference_date; out.rationale = (scFields.rationale ?? '').trim();
        out.limitations = parts(scFields.limitations ?? '', ['text', 'impact']);
        out.exclusions = parts(scFields.exclusions ?? '', ['text', 'reason', 'impact']);
        return out;
    }
    function applyStepsState(c: Record<string, any>) {
        // The case's stored Understand / Discover results (fix A): only this case's, never a browser copy.
        if (c.work && !unBusy && !dsBusy) {
            const un = c.work.understand, ds = c.work.discovery;
            const perimeter = (un ?? ds)?.perimeter_id ?? '';
            if (un || ds) { ssPerimeterId = perimeter ?? ''; ssCommitted = { ...ssCommitted, perimeter: ssPerimeterId }; resolveFilesQuietly(); }
            unDrafts = un?.items ?? [];
            if (un) unProgress = `${unDrafts.length} drafts stored in the case · last change ${personDate(un.updated_at)}`;
            dsPlanned = ds?.items ?? [];
            dsPlans = dsPlanned.flatMap((p: Record<string, any>) => p.plans ?? []);
            dsResult = ds?.result ?? null;
            if (ds?.result) dsProgress = `Stored in the case · run ${personDate(ds.updated_at)} · reference date ${ds.result.reference_date}`;
        }
        const scope = c.scope;
        if (scope?.status === 'change_requested' && scPrefilled !== `${scope.flow_id}:${scope.events.length}`) {
            scPrefilled = `${scope.flow_id}:${scope.events.length}`;
            scopeFormFrom(scope.fields ?? {});  // fix B for the scope: the previous request, with the note shown
        } else if (!Object.values(scFields).some((v) => v)) {
            if (scope?.fields) scopeFormFrom(scope.fields);
            else if (c.scope_draft) scopeFormFrom(c.scope_draft);
        }
        if (!Object.keys(crEdits).length) {
            const values = c.criteria?.values ?? Object.fromEntries((c.criteria_defaults ?? []).map((a: Record<string, any>) => [a.id, a.value]));
            crEdits = Object.fromEntries(Object.entries(values).map(([k, v]) => [k, String(v)]));
        }
        if (!rcStakeholders.length && (c.raci || c.raci_draft)) raciFormFrom(c.raci ?? c.raci_draft, c.raci_draft);
        if (!plForm && (c.project_plan || c.plan_draft)) planFormFrom(c.project_plan ?? c.plan_draft);
        if (c.register && !rgRationale) {
            rgRationale = c.register.entries?.[0]?.rationale ?? ''; rgOwner = c.register.entries?.[0]?.owner ?? '';
            rgQuestions = (c.register.questions ?? []).join('\n');
        }
    }
    async function s2Run(task: () => Promise<void>) {
        if (hbBusy) return;
        hbBusy = true; s2Error = ''; s2Notice = '';
        try { await task(); } catch (error) {
            s2Error = error instanceof Error ? error.message : 'The step could not be saved.';
        } finally { hbBusy = false; }
    }
    function s2Action(action: string, data: Record<string, unknown>, notice: string, after?: (d: Record<string, any>) => void) {
        void s2Run(async () => {
            const res = await handbookCall({ action, case_id: hbCase?.id, data });
            applyHandbookCase(res.case ?? hbCase);
            after?.(res);
            s2Notice = notice;
        });
    }
    function confirmProfile() {
        s2Action('confirm_profile', { assumptions: lines(pfAssumptions), drop: pfDrop },
            'Organization profile confirmed by you and saved in the case (step 3).');
    }
    function proposeObligations() {
        void s2Run(async () => {
            const res = await handbookCall({ action: 'propose_obligations', case_id: hbCase?.id });
            applyHandbookCase(res.case ?? hbCase);
            rgDecisions = {};
            s2Notice = 'AI proposals for review only: decide each one; nothing applies until you decide.';
        });
    }
    function confirmRegister() {
        s2Action('confirm_register', { rationale: rgRationale.trim(), owner: rgOwner.trim(), questions: lines(rgQuestions),
            decisions: rgDecisions }, 'Regulatory applicability register confirmed by you and saved in the case (step 4).');
    }
    function draftScope() {
        s2Action('scope_draft', {}, 'Scope proposal prepared by code from the platform records. Edit it, then submit it.',
            (res) => { if (res.result) scopeFormFrom(res.result); });
    }
    function confirmCriteria() {
        s2Action('confirm_criteria', { values: crEdits }, 'Assessment criteria confirmed by you (recorded with your name and the time).',
            () => { if (dsPlans.length && hbCase?.scope_in_force) void rerunWithAssumptions(); });
    }
    function submitScope() {
        void s2Run(async () => {
            const res = await handbookCall({ action: 'submit_scope', case_id: hbCase?.id, data: { fields: scopeFieldsOut() }, notes: scNotes.trim() });
            applyHandbookCase(res.case ?? hbCase);
            scNotes = '';
            s2Notice = `Scope request ${res.case?.scope?.ref_id ?? ''} submitted to the sponsor who accepted the mandate.`;
        });
    }
    // ---- Handbook steps 6-7 (S3) -------------------------------------------------------------------
    function raciFormFrom(src: Record<string, any>, draft?: Record<string, any> | null) {
        const candidates = Object.fromEntries((draft?.stakeholders ?? []).map((s: Record<string, any>) => [s.key, s.candidates ?? []]));
        rcStakeholders = (src.stakeholders ?? []).map((s: Record<string, any>) => ({ ...s, candidates: s.candidates ?? candidates[s.key] ?? [] }));
        rcActivities = (src.activities ?? []).map((a: Record<string, any>) => ({ activity: a.activity, cells: { ...(a.cells ?? {}) } }));
    }
    function planFormFrom(src: Record<string, any>) {
        plForm = JSON.parse(JSON.stringify({ start_date: src.start_date, tasks: src.tasks ?? [], drl: src.drl ?? [],
            kickoff: src.kickoff ?? { status: 'planned', attendees: [], agenda: [] } }));
        plStart = src.start_date ?? plStart;
    }
    function draftRaci() {
        s2Action('raci_draft', {}, 'Stakeholders and RACI proposed by code from the platform users and Teams. Check them, then confirm.',
            (res) => { if (res.result) raciFormFrom(res.result, res.result); });
    }
    function setCell(i: number, key: string, code: string) {
        rcActivities = rcActivities.map((a, n) => n === i ? { ...a, cells: { ...a.cells, [key]: code } } : a);
    }
    function addStakeholder() {
        const used = rcStakeholders.map((s) => Number(String(s.key).slice(1)) || 0);
        const person = (hbChoices.approvers ?? []).find((a: Record<string, any>) => a.id === rcNewUser);
        rcStakeholders = [...rcStakeholders, { key: `S${Math.max(0, ...used) + 1}`, kind: 'other', role: rcNewRole.trim(),
            user_id: rcNewUser, person: person?.name ?? '', needs: '', candidates: [] }];
        rcNewRole = ''; rcNewUser = '';
    }
    function confirmRaci() {
        s2Action('confirm_raci', { stakeholders: rcStakeholders.map(({ candidates, ...s }) => s), activities: rcActivities },
            'Stakeholder register and RACI confirmed by you and saved in the case (step 6).');
    }
    function whyConfirmRaci(): string {
        if (hbBusy) return 'Working…';
        if (!rcStakeholders.length) return 'Prepare the proposal first.';
        const people = Object.fromEntries(rcStakeholders.map((s) => [s.key, s]));
        for (const a of rcActivities) {
            if ((a.activity ?? '').trim().length < 5) return 'Every activity needs a name (at least 5 characters).';
            const acc = Object.entries(a.cells ?? {}).filter(([, c]) => c === 'A' || c === 'A/R').map(([k]) => k);
            if (acc.length !== 1) return `"${a.activity}" has ${acc.length} accountable roles: exactly one is allowed.`;
            if (!people[acc[0]]?.user_id) return `"${a.activity}": the accountable role ${people[acc[0]]?.role} names no person.`;
        }
        return '';
    }
    function draftPlan() {
        s2Action('plan_draft', { start_date: plStart }, 'Project plan, initial requests and kickoff agenda proposed by code. Check the dates and owners, then confirm.',
            (res) => { if (res.result) planFormFrom(res.result); });
    }
    function setPlan(path: (p: Record<string, any>) => void) {
        if (!plForm) return;
        const next = JSON.parse(JSON.stringify(plForm));
        path(next);
        plForm = next;
    }
    function confirmPlan() {
        if (!plForm) return;
        s2Action('confirm_plan', { plan: plForm }, 'Project plan confirmed by you and saved in the case (step 7). The kickoff stays planned; the minutes stay a template.');
    }
    function whyConfirmPlan(): string {
        if (hbBusy) return 'Working…';
        if (!hbCase?.raci) return 'Confirm the stakeholders and the RACI first (step 6).';
        if (!plForm) return 'Prepare the plan first.';
        const keys = new Set(plForm.tasks.map((t: Record<string, any>) => t.key));
        for (const t of plForm.tasks) {
            if (!t.owner) return `"${t.name}": choose the owner.`;
            if (!t.start || !t.end || t.end < t.start || t.start < plForm.start_date) return `"${t.name}": check its dates.`;
            for (const d of t.depends_on ?? []) if (!keys.has(d)) return `"${t.name}": unknown dependency ${d}.`;
        }
        if (!plForm.tasks.some((t: Record<string, any>) => t.milestone)) return 'Mark at least one milestone.';
        if (!plForm.drl.length) return 'Add at least one request to the initial data request list.';
        for (const [i, d] of plForm.drl.entries()) if ((d.request ?? '').trim().length < 10 || !d.owner || !d.due) return `Request ${i + 1}: text (10+ characters), owner and due date.`;
        if (!plForm.kickoff.planned_date || !plForm.kickoff.attendees.length) return 'Plan the kickoff date and invite at least one stakeholder.';
        return '';
    }
    // ---- Handbook steps 8-11 (S4) ------------------------------------------------------------------
    function stakeholder(key: string): string {
        const st = (hbCase?.raci?.stakeholders ?? []).find((x: Record<string, any>) => x.key === key);
        return st ? `${st.role}${st.person ? ` — ${st.person}` : ''}` : key;
    }
    function toggle(list: string[], value: string): string[] {
        return list.includes(value) ? list.filter((v) => v !== value) : [...list, value];
    }
    function where(src: Record<string, any> | null | undefined): string {
        if (!src) return '';
        const loc = src.locator ? Object.entries(src.locator).map(([k, v]) => `${k} ${v}`).join(', ') : '';
        return `${src.file_name ?? ''}${loc ? ` (${loc})` : ''}`;
    }
    function draftGovernance() {
        s2Action('governance_draft', { evidence_ids: gvPick }, gvPick.length
            ? 'Governance review prepared: the AI summarized only the documents you chose; every quote was checked against its source.'
            : 'Governance review prepared by code: no document was chosen, so every item is a request (no AI).', () => { gvDrop = []; });
    }
    function confirmGovernance() {
        s2Action('confirm_governance', { observations: lines(gvObs), unknowns: lines(gvUnknowns), preliminary_gaps: lines(gvGaps), drop: gvDrop },
            'Governance review confirmed by you and saved in the case (step 8). No finding is created at this step.');
    }
    function draftDocuments() {
        s2Action('documents_draft', {}, 'Document inventory prepared by code from the supplied files and the platform records (step 9).', () => { dcDrop = []; });
    }
    function mapClauses() {
        s2Action('map_clauses', {}, 'Preliminary clause mapping proposed by the AI from the supplied texts only; each quote and requirement was checked.');
    }
    function confirmDocuments() {
        s2Action('confirm_documents', { observations: lines(dcObs), drop_mappings: dcDrop },
            'Document inventory confirmed by you and saved in the case (step 9). Nothing is called missing before step 32.');
    }
    function draftAssets() {
        s2Action('assets_draft', {}, 'Assets reconciled by code: Asset ID first, then exact names to confirm; nothing fuzzy (step 10).', () => { asDecisions = {}; asKeep = []; });
    }
    function proposeAssets() {
        s2Action('propose_assets', { evidence_ids: asPick }, 'Other assets proposed by the AI from the files you chose: candidates only, nothing is added to the platform.');
    }
    function nameMatches(): Record<string, any>[] {
        return (hbCase?.assets_draft?.files ?? []).flatMap((f: Record<string, any>) => f.rows.filter((r: Record<string, any>) => r.match === 'name'));
    }
    function whyConfirmAssets(): string {
        if (hbBusy) return 'Working…';
        if (!hbCase?.assets_draft) return 'Reconcile the assets first.';
        const open = nameMatches().find((r) => !['accept', 'reject'].includes(asDecisions[r.asset.id]));
        return open ? `Accept or reject the match by name of ${open.file_name}.` : '';
    }
    function confirmAssets() {
        s2Action('confirm_assets', { name_matches: asDecisions, keep_candidates: asKeep, observations: lines(asObs) },
            'Asset register confirmed by you and saved in the case (step 10). Nothing was written to the platform.');
    }
    function ruleBasis(): string {
        return clBasis ?? (hbCase?.criticality_rule?.basis_by_person ? hbCase.criticality_rule.basis : '');
    }
    function whyConfirmRule(): string {
        if (hbBusy) return 'Working…';
        const basis = ruleBasis().trim();
        if (basis && (basis.length < 10 || basis.length > 300)) return 'Basis: 10 to 300 characters, or leave it empty for the handbook\'s rule.';
        return '';
    }
    function ruleValue(level: string): string {
        return clRule[level] ?? hbCase?.criticality_rule?.map?.[level] ?? hbCase?.criticality_rule_defaults?.[level] ?? '';
    }
    function confirmRule() {
        const map = Object.fromEntries(Object.keys(hbCase?.criticality_rule_defaults ?? {}).map((l) => [l, ruleValue(l)]));
        s2Action('confirm_criticality_rule', { map, basis: ruleBasis().trim() }, 'Criticality rule confirmed by you for this assessment (recorded with your name, the time and its basis).', () => { clRule = {}; clBasis = null; });
    }
    function draftClassification() {
        s2Action('classification_draft', {}, 'Classification prepared from the stored Understand reviews and the confirmed rule (step 11).', () => { clEdits = {}; });
    }
    function clEdit(id: string): Record<string, any> {
        return clEdits[id] ?? { levels: {}, reason: '', owner: '', method: 'meeting', on: '' };
    }
    function setCl(id: string, change: (e: Record<string, any>) => void) {
        const next = JSON.parse(JSON.stringify(clEdit(id)));
        change(next);
        clEdits = { ...clEdits, [id]: next };
    }
    function clLevel(row: Record<string, any>, dim: string): string {
        return clEdits[row.asset_id]?.levels?.[dim] || row.ratings[dim].level || '';
    }
    function clCriticality(row: Record<string, any>): string {
        const levels: string[] = hbCase?.classification_draft?.levels ?? [];
        const chosen = DIMENSIONS.map((d) => clLevel(row, d));
        if (chosen.some((l) => !levels.includes(l))) return '';
        const highest = chosen.reduce((a, b) => (levels.indexOf(b) > levels.indexOf(a) ? b : a));
        return hbCase?.criticality_rule?.map?.[highest] ?? '';
    }
    function changedDims(row: Record<string, any>): string[] {
        return DIMENSIONS.filter((d) => (clEdits[row.asset_id]?.levels?.[d] ?? '') !== '' && clEdits[row.asset_id].levels[d] !== row.ratings[d].level);
    }
    function whyConfirmClassification(): string {
        if (hbBusy) return 'Working…';
        if (!hbCase?.classification_draft) return 'Prepare the classification first.';
        for (const row of hbCase.classification_draft.rows) {
            const e = clEdits[row.asset_id];
            if (changedDims(row).length && (e?.reason ?? '').trim().length < 10) return `${row.asset}: give the reason for the changed level (10+ characters).`;
            if (e?.owner?.trim() && !e.on) return `${row.asset}: the date the owner confirmed it.`;
        }
        return '';
    }
    // ---- Handbook step 12 (S5): risk methodology ------------------------------------------------
    const MT_REOPEN = ['change_requested', 'rejected', 'revoked', 'dropped', 'expired'];
    function draftMethodology(newVersion = false) {
        s2Action('methodology_draft', {}, newVersion
            ? 'New methodology version: the other fields come from the approved version; write the appetite and the acceptance authority of every level again (no default text), then submit it to the sponsor. The approved version stays in force until the sponsor accepts the new one.'
            : 'Methodology proposal prepared by code from the loaded matrix and the existing registers (no AI). Write the appetite and the acceptance authority of every level, then submit it to the sponsor.',
            (res) => {
                const draft = res.result?.fields ?? {};
                let fields: Record<string, any>;
                if (newVersion) {
                    const next = hbCase?.methodology_next;
                    const approved = next?.status === 'accepted' ? next : hbCase?.methodology;
                    fields = next && MT_REOPEN.includes(next.status) ? { ...draft, ...next.fields } : { ...draft, ...(approved?.fields ?? {}), levels: draft.levels };
                } else {
                    const prev = hbCase?.methodology;
                    fields = { ...draft, ...(prev && MT_REOPEN.includes(prev.status) ? prev.fields : {}) };
                }
                mtNew = newVersion;
                mtFields = JSON.parse(JSON.stringify(fields));
            });
    }
    function submitMethodology() {
        void s2Run(async () => {
            const res = await handbookCall({ action: 'submit_methodology', case_id: hbCase?.id, data: { fields: mtFields, new_version: mtNew }, notes: mtNotes.trim() });
            applyHandbookCase(res.case ?? hbCase);
            mtNotes = '';
            s2Notice = mtNew
                ? `New methodology version ${res.case?.methodology_next?.ref_id ?? ''} submitted to the sponsor named in the RACI. The approved version stays in force until the sponsor accepts it.`
                : `Methodology request ${res.case?.methodology?.ref_id ?? ''} submitted to the sponsor named in the RACI. Formal ratings rely on it only once accepted.`;
            mtNew = false;
        });
    }
    function whySubmitMethodology(): string {
        if (hbBusy) return 'Working…';
        if (mtNew && hbCase?.methodology_next?.status === 'submitted') return 'The new version is already with the sponsor.';
        if (!mtNew && ['submitted', 'accepted'].includes(hbCase?.methodology?.status)) return `The methodology request is ${hbCase?.methodology?.status}.`;
        if (!mtFields.period_from || !mtFields.period_to) return 'Choose the assessment period.';
        if (!(mtFields.period_from < mtFields.period_to)) return 'The assessment period must start before it ends.';
        if ((mtFields.review_frequency ?? '').trim().length < 5) return 'Write the review frequency.';
        if (!(mtFields.treatment_options ?? []).length) return 'Choose at least one treatment option.';
        if ((mtFields.uncertainty_rule ?? '').trim().length < 20) return 'Write how uncertainties and controls are evaluated (at least 20 characters).';
        for (const l of mtFields.levels ?? []) {
            if ((l.appetite ?? '').trim().length < 3) return `Write the appetite of level ${l.level}.`;
            if ((l.authority ?? '').trim().length < 3) return `Write who may accept a risk of level ${l.level}.`;
            if (!['risk_owner', 'sponsor', 'not_acceptable'].includes(l.accepted_by)) return `Choose who may accept a risk of level ${l.level} (risk owner, sponsor or not acceptable).`;
            if (l.urgent && l.accepted_by === 'risk_owner') return `Level ${l.level} is to be urgently addressed: only the sponsor may accept it, or mark it not acceptable (HB p.12).`;
        }
        return '';
    }
    // ---- Handbook step 16 (S6): existing controls ------------------------------------------------------------
    function draftControls(restart = false) {
        void s2Run(async () => {
            await aiLoop('controls_draft', { restart }, (t) => { ctProgress = t; });
            s2Notice = 'Control inventory prepared by code from the platform records (no AI). A status is a claim until the files support it (HB p.16). Nothing was changed in the platform.';
        });
    }
    function ctFile(id: string): Record<string, any> | undefined {
        return (hbCase?.controls_draft?.check_files ?? []).find((f: Record<string, any>) => f.id === id);
    }
    function ctOption(part: Record<string, any>): Record<string, any> | undefined {
        return ctFile(part.file)?.options.find((o: Record<string, any>) => o.id === part.option);
    }
    function editPlan(key: string) {
        ctEditKey = key;
        ctParts = (hbCase?.controls_draft?.plan?.[key]?.parts ?? []).map((x: Record<string, any>) => ({
            part: x.part, file: x.file, option: x.option, assumption: x.assumption ?? '',
            where_column: x.parameters?.where_column ?? '', where_values: [...(x.parameters?.where_values ?? [])]
        }));
    }
    function whyCheckPlan(): string {
        if (hbBusy) return 'Working…';
        for (const x of ctParts) {
            if (!x.file || !x.option) return 'Choose a file and a check for every part.';
            if ((x.part ?? '').trim().length < 3) return 'Name the part of the claim each check tests.';
            if (ctOption(x)?.needs_assumption && !x.assumption) return 'Choose the confirmed criterion the check needs.';
            if (x.where_column && !x.where_values.length) return 'Choose at least one value of the filter column.';
        }
        return '';
    }
    function saveCheckPlan() {
        const parts = ctParts.map((x) => ({ part: x.part, file: x.file, option: x.option, assumption: x.assumption || null,
            ...(x.where_column ? { where_column: x.where_column, where_values: x.where_values } : {}) }));
        s2Action('set_check_plan', { control: ctEditKey, parts }, `Check plan of ${ctEditKey} set by you. It runs only when you run the checks.`,
            () => { ctEditKey = ''; ctParts = []; });
    }
    function whyRunChecks(): string {
        if (hbBusy) return 'Working…';
        const cd = hbCase?.controls_draft;
        const keys = (cd?.inventory ?? []).filter((c: Record<string, any>) => c.implementation === 'reported' && !c.document).map((c: Record<string, any>) => c.key);
        const missing = keys.filter((k: string) => !cd?.plan?.[k]);
        if (missing.length) return `No check plan yet for ${missing.join(', ')}.`;
        if (ctEditKey) return 'Save or cancel the plan you are editing first.';
        return '';
    }
    function runChecks() {
        s2Action('run_checks', {}, 'Checks run by code on the supplied files (no AI), each once and stored (R2), at the reference date of the scope. The results are the evidence under each control; no finding was created and nothing was changed in the platform.');
    }
    // Step 16 (C4): which controls address each scenario, the parts that matter and their effect (HB p.17).
    function linkControls(restart = false) {
        void s2Run(async () => {
            await aiLoop('control_links', { restart }, (t) => { ctLinkProgress = t; });
            s2Notice = 'Controls mapped to the scenarios, one scenario at a time (AI proposes, code validates). Links recorded in the platform are always kept; review the effect of each link and confirm. Nothing was changed in the platform.';
        });
    }
    function ctBaseLinks(key: string): Record<string, any>[] {
        return hbCase?.controls?.links?.[key] ?? hbCase?.controls_draft?.links?.[key] ?? [];
    }
    function ctScenarioLinks(key: string): Record<string, any>[] {
        return ctLinks[key] ?? ctBaseLinks(key);
    }
    function ctEditLink(key: string, i: number, change: Record<string, any>) {
        const rows = ctScenarioLinks(key).map((x, j) => (j === i ? { ...x, ...change } : { ...x }));
        ctLinks = { ...ctLinks, [key]: rows };
    }
    function ctRemoveLink(key: string, i: number) {
        ctLinks = { ...ctLinks, [key]: ctScenarioLinks(key).filter((_, j) => j !== i) };
    }
    function ctAddLink(key: string) {
        const control = ctAddControl[key];
        if (!control || ctScenarioLinks(key).some((x) => x.control === control)) return;
        ctLinks = { ...ctLinks, [key]: [...ctScenarioLinks(key), { control, parts: [], effect: '', reason: '' }] };
        ctAddControl = { ...ctAddControl, [key]: '' };
    }
    function ctPartsOf(control: string): string[] {
        return (hbCase?.controls_draft?.plan?.[control]?.parts ?? []).map((x: Record<string, any>) => x.part);
    }
    function ctLeadReqs(control: string): string[] {
        if (ctReqs[control]) return ctReqs[control];
        const row = (hbCase?.controls?.controls ?? []).find((c: Record<string, any>) => c.key === control);
        return (row?.requirements_linked ?? []).filter((r: Record<string, any>) => r.state.startsWith('linked by the assessment lead')).map((r: Record<string, any>) => r.ref_id);
    }
    function ctLinkRequirement(control: string) {
        const r = requirementChoice(ctReqText[control]);
        if (!r) return;
        const now = ctLeadReqs(control);
        if (!now.includes(r.ref_id)) ctReqs = { ...ctReqs, [control]: [...now, r.ref_id] };
        ctReqText = { ...ctReqText, [control]: '' };
    }
    function ctSetOverride(control: string, change: Record<string, any> | null) {
        const next = { ...ctOverrides };
        if (change === null) delete next[control];
        else next[control] = { part: 0, verdict: '', reason: '', ...(next[control] ?? {}), ...change };
        ctOverrides = next;
    }
    function whyConfirmControls(): string {
        if (hbBusy) return 'Working…';
        const cd = hbCase?.controls_draft;
        if (!cd?.verification) return 'Run the checks first.';
        const pr = cd.links_progress;
        if (!pr || pr.done < pr.total) return 'Map the controls to every scenario first.';
        for (const sc of cd.scenarios ?? []) {
            const open = ctScenarioLinks(sc.key).filter((x) => !['likelihood', 'impact', 'both'].includes(x.effect));
            if (open.length) return `${sc.key}: say whether ${open.map((x) => x.control).join(', ')} lowers the likelihood, the impact or both (HB p.17).`;
        }
        for (const [k, o] of Object.entries(ctOverrides)) {
            if (!o.verdict) return `${k}: choose the verdict you set.`;
            if ((o.reason ?? '').trim().length < 10) return `${k}: give the reason for setting the verdict yourself (10 characters or more).`;
        }
        if (ctEditKey) return 'Save or cancel the check plan you are editing first.';
        return '';
    }
    function confirmControls() {
        const links: Record<string, any[]> = {};
        for (const [k, rows] of Object.entries(ctLinks)) links[k] = rows.map((x) => ({ control: x.control, parts: x.parts ?? [], effect: x.effect, reason: x.reason ?? '' }));
        s2Action('confirm_controls', { links, requirements: ctReqs, overrides: ctOverrides },
            'Control inventory confirmed (step 16) as a new version: links, effects and requirement links are yours; nothing was written to the platform and no finding was created.',
            () => { ctLinks = {}; ctReqs = {}; ctReqText = {}; ctOverrides = {}; ctAddControl = {}; });
    }
    // ---- Handbook step 17 (S6): inherent and current ratings (HB p.17-18) ----------------------------------
    function draftRatings(restart = false) {
        void s2Run(async () => {
            await aiLoop('ratings_draft', { restart }, (t) => { rtProgress = t; });
            s2Notice = 'Ratings proposed one scenario at a time (AI); code checked the labels, computed each level from the approved matrix and allowed a lower current rating only where a linked control is verified (HB p.17). Nothing was changed in the platform.';
        });
    }
    // Inherent = risk before the controls (HB p.17): once confirmed it is kept; the lead may ask for a new proposal.
    function inherentAgain(key: string) {
        void s2Run(async () => {
            await aiLoop('ratings_draft', { inherent_again: [key] }, (t) => { rtProgress = t; });
            s2Notice = `Inherent rating of ${key} proposed again by the AI at your request. Confirm the ratings to keep it.`;
        });
    }
    function rtConfirmed(key: string): Record<string, any> | undefined {
        return (hbCase?.ratings?.rows ?? []).find((r: Record<string, any>) => r.key === key);
    }
    function rtEdit(key: string, stage: string, axis: string, value: string) {
        const base = rtEdits[key] ?? {};
        const row = rtConfirmed(key)?.lead_changed ? rtConfirmed(key) : hbCase?.ratings_draft?.ratings?.[key];
        const now = { likelihood: row?.[stage]?.likelihood ?? '', impact: row?.[stage]?.impact ?? '', ...(base[stage] ?? {}) };
        rtEdits = { ...rtEdits, [key]: { ...base, [stage]: { ...now, [axis]: value } } };
    }
    function rtOwnerSet(key: string, change: Record<string, any> | null) {
        const next = { ...rtOwner };
        if (change === null) delete next[key];
        else next[key] = { owner: '', method: '', on: '', note: '', ...(next[key] ?? {}), ...change };
        rtOwner = next;
    }
    function whyConfirmRatings(): string {
        if (hbBusy) return 'Working…';
        const rd = hbCase?.ratings_draft;
        if (!rd) return 'Prepare the ratings first.';
        const missing = (hbCase?.controls?.scenarios ?? []).map((s: Record<string, any>) => s.key).filter((k: string) => !rd.ratings?.[k] && !rtEdits[k]);
        if (missing.length) return `Rate ${missing.join(', ')} first (continue, or set the rating yourself).`;
        for (const [k, e] of Object.entries(rtEdits)) {
            if ((e.reason ?? '').trim().length < 10) return `${k}: give the reason for setting the rating yourself (10 characters or more).`;
        }
        for (const [k, o] of Object.entries(rtOwner)) {
            if ((o.owner ?? '').trim().length < 3 || !o.method || !o.on) return `${k}: name the owner, how and when they confirmed.`;
        }
        return '';
    }
    function confirmRatings() {
        s2Action('confirm_ratings', { ratings: rtEdits, owner_confirmations: rtOwner },
            'Ratings confirmed (step 17) as a new version. Owner validations you recorded are shown as confirmed on behalf of the owner; the others are requests to the risk owners. Nothing was written to the platform and no finding was created.',
            () => { rtEdits = {}; rtOwner = {}; });
    }
    // ---- Handbook step 13 (S5): threats from the catalogue, one batch of assets per call (R5) -------------
    // Steps 13-15: one asset per server request; the page calls again until every asset is done (R5).
    // ---- Handbook step 18 (S7): risk treatment (HB p.19-20) ------------------------------------------------------
    const ACCEPT_HINT = 'HB p.19: acceptance is not ignoring the risk and cannot waive mandatory obligations; the approver is the one the methodology names for the level (Q1). A case approval flow; no platform record is written (Q4).';
    const TR_BASIS: [string, string][] = [['feasibility', 'Feasibility'], ['cost', 'Cost'], ['business_need', 'Business need'], ['expected_effectiveness', 'Expected effectiveness']];
    function draftTreatment(restart = false) {
        void s2Run(async () => {
            await aiLoop('treatment_draft', { restart }, (t) => { trProgress = t; });
            s2Notice = 'Treatments proposed one risk at a time (AI): strategy, actions with a role and a duration, document needs and a target; code kept every target at or below the current rating. The current ratings were not changed. Nothing was written to the platform.';
        });
    }
    function trConfirmed(key: string): Record<string, any> | undefined {
        return (hbCase?.treatment?.rows ?? []).find((r: Record<string, any>) => r.key === key);
    }
    function trPlan(key: string): Record<string, any> | undefined {
        const conf = trConfirmed(key);
        return conf?.lead_changed ? conf : hbCase?.treatment_draft?.proposals?.[key];
    }
    function trActions(key: string): Record<string, any>[] {
        const ed = trDecisions[key];
        if (ed?.actions) return ed.actions;
        const conf = trConfirmed(key);
        if (conf?.lead_changed) return (conf.action_ids ?? []).map((id: string) => (hbCase?.treatment?.actions ?? []).find((a: Record<string, any>) => a.id === id) ?? {});
        return hbCase?.treatment_draft?.proposals?.[key]?.actions ?? [];
    }
    function trActionAssigned(key: string, i: number): Record<string, string> {
        const given = trAssign[key]?.[String(i)];
        if (given) return given;
        const conf = trConfirmed(key);
        const act = conf ? (hbCase?.treatment?.actions ?? []).find((a: Record<string, any>) => a.id === conf.action_ids?.[i]) : undefined;
        return { person: act?.person ?? '', due: act?.due ?? '' };
    }
    function trSetAssign(key: string, i: number, field: string, value: string) {
        const now = trActionAssigned(key, i);
        trAssign = { ...trAssign, [key]: { ...(trAssign[key] ?? {}), [String(i)]: { ...now, [field]: value } } };
    }
    function trEdit(key: string, change: Record<string, any> | null) {
        const next = { ...trDecisions };
        if (change === null) delete next[key];
        else {
            const base = trPlan(key) ?? {};
            next[key] = { strategy: base.strategy ?? '', reason: '', target: base.target ? { likelihood: base.target.likelihood, impact: base.target.impact } : {}, ...(next[key] ?? {}), ...change };
        }
        trDecisions = next;
    }
    function trAddAction(key: string, row: Record<string, any>) {
        const list = [...(trDecisions[key]?.actions ?? trActions(key).map((a) => ({ action: a.action, addresses: a.addresses, role: a.role, closure_evidence: a.closure_evidence, success_criteria: a.success_criteria, resources: a.resources, depends_on: a.depends_on ?? [], effect: a.effect })))];
        list.push({ action: '', addresses: row.addresses?.[0]?.key ?? '', role: '', closure_evidence: '', success_criteria: '', resources: '', depends_on: [], effect: 'both' });
        trEdit(key, { actions: list });
    }
    function trSetAction(key: string, i: number, field: string, value: string) {
        const list = [...(trDecisions[key]?.actions ?? [])];
        list[i] = { ...list[i], [field]: value };
        trEdit(key, { actions: list });
    }
    function trOwnerSet(key: string, change: Record<string, any> | null) {
        const next = { ...trOwner };
        if (change === null) delete next[key];
        else next[key] = { owner: '', method: '', on: '', ...(next[key] ?? {}), ...change };
        trOwner = next;
    }
    // Decision of 2026-12-22 (not in the handbook): a risk still "needs review" does not block the confirmation; it
    // stays "treatment pending" (same pattern as step 11 "not rated").
    function trPending(): string[] {
        const td = hbCase?.treatment_draft;
        return (td?.needs_review_keys ?? []).filter((k: string) => !td.proposals?.[k] && !trDecisions[k] && !trConfirmed(k)?.lead_changed);
    }
    function whyConfirmTreatment(): string {
        if (hbBusy) return 'Working…';
        const td = hbCase?.treatment_draft;
        if (!td) return 'Propose the treatments first.';
        const rows = hbCase?.treatment_overview?.rows ?? [];
        const pending = trPending();
        const missing = rows.map((r: Record<string, any>) => r.key).filter((k: string) => !td.proposals?.[k] && !trDecisions[k] && !trConfirmed(k)?.lead_changed && !pending.includes(k));
        if (missing.length) return `Treat ${missing.join(', ')} first (continue, or set the treatment yourself).`;
        for (const [k, e] of Object.entries(trDecisions)) {
            if ((e.reason ?? '').trim().length < 20) return `${k}: give the reason for the treatment you set (20 characters or more).`;
            if (!e.strategy) return `${k}: choose the strategy.`;
        }
        for (const r of rows) {
            if (!r.rating_validated || pending.includes(r.key)) continue; // "treatment pending": nothing to confirm
            const b = { ...(trConfirmed(r.key)?.basis ?? {}), ...(trBasis[r.key] ?? {}) };
            for (const [f, label] of TR_BASIS) if ((b[f] ?? '').trim().length < 3) return `${r.key}: record the ${label.toLowerCase()} considered (HB p.19; write "unknown" if not known yet).`;
            const acts = trActions(r.key);
            for (let i = 0; i < acts.length; i++) {
                const a = trActionAssigned(r.key, i);
                if (!a.person || !isoDay(a.due)) return `${r.key} action ${i + 1}: choose the person and the deadline (Q8).`;
            }
        }
        for (const [k, o] of Object.entries(trOwner)) {
            if ((o.owner ?? '').trim().length < 3 || !o.method || !isoDay(o.on)) return `${k}: the owner's name, how and when they validated the treatment.`;
        }
        return '';
    }
    function confirmTreatment() {
        s2Action('confirm_treatment', { decisions: trDecisions, assign: trAssign, basis: trBasis, owner_confirmations: trOwner },
            'Treatment plan confirmed (step 18) as a new version: RTP per risk, one shared action register, document needs and the target matrix. Risks whose rating the owner has not validated stay proposals (Q7). The current ratings were not changed. Nothing was written to the platform and no finding was created.',
            () => { trDecisions = {}; trAssign = {}; trBasis = {}; trOwner = {}; });
    }
    function whyRequestAcceptance(key: string): string {
        if (hbBusy) return 'Working…';
        const f = acFields[key] ?? {};
        if ((f.justification ?? '').trim().length < 20) return 'Write the reasons for accepting (20 characters or more).';
        if ((f.remaining_risk ?? '').trim().length < 10) return 'Describe the remaining risk.';
        if ((f.conditions ?? '').trim().length < 5) return 'Write the conditions.';
        if ((f.monitoring ?? '').trim().length < 10) return 'Write how the risk is monitored.';
        if (!isoDay(f.review_date)) return 'Choose the review / expiry date.';
        return '';
    }
    function requestAcceptance(key: string) {
        s2Action('request_acceptance', { risk: key, fields: acFields[key] ?? {} },
            `Acceptance request for ${key} sent to the approver the methodology names for its level (Q1). It is a case approval flow; no platform risk acceptance was created (Q4).`,
            () => { const n = { ...acFields }; delete n[key]; acFields = n; });
    }
    async function aiLoop(action: string, data: Record<string, any>, progress: (text: string) => void) {
        let res = await handbookCall({ action, case_id: hbCase?.id, data });
        let guard = 0;
        while (res.draft && res.draft.progress.done < res.draft.progress.total && guard < 200) {
            progress(`${res.draft.progress.done} of ${res.draft.progress.total} done · now: ${(res.draft.progress.current ?? []).join(', ')}`);
            applyHandbookCase(res.case ?? hbCase);
            res = await handbookCall({ action, case_id: hbCase?.id, data: { ...data, restart: false } });
            guard += 1;
        }
        applyHandbookCase(res.case ?? hbCase);
        progress(res.draft ? `${res.draft.progress.done} of ${res.draft.progress.total} done` : '');
        return res;
    }
    function identifyThreats(restart = false) {
        void s2Run(async () => {
            await aiLoop('threats_draft', { restart }, (t) => { thProgress = t; });
            thDrop = []; thKeep = []; thRel = {}; thAdd = [];
            s2Notice = 'Threats proposed from the loaded catalogue (AI; every quote checked by code). Review them, then confirm.';
        });
    }
    function addCatalogueThreat() {
        if (!thAddAsset || !thAddThreat) return;
        if (!thAdd.some((x) => x.asset_id === thAddAsset && x.threat === thAddThreat)) thAdd = [...thAdd, { asset_id: thAddAsset, threat: thAddThreat }];
        thAddThreat = '';
    }
    function confirmThreats() {
        s2Action('confirm_threats', { drop: thDrop, keep_candidates: thKeep, relevance: thRel, add: thAdd },
            'Threat catalogue of the assessment confirmed by you (step 13). Nothing was written to the platform.');
    }
    function whyConfirmThreats(): string {
        if (hbBusy) return 'Working…';
        const p = hbCase?.threats_draft?.progress;
        if (!p) return 'Identify the threats first.';
        if (p.done < p.total) return `${p.total - p.done} assets are not processed yet: continue the identification.`;
        return '';
    }
    // ---- Handbook step 14 (S5): weakness register ------------------------------------------------------
    function draftWeaknesses() {
        s2Action('weaknesses_draft', {}, 'Weakness register prepared by code from the supplied report, the platform records and the departures / accounts comparison (no AI). Nothing was changed in the platform.',
            () => { wkDrop = []; wkStates = {}; wkNotes = {}; wkAssets = {}; });
    }
    function confirmWeaknesses() {
        s2Action('confirm_weaknesses', { drop: wkDrop, states: wkStates, notes: wkNotes, assets: wkAssets },
            'Weakness register confirmed by you (step 14). Proposals stay proposals; requests stay with step 14. Nothing was written to the platform.');
    }
    function proposeWeaknesses(restart = false) {
        void s2Run(async () => {
            await aiLoop('propose_weaknesses', { evidence_ids: wkPick, restart }, (t) => { wkProgress = t; });
            s2Notice = 'Weakness hypotheses added (AI, one asset at a time, checked by code): each one quotes a chosen file or a confirmed observation and stays a request until records confirm or disprove it. Nothing was changed in the platform.';
        });
    }
    function weaknessItems(): Record<string, any>[] {
        const d = hbCase?.weaknesses_draft;
        return d ? [...(d.items ?? []), ...((d.hypotheses?.items) ?? [])] : [];
    }
    function whyConfirmWeaknesses(): string {
        if (hbBusy) return 'Working…';
        if (!hbCase?.weaknesses_draft) return 'Prepare the weakness register first.';
        for (const it of weaknessItems()) {
            const st = wkStates[it.key];
            if (st && st !== it.hb_state && (wkNotes[it.key] ?? '').trim().length < 10) return `${it.description}: give the reason for the status ${st}.`;
            if (st === 'verified' && !(it.evidence ?? []).length) return `${it.description}: "verified" needs evidence.`;
        }
        return '';
    }
    // ---- Handbook step 15 (S5): risk scenarios ----------------------------------------------------------
    function draftScenarios(restart = false) {
        void s2Run(async () => {
            await aiLoop('scenarios_draft', { restart }, (t) => { scProgress = t; });
            scDrop = {}; scAccept = []; scReqs = {}; scReqText = {}; scAdd = []; scRestore = []; scUnlink = {};
            s2Notice = 'Risk scenarios drafted (AI, one asset at a time; code checks every link and writes the statement). Not rated; nothing was changed in the platform.';
        });
    }
    function confirmScenarios() {
        s2Action('confirm_scenarios', { drop: scDrop, accept_links: scAccept, requirements: scReqs, add: scAdd, restore: scRestore, unlink: scUnlink },
            'Initial risk register confirmed by you (step 15). The six questions went to the owners as requests; accepted links are kept in the case only. Nothing was written to the platform.',
            // the table now shows the confirmed version (drops, links, added scenarios); nothing local is left over
            () => { scDrop = {}; scAccept = []; scReqs = {}; scReqText = {}; scAdd = []; scRestore = []; scUnlink = {}; });
    }
    // Requirement picker (not in the handbook): the case framework's requirements only.
    function requirementChoice(text: string): Record<string, any> | undefined {
        const t = (text ?? '').trim().toLowerCase();
        if (!t) return undefined;
        const all: Record<string, any>[] = hbCase?.requirement_choices ?? [];
        return all.find((r) => r.ref_id.toLowerCase() === t) ?? all.find((r) => `${r.ref_id} — ${r.name}`.toLowerCase() === t);
    }
    function linkRequirement(key: string) {
        const r = requirementChoice(scReqText[key]);
        if (!r) return;
        const now = scReqs[key] ?? [];
        if (!now.includes(r.ref_id)) scReqs = { ...scReqs, [key]: [...now, r.ref_id] };
        scReqText = { ...scReqText, [key]: '' };
    }
    function unlinkRequirement(key: string, ref: string) {
        scReqs = { ...scReqs, [key]: (scReqs[key] ?? []).filter((x) => x !== ref) };
    }
    // A scenario added by the assessment lead (no AI): confirmed asset, its confirmed threat and weakness.
    function scenarioAssets(): { id: string; name: string }[] {
        const threats: Record<string, any>[] = hbCase?.threats?.threats ?? [];
        const weak: Record<string, any>[] = hbCase?.weaknesses?.items ?? [];
        const out = new Map<string, string>();
        for (const t of threats) if (weak.some((w) => w.asset_id === t.asset_id)) out.set(t.asset_id, t.asset);
        return [...out].map(([id, name]) => ({ id, name }));
    }
    function addLeadScenario() {
        if (!scAddAsset || !scAddThreat || !scAddWeakness) return;
        if (scAdd.some((x) => x.asset_id === scAddAsset && x.threat === scAddThreat && x.weakness === scAddWeakness)) return;
        const req = requirementChoice(scAddReq);
        scAdd = [...scAdd, { asset_id: scAddAsset, threat: scAddThreat, weakness: scAddWeakness, consequence: scAddConsequence.trim(), requirements: req ? [req.ref_id] : [] }];
        scAddThreat = ''; scAddWeakness = ''; scAddConsequence = ''; scAddReq = '';
    }
    function whyConfirmScenarios(): string {
        if (hbBusy) return 'Working…';
        if (!hbCase?.scenarios_draft) return 'Draft the risk scenarios first.';
        const d = hbCase.scenarios_draft;
        if (d.progress && d.progress.done < d.progress.total) return `${d.progress.total - d.progress.done} assets are not processed yet: continue the drafting.`;
        for (const [k, why] of Object.entries(scDrop)) if (why.trim().length < 10) return `${k}: give the reason for dropping it (at least 10 characters).`;
        if (d.items.every((it: Record<string, any>) => it.key in scDrop || (it.dropped && !scRestore.includes(it.key))) && !scAccept.length && !scAdd.length) return 'Keep at least one scenario or accept one link.';
        return '';
    }
    function evidenceText(e: Record<string, any>): string {
        if (e.departure_row) return `${e.person}: left ${e.departed_on} (${e.departure_row.file_name} row ${e.departure_row.row}) · account ${e.account_state} (${e.account_row.file_name} row ${e.account_row.row})`;
        const at = e.source ? `${e.source.file_name} row ${e.source.row}` : '';
        return `${e.id || at} · ${e.cve_id} on ${e.host_name} · ${e.tech_severity || '—'} · ${e.state ?? '—'}${e.first_seen_on ? ` since ${e.first_seen_on}` : ''}${e.days_open_at_reference != null ? ` (${e.days_open_at_reference} days at the reference date)` : ''} · ${at}`;
    }
    function toggleTreatment(key: string) {
        const now: string[] = mtFields.treatment_options ?? [];
        mtFields.treatment_options = now.includes(key) ? now.filter((k) => k !== key) : [...now, key];
    }
    function confirmClassification() {
        const rows = (hbCase?.classification_draft?.rows ?? []).map((row: Record<string, any>) => {
            const e = clEdits[row.asset_id] ?? {};
            return { asset_id: row.asset_id, levels: e.levels ?? {}, reason: e.reason ?? '',
                owner_confirmation: e.owner?.trim() ? { owner: e.owner.trim(), method: e.method || 'meeting', on: e.on } : null };
        });
        s2Action('confirm_classification', { rows }, 'Classification confirmed by you (step 11). Owner validations are recorded on behalf of the owners; nothing was written to the platform.');
    }
    function whyConfirmProfile(): string {
        if (hbBusy) return 'Working…';
        if (hbCase?.steps_3_4_locked) return 'The scope request is open or approved: the profile it rests on is locked.';
        if (!hbCase?.profile_preview?.understand_run?.whole_organization) return 'Run "Understand the organization" with Scope = Whole organization first.';
        return '';
    }
    function whyConfirmRegister(): string {
        if (hbBusy) return 'Working…';
        if (!hbCase?.profile) return 'Confirm the organization profile first (step 3).';
        if (hbCase?.steps_3_4_locked) return 'The scope request is open or approved: the register it rests on is locked.';
        if (rgRationale.trim().length < 20) return 'Write the rationale for the selected framework (at least 20 characters).';
        if (rgOwner.trim().length < 3) return 'Name the owner of the register.';
        const proposals = hbCase?.register_draft?.proposals ?? [];
        for (const [i, p] of proposals.entries()) {
            const d = rgDecisions[String(i)];
            if (!d?.decision) return `Decide the AI proposal "${p.obligation}".`;
            if (d.decision !== 'needs_review' && (d.note ?? '').trim().length < 10) return `Give the reason for your decision on "${p.obligation}" (at least 10 characters).`;
        }
        return '';
    }
    function whySubmitScope(): string {
        if (hbBusy) return 'Working…';
        if (!hbCase?.register) return 'Confirm the register first (step 4).';
        if (['submitted', 'accepted'].includes(hbCase?.scope?.status)) return `The scope request is ${hbCase.scope.status}.`;
        if (!lines(scFields.locations ?? '').length) return 'Write at least one location.';
        if (!lines(scFields.departments ?? '').length) return 'Write at least one department.';
        if (!scFields.evidence_from || !scFields.evidence_to || !scFields.reference_date) return 'Choose the evidence period and the reference date.';
        if (!(scFields.evidence_from < scFields.evidence_to && scFields.evidence_to <= scFields.reference_date)) return 'The evidence period must start before it ends; the reference date may not be before its end.';
        for (const l of parts(scFields.limitations ?? '', ['text', 'impact'])) if (l.impact.length < 3) return `Limitation "${l.text}": write its impact after a "|".`;
        for (const e of parts(scFields.exclusions ?? '', ['text', 'reason', 'impact'])) if (e.reason.length < 3 || e.impact.length < 3) return `Exclusion "${e.text}": write "| reason | impact".`;
        if ((scFields.rationale ?? '').trim().length < 20) return 'Write the rationale (at least 20 characters).';
        return '';
    }
    function mandateFormOpen(): boolean {
        return Boolean(hbCase?.objective) && (!hbCase?.mandate || MANDATE_REOPEN.includes(hbCase.mandate.status));
    }
    function mandateFieldsComplete(): boolean {
        return (hbChoices.mandate_fields ?? []).every((f: Record<string, any>) => (hbFields[f.name] ?? '').trim().length >= 10);
    }
    function markerIn(text: string): string {
        const folded = (text ?? '').toLowerCase();
        for (const m of ['removed from the ai draft by the checks', 'removed by the checks']) if (folded.includes(m)) return m;
        return CHECK_CODES.find((code) => new RegExp(`(^|[^a-z_])${code}([^a-z_]|$)`).test(folded)) ?? '';
    }
    function partsMissing(name: string): string[] {
        const text = hbFields[name] ?? '';
        const labels = MANDATE_PARTS[name] ?? [];
        return labels.filter((label, i) => {
            const at = text.toLowerCase().indexOf(label.toLowerCase());
            if (at < 0) return true;
            const next = labels.slice(i + 1).map((l) => text.toLowerCase().indexOf(l.toLowerCase())).filter((x) => x > at);
            return text.slice(at + label.length, next.length ? Math.min(...next) : undefined).trim().length < 5;
        });
    }
    // Why a button is disabled ('' when it is enabled): shown under the button.
    function whyStart(): string {
        if (hbBusy) return 'Working…';
        if (!hbDomainId) return 'Choose an organization.';
        if (!hbFrameworkId) return 'Choose a framework and edition.';
        if (hbType === 'custom' && hbCustomType.trim().length < 3) return 'Write your assessment type (at least 3 characters).';
        const n = hbObjectiveText.trim().length;
        if (hbType === 'custom' && n < 20) return `With "Write your own", type at least 20 characters of objective (${n} so far).`;
        return '';
    }
    function whyApproveObjective(): string {
        if (hbBusy) return 'Working…';
        const n = hbObjective.trim().length;
        if (n < 40) return `The objective needs at least 40 characters (${n} so far). Draft it with the AI or write it.`;
        if (!hbOutputs.trim()) return 'List at least one expected output (one per line).';
        const marker = markerIn(hbObjective) || markerIn(hbOutputs);
        if (marker) return `Remove the check note "${marker}" from the text: it is not part of the objective.`;
        return '';
    }
    function whyDraftMandate(): string {
        if (hbBusy) return 'Working…';
        if (!hbApproverId) return 'Choose the approver first: the draft names the sponsor.';
        return '';
    }
    function whySubmitMandate(): string {
        if (hbBusy) return 'Working…';
        if (!hbApproverId) return 'Choose the approver (the sponsor\'s account).';
        if (!hbValidUntil) return 'Choose the date the mandate is valid until.';
        const short = (hbChoices.mandate_fields ?? []).filter((f: Record<string, any>) => (hbFields[f.name] ?? '').trim().length < 10)
            .map((f: Record<string, any>) => f.label);
        if (short.length) return `Complete ${short.join(', ')} (at least 10 characters each).`;
        for (const name of Object.keys(MANDATE_PARTS)) {
            const missing = partsMissing(name);
            if (missing.length) return `Make ${name === 'access_boundaries' ? 'Access boundaries' : 'Testing permissions'} concrete: write ${missing.map((m) => `"${m}"`).join(' and ')} (at least 5 characters each).`;
        }
        const marked = (hbChoices.mandate_fields ?? []).map((f: Record<string, any>) => markerIn(hbFields[f.name] ?? '')).find(Boolean);
        if (marked) return `Remove the check note "${marked}" from the fields: it is not part of the request.`;
        return '';
    }
    function whyDecide(flowId: string, decision: string): string {
        if (hbBusy) return 'Working…';
        if (decision !== 'accept' && (hbDecisionNotes[flowId] ?? '').trim().length < 5) return 'Write the reason in "Your notes" (at least 5 characters).';
        return '';
    }
    function removedText(r: Record<string, any>): string {
        const field = r.field ? `${String(r.field).replace(/_/g, ' ')}: ` : '';
        return `${field}"${r.sentence}" — ${REMOVED_REASONS[r.reason] ?? 'did not pass a check'}`;
    }
    function whyUnderstand(): string {
        if (unBusy) return 'Preparing drafts…';
        if (ssBusy) return 'Reading the scope…';
        if (dsBusy) return 'Wait until the checks finish.';
        if (!ssDomainId || !unFrameworkId) return 'The case has no organization or framework yet (Step 1).';
        return '';
    }
    // Stored times are UTC; they are shown in the browser's local time zone, always as YYYY-MM-DD HH:mm.
    const PERSON_TIME = new Intl.DateTimeFormat('en-CA', { year: 'numeric', month: '2-digit', day: '2-digit',
        hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
    function personDate(iso: string | undefined): string {
        if (!iso) return '';
        if (/^\d{4}-\d{2}-\d{2}$/.test(iso)) return iso;  // a date without a time is not shifted
        const at = new Date(iso);
        if (Number.isNaN(at.getTime())) return iso.slice(0, 16).replace('T', ' ');
        const p = Object.fromEntries(PERSON_TIME.formatToParts(at).map((x) => [x.type, x.value]));
        return `${p.year}-${p.month}-${p.day} ${p.hour}:${p.minute}`;
    }
    // ---- Step 1: Understand the organization (drafts only) -----------------------------------
    async function loadUnderstandInputs() {
        try {
            const data = (await sicoPostAction('understand', { action: 'inputs' })).data as Record<string, any>;
            unFrameworks = data?.understand?.frameworks ?? [];
            unTypes = data?.understand?.assessment_types ?? [];
        } catch { /* the bar stays empty; the old input below still works */ }
    }
    function understandFields(extra: Record<string, string> = {}): Record<string, string> {
        // The backend takes organization, framework, type and text from the approved case (S2); case_id binds the run.
        return { domain_id: ssDomainId, perimeter_id: ssPerimeterId, framework_id: unFrameworkId, case_id: hbCase?.id ?? '',
            assessment_type: unType, custom_type: unCustomType.trim(),
            purpose: unType === 'custom' ? unPurpose.trim() : '', ...extra };
    }
    async function runUnderstanding() {
        if (unBusy || !ssDomainId || !unFrameworkId) return;
        unBusy = true; unError = ''; unDrafts = [];
        const started = Date.now();
        try {
            const context = (await sicoPostAction('understand', understandFields({ action: 'context' }))).data as Record<string, any>;
            const assets = (context?.understand?.assets ?? []) as Record<string, any>[];
            // Whole organization: the profile is made per department, then merged by code (no model call).
            const departments = (context?.understand?.departments ?? []) as Record<string, any>[];
            const jobs: [string, string][] = [['profile', ''], ['scope', ''], ...assets.map((a) => ['asset', String(a.cite)] as [string, string])];
            const total = jobs.length + Math.max(0, departments.length - 1);
            let step = 0;
            unTotal = total; unStep = 0;
            for (const [kind, cite] of jobs) {
                step += 1;
                unProgress = `Draft ${step} of ${total} (${kind}${cite ? ' ' + cite : ''}) · one request at a time · stored in the case`;
                unStep = step - 1;
                if (kind === 'profile' && departments.length) {
                    const collected: Record<string, any>[] = [];
                    for (const [i, dept] of departments.entries()) {
                        if (i) step += 1;
                        unProgress = `Draft ${step} of ${total} (profile: ${dept.department}) · one request at a time · stored in the case`;
                        unStep = step - 1;
                        try {
                            const response = await sicoPostAction('understand', { ...understandFields({ action: 'draft', kind: 'profile' }), perimeter_id: String(dept.id) });
                            const part = (response.data as Record<string, any>)?.understand?.draft;
                            for (const st of part?.statements ?? []) collected.push({ ...st, department: dept.department });
                        } catch { /* a failed department adds nothing; the merge shows what was kept */ }
                    }
                    try {
                        const merged = await sicoPostAction('understand', understandFields({ action: 'merge_profile', statements: JSON.stringify(collected) }));
                        const draft = (merged.data as Record<string, any>)?.understand?.draft;
                        if (draft) unDrafts = [...unDrafts, draft];
                    } catch (error) {
                        unDrafts = [...unDrafts, { kind, failed: true, reason: error instanceof Error ? error.message : 'failed' }];
                    }
                    continue;
                }
                try {
                    // An asset review may cite the accepted profile statements about this asset (checked again by code).
                    const profile = kind === 'asset' ? (unDrafts.find((d) => d.kind === 'profile' && !d.failed)?.statements ?? [])
                        .map((st: Record<string, any>) => ({ text: st.text, source_key: st.source_key })) : [];
                    const response = await sicoPostAction('understand', understandFields({ action: 'draft', kind,
                        ...(cite ? { asset_cite: cite } : {}), ...(profile.length ? { profile_statements: JSON.stringify(profile) } : {}) }));
                    const draft = (response.data as Record<string, any>)?.understand?.draft;
                    if (draft) unDrafts = [...unDrafts, draft];
                } catch (error) {
                    unDrafts = [...unDrafts, { kind, failed: true, asset: cite, reason: error instanceof Error ? error.message : 'failed' }];
                }
            }
            unStep = total;
            unProgress = `${unDrafts.filter((d) => !d.failed).length} drafts in ${Math.round((Date.now() - started) / 1000)}s · stored in the case (no platform record written)`;
            void loadHandbookCaseQuietly();  // step 3 preview reads the stored run
        } catch (error) {
            unError = error instanceof Error ? error.message : 'The drafts could not be prepared.';
        } finally {
            unBusy = false;
        }
    }
    function sourceText(source: Record<string, any>): string {
        if (source.kind === 'file') return `${source.cite} · ${source.file} · ${locatorText(source.locator ?? {})}`;
        return `${source.cite} · ${source.name ?? source.kind}`;
    }
    function levelText(rating: Record<string, any>): string {
        return rating?.level && rating.level !== 'not_rated' ? `Proposed: ${rating.level}` : 'Not rated';
    }

    // ---- Step 2: Checks & discovered issues (drafts only) ----------------------------------------
    function discoverFields(extra: Record<string, string> = {}): Record<string, string> {
        return { domain_id: ssDomainId, perimeter_id: ssPerimeterId, framework_id: unFrameworkId, case_id: hbCase?.id ?? '', ...extra };
    }
    async function discoverCall(fields: Record<string, string>) {
        return ((await sicoPostAction('discover', fields)).data as Record<string, any>)?.discover ?? null;
    }
    async function runDiscovery() {
        if (dsBusy || !ssDomainId || !unFrameworkId) return;
        dsBusy = true; dsError = ''; dsPlans = []; dsPlanned = []; dsResult = null;
        const started = Date.now();
        try {
            if (!dsAssumptions.length) dsAssumptions = (await discoverCall({ action: 'assumptions' }))?.assumptions ?? [];
            const files = ((await discoverCall(discoverFields({ action: 'files' })))?.files ?? []) as Record<string, any>[];
            dsTotal = files.length + 1; dsStep = 0;  // one step per file, then the code runs the checks
            for (const [i, file] of files.entries()) {
                dsStep = i;
                dsProgress = `Choosing checks for file ${i + 1} of ${files.length} (${file.id} ${file.name}) · one request at a time · nothing is saved`;
                try {
                    const planned = (await discoverCall(discoverFields({ action: 'plan', file_id: String(file.id) })))?.planned;
                    if (planned) { dsPlanned = [...dsPlanned, planned]; dsPlans = [...dsPlans, ...(planned.plans ?? [])]; }
                } catch (error) {
                    dsPlanned = [...dsPlanned, { file: file.id, name: file.name, plans: [], dropped: [],
                        error: error instanceof Error ? error.message : 'failed' }];
                }
            }
            dsStep = files.length;
            dsProgress = 'Running the checks (code, no AI) · nothing is saved';
            const result = await rerunChecks();
            dsStep = dsTotal;
            dsProgress = `${result?.counts?.checks ?? 0} checks in ${Math.round((Date.now() - started) / 1000)}s · drafts only, not saved`;
        } catch (error) {
            dsError = error instanceof Error ? error.message : 'The checks could not run.';
        } finally {
            dsBusy = false;
        }
    }
    // The code runs the case's STORED plans with the confirmed criteria and the scope's reference date (R3, R4).
    async function rerunChecks(): Promise<Record<string, any> | null> {
        const data = await discoverCall(discoverFields({ action: 'run', plans: '[]', assumptions: '{}' }));
        dsResult = data;
        if (data?.assumptions) dsAssumptions = data.assumptions;
        return data;
    }
    function whyDiscover(): string {
        if (dsBusy) return 'Checks are running…';
        if (unBusy) return 'Wait until the drafts above are ready.';
        if (!hbCase?.scope_in_force) return `Checks run on the approved scope (step 5), which fixes the reference date: ${hbCase?.scope_reason ?? ''}`;
        if (!hbCase?.criteria) return 'Confirm the assessment criteria first (step 5).';
        return '';
    }
    async function rerunWithAssumptions() {
        if (dsBusy || !dsPlans.length || whyDiscover()) return;
        dsBusy = true; dsError = '';
        try { await rerunChecks(); } catch (error) {
            dsError = error instanceof Error ? error.message : 'The checks could not run.';
        } finally { dsBusy = false; }
    }
    function checkFiles(check: Record<string, any>): string {
        const p = check.plan.parameters ?? {};
        return [p.file, p.other_file].filter(Boolean).join(' + ');
    }
    function checkAssumption(check: Record<string, any>): string {
        const a = check.assumption;
        return a ? `${a.label} ${a.value} ${a.unit}${a.edited ? ' (edited)' : ''}` : '—';
    }
    function countsText(counts: Record<string, any>): string {
        return Object.entries(counts ?? {}).filter(([, v]) => typeof v !== 'object')
            .map(([k, v]) => `${k.replaceAll('_', ' ')}: ${v}`).join(' · ');
    }
    function locatorText(locator: Record<string, any>): string {
        if (locator.sheet) return `Sheet "${locator.sheet}", row ${locator.row}`;
        if (locator.table) return `Table ${locator.table}, row ${locator.row}`;
        if (locator.paragraph) return `Paragraph ${locator.paragraph}`;
        if (locator.page) return `Page ${locator.page}, line ${locator.line}`;
        return `Row ${locator.row}`;
    }
    function fileExtent(file: Record<string, any>): string {
        if (file.status !== 'read') return '—';
        if (file.pages) return `${file.pages} page${file.pages === 1 ? '' : 's'}`;
        const parts = [];
        if (file.rows !== null && file.rows !== undefined) parts.push(`${file.rows} rows`);
        if (file.sheets?.length > 1) parts.push(`${file.sheets.length} sheets`);
        if (file.paragraphs) parts.push(`${file.paragraphs} paragraphs`);
        return parts.join(' · ') || `${file.unit_count} units`;
    }

    // ---- Review & save to SICO -------------------------------------------------------------
    // Accepted drafts as they were generated, plus every planned slot that was not accepted
    // (with the gate's code when there was one), so the backend can say why it is skipped.
    function caseSaveDrafts(): Record<string, unknown>[] {
        const accepted = qualityDrafts
            .filter((r) => r?.draft?.status === 'new_unsaved_ai_draft_pending_verification')
            .map((r) => ({
                draft_reference: r.draft.draft_reference, accepted: true,
                record_type: String(r.draft.record_type ?? '').slice(0, 90),
                title: String(r.draft.title ?? '').slice(0, 110),
                content: String(r.draft.content ?? '').slice(0, 700),
                proposed_attributes: (r.draft.proposed_attributes ?? []).slice(0, 8),
                evidence_request: String(r.draft.evidence_request ?? '').slice(0, 300),
                verification_question: String(r.draft.verification_question ?? '').slice(0, 300),
                related_draft_references: (r.draft.related_draft_references ?? []).slice(0, 3),
                ...(r.draft.proposed_rating ? { proposed_rating: r.draft.proposed_rating } : {})
            }));
        const done = new Set(accepted.map((d) => d.draft_reference));
        const missing = (casePlan?.slots ?? []).filter((slot) => !done.has(slot.draft_reference)).map((slot) => {
            const code = (lastRejectionBySlot[slot.draft_reference] as Record<string, any> | undefined)?.failure_reason;
            return {
                draft_reference: slot.draft_reference, accepted: false,
                ...(typeof code === 'string' && /^[a-z][a-z0-9_]{1,63}$/.test(code) ? { rejection_reason: code } : {}),
                related_draft_references: slot.parent_reference ? [slot.parent_reference] : []
            };
        });
        return [...accepted, ...missing].slice(0, 60);
    }

    function caseSaveFields(action: string, extra: Record<string, string> = {}): Record<string, string> {
        return {
            action, folder_id: saveDomainId, risk_assessment_id: saveRiskAssessmentId,
            compliance_assessment_id: saveAuditId,
            framework_id: String(authorizedFrameworkSource?.framework_id ?? ''),
            organization_name: organization.trim(), objective: instruction.trim(),
            drafts: JSON.stringify(caseSaveDrafts()), ...extra
        };
    }

    function saveDomain(): Record<string, any> | null {
        return (saveScope?.domains ?? []).find((d: Record<string, any>) => d.id === saveDomainId) ?? null;
    }

    function pickSaveDefaults() {
        const domain = saveDomain();
        const risks = (domain?.risk_assessments ?? []) as Record<string, any>[];
        saveRiskAssessmentId = String((risks.find((r) => r.rates_proposals) ?? risks[0])?.id ?? '');
        saveAuditId = String(domain?.audits?.[0]?.id ?? '');
    }

    async function caseSaveRun(task: () => Promise<void>) {
        if (saveBusy) return;
        saveBusy = true; saveError = '';
        try {
            await task();
        } catch (error) {
            saveError = error instanceof Error ? error.message : 'The case review could not finish. Nothing was saved.';
        } finally {
            saveBusy = false;
        }
    }

    function openCaseSave() {
        void caseSaveRun(async () => {
            const response = await sicoPostAction('case_save_scope', {
                organization_name: organization.trim(),
                framework_id: String(authorizedFrameworkSource?.framework_id ?? '')
            });
            saveScope = (response.data as Record<string, any>)?.case_save_scope ?? null;
            saveDomainId = String(saveScope?.suggested_domain_id ?? saveScope?.domains?.[0]?.id ?? '');
            pickSaveDefaults();
            if (saveDomainId) await refreshCaseSavePlan();
        });
    }

    async function refreshCaseSavePlan() {
        savePreview = null; saveConfirmed = false; saveNotice = '';
        const response = await sicoPostAction('case_save_review', caseSaveFields('plan'));
        savePlan = (response.data as Record<string, any>)?.case_save_review ?? null;
        saveLocalDraftCheckpoint();
    }

    // After leaving the page and coming back: the same scope, then the plan with its record links.
    function restoreCaseSave(domainId: string, riskAssessmentId: string, auditId: string) {
        return caseSaveRun(async () => {
            const response = await sicoPostAction('case_save_scope', {
                organization_name: organization.trim(),
                framework_id: String(authorizedFrameworkSource?.framework_id ?? '')
            });
            saveScope = (response.data as Record<string, any>)?.case_save_scope ?? null;
            if (!(saveScope?.domains ?? []).some((d: Record<string, any>) => d.id === domainId)) return;
            saveDomainId = domainId;
            const domain = saveDomain();
            saveRiskAssessmentId = (domain?.risk_assessments ?? []).some((r: Record<string, any>) => r.id === riskAssessmentId) ? riskAssessmentId : '';
            saveAuditId = (domain?.audits ?? []).some((a: Record<string, any>) => a.id === auditId) ? auditId : '';
            await refreshCaseSavePlan();
        });
    }

    function changeCaseSaveScope(domainChanged: boolean) {
        if (domainChanged) pickSaveDefaults();
        void caseSaveRun(refreshCaseSavePlan);
    }

    function previewCaseSaveStage() {
        void caseSaveRun(async () => {
            saveNotice = ''; saveConfirmed = false;
            const response = await sicoPostAction('case_save_review', caseSaveFields('preview'));
            const data = (response.data as Record<string, any>)?.case_save_review ?? null;
            savePlan = data;
            savePreview = data?.preview ?? null;
        });
    }

    function approveAndSaveStage() {
        const preview = savePreview;
        if (!preview?.can_save || !saveConfirmed) return;
        void caseSaveRun(async () => {
            const response = await sicoPostAction('case_save_review', caseSaveFields('save', {
                stage: String(preview.stage), prepared_digest: String(preview.prepared_digest),
                confirm_reviewed: 'true'
            }));
            savePlan = (response.data as Record<string, any>)?.case_save_review ?? null;
            savePreview = null; saveConfirmed = false;
            const label = savePlan?.stages?.find((s: Record<string, any>) => s.stage === preview.stage)?.label ?? preview.stage;
            saveNotice = `${label} saved to SICO. Open the new records from the links below.`;
        });
    }

    function stageLabel(stage: string): string {
        return savePlan?.stages?.find((s: Record<string, any>) => s.stage === stage)?.label ?? stage;
    }

    function proposedText(value: unknown): string {
        return typeof value === 'string' && value && value !== 'not_rated' ? `Proposed: ${value}` : 'Not rated';
    }

    // Extract facts (1 request), judge each fact (1 request each), then save one new audit.
    // Every request makes at most one model call; nothing is saved before the last step.
    async function runPreAssessment() {
        const frameworkId = String(authorizedFrameworkSource?.framework_id ?? '');
        if (preAssessBusy || draftedCaseBusy || !frameworkId) return;
        preAssessBusy = true; preAssessError = ''; preAssessResult = null;
        preAssessStep = 0; preAssessSteps = 2;
        const scope = { framework_id: frameworkId, organization_name: organization.trim(), objective: instruction.trim() };
        try {
            const extracted = await sicoPostAction('pre_assessment_extract', scope);
            const facts = ((extracted.data as Record<string, any>)?.pre_assessment_extract?.facts ?? []) as Record<string, any>[];
            if (!facts.length) throw new Error('No fact could be quoted from the objective. Nothing was saved.');
            const toJudge = facts.map((fact, index) => ({ fact, index })).filter((item) => item.fact.judgeable);
            preAssessStep = 1; preAssessSteps = 2 + toJudge.length;
            const judgements: { fact_index: number; items: Record<string, string>[] }[] = [];
            for (const { fact, index } of toJudge) {
                const judged = await sicoPostAction('pre_assessment_judge', {
                    framework_id: frameworkId, objective: scope.objective,
                    fact_index: String(index), fact: JSON.stringify(fact)
                });
                judgements.push({ fact_index: index, items: (judged.data as Record<string, any>)?.pre_assessment_judge?.judgements ?? [] });
                preAssessStep += 1;
            }
            const saved = await sicoPostAction('pre_assessment_commit', {
                ...scope, facts: JSON.stringify(facts), judgements: JSON.stringify(judgements)
            });
            preAssessStep = preAssessSteps;
            preAssessResult = (saved.data as Record<string, any>)?.pre_assessment_commit ?? null;
        } catch (error) {
            preAssessError = error instanceof Error ? error.message : 'The AI pre-assessment could not finish. Nothing was saved.';
        } finally {
            preAssessBusy = false;
        }
    }

    async function loadSavedControlProgress(caseId = '') {
        try {
            const response = await sicoPostAction('requirement_review', {
                action: 'status', engagement_id: caseId || activeEngagement
            });
            const progress = (response.data as Record<string, any>)?.control_review?.progress;
            if (progress?.case_id) {
                controlProgress = progress;
                controlError = '';
            }
        } catch {
            // An unprovisioned or not-yet-saved company has no control records.
            // Do not display a misleading result or ask for manual UUIDs.
        }
    }

    async function generateAndSaveNextControl() {
        if (controlBusy || !controlProgress?.case_id) return;
        controlBusy = true;
        controlError = '';
        controlNotice = '';
        try {
            const response = await sicoPostAction('requirement_review', {
                action: 'generate_and_save', engagement_id: activeEngagement,
                confirm_preliminary_write: 'true'
            });
            const result = (response.data as Record<string, any>)?.control_review;
            if (result?.business_records_written !== true || result?.verified !== true ||
                !result?.progress?.case_id || result?.record?.result !== 'not_assessed') {
                throw new Error('The audit record could not be independently verified as saved.');
            }
            controlProgress = result.progress;
            controlNotice = 'A control-specific review was generated and retrieved through SICO.';
        } catch (error) {
            controlError = error instanceof Error ? error.message : 'Control review could not be saved.';
        } finally {
            controlBusy = false;
        }
    }


    async function startGeneratedCase(event: SubmitEvent) {
        event.preventDefault();
        await generateConnectedThrough(16);
    }

    async function generateConnectedThrough(lastActivity: number) {
        if (sixteenBusy || !organization.trim() || !frameworkSearch.trim() || instruction.trim().length < 20) return;
        sixteenBusy = true;
        sixteenError = '';
        caseSaveNotice = '';
        const submitted = {
            organization_name: organization.trim(), framework_name: frameworkSearch.trim(), problem: instruction.trim()
        };
        const fingerprint = JSON.stringify(submitted);
        if (fingerprint !== generatedFor) {
            generatedSixteen = [];
            generatedFor = fingerprint;
        }
        try {
            // A single click generates sequentially; each validated result is
            // displayed immediately and a retry resumes the first missing item.
            for (let number = generatedSixteen.length + 1; number <= lastActivity; number++) {
                // Prior Qwen work products form the shared, unverified case context.
                // Only bounded earlier-stage text and proposed objects are forwarded.
                const keyStages = new Set([2, 4, 6, 7, 9, 11, 12]);
                const prior = generatedSixteen.filter((item) =>
                    keyStages.has(Number(item.number)) || Number(item.number) >= number - 2
                ).map((item) => ({
                    number: Number(item.number),
                    analysis: String(item.analysis ?? '').slice(0, 180),
                    proposed_work: String(item.proposed_work ?? '').slice(0, 180),
                    case_profile: item.case_profile ?? null,
                    candidate_assets: item.candidate_assets ?? []
                }));
                const response = await sicoPostAction('ai_sixteen_item', {
                    ...submitted, activity_number: String(number),
                    case_context: JSON.stringify(prior)
                });
                const result = (response.data as Record<string, any>)?.ai_sixteen_item;
                if (!result || result.activity_number !== number ||
                    !result.activity || result.activity.number !== number ||
                    typeof result.activity.analysis !== 'string') {
                    throw new Error(`Activity ${number} returned an invalid draft result.`);
                }
                generatedSixteen = [...generatedSixteen, result.activity];
            }
        } catch (err) {
            sixteenError = err instanceof Error ? err.message : 'Draft generation stopped unexpectedly.';
        }
        // This phase is GENERATION ONLY by user request. Never try to create,
        // approve or save an audit or tenant after finishing the 16 drafts.
        sixteenBusy = false;
    }
    const latestResponse = $derived(form as Record<string, any> | null);
    $effect(() => {
        if (latestResponse?.sico_run) lastAgentRun = latestResponse;
        if (latestResponse?.workflow_options) eligibleOptions = latestResponse.workflow_options;
        if (latestResponse?.workflow_prepared) {
            generatedAssessment = latestResponse?.generated_assessment ?? null;
            generationError = String(latestResponse?.generation_error ?? '');
            preparedWorkflow = latestResponse.workflow_prepared;
            activeEngagement = String(preparedWorkflow?.engagement_id ?? '');
            if (preparedWorkflow?.lifecycle) lifecycleProgress = preparedWorkflow.lifecycle;
            recordedApproval = null;
        }
        if (latestResponse?.workflow_review) {
            preparedWorkflow = latestResponse.workflow_review;
            recordedApproval = latestResponse.workflow_review.approved ?
                { commit_enabled: latestResponse.workflow_review.commit_enabled } : null;
        }
        if (latestResponse?.workflow_approved) recordedApproval = latestResponse.workflow_approved;
        const newlySavedCase = latestResponse?.workflow_committed?.business_records_written === true
            ? String(preparedWorkflow?.engagement_id ?? activeEngagement) : '';
        if (newlySavedCase && newlySavedCase !== lastControlCaseLoaded) {
            lastControlCaseLoaded = newlySavedCase;
            void loadSavedControlProgress(newlySavedCase);
        }
        if (latestResponse?.workflow_committed?.workflow) {
            activeEngagement = String(preparedWorkflow?.engagement_id ?? activeEngagement);
            if (latestResponse.workflow_committed.lifecycle)
                lifecycleProgress = latestResponse.workflow_committed.lifecycle;
        }
        if (latestResponse?.lifecycle_status) {
            lifecycleProgress = latestResponse.lifecycle_status;
            activeEngagement = String(latestResponse.lifecycle_status.engagement_id ?? activeEngagement);
        }
        if (latestResponse?.lifecycle_next) {
            lifecycleProposal = latestResponse.lifecycle_next;
            lifecycleApproval = null;
            if (lifecycleProposal?.lifecycle) lifecycleProgress = lifecycleProposal.lifecycle;
        }
        if (latestResponse?.lifecycle_stage_approved) lifecycleApproval = latestResponse.lifecycle_stage_approved;
        if (latestResponse?.lifecycle_stage_committed) {
            if (latestResponse.lifecycle_stage_committed.lifecycle)
                lifecycleProgress = latestResponse.lifecycle_stage_committed.lifecycle;
            lifecycleProposal = null;
            lifecycleApproval = null;
        }
    });
    const result = $derived((latestResponse?.sico_run ? latestResponse : lastAgentRun) as Record<string, any> | null);
    const run = $derived(result?.sico_run as Record<string, any> | undefined);
    const plan = $derived(result?.sico_plan as Record<string, any> | undefined);
    const agent = $derived(result?.sico_agent as Record<string, any> | undefined);
    const discovery = $derived(result?.discovery ?? result?.records ?? null);
    const advisory = $derived(result?.draft ?? result?.case_plan ?? result?.case_intake ?? null);
    const providerMode = $derived(String(advisory?.source_summary?.provider_mode ?? 'unknown'));
    const providerFailed = $derived(/fallback|error|failed|unavailable/i.test(providerMode));
    const recordsReady = $derived(run?.discovery === 'completed');
    const intakeReady = $derived(run?.intake === 'completed' && !providerFailed);
    const recordGroups = $derived(summarizeRecordGroups(discovery));
    const advisoryNotes = $derived(intakeReady ? collectPlainNotes(advisory) : []);
    const discoveryFailure = $derived(String(result?.discovery_error ?? '').trim());
    const intakeFailure = $derived(String(result?.intake_error ?? '').trim());
    const needsOrganization = $derived(!organization.trim() && (
        /organization|domain/i.test(discoveryFailure) || !recordsReady
    ));

    const examples = [
        'Assess the cybersecurity compliance of Demo Bank in Saudi Arabia against NCA ECC. Look up permitted records, identify missing information, and propose next steps for human review.',
        'Prepare an ISO 27001:2022 assessment plan. Confirm the scope, discover authorized records, and identify evidence that still needs review.',
        'Investigate our cybersecurity risk exposure, existing safeguards, and the additional information needed for a formal risk assessment.',
        'Assess our readiness for an internal security audit. Report only verified records and identify unanswered questions.'
    ];

    type Group = { label: string; count: number; examples: string[] };
    function isObject(v: unknown): v is Record<string, unknown> {
        return !!v && typeof v === 'object' && !Array.isArray(v);
    }
    function plainText(v: unknown): string {
        if (typeof v !== 'string') return '';
        const s = v.replace(/\s+/g, ' ').trim();
        if (!s || /^[\[{]/.test(s) || s.length > 650 || /\"[a-z_]+\"\s*:/.test(s)) return '';
        return s;
    }
    // Presentation only: preserve the original keys and values in checkpoint JSON.
    // Turns labels like asset_type / owner_role / linkedRiskReference into readable text.
    function displayFieldLabel(raw: unknown): string {
        const label = String(raw ?? '')
            .replace(/([a-z0-9])([A-Z])/g, '$1 $2')
            .replace(/[_-]+/g, ' ')
            .replace(/\s*\/\s*/g, ' / ')
            .replace(/\s+/g, ' ')
            .trim();
        const abbreviations = new Set(['AI', 'API', 'CSF', 'CVSS', 'GRC', 'ID', 'IP', 'ISO', 'IT', 'MFA', 'NCA', 'PDPL', 'RBAC', 'RPO', 'RTO', 'SICO', 'SOC', 'URL']);
        return label.split(' ').map(part => {
            if (!part || part === '/') return part;
            const upper = part.toUpperCase();
            return abbreviations.has(upper) ? upper : part.charAt(0).toUpperCase() + part.slice(1).toLowerCase();
        }).join(' ');
    }

    function itemLabel(v: unknown): string {
        if (!isObject(v)) return '';
        for (const k of ['name', 'title', 'ref_id', 'label']) {
            const name = plainText(v[k]);
            if (name) return name.slice(0, 95);
        }
        return '';
    }
    function summarizeRecordGroups(source: unknown): Group[] {
        const found = new Map<string, Group>();
        const categories: [RegExp, string][] = [
            [/framework|librar/i, 'Frameworks'],
            [/asset/i, 'Assets'],
            [/polic/i, 'Policies'],
            [/applied.control|safeguard|^controls?$/i, 'Controls'],
            [/eviden/i, 'Evidence'],
            [/assessment/i, 'Assessments'],
            [/risk.scenario/i, 'Risk scenarios'],
            [/domain|folders?/i, 'Organizations / folders']
        ];
        function walk(v: unknown, depth: number) {
            if (depth > 4 || !isObject(v)) return;
            for (const [key, child] of Object.entries(v)) {
                const type = categories.find(([re]) => re.test(key))?.[1];
                if (type && Array.isArray(child)) {
                    const labelled = child.map(itemLabel).filter(Boolean);
                    if (child.length || labelled.length) {
                        const group = found.get(type) ?? { label: type, count: 0, examples: [] };
                        group.count += child.length;
                        for (const name of labelled) {
                            if (group.examples.length < 3 && !group.examples.includes(name)) group.examples.push(name);
                        }
                        found.set(type, group);
                    }
                } else if (isObject(child)) {
                    walk(child, depth + 1);
                }
            }
        }
        walk(source, 0);
        return [...found.values()].slice(0, 8);
    }
    function collectPlainNotes(source: unknown): string[] {
        const output: string[] = [];
        const matching = /summary|objective|recommendation|next.step|question|missing|warning|human.review/i;
        function walk(v: unknown, depth: number) {
            if (depth > 3 || output.length >= 5) return;
            if (Array.isArray(v)) {
                for (const child of v.slice(0, 6)) {
                    const text = plainText(child);
                    if (text && !output.includes(text)) output.push(text);
                    else if (isObject(child)) walk(child, depth + 1);
                }
                return;
            }
            if (!isObject(v)) return;
            for (const [key, child] of Object.entries(v)) {
                if (output.length >= 5) return;
                if (!matching.test(key)) continue;
                const text = plainText(child);
                if (text && !output.includes(text)) output.push(text);
                else if (Array.isArray(child) || isObject(child)) walk(child, depth + 1);
            }
        }
        walk(source, 0);
        return output;
    }
</script>

<svelte:head>
    <title>SICO AI Next — Assessment Workspace</title>
    <meta name="description" content="Generate structured, reviewable GRC case drafts using the existing SICO workspace." />
</svelte:head>

<div class="workspace">
    <div class="shell">
        <header class="topbar">
            <div class="logo">✦</div>
            <div><strong>SICO AI</strong><small>ASSESSMENT WORKSPACE</small></div>
            <span class="scope-pill">Uses your GRC permissions</span>
        </header>

        <section class="report ss-section hb-section" aria-label="Objective and mandate">
            <h2>Step 1 · Objective <span class="footnote">handbook step 1 · saved in SICO</span></h2>
            {#if hbError}<p class="message error" role="alert">{hbError}</p>{/if}
            {#if hbNotice}<p class="footnote" role="status">{hbNotice}</p>{/if}
            {#if !hbCase}
                <p class="report-intro">Start with the three initial inputs. Until the mandate (Step 2) is accepted, SICO reads nothing about the organization: only its name is used. Your own text says why the assessment is done; it is never used as evidence.</p>
                <div class="cs-scope">
                    <label>Organization
                        <select bind:value={hbDomainId} disabled={hbBusy}>
                            <option value="">Choose an organization…</option>
                            {#each hbChoices.organizations ?? [] as org (org.id)}<option value={org.id}>{org.name}</option>{/each}
                        </select>
                    </label>
                    <label>Framework and edition
                        <select bind:value={hbFrameworkId} disabled={hbBusy}>
                            <option value="">Choose a loaded framework…</option>
                            {#each hbChoices.frameworks ?? [] as fw (fw.id)}<option value={fw.id}>{fw.name}{fw.edition ? ` — ${fw.edition}` : ''}</option>{/each}
                        </select>
                    </label>
                    <label>Assessment type
                        <select bind:value={hbType} disabled={hbBusy}>
                            {#each hbChoices.assessment_types ?? [] as t (t.id)}<option value={t.id}>{t.name}</option>{/each}
                        </select>
                    </label>
                </div>
                {#if hbType === 'custom'}
                    <label class="ss-purpose">Your assessment type<input type="text" bind:value={hbCustomType} maxlength="120" disabled={hbBusy} /></label>
                {/if}
                <label class="ss-purpose">{hbType === 'custom' ? 'Objective (required): why the assessment is done and what management needs to decide' : 'Objective in your words (optional): without it, the AI drafts the objective from the type and the inputs above'} · kept exactly as typed
                    <textarea bind:value={hbObjectiveText} rows="3" maxlength="2000" disabled={hbBusy}></textarea>
                </label>
                <div class="hb-actions">
                    <button type="button" class="hb-btn" disabled={Boolean(whyStart())} title={whyStart()} onclick={startHandbookCase}>{hbBusy ? 'Saving…' : 'Start the case'}</button>
                    {#if whyStart()}<span class="hb-why">{whyStart()}</span>{/if}
                </div>
            {:else}
                <dl class="hb-inputs">
                    <dt>Organization</dt><dd>{hbCase.inputs.organization.name}</dd>
                    <dt>Framework</dt><dd>{hbCase.inputs.framework.name}{hbCase.inputs.framework.ref_id ? ` — ${hbCase.inputs.framework.ref_id}` : ''}{hbCase.inputs.framework.library_version != null ? ` · library version ${hbCase.inputs.framework.library_version}` : ''}{hbCase.inputs.framework.publication_date ? ` · published ${hbCase.inputs.framework.publication_date}` : ''}</dd>
                    <dt>Assessment type</dt><dd>{hbCase.inputs.assessment_type.label}</dd>
                    <dt>Your text (kept as typed)</dt><dd>{hbCase.inputs.objective_text || '— (none: drafted from the type and the inputs)'}</dd>
                </dl>
                {#if hbCase.objective}
                    <div class="hb-approved">
                        <strong>Approved objective</strong>
                        <p>{hbCase.objective.text}</p>
                        <ul>{#each hbCase.objective.expected_outputs as out, i (i)}<li>{out}</li>{/each}</ul>
                        <p class="cs-note">Approved by {hbCase.objective.approved_by_email} on {personDate(hbCase.objective.approved_at)}{hbCase.objective.edited_from_draft ? ' · edited from the AI draft' : ''}.</p>
                    </div>
                {:else}
                    <div class="hb-actions">
                        <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} title={hbBusy ? 'Working…' : ''} onclick={draftHandbookObjective}>{hbBusy ? 'Working…' : 'Draft the objective (AI, from your inputs only)'}</button>
                        {#if hbBusy}<span class="hb-why">Working…</span>{/if}
                    </div>
                    <label class="ss-purpose">Objective (edit it before approving)
                        <textarea bind:value={hbObjective} rows="3" maxlength="2000" disabled={hbBusy}></textarea>
                    </label>
                    <label class="ss-purpose">Expected outputs (one per line)
                        <textarea bind:value={hbOutputs} rows="4" maxlength="2000" disabled={hbBusy}></textarea>
                    </label>
                    <div class="hb-actions">
                        <button type="button" class="hb-btn" disabled={Boolean(whyApproveObjective())} title={whyApproveObjective()} onclick={approveHandbookObjective}>Approve the objective</button>
                        {#if whyApproveObjective()}<span class="hb-why">{whyApproveObjective()}</span>{/if}
                    </div>
                    <p class="cs-note">A draft is not an approval: you approve the objective, the AI cannot.</p>
                    {#if hbRemovedObjective.length}
                        <details class="hb-removed"><summary>Removed by the checks ({hbRemovedObjective.length})</summary>
                            <ul>{#each hbRemovedObjective as r, i (i)}<li>{removedText(r)}</li>{/each}</ul>
                        </details>
                    {/if}
                {/if}
                <h2>Step 2 · Mandate <span class="footnote">handbook step 2 · native validation flow</span></h2>
                {#if !hbCase.objective}
                    <p class="cs-note">Approve the objective first.</p>
                {:else}
                    {#if hbCase.mandate}
                        <div class="hb-mandate">
                            <p><strong>{hbCase.mandate.ref_id}</strong> <span class="status-pill">{hbCase.mandate.status}</span> · requester {hbCase.mandate.requester} · approver {hbCase.mandate.approver} · period {hbCase.mandate.valid_from} to {hbCase.mandate.valid_until}</p>
                            <ol class="hb-events">{#each hbCase.mandate.events as e, i (i)}<li>{personDate(e.at)} · {e.type} · {e.actor}{e.notes ? ` — ${e.notes}` : ''}</li>{/each}</ol>
                            {#if hbCase.mandate.change_note}<p class="cs-new" role="status">Changes requested by {hbCase.mandate.change_note.by} on {personDate(hbCase.mandate.change_note.at)}: “{hbCase.mandate.change_note.notes}”. The form below holds your previous request: change it and submit it again.</p>{/if}
                            <p class="cs-note">Also in the platform's Validation flows ({hbCase.mandate.native_url}) for users with access.</p>
                            {#if ['submitted', 'change_requested'].includes(hbCase.mandate.status)}
                                <div class="hb-actions">
                                    <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} title={hbBusy ? 'Working…' : ''} onclick={() => decideHandbookMandate(String(hbCase?.mandate?.flow_id ?? ''), 'drop')}>Withdraw the request</button>
                                    {#if hbBusy}<span class="hb-why">Working…</span>{/if}
                                </div>
                            {/if}
                        </div>
                    {/if}
                    {#if mandateFormOpen()}
                        <div class="cs-scope">
                            <label>Approver (the sponsor's account; never you)
                                <select bind:value={hbApproverId} disabled={hbBusy}>
                                    <option value="">Choose the approver…</option>
                                    {#each (hbCase?.raci_sponsor_id ? (hbChoices.approvers ?? []).filter((a: Record<string, any>) => a.id === hbCase?.raci_sponsor_id) : hbChoices.approvers ?? []) as a (a.id)}<option value={a.id}>{a.name} — {a.email}</option>{/each}
                                </select>
                                {#if hbCase?.raci_sponsor_id}<span class="cs-note">The case has a confirmed RACI: the request goes only to its sponsor.</span>{/if}
                            </label>
                            <label>Sponsor's role (optional)<input type="text" bind:value={hbSponsorRole} maxlength="120" disabled={hbBusy} /></label>
                            <label>Mandate valid until<input type="date" bind:value={hbValidUntil} disabled={hbBusy} /><span class="hb-iso" aria-hidden="true">{isoDay(hbValidUntil) || 'YYYY-MM-DD'}</span></label>
                        </div>
                        <div class="hb-actions">
                            <button type="button" class="hb-btn hb-btn-secondary" disabled={Boolean(whyDraftMandate())} title={whyDraftMandate()} onclick={draftHandbookMandate}>{hbBusy ? 'Working…' : 'Draft the request (AI)'}</button>
                            {#if whyDraftMandate()}<span class="hb-why">{whyDraftMandate()}</span>{/if}
                        </div>
                        {#each hbChoices.mandate_fields ?? [] as f (f.name)}
                            <label class="ss-purpose">{f.label} <span class="cs-note">{f.help}</span>
                                <textarea rows={MANDATE_PARTS[f.name] ? 3 : 2} maxlength="800" disabled={hbBusy} value={hbFields[f.name] ?? ''} oninput={(event) => { hbFields = { ...hbFields, [f.name]: (event.currentTarget as HTMLTextAreaElement).value }; }}></textarea>
                            </label>
                        {/each}
                        <label class="ss-purpose">Note to the approver (optional)<input type="text" bind:value={hbNotes} maxlength="1000" disabled={hbBusy} /></label>
                        <div class="hb-actions">
                            <button type="button" class="hb-btn" disabled={Boolean(whySubmitMandate())} title={whySubmitMandate()} onclick={submitHandbookMandate}>Submit the mandate request</button>
                            {#if whySubmitMandate()}<span class="hb-why">{whySubmitMandate()}</span>{/if}
                        </div>
                        {#if hbRemovedMandate.length}
                            <details class="hb-removed"><summary>Removed by the checks ({hbRemovedMandate.length})</summary>
                                <ul>{#each hbRemovedMandate as r, i (i)}<li>{removedText(r)}</li>{/each}</ul>
                            </details>
                        {/if}
                    {/if}
                {/if}
                <p class={mandateInForce ? 'ss-read' : 'cs-new'} role="status">{mandateInForce ? `Mandate in force until ${hbCase.mandate?.valid_until}: SICO may read this organization's records and files.` : `Reading is locked: ${hbCase.mandate_reason}`}</p>
                <div class="hb-actions">
                    <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} title={hbBusy ? 'Working…' : ''} onclick={startNewHandbookCase}>Start a new case</button>
                    {#if hbBusy}<span class="hb-why">Working…</span>{/if}
                </div>
            {/if}
            {#if (hbChoices.approvals ?? []).length}
                <h2>Requests you approve <span class="footnote">mandates (step 2), scopes (step 5), risk methodologies (step 12) and risk acceptances (step 18)</span></h2>
                {#each hbChoices.approvals as a (a.flow_id)}
                    <div class="hb-mandate">
                        <p><strong>{flowLabel(a.kind)} {a.ref_id}</strong> <span class="status-pill">{a.status}</span> · {a.organization} · requested by {a.requester}</p>
                        <pre class="hb-request">{a.request_notes}</pre>
                        <ol class="hb-events">{#each a.events as e, i (i)}<li>{personDate(e.at)} · {e.type} · {e.actor}{e.notes ? ` — ${e.notes}` : ''}</li>{/each}</ol>
                        {#if ['submitted', 'accepted'].includes(a.status)}
                            <label class="ss-purpose">Your notes (required to reject, request changes or revoke)
                                <input type="text" maxlength="1000" disabled={hbBusy} value={hbDecisionNotes[a.flow_id] ?? ''} oninput={(event) => { hbDecisionNotes = { ...hbDecisionNotes, [a.flow_id]: (event.currentTarget as HTMLInputElement).value }; }} />
                            </label>
                            <div class="hb-actions">
                                {#if a.status === 'submitted'}
                                    <button type="button" class="hb-btn" disabled={Boolean(whyDecide(a.flow_id, 'accept'))} title={whyDecide(a.flow_id, 'accept')} onclick={() => decideHandbookMandate(a.flow_id, 'accept')}>Accept the {flowLabel(a.kind).toLowerCase()}</button>
                                    <button type="button" class="hb-btn hb-btn-secondary" disabled={Boolean(whyDecide(a.flow_id, 'request_change'))} title={whyDecide(a.flow_id, 'request_change')} onclick={() => decideHandbookMandate(a.flow_id, 'request_change')}>Request changes</button>
                                    <button type="button" class="hb-btn hb-btn-danger" disabled={Boolean(whyDecide(a.flow_id, 'reject'))} title={whyDecide(a.flow_id, 'reject')} onclick={() => decideHandbookMandate(a.flow_id, 'reject')}>Reject</button>
                                    {#if whyDecide(a.flow_id, 'reject')}<span class="hb-why">{hbBusy ? 'Working…' : 'Request changes and Reject: write the reason in "Your notes" (at least 5 characters).'}</span>{/if}
                                {:else}
                                    <button type="button" class="hb-btn hb-btn-danger" disabled={Boolean(whyDecide(a.flow_id, 'revoke'))} title={whyDecide(a.flow_id, 'revoke')} onclick={() => decideHandbookMandate(a.flow_id, 'revoke')}>Revoke the {flowLabel(a.kind).toLowerCase()}</button>
                                    {#if whyDecide(a.flow_id, 'revoke')}<span class="hb-why">{whyDecide(a.flow_id, 'revoke')}</span>{/if}
                                {/if}
                            </div>
                        {/if}
                    </div>
                {/each}
            {/if}
        </section>

        <section class="report ss-section" aria-label="Scope and sources">
            <h2>Scope &amp; sources</h2>
            {#if !mandateInForce}
                <p class="cs-new" role="status">Locked until the assessment mandate is accepted (handbook step 2). No organization record or file is read before then; the backend refuses it too. {hbCase?.mandate_reason ?? 'Start with Step 1 above.'}</p>
            {:else}
            <p class="report-intro">Read-only. Choose an organization and a scope to see the records and files SICO will read. Files are read by code, not by AI; their content is treated as data, and nothing written inside a file is followed.</p>
            <div class="framework-actions ss-actions">
                <button type="button" onclick={downloadQualityCheckpoint}>Download checkpoint</button>
                <span class="cs-note">Results are stored in the case (server side) and shown again after a reload; a checkpoint file is a copy, never restored into a case.</span>
            </div>
            {#if ssNotice}<p class="footnote" role="status">{ssNotice}</p>{/if}
            <p class="hb-from-case">From the case (Step 1): <strong>{hbCase?.inputs?.organization?.name}</strong> · {hbCase?.inputs?.framework?.name}{hbCase?.inputs?.framework?.ref_id ? ` — ${hbCase.inputs.framework.ref_id}` : ''} · {hbCase?.inputs?.assessment_type?.label}</p>
            <div class="cs-scope">
                <label>Scope
                    <select bind:value={ssPerimeterId} disabled={ssBusy || unBusy || dsBusy || !ssDomainId} onchange={(event) => changeScopeSelection('perimeter', event)}>
                        <option value="">Whole organization</option>
                        {#each scopeDepartments() as dept (dept.id)}<option value={dept.id}>{dept.department}</option>{/each}
                    </select>
                </label>
            </div>
            {#if s2Error}<p class="message error" role="alert">{s2Error}</p>{/if}
            {#if s2Notice}<p class="footnote" role="status">{s2Notice}</p>{/if}
            <div class="hb-actions">
                <button type="button" class="hb-btn" disabled={Boolean(whyUnderstand())} title={whyUnderstand()} onclick={() => void runUnderstanding()}>
                    {unBusy ? 'Preparing drafts…' : 'Understand the organization (AI drafts)'}
                </button>
                {#if whyUnderstand()}<span class="hb-why">{whyUnderstand()}</span>{/if}
            </div>
            {#if unTotal && (unBusy || unStep)}<progress class="sico-progress" max={unTotal} value={unStep} aria-label="Understand the organization progress">{unStep} of {unTotal}</progress>{/if}
            {#if unProgress}<p class="footnote" role="status">{unProgress}</p>{/if}
            {#if unError}<p class="message error" role="alert">{unError}</p>{/if}
            {#if ssBusy}<p class="footnote" role="status">Reading the scope…</p>{/if}
            {#if ssResult}
                <ul class="pa-result-counts ss-counts">
                    <li class="pa-count pa-tbc"><strong>{ssResult.counts.assets}</strong><span>Assets</span></li>
                    <li class="pa-count pa-tbc"><strong>{ssResult.counts.suppliers}</strong><span>Suppliers</span></li>
                    <li class="pa-count pa-tbc"><strong>{ssResult.counts.teams}</strong><span>Teams</span></li>
                    <li class="pa-count {ssResult.counts.files_not_read ? 'pa-partial' : 'pa-na'}"><strong>{ssResult.counts.files_read}/{ssResult.counts.files}</strong><span>Files read{ssResult.counts.files_not_read ? ` · ${ssResult.counts.files_not_read} not read` : ''}</span></li>
                </ul>
                {#if ssResult.files.length}
                    <table class="ss-files">
                        <thead><tr><th>File</th><th>Type</th><th>Size</th><th>Rows / pages</th><th>Status</th><th></th></tr></thead>
                        <tbody>
                            {#each ssResult.files as file (file.evidence_id)}
                                <tr>
                                    <td><strong>{file.file_name ?? '—'}</strong><span class="cs-note">{file.evidence_name} · {(file.labels ?? []).join(', ')}</span></td>
                                    <td>{(file.file_type ?? '').toUpperCase()}</td>
                                    <td>{file.size ? `${Math.max(1, Math.round(file.size / 1024))} KB` : '—'}</td>
                                    <td>{fileExtent(file)}</td>
                                    <td>{#if file.status === 'read'}<span class="ss-read">Read</span>{:else}<span class="cs-new">Not read — needs human review</span><span class="cs-note">{file.reason}</span>{/if}</td>
                                    <td>{#if file.status === 'read'}<button type="button" class="ss-preview-btn" disabled={ssBusy} onclick={() => previewScopeFile(file.evidence_id)}>Preview</button>{/if}</td>
                                </tr>
                            {/each}
                        </tbody>
                    </table>
                {:else}
                    <p class="footnote">No file in this scope.</p>
                {/if}
                {#if ssPreview}
                    <div class="cs-preview" role="status">
                        <strong>Preview: {ssPreview.file.file_name} — first {ssPreview.units.length} source units</strong>
                        <span class="cs-digest">SHA-256 {String(ssPreview.file.sha256 ?? '').slice(0, 16)}… · version {ssPreview.file.version}</span>
                        <ol class="ss-units">
                            {#each ssPreview.units as unit, i (i)}<li><span class="cs-ref">{locatorText(unit.locator)}</span> {unit.text}</li>{/each}
                        </ol>
                    </div>
                {/if}
            {/if}
            {#if ssError}<p class="message error" role="alert">{ssError}</p>{/if}
            {#if unDrafts.length}
                <div class="un-drafts" aria-label="Understand the organization drafts">
                    {#each unDrafts as d, i (i)}
                        <article class="sico-case-draft">
                            {#if d.failed}
                                <h4>{d.kind}{d.asset ? ' ' + d.asset : ''} <span class="footnote">not drafted</span></h4>
                                <p class="cs-note">{d.reason}</p>
                            {:else if d.kind === 'objective'}
                                <h4>Assessment objective <span class="footnote">draft · not saved</span></h4>
                                <p>{d.objective === 'not_rated' ? 'No objective passed the checks.' : d.objective}</p>
                            {:else if d.kind === 'profile'}
                                <h4>Organization profile <span class="footnote">draft · not saved</span></h4>
                                {#if d.merged_from_departments}<p class="cs-note">Merged by code from the department profiles; every statement was checked again.</p>{/if}
                                <ul class="un-list">{#each d.statements as st}<li><strong>{st.topic}</strong>{st.department ? ` (${st.department})` : ''} — {st.text}<span class="cs-note">{st.sources.map(sourceText).join(' | ')}</span></li>{/each}</ul>
                            {:else if d.kind === 'scope'}
                                <h4>Scope <span class="footnote">draft · not saved</span></h4>
                                <p class="cs-note">Departments: {d.included.departments.join(', ')} · Assets: {d.included.assets.length} · Suppliers: {d.included.suppliers.join(', ') || 'none'} · Files: {d.included.files.length}</p>
                                <p><strong>Information types</strong> <span class="cs-note">Candidates found by code: {(d.information_type_candidates ?? []).map((t: Record<string, any>) => t.type).join(', ') || 'none'}</span></p>
                                {#if d.information_types.length}<ul class="un-list">{#each d.information_types as it}<li><strong>{it.type}</strong> — {it.text}<span class="cs-note">{it.sources.map(sourceText).join(' | ')}</span></li>{/each}</ul>{/if}
                                {#if d.exclusions.length}<p><strong>Exclusions</strong></p><ul class="un-list">{#each d.exclusions as it}<li>{it.text}</li>{/each}</ul>{/if}
                                <p><strong>Missing information</strong>{#if d.missing_information_by_model} <span class="cs-note">AI statements accepted: {d.missing_information_by_model.accepted}{d.missing_information_by_model.retried ? ' (asked again once)' : ''}{d.missing_information_by_model.failure ? ` · the AI part failed: ${d.missing_information_by_model.failure}` : ''}</span>{/if}</p>
                                <ul class="un-list">{#each d.missing_information as it}<li>{it.text}{#if it.by_code}<span class="cs-new">from the records</span>{/if}</li>{/each}</ul>
                            {:else if d.kind === 'asset'}
                                <h4>Asset review: {d.asset} <span class="footnote">draft · not saved · scale {d.scale}</span></h4>
                                <p class="cs-note">Owner: {d.owner.present ? d.owner.owners.join(', ') : 'Owner missing (from the record)'}</p>
                                {#if d.status === 'needs_review'}<p class="cs-new">Needs review — {d.reason}</p>{/if}
                                <dl class="cs-rating">
                                    {#each ['confidentiality', 'integrity', 'availability'] as dim}
                                        <dt>{dim}</dt><dd>{levelText(d.ratings[dim])}{#if d.ratings[dim].rationale} — {d.ratings[dim].rationale}{/if}{#if d.ratings[dim].sources?.length}<span class="cs-note">{d.ratings[dim].sources.map(sourceText).join(' | ')}</span>{/if}</dd>
                                    {/each}
                                </dl>
                            {/if}
                            {#if d.removed?.length}
                                <details class="cs-skipped"><summary>Removed by the checks ({d.removed.length})</summary>
                                    <ul>{#each d.removed as r}<li>{r.reason}: {r.sentence}{r.source_key ? ` (${r.source_key})` : ''}</li>{/each}</ul>
                                </details>
                            {/if}
                        </article>
                    {/each}
                </div>
            {/if}
            {#if hbCase?.mandate_in_force}
                <div class="hb-step" aria-label="Step 3 organization profile">
                    <h3>Step 3 · Organization profile {#if hbCase.profile}<span class="status-pill">Confirmed v{hbCase.profile.version}</span>{/if} <span class="footnote">HB p.5 · from the stored “Understand the organization” run (Whole organization) and the platform records</span></h3>
                    {#if hbCase.profile}
                        <p class="cs-note">Confirmed by {hbCase.profile.confirmed_by_email} on {personDate(hbCase.profile.confirmed_at)} · {hbCase.profile.facts.length} facts · {hbCase.profile.context_requests.length} context requests · {hbCase.profile.assumptions.length} assumptions · SHA-256 {String(hbCase.profile.sha256).slice(0, 12)}…</p>
                        <ul class="un-list">{#each hbCase.profile.facts as f (f.n)}<li><strong>{f.topic ?? 'Fact'}</strong> — {f.text}{#if f.sources?.length}<span class="cs-note">{f.sources.map(sourceText).join(' | ')}</span>{/if}</li>{/each}</ul>
                        {#if hbCase.profile.assumptions.length}<p><strong>Assumptions (stated by you)</strong></p><ul class="un-list">{#each hbCase.profile.assumptions as a, i (i)}<li>{a}</li>{/each}</ul>{/if}
                    {/if}
                    {#if hbCase.profile_preview}
                        {@const pv = hbCase.profile_preview}
                        <details class="cs-skipped" open={!hbCase.profile}>
                            <summary>Business processes → systems → owner role ({pv.process_overview.rows.length} processes / information assets, by code)</summary>
                            <table class="ss-files">
                                <thead><tr><th>Business process / information</th><th>Supporting systems (linked in the platform)</th><th>Owner role</th></tr></thead>
                                <tbody>{#each pv.process_overview.rows as r, i (i)}<tr><td>{r.process}</td><td>{r.dependencies.join(', ') || '—'}</td><td>{r.owner_role ?? 'Not recorded'}</td></tr>{/each}</tbody>
                            </table>
                            {#if pv.process_overview.systems_without_process_link.length}<p class="cs-note">Systems not linked to any process: {pv.process_overview.systems_without_process_link.join(', ')}</p>{/if}
                        </details>
                        {#if !hbCase.profile}
                            <p class="cs-note">{pv.understand_run.whole_organization ? `Stored whole-organization run of ${personDate(pv.understand_run.updated_at)}.` : 'No stored whole-organization run yet: choose Scope = Whole organization above and run “Understand the organization”.'}</p>
                            {#if pv.facts.length}
                                <p><strong>Facts to confirm</strong> <span class="footnote">untick a fact you do not accept</span></p>
                                <ul class="un-list">
                                    {#each pv.facts as f (f.n)}
                                        <li><label><input type="checkbox" checked={!pfDrop.includes(f.n)} disabled={hbBusy || hbCase.steps_3_4_locked}
                                            onchange={(event) => { pfDrop = (event.currentTarget as HTMLInputElement).checked ? pfDrop.filter((x) => x !== f.n) : [...pfDrop, f.n]; }} />
                                            <strong>{f.topic ?? 'Fact'}</strong> — {f.text}</label>{#if f.sources?.length}<span class="cs-note">{f.sources.map(sourceText).join(' | ')}</span>{/if}</li>
                                    {/each}
                                </ul>
                            {/if}
                            {#if pv.context_requests.length}
                                <p><strong>Context requests</strong> <span class="footnote">questions for the organization; recorded with the profile</span></p>
                                <ul class="un-list">{#each pv.context_requests as q, i (i)}<li>{q.text}{#if q.by_code}<span class="cs-new">from the records</span>{/if}</li>{/each}</ul>
                            {/if}
                            <label class="hb-field">Assumptions you make (one per line, optional)
                                <textarea rows="3" maxlength="3000" bind:value={pfAssumptions} disabled={hbBusy}></textarea>
                            </label>
                        {/if}
                    {/if}
                    <div class="hb-actions">
                        <button type="button" class="hb-btn" disabled={Boolean(whyConfirmProfile())} title={whyConfirmProfile()} onclick={confirmProfile}>{hbCase.profile ? 'Confirm the profile again (new version)' : 'Confirm the organization profile'}</button>
                        {#if whyConfirmProfile()}<span class="hb-why">{whyConfirmProfile()}</span>{/if}
                    </div>
                </div>

                <div class="hb-step" aria-label="Step 4 regulatory applicability register">
                    <h3>Step 4 · Framework and regulatory applicability register {#if hbCase.register}<span class="status-pill">Confirmed v{hbCase.register.version}</span>{/if} <span class="footnote">HB p.5</span></h3>
                    <p class="cs-note">Selected in step 1: <strong>{hbCase.inputs.framework.name}</strong>. Its official edition, as loaded in the platform, is recorded with the register (edition, requirement count and a digest of its requirements).</p>
                    {#if hbCase.register}
                        <table class="ss-files">
                            <thead><tr><th>Obligation</th><th>Status</th><th>Why / decision</th></tr></thead>
                            <tbody>
                                {#each hbCase.register.entries as e, i (i)}
                                    <tr><td><strong>{e.obligation}</strong><span class="cs-note">{e.kind}{e.edition ? ` · ${e.edition.edition} · ${e.edition.assessable_requirements}/${e.edition.requirement_nodes} assessable · SHA-256 ${String(e.edition.requirements_sha256).slice(0, 12)}…` : ''}</span></td>
                                        <td>{e.status.replaceAll('_', ' ')}</td>
                                        <td>{e.rationale ?? e.why}{#if e.owner}<span class="cs-note">Owner: {e.owner}</span>{/if}{#if e.decision_note}<span class="cs-note">Decision: {e.decision_note}</span>{/if}</td></tr>
                                {/each}
                            </tbody>
                        </table>
                        {#if hbCase.register.questions.length}<p><strong>Questions for legal / regulatory experts</strong></p><ul class="un-list">{#each hbCase.register.questions as q, i (i)}<li>{q}</li>{/each}</ul>{/if}
                        <p class="cs-note">Confirmed by {hbCase.register.confirmed_by_email} on {personDate(hbCase.register.confirmed_at)}.</p>
                    {/if}
                    {#if hbCase.profile && !hbCase.steps_3_4_locked}
                        <label class="hb-field">Rationale for the selected framework (at least 20 characters)
                            <textarea rows="2" maxlength="2000" bind:value={rgRationale} disabled={hbBusy}></textarea>
                        </label>
                        <label class="hb-field">Owner of the register (role or team)
                            <input type="text" maxlength="200" bind:value={rgOwner} disabled={hbBusy} />
                        </label>
                        <label class="hb-field">Questions for legal or regulatory experts (one per line, optional)
                            <textarea rows="2" maxlength="3000" bind:value={rgQuestions} disabled={hbBusy}></textarea>
                        </label>
                        <div class="hb-actions">
                            <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={proposeObligations}>{hbBusy ? 'Working…' : 'Propose other obligations (AI, for review only)'}</button>
                            <span class="cs-note">Optional. The AI only proposes; you decide each one.</span>
                        </div>
                        {#if hbCase.register_draft}
                            {@const rd = hbCase.register_draft}
                            <p class="cs-note">{rd.note} · {rd.model} · {personDate(rd.drafted_at)}</p>
                            {#if !rd.proposals.length}<p class="footnote">No other obligation proposed.</p>{/if}
                            {#each rd.proposals as pr, i (i)}
                                <div class="hb-mandate">
                                    <p><strong>{pr.obligation}</strong> <span class="status-pill">for review only</span> <span class="cs-note">{pr.kind}{pr.in_platform_library ? ' · loaded in the platform library' : ''}</span></p>
                                    <p>{pr.why}{#if pr.sources?.length}<span class="cs-note">{pr.sources.map(sourceText).join(' | ')}</span>{/if}</p>
                                    <select value={rgDecisions[String(i)]?.decision ?? ''} disabled={hbBusy} aria-label="Your decision"
                                        onchange={(event) => { rgDecisions = { ...rgDecisions, [String(i)]: { decision: (event.currentTarget as HTMLSelectElement).value, note: rgDecisions[String(i)]?.note ?? '' } }; }}>
                                        <option value="">Your decision…</option>
                                        <option value="applicable">Applies</option>
                                        <option value="not_applicable">Does not apply</option>
                                        <option value="needs_review">Needs legal / regulatory review</option>
                                    </select>
                                    <input type="text" maxlength="500" placeholder="Your reason (at least 10 characters; optional for review)" value={rgDecisions[String(i)]?.note ?? ''} disabled={hbBusy}
                                        oninput={(event) => { rgDecisions = { ...rgDecisions, [String(i)]: { decision: rgDecisions[String(i)]?.decision ?? '', note: (event.currentTarget as HTMLInputElement).value } }; }} />
                                </div>
                            {/each}
                            {#if rd.removed?.length}
                                <details class="cs-skipped"><summary>Removed by the checks ({rd.removed.length})</summary>
                                    <ul>{#each rd.removed as r, i (i)}<li>{r.reason}: {r.sentence}</li>{/each}</ul>
                                </details>
                            {/if}
                        {/if}
                        <div class="hb-actions">
                            <button type="button" class="hb-btn" disabled={Boolean(whyConfirmRegister())} title={whyConfirmRegister()} onclick={confirmRegister}>{hbCase.register ? 'Confirm the register again (new version)' : 'Confirm the register'}</button>
                            {#if whyConfirmRegister()}<span class="hb-why">{whyConfirmRegister()}</span>{/if}
                        </div>
                    {/if}
                </div>

                <div class="hb-step" aria-label="Step 5 scope">
                    <h3>Step 5 · Scope {#if hbCase.scope}<span class="status-pill">{hbCase.scope.ref_id} · {hbCase.scope.status}</span>{/if} <span class="footnote">HB p.5 · approved by management</span></h3>
                    <p class="cs-note">Approver: <strong>{hbCase.mandate?.approver ?? '—'}</strong>, the sponsor who accepted the mandate (HB p.5: management approves the scope; Table 2: the sponsor is the CEO / authorized management). Same native approval flow as the mandate; the scope ends when the mandate ends ({hbCase.mandate?.valid_until}). An exclusion means an area is not included; a limitation means the ability to assess it is constrained. Out of scope is not “not applicable”.</p>
                    {#if hbCase.scope}
                        <p class="cs-note">{hbCase.scope_reason}{hbCase.reference_date ? ` · Reference date ${hbCase.reference_date}` : ''} · <a href={hbCase.scope.native_url}>Open in Validation flows</a></p>
                        <ol class="hb-events">{#each hbCase.scope.events as e, i (i)}<li>{personDate(e.at)} · {e.type} · {e.actor}{e.notes ? ` — ${e.notes}` : ''}</li>{/each}</ol>
                        {#if hbCase.scope.change_note}<p class="cs-new" role="status">Changes requested by {hbCase.scope.change_note.by} on {personDate(hbCase.scope.change_note.at)}: “{hbCase.scope.change_note.notes}”. The form below holds your previous scope: change it and submit it again.</p>{/if}
                    {/if}
                    {#if hbCase.register && !['submitted', 'accepted'].includes(hbCase.scope?.status)}
                        <div class="hb-actions">
                            <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={draftScope}>Prepare the scope proposal (code, from the records)</button>
                        </div>
                        {#if hbCase.scope_draft?.notes}<p class="cs-note">{hbCase.scope_draft.notes.locations} {hbCase.scope_draft.notes.information}</p>{/if}
                        <div class="hb-grid">
                            {#each SCOPE_LISTS as name (name)}
                                <label class="hb-field">{name.replaceAll('_', ' ')} (one per line{name === 'locations' || name === 'departments' ? ', at least one' : ''})
                                    <textarea rows="4" maxlength="6000" value={scFields[name] ?? ''} disabled={hbBusy}
                                        oninput={(event) => { scFields = { ...scFields, [name]: (event.currentTarget as HTMLTextAreaElement).value }; }}></textarea>
                                </label>
                            {/each}
                        </div>
                        <div class="hb-grid">
                            <label class="hb-field">Evidence period from
                                <input type="date" value={scFields.evidence_from ?? ''} disabled={hbBusy} oninput={(event) => { scFields = { ...scFields, evidence_from: (event.currentTarget as HTMLInputElement).value }; }} /><span class="hb-iso" aria-hidden="true">{isoDay(scFields.evidence_from) || 'YYYY-MM-DD'}</span>
                            </label>
                            <label class="hb-field">Evidence period to
                                <input type="date" value={scFields.evidence_to ?? ''} disabled={hbBusy} oninput={(event) => { scFields = { ...scFields, evidence_to: (event.currentTarget as HTMLInputElement).value }; }} /><span class="hb-iso" aria-hidden="true">{isoDay(scFields.evidence_to) || 'YYYY-MM-DD'}</span>
                            </label>
                            <label class="hb-field">Assessment reference date (every date-based check uses it, never today's date)
                                <input type="date" value={scFields.reference_date ?? ''} disabled={hbBusy} oninput={(event) => { scFields = { ...scFields, reference_date: (event.currentTarget as HTMLInputElement).value }; }} /><span class="hb-iso" aria-hidden="true">{isoDay(scFields.reference_date) || 'YYYY-MM-DD'}</span>
                            </label>
                        </div>
                        <label class="hb-field">Limitations (one per line: what is constrained | its impact on the conclusions)
                            <textarea rows="3" maxlength="6000" value={scFields.limitations ?? ''} disabled={hbBusy} oninput={(event) => { scFields = { ...scFields, limitations: (event.currentTarget as HTMLTextAreaElement).value }; }}></textarea>
                        </label>
                        <label class="hb-field">Exclusions (one per line: what is not included | why | its impact)
                            <textarea rows="3" maxlength="6000" value={scFields.exclusions ?? ''} disabled={hbBusy} oninput={(event) => { scFields = { ...scFields, exclusions: (event.currentTarget as HTMLTextAreaElement).value }; }}></textarea>
                        </label>
                        <label class="hb-field">Rationale for this scope (at least 20 characters)
                            <textarea rows="2" maxlength="2000" value={scFields.rationale ?? ''} disabled={hbBusy} oninput={(event) => { scFields = { ...scFields, rationale: (event.currentTarget as HTMLTextAreaElement).value }; }}></textarea>
                        </label>
                        <label class="hb-field">Note to the approver (optional)
                            <input type="text" maxlength="500" bind:value={scNotes} disabled={hbBusy} />
                        </label>
                        <div class="hb-actions">
                            <button type="button" class="hb-btn" disabled={Boolean(whySubmitScope())} title={whySubmitScope()} onclick={submitScope}>{hbCase.scope?.status === 'change_requested' ? 'Submit the changed scope again' : 'Submit the scope for approval'}</button>
                            {#if whySubmitScope()}<span class="hb-why">{whySubmitScope()}</span>{/if}
                        </div>
                    {:else if hbCase.scope}
                        {@const f = hbCase.scope.fields}
                        <dl class="cs-rating cs-stack">
                            {#each SCOPE_LISTS as name (name)}<dt>{name.replaceAll('_', ' ')}</dt><dd>{(f[name] ?? []).join(', ') || '—'}</dd>{/each}
                            <dt>Evidence period</dt><dd>{f.evidence_from} → {f.evidence_to}</dd>
                            <dt>Reference date</dt><dd>{f.reference_date}</dd>
                            <dt>Limitations</dt><dd>{#each f.limitations ?? [] as l, i (i)}<span class="cs-note">{l.text} — impact: {l.impact}</span>{:else}—{/each}</dd>
                            <dt>Exclusions</dt><dd>{#each f.exclusions ?? [] as e, i (i)}<span class="cs-note">{e.text} — why: {e.reason} — impact: {e.impact}</span>{:else}—{/each}</dd>
                            <dt>Rationale</dt><dd>{f.rationale}</dd>
                        </dl>
                    {/if}
                </div>

                <div class="hb-step" aria-label="Assessment criteria">
                    <h3>Assessment criteria {#if hbCase.criteria}<span class="status-pill">Confirmed v{hbCase.criteria.version}</span>{/if} <span class="footnote">thresholds every check uses · a change is a new version</span></h3>
                    {#if hbCase.criteria}<p class="cs-note">Confirmed by {hbCase.criteria.confirmed_by_email} on {personDate(hbCase.criteria.confirmed_at)}.</p>{/if}
                    <table class="ss-files ds-table">
                        <thead><tr><th>Criterion</th><th>Value</th><th>Basis</th></tr></thead>
                        <tbody>
                            {#each hbCase.criteria?.items ?? hbCase.criteria_defaults ?? [] as a (a.id)}
                                <tr>
                                    <td>{a.label}</td>
                                    <td><input class="ds-value" type="number" min="1" value={crEdits[a.id] ?? String(a.value)} aria-label={a.label} disabled={hbBusy}
                                        oninput={(e) => { crEdits = { ...crEdits, [a.id]: (e.currentTarget as HTMLInputElement).value }; }} /> {a.unit}{#if a.edited}<span class="cs-new">changed (default {a.default})</span>{/if}</td>
                                    <td class="cs-note">{a.basis}</td>
                                </tr>
                            {/each}
                        </tbody>
                    </table>
                    <div class="hb-actions">
                        <button type="button" class="hb-btn" disabled={hbBusy} onclick={confirmCriteria}>{hbCase.criteria ? 'Confirm the changed criteria (new version)' : 'Confirm the assessment criteria'}</button>
                    </div>
                </div>

                <div class="hb-step" aria-label="Step 6 stakeholders and RACI">
                    <h3>Step 6 · Stakeholders and RACI {#if hbCase.raci}<span class="status-pill">Confirmed v{hbCase.raci.version}</span>{/if} <span class="footnote">HB p.5–6 · people are platform users only · one accountable role per activity</span></h3>
                    {#if !hbCase.scope_in_force}
                        <p class="hb-why">Steps 6 and 7 follow the approved scope (step 5): {hbCase.scope_reason}</p>
                    {:else}
                        {#if hbCase.raci}<p class="cs-note">Confirmed by {hbCase.raci.confirmed_by_email} on {personDate(hbCase.raci.confirmed_at)}. From now on a mandate or scope request of this case goes only to the RACI's sponsor.</p>{/if}
                        <div class="hb-actions">
                            <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={draftRaci}>Prepare the stakeholders and RACI (code, from the platform)</button>
                            <span class="cs-note">R does the work · A owns the outcome and decision (exactly one) · C gives input · I is informed.</span>
                        </div>
                        {#if rcStakeholders.length}
                            <table class="ss-files">
                                <thead><tr><th>Key</th><th>Role / team</th><th>Person (platform user)</th><th>What you need from them</th></tr></thead>
                                <tbody>
                                    {#each rcStakeholders as st, i (st.key)}
                                        <tr>
                                            <td>{st.key}</td>
                                            <td>{st.role}{#if st.source}<span class="cs-note">{st.source}</span>{/if}</td>
                                            <td>
                                                {#if st.kind === 'team' && st.candidates?.length}
                                                    <select value={st.user_id ?? ''} disabled={hbBusy} aria-label="Person for {st.role}"
                                                        onchange={(event) => { const v = (event.currentTarget as HTMLSelectElement).value; rcStakeholders = rcStakeholders.map((x, n) => n === i ? { ...x, user_id: v || null, person: x.candidates.find((c: Record<string, any>) => c.id === v)?.name ?? null } : x); }}>
                                                        <option value="">No person yet</option>
                                                        {#each st.candidates as c (c.id)}<option value={c.id}>{c.name}</option>{/each}
                                                    </select>
                                                {:else}
                                                    {st.person ?? '—'}
                                                {/if}
                                            </td>
                                            <td><input type="text" maxlength="300" value={st.needs ?? ''} disabled={hbBusy} aria-label="Needs from {st.role}"
                                                oninput={(event) => { const v = (event.currentTarget as HTMLInputElement).value; rcStakeholders = rcStakeholders.map((x, n) => n === i ? { ...x, needs: v } : x); }} /></td>
                                        </tr>
                                    {/each}
                                </tbody>
                            </table>
                            <div class="hb-actions">
                                <input type="text" maxlength="200" placeholder="Another stakeholder's role (e.g. Procurement)" bind:value={rcNewRole} disabled={hbBusy} />
                                <select bind:value={rcNewUser} disabled={hbBusy} aria-label="Person">
                                    <option value="">Person (platform user)…</option>
                                    {#each hbChoices.approvers ?? [] as a (a.id)}<option value={a.id}>{a.name}</option>{/each}
                                </select>
                                <button type="button" class="ss-preview-btn" disabled={hbBusy || rcNewRole.trim().length < 3 || !rcNewUser} onclick={addStakeholder}>Add stakeholder</button>
                            </div>
                            <table class="ss-files raci">
                                <thead><tr><th>Activity</th>{#each rcStakeholders as st (st.key)}<th title={st.role}>{st.key}</th>{/each}<th></th></tr></thead>
                                <tbody>
                                    {#each rcActivities as a, i (i)}
                                        <tr>
                                            <td><input type="text" maxlength="200" value={a.activity} disabled={hbBusy} aria-label="Activity"
                                                oninput={(event) => { const v = (event.currentTarget as HTMLInputElement).value; rcActivities = rcActivities.map((x, n) => n === i ? { ...x, activity: v } : x); }} /></td>
                                            {#each rcStakeholders as st (st.key)}
                                                <td><select value={a.cells[st.key] ?? ''} disabled={hbBusy} aria-label="{st.key} on {a.activity}"
                                                    onchange={(event) => setCell(i, st.key, (event.currentTarget as HTMLSelectElement).value)}>
                                                    {#each RACI_CODES as code (code)}<option value={code}>{code || '–'}</option>{/each}
                                                </select></td>
                                            {/each}
                                            <td><button type="button" class="ss-preview-btn" disabled={hbBusy || rcActivities.length < 2} onclick={() => { rcActivities = rcActivities.filter((_, n) => n !== i); }}>Remove</button></td>
                                        </tr>
                                    {/each}
                                </tbody>
                            </table>
                            <div class="hb-actions">
                                <button type="button" class="ss-preview-btn" disabled={hbBusy} onclick={() => { rcActivities = [...rcActivities, { activity: '', cells: {} }]; }}>Add activity</button>
                                <button type="button" class="hb-btn" disabled={Boolean(whyConfirmRaci())} title={whyConfirmRaci()} onclick={confirmRaci}>{hbCase.raci ? 'Confirm the changed RACI (new version)' : 'Confirm the stakeholders and RACI'}</button>
                                {#if whyConfirmRaci()}<span class="hb-why">{whyConfirmRaci()}</span>{/if}
                            </div>
                        {/if}
                    {/if}
                </div>

                <div class="hb-step" aria-label="Step 7 project plan and kickoff">
                    <h3>Step 7 · Project plan and kickoff {#if hbCase.project_plan}<span class="status-pill">Confirmed v{hbCase.project_plan.version}</span>{/if} <span class="footnote">HB p.6–7 · the kickoff is planned, never marked as held · the minutes stay a template</span></h3>
                    {#if !hbCase.raci}
                        <p class="hb-why">Confirm the stakeholders and the RACI first (step 6).</p>
                    {:else}
                        {#if hbCase.project_plan && !hbCase.plan_current}<p class="cs-new" role="status">The RACI changed after this plan was confirmed: check the owners and confirm the plan again.</p>{/if}
                        {#if hbCase.plan_ends_after_mandate}<p class="cs-new" role="status">The plan ends after the mandate period (until {hbCase.mandate?.valid_until}): later tasks need a new mandate.</p>{/if}
                        <div class="hb-actions">
                            <label class="hb-field">Plan start date<input type="date" bind:value={plStart} disabled={hbBusy} /><span class="hb-iso" aria-hidden="true">{isoDay(plStart) || 'YYYY-MM-DD'}</span></label>
                            <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy || !plStart} title={!plStart ? 'Choose the start date first.' : ''} onclick={draftPlan}>Prepare the plan (code: the handbook's illustrative 8 weeks)</button>
                        </div>
                        {#if plForm}
                            <table class="ss-files">
                                <thead><tr><th>Task</th><th>Output</th><th>Owner</th><th>Start</th><th>End</th><th>Depends on</th><th>Milestone</th></tr></thead>
                                <tbody>
                                    {#each plForm.tasks as t, i (t.key)}
                                        <tr>
                                            <td>{t.key} · <input type="text" maxlength="200" value={t.name} disabled={hbBusy} aria-label="Task" oninput={(e) => setPlan((p) => { p.tasks[i].name = (e.currentTarget as HTMLInputElement).value; })} /></td>
                                            <td><input type="text" maxlength="200" value={t.output} disabled={hbBusy} aria-label="Output" oninput={(e) => setPlan((p) => { p.tasks[i].output = (e.currentTarget as HTMLInputElement).value; })} /></td>
                                            <td><select value={t.owner} disabled={hbBusy} aria-label="Owner" onchange={(e) => setPlan((p) => { p.tasks[i].owner = (e.currentTarget as HTMLSelectElement).value; })}>
                                                {#each hbCase.raci.stakeholders as st (st.key)}<option value={st.key}>{st.role}{st.person ? ` — ${st.person}` : ''}</option>{/each}
                                            </select></td>
                                            <td><input type="date" value={t.start} disabled={hbBusy} aria-label="Start" oninput={(e) => setPlan((p) => { p.tasks[i].start = (e.currentTarget as HTMLInputElement).value; })} /><span class="hb-iso" aria-hidden="true">{isoDay(t.start) || 'YYYY-MM-DD'}</span></td>
                                            <td><input type="date" value={t.end} disabled={hbBusy} aria-label="End" oninput={(e) => setPlan((p) => { p.tasks[i].end = (e.currentTarget as HTMLInputElement).value; })} /><span class="hb-iso" aria-hidden="true">{isoDay(t.end) || 'YYYY-MM-DD'}</span></td>
                                            <td><input type="text" maxlength="60" value={(t.depends_on ?? []).join(', ')} disabled={hbBusy} aria-label="Depends on" oninput={(e) => setPlan((p) => { p.tasks[i].depends_on = (e.currentTarget as HTMLInputElement).value.split(',').map((x) => x.trim()).filter(Boolean); })} /></td>
                                            <td><input type="checkbox" checked={t.milestone} disabled={hbBusy} aria-label="Milestone" onchange={(e) => setPlan((p) => { p.tasks[i].milestone = (e.currentTarget as HTMLInputElement).checked; })} /></td>
                                        </tr>
                                    {/each}
                                </tbody>
                            </table>
                            <p class="cs-note">Eight weeks is an illustrative engagement, not a mandatory duration (HB p.6): set realistic dates. A task may not start or end before a task it depends on.</p>
                            <p><strong>Initial data request list</strong> <span class="footnote">becomes requirement-specific in step 22</span></p>
                            <table class="ss-files">
                                <thead><tr><th>Request</th><th>Owner</th><th>Due</th><th></th></tr></thead>
                                <tbody>
                                    {#each plForm.drl as d, i (i)}
                                        <tr>
                                            <td><input type="text" maxlength="600" value={d.request} disabled={hbBusy} aria-label="Request" oninput={(e) => setPlan((p) => { p.drl[i].request = (e.currentTarget as HTMLInputElement).value; })} />{#if d.source}<span class="cs-note">{d.source}</span>{/if}</td>
                                            <td><select value={d.owner ?? ''} disabled={hbBusy} aria-label="Owner" onchange={(e) => setPlan((p) => { p.drl[i].owner = (e.currentTarget as HTMLSelectElement).value; p.drl[i].owner_note = 'set by the assessment lead'; })}>
                                                <option value="">Owner…</option>
                                                {#each hbCase.raci.stakeholders as st (st.key)}<option value={st.key}>{st.role}{st.person ? ` — ${st.person}` : ''}</option>{/each}
                                            </select>{#if d.owner_note}<span class="cs-note">{d.owner_note}</span>{/if}</td>
                                            <td><input type="date" value={d.due ?? ''} disabled={hbBusy} aria-label="Due" oninput={(e) => setPlan((p) => { p.drl[i].due = (e.currentTarget as HTMLInputElement).value; })} /><span class="hb-iso" aria-hidden="true">{isoDay(d.due) || 'YYYY-MM-DD'}</span></td>
                                            <td><button type="button" class="ss-preview-btn" disabled={hbBusy} onclick={() => setPlan((p) => { p.drl.splice(i, 1); })}>Remove</button></td>
                                        </tr>
                                    {/each}
                                </tbody>
                            </table>
                            <button type="button" class="ss-preview-btn" disabled={hbBusy} onclick={() => setPlan((p) => { p.drl.push({ request: '', owner: '', due: p.start_date, source: 'added by the assessment lead' }); })}>Add request</button>
                            <p><strong>Kickoff</strong> <span class="status-pill">planned</span></p>
                            <div class="hb-grid">
                                <label class="hb-field">Planned date<input type="date" value={plForm.kickoff.planned_date ?? ''} disabled={hbBusy} oninput={(e) => setPlan((p) => { p.kickoff.planned_date = (e.currentTarget as HTMLInputElement).value; })} /><span class="hb-iso" aria-hidden="true">{isoDay(plForm.kickoff.planned_date) || 'YYYY-MM-DD'}</span></label>
                                <label class="hb-field">Duration (minutes)<input type="number" min="15" max="480" value={plForm.kickoff.duration_minutes ?? 60} disabled={hbBusy} oninput={(e) => setPlan((p) => { p.kickoff.duration_minutes = Number((e.currentTarget as HTMLInputElement).value); })} /></label>
                            </div>
                            <p class="cs-note">Invited:</p>
                            <ul class="un-list">
                                {#each hbCase.raci.stakeholders as st (st.key)}
                                    <li><label><input type="checkbox" checked={plForm.kickoff.attendees.includes(st.key)} disabled={hbBusy || !st.person}
                                        onchange={(e) => setPlan((p) => { p.kickoff.attendees = (e.currentTarget as HTMLInputElement).checked ? [...p.kickoff.attendees, st.key] : p.kickoff.attendees.filter((k: string) => k !== st.key); })} />
                                        {st.role}{st.person ? ` — ${st.person}` : ' (no person named)'}</label></li>
                                {/each}
                            </ul>
                            <label class="hb-field">Agenda (one item per line; from the approved case)
                                <textarea rows="8" maxlength="8000" value={(plForm.kickoff.agenda ?? []).join('\n')} disabled={hbBusy} oninput={(e) => setPlan((p) => { p.kickoff.agenda = lines((e.currentTarget as HTMLTextAreaElement).value); })}></textarea>
                            </label>
                            <div class="hb-actions">
                                <button type="button" class="hb-btn" disabled={Boolean(whyConfirmPlan())} title={whyConfirmPlan()} onclick={confirmPlan}>{hbCase.project_plan ? 'Confirm the changed plan (new version)' : 'Confirm the project plan'}</button>
                                {#if whyConfirmPlan()}<span class="hb-why">{whyConfirmPlan()}</span>{/if}
                            </div>
                        {/if}
                        {#if hbCase.project_plan}
                            <p class="cs-note">Confirmed by {hbCase.project_plan.confirmed_by_email} on {personDate(hbCase.project_plan.confirmed_at)} · kickoff {hbCase.project_plan.kickoff.status} for {hbCase.project_plan.kickoff.planned_date}.</p>
                            <details class="cs-skipped"><summary>Kickoff minutes template (MOM) · {hbCase.project_plan.minutes_template.status}</summary>
                                <p class="cs-note">{hbCase.project_plan.minutes_template.note}</p>
                                <dl class="cs-rating cs-stack">{#each hbCase.project_plan.minutes_template.fields as f (f.field)}<dt>{f.field}</dt><dd>{f.proposed || '—'}</dd>{/each}</dl>
                            </details>
                        {/if}
                    {/if}
                </div>
                <div class="hb-step" aria-label="Step 8 governance review">
                    <h3>Step 8 · Governance review {#if hbCase.governance}<span class="status-pill">Confirmed v{hbCase.governance.version}</span>{/if} <span class="footnote">HB p.7 · a document shows what is written, not that it operates · no finding here</span></h3>
                    {#if !hbCase.raci}
                        <p class="hb-why">Steps 8–11 follow the confirmed RACI (step 6): it says who supplies the records.</p>
                    {:else}
                        <p class="cs-note">Tick the supplied governance documents, if any. The AI summarizes only those (every quote is checked word for word); an item with no document becomes a request. With nothing ticked there is no AI call.</p>
                        {#if (hbCase.evidence_choices ?? []).length}
                            <details class="cs-skipped"><summary>Supplied files of the organization ({gvPick.length} chosen)</summary>
                                <ul class="un-list">{#each hbCase.evidence_choices as e (e.id)}<li><label><input type="checkbox" checked={gvPick.includes(e.id)} disabled={hbBusy} onchange={() => { gvPick = toggle(gvPick, e.id); }} /> {e.name}{#if e.file_name} <span class="cs-note">{e.file_name}</span>{/if}</label></li>{/each}</ul>
                            </details>
                        {/if}
                        <div class="hb-actions">
                            <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={draftGovernance}>Prepare the governance review{gvPick.length ? ' (AI summary of the chosen documents)' : ' (code: requests only)'}</button>
                        </div>
                        {#if hbCase.governance_draft}
                            {@const gd = hbCase.governance_draft}
                            {#if gd.reused}<p class="cs-note">Stored result reused (same files): no new AI call.</p>{/if}
                            <table class="ss-files">
                                <thead><tr><th>Item to request</th><th>What to assess</th><th>State</th><th>What the documents state / request</th></tr></thead>
                                <tbody>
                                    {#each gd.areas as a (a.key)}
                                        <tr>
                                            <td>{a.item}</td><td>{a.assess}</td><td>{a.state}</td>
                                            <td>
                                                {#each a.statements as st, i (i)}
                                                    <p class="cs-note"><label><input type="checkbox" checked={!gvDrop.includes(`${a.key}:${i}`)} disabled={hbBusy} onchange={() => { gvDrop = toggle(gvDrop, `${a.key}:${i}`); }} /> {st.text}</label> <em>“{st.quote}”</em> · {where(st.source)}</p>
                                                {/each}
                                                {#if a.request}{a.request.text}<span class="cs-note">{a.request.key} · {stakeholder(a.request.owner)} · {a.request.owner_note}</span>{/if}
                                            </td>
                                        </tr>
                                    {/each}
                                </tbody>
                            </table>
                            {#if gd.removed?.length}<details class="cs-skipped"><summary>{gd.removed.length} AI statements removed by the checks</summary><ul class="un-list">{#each gd.removed as r, i (i)}<li>{r.sentence} <span class="cs-note">{r.reason}</span></li>{/each}</ul></details>{/if}
                            <p class="cs-note">{gd.note}</p>
                            <div class="hb-grid">
                                <label class="hb-field">Confirmed observations (one per line)<textarea rows="3" maxlength="6000" bind:value={gvObs} disabled={hbBusy}></textarea></label>
                                <label class="hb-field">Unknowns (one per line)<textarea rows="3" maxlength="6000" bind:value={gvUnknowns} disabled={hbBusy}></textarea></label>
                                <label class="hb-field">Preliminary gaps, not findings (one per line)<textarea rows="3" maxlength="6000" bind:value={gvGaps} disabled={hbBusy}></textarea></label>
                            </div>
                            <div class="hb-actions"><button type="button" class="hb-btn" disabled={hbBusy} onclick={confirmGovernance}>{hbCase.governance ? 'Confirm the changed governance review (new version)' : 'Confirm the governance review'}</button></div>
                        {/if}
                        {#if hbCase.governance}<p class="cs-note">Confirmed by {hbCase.governance.confirmed_by_email} on {personDate(hbCase.governance.confirmed_at)} · {hbCase.governance.requests.length} requests · findings: 0.</p>{/if}
                    {/if}
                </div>
                <div class="hb-step" aria-label="Step 9 document inventory">
                    <h3>Step 9 · Policies and procedures {#if hbCase.documents}<span class="status-pill">Confirmed v{hbCase.documents.version}</span>{/if} <span class="footnote">HB p.7–8 · not supplied = request, existence unverified · never "missing" before step 32</span></h3>
                    {#if !hbCase.raci}
                        <p class="hb-why">Confirm the stakeholders and the RACI first (step 6).</p>
                    {:else}
                        <div class="hb-actions">
                            <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={draftDocuments}>Prepare the document inventory (code)</button>
                            {#if hbCase.documents_draft}<button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={mapClauses}>Propose a preliminary clause mapping (AI, supplied texts only)</button>{/if}
                        </div>
                        {#if hbCase.documents_draft}
                            {@const dd = hbCase.documents_draft}
                            <p class="cs-note">Reference date {dd.reference_date}{dd.reused ? ' · stored result reused (same files and records)' : ''}.</p>
                            <table class="ss-files">
                                <thead><tr><th>Document</th><th>Platform record</th><th>Status</th><th>What the files state</th></tr></thead>
                                <tbody>
                                    {#each dd.rows as r, i (i)}
                                        <tr>
                                            <td>{r.name}{#if r.match}<span class="cs-note">{r.match}</span>{/if}</td>
                                            <td>{r.record ? `${r.record.ref_id} · ${r.record.native_status}` : '—'}</td>
                                            <td>{r.state_label}{#if r.question}<span class="cs-note">Needs clarification (approval-date question)</span>{/if}</td>
                                            <td>{r.text}{#if !r.content_supplied && r.in_register}<span class="cs-note">content not supplied</span>{/if}{#each r.sources as src, k (k)}<span class="cs-note">{where(src)}</span>{/each}</td>
                                        </tr>
                                    {/each}
                                </tbody>
                            </table>
                            {#each dd.questions as q, i (i)}<p class="cs-new" role="status">Question (asked once for the register): {q.text}</p>{/each}
                            {#if dd.mapping}
                                <p><strong>Preliminary clause mapping</strong> <span class="cs-note">{dd.mapping.note}{dd.mapping.reused ? ' · stored result reused' : ''}</span></p>
                                {#if dd.mapping.mappings.length}
                                    <ul class="un-list">{#each dd.mapping.mappings as m, i (i)}<li><label><input type="checkbox" checked={!dcDrop.includes(String(i))} disabled={hbBusy} onchange={() => { dcDrop = toggle(dcDrop, String(i)); }} /> {m.ref_id} {m.requirement}</label> <em>“{m.quote}”</em> · {where(m.source)}</li>{/each}</ul>
                                {:else}<p class="cs-note">No clause was mapped.</p>{/if}
                            {/if}
                            <label class="hb-field">Document review observations (one per line)<textarea rows="3" maxlength="6000" bind:value={dcObs} disabled={hbBusy}></textarea></label>
                            <div class="hb-actions"><button type="button" class="hb-btn" disabled={hbBusy} onclick={confirmDocuments}>{hbCase.documents ? 'Confirm the changed inventory (new version)' : 'Confirm the document inventory'}</button></div>
                        {/if}
                        {#if hbCase.documents}<p class="cs-note">Confirmed by {hbCase.documents.confirmed_by_email} on {personDate(hbCase.documents.confirmed_at)} · {hbCase.documents.rows.length} documents · {hbCase.documents.requests.length} requests · findings: 0.</p>{/if}
                    {/if}
                </div>
                <div class="hb-step" aria-label="Step 10 asset reconciliation">
                    <h3>Step 10 · Assets {#if hbCase.asset_register}<span class="status-pill">Confirmed v{hbCase.asset_register.version}</span>{/if} <span class="footnote">HB p.9–10 · Asset ID first, exact name to confirm, nothing fuzzy · do not call them missing until confirmed</span></h3>
                    {#if !hbCase.raci}
                        <p class="hb-why">Confirm the stakeholders and the RACI first (step 6).</p>
                    {:else}
                        <div class="hb-actions"><button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={draftAssets}>Reconcile the assets (code)</button></div>
                        {#if hbCase.assets_draft}
                            {@const ad = hbCase.assets_draft}
                            {#if !ad.files.length}<p class="hb-why">No asset inventory was found among the supplied files: it is requested.</p>{/if}
                            {#each ad.files as f (f.evidence_id)}
                                <p class="cs-note">{f.file_name}: {f.counts.file_rows} rows · {f.counts.matched_by_id} matched by Asset ID · {f.counts.matched_by_name} by name (to confirm) · {f.counts.not_in_platform} only in the file · {f.counts.not_in_file} only in the platform ({f.counts.platform_assets} platform assets) · {f.counts.with_differences} with differences{ad.reused ? ' · stored result reused' : ''}</p>
                                <table class="ss-files">
                                    <thead><tr><th>Row</th><th>In the file</th><th>Platform asset</th><th>Match</th><th>Differences</th></tr></thead>
                                    <tbody>
                                        {#each f.rows as r, i (i)}
                                            <tr>
                                                <td>{r.file_row?.row}</td>
                                                <td>{r.file_id ? `${r.file_id} · ` : ''}{r.file_name}<span class="cs-note">{r.file_owner || 'no owner'}{r.file_criticality ? ` · ${r.file_criticality}` : ''}{r.file_classification ? ` · ${r.file_classification}` : ''}</span></td>
                                                <td>{r.asset ? `${r.asset.ref_id ? r.asset.ref_id + ' · ' : ''}${r.asset.name}` : '—'}{#if r.asset}<span class="cs-note">{r.asset.owners.join(', ') || 'no owner'}</span>{/if}</td>
                                                <td>{r.match_label}
                                                    {#if r.match === 'name'}
                                                        <select value={asDecisions[r.asset.id] ?? ''} disabled={hbBusy} aria-label="Match by name of {r.file_name}" onchange={(e) => { asDecisions = { ...asDecisions, [r.asset.id]: (e.currentTarget as HTMLSelectElement).value }; }}>
                                                            <option value="">Decide…</option><option value="accept">Same asset</option><option value="reject">Not the same</option>
                                                        </select>
                                                    {/if}
                                                </td>
                                                <td>{#each r.differences as d, k (k)}<span class="cs-note">{d.field}: file “{d.file}” · platform “{d.platform}”</span>{/each}</td>
                                            </tr>
                                        {/each}
                                    </tbody>
                                </table>
                                {#if f.platform_only.length}<p class="cs-note">Only in the platform (confirm): {f.platform_only.map((p: Record<string, any>) => p.asset.name).join(', ')}</p>{/if}
                                {#if f.observations.length}
                                    <p><strong>Observations</strong> <span class="cs-note">{f.observations.length} of {f.counts.file_rows} assets without an owner</span></p>
                                    <ul class="un-list">{#each f.observations as o, k (k)}<li>{o.text}</li>{/each}</ul>
                                {/if}
                            {/each}
                            {#if (hbCase.evidence_choices ?? []).length}
                                <details class="cs-skipped"><summary>Other assets named in the files (AI, candidates only) · {asPick.length} files chosen</summary>
                                    <ul class="un-list">{#each hbCase.evidence_choices as e (e.id)}<li><label><input type="checkbox" checked={asPick.includes(e.id)} disabled={hbBusy} onchange={() => { asPick = toggle(asPick, e.id); }} /> {e.name}</label></li>{/each}</ul>
                                    <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy || !asPick.length} title={!asPick.length ? 'Choose at least one file.' : ''} onclick={proposeAssets}>Look for other assets in these files</button>
                                </details>
                            {/if}
                            {#if ad.candidates}
                                <p><strong>Candidates</strong> <span class="cs-note">{ad.candidates.note}</span></p>
                                {#if ad.candidates.candidates.length}
                                    <ul class="un-list">{#each ad.candidates.candidates as c, i (i)}<li><label><input type="checkbox" checked={asKeep.includes(String(i))} disabled={hbBusy} onchange={() => { asKeep = toggle(asKeep, String(i)); }} /> keep {c.name}</label> <span class="cs-note">{c.why} · “{c.quote}” · {where(c.source)}</span></li>{/each}</ul>
                                {:else}<p class="cs-note">No candidate.</p>{/if}
                            {/if}
                            <label class="hb-field">Other observations (one per line)<textarea rows="2" maxlength="6000" bind:value={asObs} disabled={hbBusy}></textarea></label>
                            <div class="hb-actions">
                                <button type="button" class="hb-btn" disabled={Boolean(whyConfirmAssets())} title={whyConfirmAssets()} onclick={confirmAssets}>{hbCase.asset_register ? 'Confirm the changed register (new version)' : 'Confirm the asset register'}</button>
                                {#if whyConfirmAssets()}<span class="hb-why">{whyConfirmAssets()}</span>{/if}
                            </div>
                        {/if}
                        {#if hbCase.asset_register}<p class="cs-note">Confirmed by {hbCase.asset_register.confirmed_by_email} on {personDate(hbCase.asset_register.confirmed_at)} · findings: 0 · nothing written to the platform.</p>{/if}
                    {/if}
                </div>
                <div class="hb-step" aria-label="Step 11 classification and criticality">
                    <h3>Step 11 · Classification and criticality {#if hbCase.classification}<span class="status-pill">Confirmed v{hbCase.classification.version}</span>{/if} <span class="footnote">HB p.10–11 · the owner validates · information classification is separate from criticality</span></h3>
                    {#if !hbCase.raci}
                        <p class="hb-why">Confirm the stakeholders and the RACI first (step 6).</p>
                    {:else}
                        <p class="cs-note">Criticality rule: highest of C, I and A (the handbook's illustrative rule: 5 Critical, 4 High, 3 Medium, 1–2 Low). Edit it if the organization has another approved method, then confirm it for this assessment.</p>
                        <table class="ss-files">
                            <thead><tr><th>Highest C/I/A level</th><th>Criticality</th></tr></thead>
                            <tbody>
                                {#each Object.keys(hbCase.criticality_rule_defaults ?? {}) as level (level)}
                                    <tr><td>{level}</td><td><select value={ruleValue(level)} disabled={hbBusy} aria-label="Criticality for level {level}" onchange={(e) => { clRule = { ...clRule, [level]: (e.currentTarget as HTMLSelectElement).value }; }}>
                                        <option value="">Choose…</option>{#each CRITICALITY as c (c)}<option value={c}>{c}</option>{/each}
                                    </select></td></tr>
                                {/each}
                            </tbody>
                        </table>
                        <label class="hb-field">Basis of the rule (optional; empty = the handbook's rule)
                            <input type="text" maxlength="300" value={ruleBasis()} disabled={hbBusy} placeholder={hbCase.criticality_rule_default_basis ?? ''} oninput={(e) => { clBasis = (e.currentTarget as HTMLInputElement).value; }} />
                        </label>
                        <div class="hb-actions">
                            <button type="button" class="hb-btn hb-btn-secondary" disabled={Boolean(whyConfirmRule())} title={whyConfirmRule()} onclick={confirmRule}>{hbCase.criticality_rule ? `Confirm the rule again (now v${hbCase.criticality_rule.version})` : 'Confirm the criticality rule'}</button>
                            {#if hbCase.criticality_rule}<span class="cs-note">Rule v{hbCase.criticality_rule.version} confirmed by {hbCase.criticality_rule.confirmed_by_email} on {personDate(hbCase.criticality_rule.confirmed_at)}{hbCase.criticality_rule.edited ? ' (edited from the handbook default)' : ''} · basis: {hbCase.criticality_rule.basis}{hbCase.criticality_rule.basis_by_person ? ' (recorded by the assessment lead)' : ''}</span>{/if}
                            {#if whyConfirmRule() && !hbBusy}<span class="hb-why">{whyConfirmRule()}</span>{/if}
                            <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy || !hbCase.asset_register || !hbCase.criticality_rule} title={!hbCase.asset_register ? 'Confirm the asset register first (step 10).' : !hbCase.criticality_rule ? 'Confirm the criticality rule first.' : ''} onclick={draftClassification}>Prepare the classification (stored Understand reviews + rule)</button>
                        </div>
                        {#if hbCase.classification_draft}
                            {@const cd = hbCase.classification_draft}
                            <p class="cs-note">{cd.reviews_found} of {cd.rows.length} assets have a stored Understand review · scale {cd.scale}. {cd.note}</p>
                            <table class="ss-files">
                                <thead><tr><th>Asset</th>{#each DIMENSIONS as d (d)}<th>{d}</th>{/each}<th>Criticality</th><th>Inventory file</th><th>Owner validation (recorded on behalf of the owner)</th></tr></thead>
                                <tbody>
                                    {#each cd.rows as row (row.asset_id)}
                                        <tr>
                                            <td>{row.asset}<span class="cs-note">{row.owners.join(', ') || 'no owner'}</span></td>
                                            {#each DIMENSIONS as d (d)}
                                                <td><select value={clLevel(row, d)} disabled={hbBusy} aria-label="{d} of {row.asset}" onchange={(e) => setCl(row.asset_id, (x) => { x.levels[d] = (e.currentTarget as HTMLSelectElement).value; })}>
                                                    <option value="">not rated</option>{#each cd.levels as l (l)}<option value={l}>{l}</option>{/each}
                                                </select>{#if row.ratings[d].rationale}<span class="cs-note" title={row.ratings[d].rationale}>{row.ratings[d].from}</span>{/if}</td>
                                            {/each}
                                            <td>{clCriticality(row) || '—'}{#if !clCriticality(row)}<span class="cs-note">{row.criticality_note}</span>{/if}
                                                {#if changedDims(row).length}<input type="text" maxlength="300" placeholder="Reason for the change" value={clEdits[row.asset_id]?.reason ?? ''} disabled={hbBusy} aria-label="Reason for {row.asset}" oninput={(e) => setCl(row.asset_id, (x) => { x.reason = (e.currentTarget as HTMLInputElement).value; })} />{/if}</td>
                                            <td>{row.file_criticality ?? '—'}{#if row.file_criticality}<span class="cs-note">{clCriticality(row) && clCriticality(row) === row.file_criticality ? 'same' : 'differs'}</span>{/if}{#if row.information_classification}<span class="cs-note">Information classification: {row.information_classification.value} ({row.information_classification.source})</span>{/if}</td>
                                            <td>
                                                <input type="text" maxlength="120" placeholder="Owner's name" value={clEdits[row.asset_id]?.owner ?? ''} disabled={hbBusy} aria-label="Owner of {row.asset}" oninput={(e) => setCl(row.asset_id, (x) => { x.owner = (e.currentTarget as HTMLInputElement).value; })} />
                                                <select value={clEdits[row.asset_id]?.method ?? 'meeting'} disabled={hbBusy} aria-label="How the owner confirmed {row.asset}" onchange={(e) => setCl(row.asset_id, (x) => { x.method = (e.currentTarget as HTMLSelectElement).value; })}><option value="meeting">meeting</option><option value="email">email</option><option value="other">other</option></select>
                                                <input type="date" value={clEdits[row.asset_id]?.on ?? ''} disabled={hbBusy} aria-label="Date the owner confirmed {row.asset}" oninput={(e) => setCl(row.asset_id, (x) => { x.on = (e.currentTarget as HTMLInputElement).value; })} /><span class="hb-iso" aria-hidden="true">{isoDay(clEdits[row.asset_id]?.on) || 'YYYY-MM-DD'}</span>
                                            </td>
                                        </tr>
                                    {/each}
                                </tbody>
                            </table>
                            <div class="hb-actions">
                                <button type="button" class="hb-btn" disabled={Boolean(whyConfirmClassification())} title={whyConfirmClassification()} onclick={confirmClassification}>{hbCase.classification ? 'Confirm the changed classification (new version)' : 'Confirm the classification'}</button>
                                {#if criticalityPending(cd.rows.map((r: Record<string, any>) => ({ criticality: clCriticality(r) })))}<span class="hb-warn" role="status">{criticalityPending(cd.rows.map((r: Record<string, any>) => ({ criticality: clCriticality(r) })))}</span>{/if}
                                {#if whyConfirmClassification()}<span class="hb-why">{whyConfirmClassification()}</span>{/if}
                            </div>
                        {/if}
                        {#if hbCase.classification}
                            <p class="cs-note">Confirmed by {hbCase.classification.confirmed_by_email} on {personDate(hbCase.classification.confirmed_at)} · rule v{hbCase.classification.rule.version} ({hbCase.classification.rule.basis}) · findings: 0 · nothing written to the platform.</p>
                            {#if criticalityPending(hbCase.classification.rows)}<p class="hb-warn" role="status">{criticalityPending(hbCase.classification.rows)}</p>{/if}
                            <ul class="un-list">{#each hbCase.classification.rows.filter((r: Record<string, any>) => r.owner_confirmation) as r (r.asset_id)}<li>{r.asset}: {r.criticality ?? '—'} · {r.owner_state}</li>{/each}</ul>
                        {/if}
                    {/if}
                </div>
                {#if (hbCase.s4_requests ?? []).length}
                    <div class="hb-step" aria-label="S4 requests">
                        <h3>Requests from steps 8–11 <span class="footnote">they stay here until step 22 · not added to the step 7 DRL</span></h3>
                        <table class="ss-files">
                            <thead><tr><th>Key</th><th>Step</th><th>Request</th><th>Owner</th></tr></thead>
                            <tbody>{#each hbCase.s4_requests as r (r.key)}<tr><td>{r.key}</td><td>{r.step}</td><td>{r.text}</td><td>{stakeholder(r.owner)}<span class="cs-note">{r.owner_note}</span></td></tr>{/each}</tbody>
                        </table>
                    </div>
                {/if}
                <div class="hb-step" aria-label="Step 12 risk methodology">
                    <h3>Step 12 · Risk methodology {#if hbCase.methodology}<span class="status-pill">{hbCase.methodology.ref_id} · {hbCase.methodology.status}</span>{/if}{#if hbCase.methodology_in_force && hbCase.methodology_version} <span class="status-pill">in force: version {hbCase.methodology_version}</span>{/if} <span class="footnote">HB p.11–12 · approved by the sponsor named in the RACI before relying on formal ratings</span></h3>
                    {#if !hbCase.raci}
                        <p class="hb-why">Confirm the stakeholders and the RACI first (step 6).</p>
                    {:else}
                        {#if hbCase.methodology}
                            <p class="cs-note">{hbCase.methodology_reason} · <a href={hbCase.methodology.native_url}>Open in Validation flows</a></p>
                            <ol class="hb-events">{#each hbCase.methodology.events as e, i (i)}<li>{personDate(e.at)} · {e.type} · {e.actor}{e.notes ? ` — ${e.notes}` : ''}</li>{/each}</ol>
                            {#if hbCase.methodology.change_note}<p class="cs-new" role="status">Changes requested by {hbCase.methodology.change_note.by} on {personDate(hbCase.methodology.change_note.at)}: “{hbCase.methodology.change_note.notes}”. Prepare the methodology again: the form keeps your previous text.</p>{/if}
                            <details class="cs-skipped"><summary>The submitted methodology</summary><pre class="hb-request">{hbCase.methodology.request_notes}</pre></details>
                        {/if}
                        {#if hbCase.methodology_next}
                            {@const nx = hbCase.methodology_next}
                            <p><strong>New version {nx.version} · {nx.ref_id}</strong> <span class="status-pill">{nx.status}</span> <span class="cs-note">replaces the approved version once the sponsor accepts it · <a href={nx.native_url}>Open in Validation flows</a></span></p>
                            <ol class="hb-events">{#each nx.events as e, i (i)}<li>{personDate(e.at)} · {e.type} · {e.actor}{e.notes ? ` — ${e.notes}` : ''}</li>{/each}</ol>
                            {#if nx.change_note}<p class="cs-new" role="status">Changes requested by {nx.change_note.by} on {personDate(nx.change_note.at)}: “{nx.change_note.notes}”. Prepare the new version again: the form keeps your text.</p>{/if}
                            <details class="cs-skipped"><summary>The submitted new version</summary><pre class="hb-request">{nx.request_notes}</pre></details>
                        {/if}
                        {#if hbCase.methodology?.status === 'accepted' && hbCase.methodology_next?.status !== 'submitted' && !mtNew}
                            <div class="hb-actions">
                                <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => draftMethodology(true)}>Prepare a new methodology version (appetite and authority written again)</button>
                                <span class="cs-note">The approved version stays in force until the sponsor accepts the new one; ratings use the latest approved version.</span>
                            </div>
                        {/if}
                        {#if !['submitted', 'accepted'].includes(hbCase.methodology?.status)}
                            <div class="hb-actions">
                                <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => draftMethodology(false)}>Prepare the methodology (code: the loaded matrix · no AI)</button>
                            </div>
                        {/if}
                        {#if hbCase.methodology_draft && mtFields.levels && (mtNew || !['submitted', 'accepted'].includes(hbCase.methodology?.status))}
                            {@const md = hbCase.methodology_draft}
                            <p class="cs-note">Matrix: {md.matrix.name} ({md.matrix.urn}) · {md.reuse_note}</p>
                            {#if md.registers.length}<ul class="un-list">{#each md.registers as r (r.id)}<li>{r.name}{r.version ? ` v${r.version}` : ''} · {r.state || '—'} · matrix {r.matrix ?? '—'} · {r.scenarios} scenarios<span class="cs-note">{r.description}</span></li>{/each}</ul>{/if}
                            <table class="ss-files">
                                <thead><tr><th>Likelihood ↓ / Impact →</th>{#each md.matrix.impact as im (im.label)}<th title={im.description}>{im.label}</th>{/each}</tr></thead>
                                <tbody>{#each [...md.matrix.grid.keys()].reverse() as p (p)}<tr><td title={md.matrix.likelihood[p].description}>{md.matrix.likelihood[p].label}</td>{#each md.matrix.grid[p] as cell, k (k)}<td>{cell}</td>{/each}</tr>{/each}</tbody>
                            </table>
                            <p class="cs-note">{md.note}</p>
                            <div class="hb-actions">
                                <label class="hb-field">Assessment period from<input type="date" bind:value={mtFields.period_from} disabled={hbBusy} /><span class="hb-iso" aria-hidden="true">{isoDay(mtFields.period_from) || 'YYYY-MM-DD'}</span></label>
                                <label class="hb-field">to<input type="date" bind:value={mtFields.period_to} disabled={hbBusy} /><span class="hb-iso" aria-hidden="true">{isoDay(mtFields.period_to) || 'YYYY-MM-DD'}</span></label>
                            </div>
                            <label class="hb-field">Review frequency<input type="text" maxlength="200" placeholder="e.g. every year and after a major change" bind:value={mtFields.review_frequency} disabled={hbBusy} /></label>
                            <p><strong>Treatment options</strong> <span class="cs-note">HB p.19</span></p>
                            <ul class="un-list">{#each md.treatment_choices as t (t.key)}<li><label><input type="checkbox" checked={(mtFields.treatment_options ?? []).includes(t.key)} disabled={hbBusy} onchange={() => toggleTreatment(t.key)} /> {t.label}</label></li>{/each}</ul>
                            <label class="hb-field">Uncertainties and controls<textarea rows="2" maxlength="600" bind:value={mtFields.uncertainty_rule} disabled={hbBusy}></textarea></label>
                            <label class="hb-field">Impact criteria (optional: measurable thresholds where possible, HB p.11)<textarea rows="2" maxlength="600" bind:value={mtFields.impact_criteria} disabled={hbBusy}></textarea></label>
                            <label class="hb-field">Reuse of an existing methodology (optional)<textarea rows="2" maxlength="600" bind:value={mtFields.reuse} disabled={hbBusy}></textarea></label>
                            <table class="ss-files">
                                <thead><tr><th>Risk level</th><th>Appetite (written by you)</th><th>Who may accept it (written by you)</th><th>Accepted by (enforced at step 18)</th></tr></thead>
                                <tbody>{#each mtFields.levels as l, i (l.level)}<tr><td>{l.level}<span class="cs-note">{md.matrix.levels[i]?.description}</span></td>
                                    <td><input type="text" maxlength="600" bind:value={mtFields.levels[i].appetite} disabled={hbBusy} aria-label="Appetite of {l.level}" /></td>
                                    <td><input type="text" maxlength="600" bind:value={mtFields.levels[i].authority} disabled={hbBusy} aria-label="Acceptance authority of {l.level}" /></td>
                                    <td><select bind:value={mtFields.levels[i].accepted_by} disabled={hbBusy} aria-label="Accepted by, level {l.level}"><option value="">— choose —</option>{#each md.accepted_by_choices ?? [] as c (c.key)}<option value={c.key}>{c.label}</option>{/each}</select>
                                        <label class="cs-note"><input type="checkbox" bind:checked={mtFields.levels[i].urgent} disabled={hbBusy} aria-label="Urgently addressed, level {l.level}" /> to be urgently addressed (HB p.12)</label></td></tr>{/each}</tbody>
                            </table>
                            <label class="hb-field">Note to the sponsor (optional)<input type="text" maxlength="1000" bind:value={mtNotes} disabled={hbBusy} /></label>
                            <div class="hb-actions">
                                <button type="button" class="hb-btn" disabled={Boolean(whySubmitMethodology())} title={whySubmitMethodology()} onclick={submitMethodology}>{mtNew ? 'Submit the new version' : 'Submit the methodology'} to {md.sponsor?.person ?? 'the sponsor'}</button>
                                {#if mtNew}<button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => { mtNew = false; }}>Cancel the new version</button>{/if}
                                {#if whySubmitMethodology()}<span class="hb-why">{whySubmitMethodology()}</span>{/if}
                            </div>
                        {/if}
                    {/if}
                </div>
                <div class="hb-step" aria-label="Step 13 threats">
                    <h3>Step 13 · Threats {#if hbCase.threats}<span class="status-pill">Confirmed v{hbCase.threats.version}</span>{/if} <span class="footnote">HB p.12–13 · from the loaded threat catalogue only · a threat could happen; it is never said to have happened</span></h3>
                    {#if !hbCase.classification}
                        <p class="hb-why">Confirm the asset register (step 10) and the classification (step 11) first.</p>
                    {:else}
                        <div class="hb-actions">
                            <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => identifyThreats(false)}>{hbCase.threats_draft ? 'Continue / refresh the threat identification (AI, catalogue only)' : 'Identify threats per asset (AI, catalogue only)'}</button>
                            {#if hbCase.threats_draft}<button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => identifyThreats(true)}>Start again (stored results are reused)</button>{/if}
                            {#if thProgress}<span class="cs-note" role="status">{thProgress}</span>{/if}
                        </div>
                        {#if hbCase.threats_draft}
                            {@const td = hbCase.threats_draft}
                            <p class="cs-note">{td.progress.done} of {td.progress.total} assets processed · catalogue {td.catalogue.urn} v{td.catalogue.version} ({td.catalogue.threats} threats) · {td.note}</p>
                            <table class="ss-files">
                                <thead><tr><th>Asset</th><th>Threat</th><th>Agent · event · outcome</th><th>Relevance</th><th>Source (quote checked)</th></tr></thead>
                                <tbody>
                                    {#each td.rows as row (row.asset_id)}
                                        {#each row.threats as t, i (i)}
                                            {@const key = `${row.asset_id}:${i}`}
                                            <tr>
                                                <td>{row.asset}<span class="cs-note">{row.criticality_pending ? 'criticality pending' : `criticality ${row.criticality}`}</span></td>
                                                <td>{#if t.candidate}<label><input type="checkbox" checked={thKeep.includes(key)} disabled={hbBusy} onchange={() => { thKeep = toggle(thKeep, key); }} /> keep {t.name}</label><span class="cs-note">{t.state}</span>{:else}<label><input type="checkbox" checked={!thDrop.includes(key)} disabled={hbBusy} onchange={() => { thDrop = toggle(thDrop, key); }} /> {t.threat.ref_id} {t.threat.name}</label>{/if}</td>
                                                <td>{t.agent || '—'} · {t.event} · {t.outcome || '—'}<span class="cs-note">{t.why}</span></td>
                                                <td><select value={thRel[key] ?? t.relevance} disabled={hbBusy} aria-label="Relevance of {t.name} for {row.asset}" onchange={(e) => { thRel = { ...thRel, [key]: (e.currentTarget as HTMLSelectElement).value }; }}><option value="high">high</option><option value="medium">medium</option><option value="low">low</option></select></td>
                                                <td>“{t.quote}”<span class="cs-note">{t.source.kind}</span></td>
                                            </tr>
                                        {/each}
                                        {#if row.needs_review}<tr><td>{row.asset}<span class="cs-note">{row.criticality_pending ? 'criticality pending' : `criticality ${row.criticality}`}</span></td><td colspan="4"><span class="hb-warn">needs review</span> <span class="cs-note">not processed after two attempts; “Start again” tries this asset again</span></td></tr>
                                        {:else if row.done && !row.threats.length}<tr><td>{row.asset}<span class="cs-note">{row.criticality_pending ? 'criticality pending' : `criticality ${row.criticality}`}</span></td><td colspan="4" class="cs-note">No catalogue threat supported by this asset's context.</td></tr>{/if}
                                    {/each}
                                </tbody>
                            </table>
                            <details class="cs-skipped"><summary>Add a threat from the catalogue (assessment lead){thAdd.length ? ` · ${thAdd.length} to add` : ''}</summary>
                                <p class="cs-note">Catalogue threats only (no free text); stored as “added by the assessment lead on &lt;date&gt;” when you confirm (new version).</p>
                                <div class="hb-actions">
                                    <select value={thAddAsset} disabled={hbBusy} aria-label="Asset for the added threat" onchange={(e) => { thAddAsset = (e.currentTarget as HTMLSelectElement).value; }}><option value="">asset…</option>{#each td.rows as row (row.asset_id)}<option value={row.asset_id}>{row.asset}</option>{/each}</select>
                                    <select value={thAddThreat} disabled={hbBusy} aria-label="Catalogue threat to add" onchange={(e) => { thAddThreat = (e.currentTarget as HTMLSelectElement).value; }}><option value="">catalogue threat…</option>{#each hbCase.threat_choices ?? [] as c (c.urn)}<option value={c.ref_id || c.urn}>{c.ref_id} {c.name}</option>{/each}</select>
                                    <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy || !thAddAsset || !thAddThreat} onclick={addCatalogueThreat}>Add to the list</button>
                                </div>
                                {#if thAdd.length}<ul class="un-list">{#each thAdd as x, k (k)}<li>{td.rows.find((r: Record<string, any>) => r.asset_id === x.asset_id)?.asset}: {x.threat} {(hbCase.threat_choices ?? []).find((c: Record<string, any>) => c.ref_id === x.threat || c.urn === x.threat)?.name ?? ''} <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => { thAdd = thAdd.filter((_, j) => j !== k); }}>remove</button></li>{/each}</ul>{/if}
                            </details>
                            {#if td.rows.some((r: Record<string, any>) => r.removed.length)}
                                <details class="hb-removed"><summary>Removed by the checks ({td.rows.reduce((n: number, r: Record<string, any>) => n + r.removed.length, 0)})</summary>
                                    <ul>{#each td.rows as row (row.asset_id)}{#each row.removed as r, k (k)}<li>{row.asset}: {r.threat} — {r.reason}</li>{/each}{/each}</ul>
                                </details>
                            {/if}
                            <div class="hb-actions">
                                <button type="button" class="hb-btn" disabled={Boolean(whyConfirmThreats())} title={whyConfirmThreats()} onclick={confirmThreats}>{hbCase.threats ? 'Confirm the changed threats (new version)' : 'Confirm the threats'}</button>
                                {#if whyConfirmThreats()}<span class="hb-why">{whyConfirmThreats()}</span>{/if}
                            </div>
                        {/if}
                        {#if hbCase.threats}
                            <p class="cs-note">Confirmed by {hbCase.threats.confirmed_by_email} on {personDate(hbCase.threats.confirmed_at)} · {hbCase.threats.threats.length} threats{hbCase.threats.added_by_lead ? ` (${hbCase.threats.added_by_lead} added by the assessment lead: ${hbCase.threats.threats.filter((t: Record<string, any>) => t.added_by).map((t: Record<string, any>) => `${t.asset} — ${t.threat.ref_id} ${t.name}`).join('; ')})` : ''}{hbCase.threats.criticality_pending.length ? ` · criticality pending for ${hbCase.threats.criticality_pending.length} assets` : ''} · findings: 0 · nothing written to the platform.</p>
                        {/if}
                    {/if}
                </div>
                <div class="hb-step" aria-label="Step 14 weaknesses">
                    <h3>Step 14 · Vulnerabilities and weaknesses {#if hbCase.weaknesses}<span class="status-pill">Confirmed v{hbCase.weaknesses.version}</span>{/if} <span class="footnote">HB p.13–14 · evidence-linked · statuses suspected / reported / supported / verified / disproved / remediated · missing evidence is not proof of a missing control</span></h3>
                    {#if !hbCase.classification}
                        <p class="hb-why">Confirm the asset register (step 10) and the classification (step 11) first.</p>
                    {:else}
                        <div class="hb-actions">
                            <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={draftWeaknesses}>Prepare the weakness register (code: report vs records, departures vs accounts · no AI)</button>
                        </div>
                        {#if hbCase.weaknesses_draft}
                            {@const wd = hbCase.weaknesses_draft}
                            <p class="cs-note">Reference date {wd.reference_date} · report: {wd.scan_files.join(', ') || 'none supplied'} · departures / accounts: {wd.comparison.files.join(' ↔ ') || 'not supplied'}{wd.reused?.scan ? ' · stored results reused' : ''} · {wd.note}</p>
                            {#if wd.hosts_to_confirm.length}<p class="cs-note">Hosts with no linked asset (asset to confirm, never guessed): {wd.hosts_to_confirm.join(', ')}</p>{/if}
                            <table class="ss-files">
                                <thead><tr><th>Keep</th><th>Asset</th><th>Weakness</th><th>Status (HB p.14)</th><th>Outcome</th><th>Evidence</th></tr></thead>
                                <tbody>
                                    {#each weaknessItems() as it (it.key)}
                                        <tr>
                                            <td><input type="checkbox" checked={!wkDrop.includes(it.key)} disabled={hbBusy} aria-label="Keep {it.description}" onchange={() => { wkDrop = toggle(wkDrop, it.key); }} /></td>
                                            <td>{it.asset}<span class="cs-note">{it.asset_link}</span>
                                                {#if !it.asset_id && (wd.register_assets ?? []).length}<select value={wkAssets[it.key] ?? ''} disabled={hbBusy} aria-label="Confirm the asset of {it.description}" onchange={(e) => { wkAssets = { ...wkAssets, [it.key]: (e.currentTarget as HTMLSelectElement).value }; }}><option value="">asset not confirmed (waits; no risk scenario in step 15)</option>{#each wd.register_assets as a (a.id)}<option value={a.id}>{a.name}</option>{/each}</select>{/if}</td>
                                            <td>{it.description}{#if it.record}<span class="cs-note">record {it.record.ref_id || it.record.name}: {it.record.recorded_label}</span>{/if}{#if it.origin === 'ai'}<span class="cs-note">AI hypothesis · “{it.quote}”</span>{/if}</td>
                                            <td><select value={wkStates[it.key] ?? it.hb_state} disabled={hbBusy} aria-label="Status of {it.description}" onchange={(e) => { wkStates = { ...wkStates, [it.key]: (e.currentTarget as HTMLSelectElement).value }; }}>{#each wd.statuses as s (s)}<option value={s}>{s}</option>{/each}</select>
                                                {#if wkStates[it.key] && wkStates[it.key] !== it.hb_state}<input type="text" maxlength="300" placeholder="Reason for the status" value={wkNotes[it.key] ?? ''} disabled={hbBusy} aria-label="Reason for the status of {it.description}" oninput={(e) => { wkNotes = { ...wkNotes, [it.key]: (e.currentTarget as HTMLInputElement).value }; }} />{/if}</td>
                                            <td>{it.outcome}{#if it.proposal}<span class="cs-note">Proposal for a person: {it.proposal.kind === 'new_record' ? `new record (${it.proposal.to})` : `status ${it.proposal.from} → ${it.proposal.to}`} · not applied</span>{/if}{#if it.request}<span class="cs-note">Request: {it.request}</span>{/if}</td>
                                            <td>{#if (it.evidence ?? []).length}<details><summary>{it.evidence.length} row{it.evidence.length === 1 ? '' : 's'}</summary><ul class="un-list">{#each it.evidence as e, k (k)}<li>{evidenceText(e)}</li>{/each}</ul></details>{:else}<span class="cs-note">no supplied evidence</span>{/if}</td>
                                        </tr>
                                    {/each}
                                </tbody>
                            </table>
                            <details class="cs-skipped"><summary>AI hypotheses from supplied files and confirmed observations (HB p.14){wd.hypotheses ? ` · ${wd.hypotheses.items.length} kept, ${wd.hypotheses.removed.length} removed` : ''}</summary>
                                <p class="cs-note">Tick the files to read. The AI may name a weakness only with a word-for-word quote from a chosen file or from the observations of steps 8–10 (always included); code checks every quote, removes any claim that it happened or that it is settled, and sets the status (reported from a file, suspected from an observation). Each one becomes a request, never a finding.</p>
                                {#if (hbCase.evidence_choices ?? []).length}
                                    <ul class="un-list">{#each hbCase.evidence_choices as e (e.id)}<li><label><input type="checkbox" checked={wkPick.includes(e.id)} disabled={hbBusy} onchange={() => { wkPick = toggle(wkPick, e.id); }} /> {e.name}{#if e.file_name} <span class="cs-note">{e.file_name}</span>{/if}</label></li>{/each}</ul>
                                {/if}
                                <div class="hb-actions">
                                    <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => proposeWeaknesses(false)}>Look for weaknesses in these files (AI, hypotheses only)</button>
                                    {#if wd.hypotheses}<button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => proposeWeaknesses(true)}>Start again (stored results are reused)</button>{/if}
                                    {#if wkProgress}<span class="cs-note" role="status">{wkProgress}</span>{/if}
                                </div>
                                {#if wd.hypotheses}
                                    <p class="cs-note">{wd.hypotheses.progress.done} of {wd.hypotheses.progress.total} groups processed · {wd.hypotheses.reused ? 'stored results reused: no new AI call · ' : ''}{wd.hypotheses.note}</p>
                                    {#if (wd.hypotheses.needs_review ?? []).length}<p><span class="hb-warn">needs review</span> <span class="cs-note">not processed after two attempts: {wd.hypotheses.needs_review.join(', ')} · “Start again” tries them again</span></p>{/if}
                                    {#if wd.hypotheses.removed.length}
                                        <ul class="un-list">{#each wd.hypotheses.removed as r, k (k)}<li>Removed: {r.asset} — "{r.weakness}" ({String(r.reason).replace(/_/g, ' ')})</li>{/each}</ul>
                                    {/if}
                                {/if}
                            </details>
                            <div class="hb-actions">
                                <button type="button" class="hb-btn" disabled={Boolean(whyConfirmWeaknesses())} title={whyConfirmWeaknesses()} onclick={confirmWeaknesses}>{hbCase.weaknesses ? 'Confirm the changed register (new version)' : 'Confirm the weakness register'}</button>
                                {#if whyConfirmWeaknesses()}<span class="hb-why">{whyConfirmWeaknesses()}</span>{/if}
                            </div>
                        {/if}
                        {#if hbCase.weaknesses}
                            <p class="cs-note">Confirmed by {hbCase.weaknesses.confirmed_by_email} on {personDate(hbCase.weaknesses.confirmed_at)} · {hbCase.weaknesses.items.length} weaknesses · {hbCase.weaknesses.proposals.length} proposals for a person (not applied) · findings: 0 · nothing written to the platform.</p>
                            {#if hbCase.weaknesses.requests.length}
                                <table class="ss-files">
                                    <thead><tr><th>Key</th><th>Request (step 14)</th><th>Owner</th></tr></thead>
                                    <tbody>{#each hbCase.weaknesses.requests as r (r.key)}<tr><td>{r.key}</td><td>{r.text}</td><td>{stakeholder(r.owner)}<span class="cs-note">{r.owner_note}</span></td></tr>{/each}</tbody>
                                </table>
                            {/if}
                        {/if}
                    {/if}
                </div>
                <div class="hb-step" aria-label="Step 15 risk scenarios">
                    <h3>Step 15 · Risk scenarios {#if hbCase.scenarios}<span class="status-pill">Confirmed v{hbCase.scenarios.version}</span>{/if} <span class="footnote">HB p.15–16 · [threat] could affect [asset] because of [weakness], resulting in [consequence] · no full product · not rated here (step 17)</span></h3>
                    {#if !hbCase.threats || !hbCase.weaknesses}
                        <p class="hb-why">Confirm the threats (step 13) and the weakness register (step 14) first.</p>
                    {:else}
                        <p class="cs-note">The AI links one asset, one of its confirmed threats (T-…) and one confirmed weakness (W-…), and writes the consequence; code writes the statement, checks every link, removes duplicates and any “every threat × every weakness” set, and takes the owner from the RACI. Existing scenarios of the organization are shown, not duplicated: a link to one is kept only if you accept it.</p>
                        <div class="hb-actions">
                            <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => draftScenarios(false)}>{hbCase.scenarios_draft ? 'Continue / refresh the scenarios (AI, one asset at a time)' : 'Draft the risk scenarios (AI links, code checks)'}</button>
                            {#if hbCase.scenarios_draft}<button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => draftScenarios(true)}>Start again (stored results are reused)</button>{/if}
                            {#if scProgress}<span class="cs-note" role="status">{scProgress}</span>{/if}
                        </div>
                        {#if hbCase.scenarios_draft}
                            {@const sd = hbCase.scenarios_draft}
                            <p class="cs-note">{sd.progress.done} of {sd.progress.total} assets processed · {sd.reused ? 'stored results reused: no new AI call · ' : ''}{sd.note}</p>
                            {#if sd.requirements_note}<p class="cs-note">{sd.requirements_note}</p>{/if}
                            {#if sd.carried && (sd.carried.lead_links || sd.carried.lead_scenarios || sd.carried.drops || sd.carried.not_carried.length)}<p class="cs-note" role="note">Kept from the last confirmed version: {sd.carried.lead_links} requirement links, {sd.carried.lead_scenarios} scenarios added by the assessment lead, {sd.carried.drops} drops{sd.carried.not_carried.length ? ` · not carried (asset, threat or weakness no longer confirmed): ${sd.carried.not_carried.map((x: Record<string, any>) => x.summary).join('; ')}` : ''}.</p>{/if}
                            <datalist id="hb-requirement-choices">{#each hbCase.requirement_choices ?? [] as r (r.ref_id)}<option value={r.ref_id}>{r.ref_id} — {r.name}</option>{/each}</datalist>
                            {#if (sd.needs_review ?? []).length}<p><span class="hb-warn">needs review</span> <span class="cs-note">not processed after two attempts: {sd.needs_review.join(', ')} · “Start again” tries them again</span></p>{/if}
                            {#if (sd.waiting_for_asset ?? []).length}<details class="cs-skipped"><summary>Waiting for asset confirmation ({sd.waiting_for_asset.length}): not sent to the AI; a scenario needs an asset (HB p.15)</summary>
                                <p class="cs-note">Confirm the asset of each one in step 14 (new version of the register), then continue the scenarios.</p>
                                <ul class="un-list">{#each sd.waiting_for_asset as x (x.id)}<li>{x.id} · {x.description}<span class="cs-note">{x.asset} · {x.state}</span></li>{/each}</ul>
                            </details>{/if}
                            <table class="ss-files">
                                <thead><tr><th>Keep / drop</th><th>Asset</th><th>Scenario (HB formula)</th><th>Links</th><th>Owner (RACI)</th><th>Related requirements <span class="cs-note">HB p.16 · the picker is not in the handbook: the case framework's requirements only</span></th></tr></thead>
                                <tbody>
                                    {#each sd.items as it (it.key)}
                                        <tr>
                                            <td>{#if it.dropped && !scRestore.includes(it.key) && !(it.key in scDrop)}<span class="hb-warn">dropped</span><span class="cs-note">{it.dropped.state} (in the last confirmed version)</span><button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} aria-label="Restore {it.key}" onclick={() => { scRestore = [...scRestore, it.key]; }}>restore</button>{:else if it.key in scDrop}<span class="hb-warn">to drop</span><input type="text" maxlength="300" placeholder="Reason (at least 10 characters)" value={scDrop[it.key]} disabled={hbBusy} aria-label="Reason to drop {it.key}" oninput={(e) => { scDrop = { ...scDrop, [it.key]: (e.currentTarget as HTMLInputElement).value }; }} /><button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} aria-label="Keep {it.key}" onclick={() => { const { [it.key]: _gone, ...rest } = scDrop; scDrop = rest; }}>keep</button>{:else}<button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} aria-label="Drop {it.key}" onclick={() => { scDrop = { ...scDrop, [it.key]: '' }; }}>Drop…</button>{/if}</td>
                                            <td>{it.asset}{#if it.criticality_pending} <span class="hb-warn">criticality pending</span>{/if}</td>
                                            <td><strong>{it.summary}</strong>{#if it.added}<span class="cs-note">{it.added}</span>{/if}<span class="cs-note">{it.statement}</span>{#each it.assumptions as a (a)}<span class="cs-note">Assumption: {a}</span>{/each}</td>
                                            <td>{it.threat.key} {it.threat.name}{#if it.threat.candidate} <span class="cs-note">candidate</span>{/if}<span class="cs-note">{it.weakness.id} · {it.weakness.hb_state}</span></td>
                                            <td>{stakeholder(it.owner)}<span class="cs-note">{it.owner_note}</span></td>
                                            <td>{#each it.requirements ?? [] as r (r.ref_id)}{#if !(scUnlink[it.key] ?? []).includes(r.ref_id)}<span class="cs-note">{r.ref_id} {r.name} · {r.state}{#if r.basis} · {r.basis}{/if}{#if r.state?.startsWith('linked by the assessment lead')} <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} aria-label="Unlink {r.ref_id} from {it.key}" onclick={() => { scUnlink = { ...scUnlink, [it.key]: [...(scUnlink[it.key] ?? []), r.ref_id] }; }}>unlink</button>{/if}</span>{/if}{/each}
                                                {#each scReqs[it.key] ?? [] as ref (ref)}<span class="cs-note">{ref} {requirementChoice(ref)?.name ?? ''} · to be linked by you on confirmation <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} aria-label="Remove {ref} from {it.key}" onclick={() => unlinkRequirement(it.key, ref)}>remove</button></span>{/each}
                                                {#if !(it.requirements ?? []).length && !(scReqs[it.key] ?? []).length}<span class="cs-note">to be linked</span>{/if}
                                                <input type="search" list="hb-requirement-choices" placeholder="Search a requirement (ref or name)" value={scReqText[it.key] ?? ''} disabled={hbBusy} aria-label="Requirement for {it.key}" oninput={(e) => { scReqText = { ...scReqText, [it.key]: (e.currentTarget as HTMLInputElement).value }; }} onkeydown={(e) => { if (e.key === 'Enter') { e.preventDefault(); linkRequirement(it.key); } }} />
                                                <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy || !requirementChoice(scReqText[it.key])} aria-label="Link the requirement to {it.key}" onclick={() => linkRequirement(it.key)}>Link</button></td>
                                        </tr>
                                    {:else}
                                        <tr><td colspan="6" class="cs-note">No new scenario proposed.</td></tr>
                                    {/each}
                                </tbody>
                            </table>
                            <h4>Existing scenarios of the organization ({sd.prior.length})</h4>
                            <table class="ss-files">
                                <thead><tr><th>Existing</th><th>Assets</th><th>Proposed links (accept to keep in the case)</th></tr></thead>
                                <tbody>
                                    {#each sd.prior as p (p.key)}
                                        <tr>
                                            <td>{p.key} {p.name}<span class="cs-note">{p.register} · {p.treatment || 'no treatment recorded'} · linked in the platform: {p.threats_linked} threats, {p.weaknesses_linked} weaknesses</span></td>
                                            <td>{p.assets.map((a: Record<string, any>) => a.name).join(', ')}</td>
                                            <td>{#each sd.links.filter((l: Record<string, any>) => l.existing === p.key) as l (l.key)}<label class="cs-note"><input type="checkbox" checked={scAccept.includes(l.key)} disabled={hbBusy} onchange={() => { scAccept = toggle(scAccept, l.key); }} /> {l.asset}: {l.threat.key} {l.threat.name} + {l.weakness.id} — {l.summary}</label>{:else}<span class="cs-note">no link proposed</span>{/each}</td>
                                        </tr>
                                    {/each}
                                </tbody>
                            </table>
                            {#if sd.removed.length}
                                <details class="cs-skipped"><summary>Removed by the checks ({sd.removed.length})</summary>
                                    <ul class="un-list">{#each sd.removed as r, k (k)}<li>{r.asset ?? '—'}: "{r.summary}" ({String(r.reason).replace(/_/g, ' ')})</li>{/each}</ul>
                                </details>
                            {/if}
                            <details class="cs-skipped"><summary>Add a scenario (assessment lead, no AI){scAdd.length ? ` · ${scAdd.length} to add` : ''}</summary>
                                <p class="cs-note">Pick a confirmed asset, one of its confirmed threats (step 13) and one of its confirmed weaknesses (step 14). No AI call: code writes the HB p.15 sentence and refuses a duplicate; stored as “added by the assessment lead on &lt;date&gt;” when you confirm. Not rated here (step 17).</p>
                                <div class="hb-actions">
                                    <select value={scAddAsset} disabled={hbBusy} aria-label="Asset of the added scenario" onchange={(e) => { scAddAsset = (e.currentTarget as HTMLSelectElement).value; scAddThreat = ''; scAddWeakness = ''; }}><option value="">asset…</option>{#each scenarioAssets() as a (a.id)}<option value={a.id}>{a.name}</option>{/each}</select>
                                    <select value={scAddThreat} disabled={hbBusy || !scAddAsset} aria-label="Threat of the added scenario" onchange={(e) => { scAddThreat = (e.currentTarget as HTMLSelectElement).value; }}><option value="">confirmed threat…</option>{#each (hbCase.threats?.threats ?? []).filter((t: Record<string, any>) => t.asset_id === scAddAsset) as t (t.key)}<option value={t.key}>{t.key} {t.name}</option>{/each}</select>
                                    <select value={scAddWeakness} disabled={hbBusy || !scAddAsset} aria-label="Weakness of the added scenario" onchange={(e) => { scAddWeakness = (e.currentTarget as HTMLSelectElement).value; }}><option value="">confirmed weakness…</option>{#each (hbCase.weaknesses?.items ?? []).filter((w: Record<string, any>) => w.asset_id === scAddAsset) as w (w.id)}<option value={w.id}>{w.id} {w.description}</option>{/each}</select>
                                </div>
                                <div class="hb-actions">
                                    <input type="text" maxlength="200" placeholder="Business consequence (optional; else the threat's outcome or the owner confirms it)" value={scAddConsequence} disabled={hbBusy} aria-label="Consequence of the added scenario" oninput={(e) => { scAddConsequence = (e.currentTarget as HTMLInputElement).value; }} />
                                    <input type="search" list="hb-requirement-choices" placeholder="Related requirement (optional)" value={scAddReq} disabled={hbBusy} aria-label="Requirement for the added scenario" oninput={(e) => { scAddReq = (e.currentTarget as HTMLInputElement).value; }} />
                                    <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy || !scAddAsset || !scAddThreat || !scAddWeakness || (Boolean(scAddReq.trim()) && !requirementChoice(scAddReq))} onclick={addLeadScenario}>Add the scenario to the list</button>
                                </div>
                                {#if scAdd.length}<ul class="un-list">{#each scAdd as x, k (k)}<li>{scenarioAssets().find((a) => a.id === x.asset_id)?.name}: {x.threat} + {x.weakness}{x.requirements.length ? ` → ${x.requirements.join(', ')}` : ' · to be linked'}{x.consequence ? ` · ${x.consequence}` : ''} <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => { scAdd = scAdd.filter((_, j) => j !== k); }}>remove</button></li>{/each}</ul>{/if}
                            </details>
                            <details class="cs-skipped"><summary>Six questions for any asset (HB p.16): sent to each owner as one request on confirmation</summary>
                                <ol>{#each sd.six_questions as q (q)}<li>{q}</li>{/each}</ol>
                            </details>
                            <div class="hb-actions">
                                <button type="button" class="hb-btn" disabled={Boolean(whyConfirmScenarios())} title={whyConfirmScenarios()} onclick={confirmScenarios}>{hbCase.scenarios ? 'Confirm the changed register (new version)' : 'Confirm the initial risk register'}</button>
                                {#if whyConfirmScenarios()}<span class="hb-why">{whyConfirmScenarios()}</span>{/if}
                            </div>
                        {/if}
                        {#if hbCase.scenarios}
                            <p class="cs-note">Confirmed by {hbCase.scenarios.confirmed_by_email} on {personDate(hbCase.scenarios.confirmed_at)} · {hbCase.scenarios.scenarios.length} new scenarios · {hbCase.scenarios.links.length} accepted links to existing scenarios · not rated (step 17) · findings: 0 · nothing written to the platform.</p>
                            <details class="cs-skipped"><summary>Confirmed risk register ({hbCase.scenarios.scenarios.length}): related requirements</summary>
                                <table class="ss-files">
                                    <thead><tr><th>Scenario</th><th>Asset</th><th>Related requirements</th></tr></thead>
                                    <tbody>{#each hbCase.scenarios.scenarios as x (x.id)}<tr><td>{x.id} {x.summary}{#if x.added}<span class="cs-note">{x.added}</span>{/if}</td><td>{x.asset}</td><td>{#each x.requirements ?? [] as r (r.ref_id)}<span class="cs-note">{r.ref_id} {r.name} · {r.state}</span>{:else}<span class="cs-note">to be linked</span>{/each}</td></tr>{/each}</tbody>
                                </table>
                            </details>
                            {#if (hbCase.scenarios.dropped ?? []).length}<details class="cs-skipped"><summary>Dropped by the assessment lead ({hbCase.scenarios.dropped.length}): kept visible, never deleted</summary>
                                <ul class="un-list">{#each hbCase.scenarios.dropped as x (x.key)}<li>{x.asset}: {x.summary}<span class="cs-note">{x.threat.key} {x.threat.name} + {x.weakness.id} · {x.state}</span></li>{/each}</ul>
                            </details>{/if}
                            {#if hbCase.scenarios.requests.length}
                                <table class="ss-files">
                                    <thead><tr><th>Key</th><th>Request (step 15)</th><th>Owner</th></tr></thead>
                                    <tbody>{#each hbCase.scenarios.requests as r (r.key)}<tr><td>{r.key}</td><td>{r.text}</td><td>{stakeholder(r.owner)}<span class="cs-note">{r.owner_note}</span></td></tr>{/each}</tbody>
                                </table>
                            {/if}
                        {/if}
                    {/if}
                </div>
                <div class="hb-step" aria-label="Step 16 existing controls">
                    <h3>Step 16 · Existing security controls {#if hbCase.controls}<span class="status-pill">Confirmed v{hbCase.controls.version}</span>{/if} <span class="footnote">HB p.16–17 · “Verify controls rather than take claims at face value” · “Proposed controls do not count as currently implemented”</span></h3>
                    {#if !hbCase.scenarios}
                        <p class="hb-why">Confirm the risk scenarios first (step 15).</p>
                    {:else}
                        <div class="hb-actions">
                            <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => draftControls(false)}>{hbCase.controls_draft ? 'Continue / refresh the inventory and the check plan' : 'Prepare the control inventory and the check plan (code reads the records; AI picks the checks, one control at a time)'}</button>
                            {#if ctProgress}<span class="cs-note" role="status">{ctProgress}</span>{/if}
                        </div>
                        {#if hbCase.controls_draft}
                            {@const cd = hbCase.controls_draft}
                            <p class="cs-note">{cd.note}</p>
                            <p class="cs-note">{cd.counts.controls} controls · {cd.counts.documents} policies and procedures · {cd.counts.reported} reported as implemented · {cd.counts.planned} planned · {cd.counts.in_progress} being put in place</p>
                            <table class="ss-files">
                                <thead><tr><th>Control</th><th>Claim (the record)</th><th>Implementation status <span class="cs-note">HB p.16–17</span></th><th>Owner (RACI)</th><th>Linked risks</th><th>Requirements</th></tr></thead>
                                <tbody>{#each cd.inventory as c (c.key)}<tr><td>{c.key} {c.name}<span class="cs-note">{c.kind}{c.eta ? ` · ETA ${c.eta}` : ''}</span></td><td>{c.claim}</td><td>{c.implementation_text}</td><td>{stakeholder(c.owner)}<span class="cs-note">{c.owner_note}</span></td><td>{c.risks.join(', ') || '—'}{#if c.planned_for.length}<span class="cs-note">planned for {c.planned_for.join(', ')}</span>{/if}</td><td>{c.requirements.join(', ') || 'to be linked'}</td></tr>{/each}</tbody>
                            </table>
                            <h4>Check plan <span class="cs-note">Q4: the AI picks among the checks code can run on a file; you review and may edit every plan before the checks run · not in the handbook: the check engine and its stored results (rules R2–R4)</span></h4>
                            {#if (cd.needs_review ?? []).length}<p><span class="hb-warn">needs review</span> <span class="cs-note">no plan after two attempts: {cd.needs_review.join(', ')} · set the plan yourself</span></p>{/if}
                            <table class="ss-files">
                                <thead><tr><th>Control</th><th>Checks (part of the claim · file · check · criterion)</th><th>Plan</th></tr></thead>
                                <tbody>{#each cd.inventory.filter((c: Record<string, any>) => c.implementation === 'reported' && !c.document) as c (c.key)}
                                    {@const pl = cd.plan?.[c.key]}
                                    <tr><td>{c.key} {c.name}</td>
                                        <td>{#if !pl}<span class="cs-note">not planned yet</span>{:else if !pl.parts.length}<span class="cs-note">no supplied file tests this claim: it will be “Not covered” and an evidence request goes to the owner</span>{:else}{#each pl.parts as x, j (j)}<span class="cs-note">“{x.part}” · {ctFile(x.file)?.name ?? x.file} · {x.on}{x.assumption ? ` · ${x.assumption}` : ''}</span>{/each}{/if}{#if pl?.why}<span class="cs-note">{pl.why}</span>{/if}</td>
                                        <td>{#if pl}<span class="cs-note">{pl.source}</span>{/if}<button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} aria-label="Edit the check plan of {c.key}" onclick={() => editPlan(c.key)}>Edit</button></td></tr>
                                    {#if ctEditKey === c.key}
                                        <tr><td colspan="3">
                                            {#each ctParts as x, j (j)}
                                                <div class="hb-actions">
                                                    <input type="text" maxlength="100" placeholder="Part of the claim (its own words)" bind:value={ctParts[j].part} disabled={hbBusy} aria-label="Part {j + 1} of {c.key}" />
                                                    <select bind:value={ctParts[j].file} disabled={hbBusy} aria-label="File of part {j + 1} of {c.key}" onchange={() => { ctParts[j].option = ''; ctParts[j].where_column = ''; ctParts[j].where_values = []; }}><option value="">file…</option>{#each cd.check_files as f (f.id)}<option value={f.id}>{f.name}</option>{/each}</select>
                                                    <select bind:value={ctParts[j].option} disabled={hbBusy || !x.file} aria-label="Check of part {j + 1} of {c.key}"><option value="">check…</option>{#each ctFile(x.file)?.options ?? [] as o (o.id)}<option value={o.id}>{o.check}: {o.on}</option>{/each}</select>
                                                    {#if ctOption(x)?.needs_assumption}<select bind:value={ctParts[j].assumption} disabled={hbBusy} aria-label="Criterion of part {j + 1} of {c.key}"><option value="">confirmed criterion…</option>{#each hbCase.criteria?.items ?? [] as a (a.id)}<option value={a.id}>{a.label}: {a.value} {a.unit ?? ''}</option>{/each}</select>{/if}
                                                    <select bind:value={ctParts[j].where_column} disabled={hbBusy || !x.file} aria-label="Filter column of part {j + 1} of {c.key}" onchange={() => { ctParts[j].where_values = []; }}><option value="">all rows</option>{#each Object.keys(ctFile(x.file)?.values ?? {}) as col (col)}<option value={col}>only rows where {col} is…</option>{/each}</select>
                                                    <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => { ctParts = ctParts.filter((_, k) => k !== j); }}>remove</button>
                                                </div>
                                                {#if x.where_column}<p class="cs-note">{#each ctFile(x.file)?.values?.[x.where_column] ?? [] as v (v)}<label><input type="checkbox" checked={x.where_values.includes(v)} disabled={hbBusy} onchange={() => { ctParts[j].where_values = toggle(ctParts[j].where_values, v); }} /> {v}</label> {/each}</p>{/if}
                                            {/each}
                                            <div class="hb-actions">
                                                {#if ctParts.length < 2}<button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => { ctParts = [...ctParts, { part: '', file: '', option: '', assumption: '', where_column: '', where_values: [] }]; }}>Add a check</button>{/if}
                                                <button type="button" class="hb-btn" disabled={Boolean(whyCheckPlan())} title={whyCheckPlan()} onclick={saveCheckPlan}>{ctParts.length ? 'Save this plan' : 'Save: no supplied file tests this claim'}</button>
                                                <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => { ctEditKey = ''; ctParts = []; }}>Cancel</button>
                                                {#if whyCheckPlan()}<span class="hb-why">{whyCheckPlan()}</span>{/if}
                                            </div>
                                        </td></tr>
                                    {/if}
                                {/each}</tbody>
                            </table>
                            <div class="hb-actions">
                                <button type="button" class="hb-btn" disabled={Boolean(whyRunChecks())} title={whyRunChecks()} onclick={runChecks}>Run the checks (code · no AI · each check once)</button>
                                {#if whyRunChecks()}<span class="hb-why">{whyRunChecks()}</span>{/if}
                            </div>
                            {#if cd.verification}
                                <p class="cs-note">Checks run at the reference date {cd.checks_run.reference_date} (rule R3) with the confirmed criteria: {cd.checks_run.new} new, {cd.checks_run.reused} reused (rule R2) · the result is the evidence under each control, never a finding (findings come at steps 29–32)</p>
                                <table class="ss-files">
                                    <thead><tr><th>Control</th><th>Implementation status</th><th>Assessment <span class="cs-note">HB p.16</span></th><th>Effectiveness by part <span class="cs-note">the check result is the evidence under it</span></th></tr></thead>
                                    <tbody>{#each cd.inventory as c (c.key)}
                                        {@const vr = cd.verification[c.key]}
                                        <tr><td>{c.key} {c.name}</td><td>{c.implementation_text}</td><td>{vr ? vr.assessment : c.document ? 'Policy or procedure: see the document inventory (step 9); not tested here' : 'No credit (HB p.16–17)'}</td>
                                            <td>{#if vr}{#each vr.parts as x, j (j)}<p><strong>“{x.part}”</strong>: {x.effectiveness}<span class="cs-note">Evidence: {x.verdict} · {x.condition}{x.coverage ? ` · ${x.coverage.text}` : ''} · {x.file_name}{x.criterion ? ` · ${x.criterion}` : ''}</span>{#if x.evidence.length}<span class="cs-note">Rows: {x.evidence.map((u: Record<string, any>) => locatorText(u.locator ?? {})).join('; ')}{x.evidence_total > x.evidence.length ? ` … (${x.evidence_total} in all)` : ''}</span>{/if}</p>{:else}<span class="cs-note">No supplied file tests this claim: effectiveness unknown, not credited (HB p.17); evidence requested</span>{/each}{/if}</td></tr>
                                    {/each}</tbody>
                                </table>
                                {#if cd.requests?.length}
                                    <table class="ss-files">
                                        <thead><tr><th>Key</th><th>Evidence request (step 16)</th><th>Owner</th></tr></thead>
                                        <tbody>{#each cd.requests as r (r.key)}<tr><td>{r.key}</td><td>{r.text}</td><td>{stakeholder(r.owner)}<span class="cs-note">{r.owner_note}</span></td></tr>{/each}</tbody>
                                    </table>
                                {/if}
                                {#if cd.interviews?.length}
                                    <details class="cs-skipped"><summary>Interview requests ({cd.interviews.length}): recorded now, performed in step 23 (Q7)</summary>
                                        <ul class="un-list">{#each cd.interviews as r (r.key)}<li>{r.key} · {stakeholder(r.owner)}: {r.text}<span class="cs-note">{r.state}</span></li>{/each}</ul>
                                    </details>
                                {/if}
                                <h4>Controls and scenarios <span class="cs-note">HB p.17: link each control to the risks it addresses and say whether it lowers the likelihood, the impact or both · planned and in-progress controls never give credit</span></h4>
                                <div class="hb-actions">
                                    <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => linkControls(false)}>{cd.links_progress ? 'Continue / refresh the links' : 'Link the controls to the scenarios (AI, one scenario at a time)'}</button>
                                    {#if cd.links_progress && cd.links_progress.done >= cd.links_progress.total}<button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => linkControls(true)}>Start the links again</button>{/if}
                                    {#if ctLinkProgress}<span class="cs-note" role="status">{ctLinkProgress}</span>{/if}
                                </div>
                                {#if (cd.links_needs_review ?? []).length}<p><span class="hb-warn">needs review</span> <span class="cs-note">no valid answer after two attempts: {cd.links_needs_review.join(', ')} · add the links yourself</span></p>{/if}
                                {#if cd.links_progress}
                                    {#if hbCase.controls}<p class="cs-note">Shown: the confirmed version v{hbCase.controls.version} with your changes; a new AI proposal never replaces what you confirmed.</p>{/if}
                                    <table class="ss-files">
                                        <thead><tr><th>Scenario</th><th>Control · parts that matter · effect (HB p.17) · source</th></tr></thead>
                                        <tbody>{#each cd.scenarios as sc (sc.key)}
                                            <tr><td>{sc.key} {sc.name}{#if ctLinks[sc.key]}<span class="cs-note">changed by you</span>{/if}</td>
                                                <td>{#each ctScenarioLinks(sc.key) as x, i (x.control)}
                                                    <div class="hb-actions">
                                                        <strong>{x.control}</strong>{#if x.planned}<span class="cs-note">planned / not reported: no credit</span>{/if}
                                                        {#each ctPartsOf(x.control) as part (part)}<label class="cs-note"><input type="checkbox" checked={(x.parts ?? []).includes(part)} disabled={hbBusy} onchange={() => ctEditLink(sc.key, i, { parts: toggle(x.parts ?? [], part) })} /> {part}</label>{/each}
                                                        <select value={x.effect ?? ''} disabled={hbBusy} aria-label="Effect of {x.control} on {sc.key}" onchange={(e) => ctEditLink(sc.key, i, { effect: (e.currentTarget as HTMLSelectElement).value })}><option value="">effect…</option><option value="likelihood">lowers the likelihood</option><option value="impact">lowers the impact</option><option value="both">lowers both</option></select>
                                                        <span class="cs-note">{x.source ?? 'added by you'}{x.reason ? ` · ${x.reason}` : ''}</span>
                                                        <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => ctRemoveLink(sc.key, i)}>remove</button>
                                                    </div>
                                                {:else}<span class="cs-note">no control addresses this scenario</span>{/each}
                                                    <div class="hb-actions">
                                                        <select value={ctAddControl[sc.key] ?? ''} disabled={hbBusy} aria-label="Control to add to {sc.key}" onchange={(e) => { ctAddControl = { ...ctAddControl, [sc.key]: (e.currentTarget as HTMLSelectElement).value }; }}><option value="">add a control…</option>{#each cd.inventory.filter((c: Record<string, any>) => !c.document && !ctScenarioLinks(sc.key).some((x) => x.control === c.key)) as c (c.key)}<option value={c.key}>{c.key} {c.name}</option>{/each}</select>
                                                        <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy || !ctAddControl[sc.key]} onclick={() => ctAddLink(sc.key)}>Add</button>
                                                    </div></td></tr>
                                        {/each}</tbody>
                                    </table>
                                    <h4>Requirements of each control <span class="cs-note">HB p.17 · Q7: platform links first; otherwise choose from the case framework</span></h4>
                                    <datalist id="hb-control-requirement-choices">{#each hbCase.requirement_choices ?? [] as r (r.ref_id)}<option value={r.ref_id}>{r.ref_id} — {r.name}</option>{/each}</datalist>
                                    <table class="ss-files">
                                        <thead><tr><th>Control</th><th>Requirements</th><th>Verdict set by you <span class="cs-note">only with a reason; the check result stays shown</span></th></tr></thead>
                                        <tbody>{#each cd.inventory.filter((c: Record<string, any>) => !c.document) as c (c.key)}
                                            {@const vr = cd.verification[c.key]}
                                            {@const ov = ctOverrides[c.key]}
                                            <tr><td>{c.key} {c.name}</td>
                                                <td>{#each c.requirements as r (r)}<span class="cs-note">{r} · linked in the platform</span>{/each}
                                                    {#each ctLeadReqs(c.key) as r (r)}<span class="cs-note">{r} · chosen by you <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => { ctReqs = { ...ctReqs, [c.key]: ctLeadReqs(c.key).filter((y) => y !== r) }; }}>remove</button></span>{/each}
                                                    {#if !c.requirements.length && !ctLeadReqs(c.key).length}<span class="cs-note">to be linked</span>{/if}
                                                    <input type="search" list="hb-control-requirement-choices" placeholder="Search a requirement (ref or name)" value={ctReqText[c.key] ?? ''} disabled={hbBusy} aria-label="Requirement for {c.key}" oninput={(e) => { ctReqText = { ...ctReqText, [c.key]: (e.currentTarget as HTMLInputElement).value }; }} onkeydown={(e) => { if (e.key === 'Enter') { e.preventDefault(); ctLinkRequirement(c.key); } }} />
                                                    <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy || !requirementChoice(ctReqText[c.key] ?? '')} onclick={() => ctLinkRequirement(c.key)}>Link</button></td>
                                                <td>{#if vr?.parts?.length}
                                                    {#if !ov}<button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => ctSetOverride(c.key, {})}>Set a verdict yourself</button>
                                                    {:else}<div class="hb-actions">
                                                        <select value={ov.part} disabled={hbBusy} aria-label="Part of {c.key}" onchange={(e) => ctSetOverride(c.key, { part: Number((e.currentTarget as HTMLSelectElement).value) })}>{#each vr.parts as x, j (j)}<option value={j}>{x.part} (check: {x.verdict})</option>{/each}</select>
                                                        <select value={ov.verdict} disabled={hbBusy} aria-label="Verdict of {c.key}" onchange={(e) => ctSetOverride(c.key, { verdict: (e.currentTarget as HTMLSelectElement).value })}><option value="">verdict…</option><option>Supported</option><option>Contradicted</option><option>Not covered</option></select>
                                                        <input type="text" maxlength="300" placeholder="Reason (10 characters or more)" value={ov.reason} disabled={hbBusy} aria-label="Reason for {c.key}" oninput={(e) => ctSetOverride(c.key, { reason: (e.currentTarget as HTMLInputElement).value })} />
                                                        <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => ctSetOverride(c.key, null)}>Cancel</button>
                                                    </div>{/if}
                                                {:else}<span class="cs-note">no check: nothing to override</span>{/if}</td></tr>
                                        {/each}</tbody>
                                    </table>
                                    <div class="hb-actions">
                                        <button type="button" class="hb-btn" disabled={Boolean(whyConfirmControls())} title={whyConfirmControls()} onclick={confirmControls}>Confirm the control inventory (step 16)</button>
                                        {#if whyConfirmControls()}<span class="hb-why">{whyConfirmControls()}</span>{/if}
                                    </div>
                                    {#if hbCase.controls}<p class="cs-note">Confirmed v{hbCase.controls.version} by {hbCase.controls.confirmed_by_email} on {personDate(hbCase.controls.confirmed_at)}: {hbCase.controls.controls.length} controls · {Object.values(hbCase.controls.links).reduce((n: number, r: any) => n + r.length, 0)} links · {hbCase.controls.requests.length} evidence requests · no finding</p>{/if}
                                {/if}
                            {/if}
                            <details class="cs-skipped"><summary>Risk scenarios evaluated in steps 16–17 ({cd.scenarios.length}): the prior register and the active scenarios of step 15 (never a dropped one)</summary>
                                <ul class="un-list">{#each cd.scenarios as sc (sc.key)}<li>{sc.key} {sc.name}<span class="cs-note">{sc.origin === 'register' ? `${sc.register} · stored current ${sc.stored_current ? `${sc.stored_current.likelihood} × ${sc.stored_current.impact} = ${sc.stored_current.level}` : 'not rated'} (read only)` : 'step 15'} · {sc.assets.map((a: Record<string, any>) => a.name).join(', ')}</span></li>{/each}</ul>
                            </details>
                        {/if}
                    {/if}
                </div>
                <div class="hb-step" aria-label="Step 17 risk ratings">
                    <h3>Step 17 · Inherent and current risk {#if hbCase.ratings}<span class="status-pill">Confirmed v{hbCase.ratings.version}</span>{/if} <span class="footnote">HB p.17–18 · “Do not credit controls with unknown effectiveness as though verified” · target risk: treatment planning (S7)</span></h3>
                    {#if !hbCase.controls}
                        <p class="hb-why">Confirm the control inventory first (step 16).</p>
                    {:else if !hbCase.methodology_in_force}
                        <p class="hb-why">No approved methodology is in force (step 12): {hbCase.methodology_reason}</p>
                    {:else}
                        <div class="hb-actions">
                            <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => draftRatings(false)}>{hbCase.ratings_draft ? 'Continue / refresh the ratings' : 'Propose the ratings (AI, one scenario at a time; code computes each level)'}</button>
                            {#if rtProgress}<span class="cs-note" role="status">{rtProgress}</span>{/if}
                        </div>
                        {#if hbCase.ratings_draft}
                            {@const rd = hbCase.ratings_draft}
                            <p class="cs-note">Methodology in force: {rd.methodology?.ref_id} version {rd.methodology?.version} (Q5: always the latest approved version) · matrix {rd.matrix?.name} · inherent = before the protections; current = after the existing controls and their verified effectiveness (HB p.17)</p>
                            {#if (rd.needs_review ?? []).length}<p><span class="hb-warn">needs review</span> <span class="cs-note">no valid answer after two attempts: {rd.needs_review.join(', ')} · set the rating yourself</span></p>{/if}
                            <table class="ss-files">
                                <thead><tr><th>Risk</th><th>Inherent</th><th>Current residual</th><th>Controls considered</th><th>Appetite (HB p.18)</th><th>Risk owner validation (Q6)</th></tr></thead>
                                <tbody>{#each hbCase.controls.scenarios as sc (sc.key)}
                                    {@const conf = rtConfirmed(sc.key)}
                                    {@const r = conf?.lead_changed ? { ...rd.ratings?.[sc.key], ...conf } : rd.ratings?.[sc.key]}
                                    {@const ed = rtEdits[sc.key]}
                                    {@const ow = rtOwner[sc.key]}
                                    <tr><td>{sc.key} {sc.name}{#if r?.platform}<span class="cs-note">{r.platform}</span>{/if}</td>
                                        <td>{#if r}{r.inherent.likelihood} × {r.inherent.impact} = <strong>{r.inherent.level}</strong><span class="cs-note">{r.inherent.rationale}</span><span class="cs-note">{r.inherent.source}</span>{:else}<span class="cs-note">not rated yet</span>{/if}</td>
                                        <td>{#if r}{r.current.likelihood} × {r.current.impact} = <strong>{r.current.level}</strong>{#if r.provisional} <span class="hb-warn">{r.provisional}</span>{/if}<span class="cs-note">{r.current.rationale}</span>{#each r.current.code_notes ?? [] as n (n)}<span class="cs-note">{n}</span>{/each}<span class="cs-note">{r.current.source}</span>{/if}</td>
                                        <td>{#each r?.controls ?? [] as c (c.control)}<span class="cs-note">{c.control} · {c.state} · lowers {c.effect}{c.verdicts.length ? ` · ${c.verdicts.join('; ')}` : ''}</span>{:else}<span class="cs-note">no linked control: current = inherent</span>{/each}</td>
                                        <td>{#if r}<span class="cs-note">{r.appetite.level}: {r.appetite.appetite || '—'}</span><span class="cs-note">acceptance authority: {r.appetite.authority || '—'} · {r.appetite.methodology}</span>{/if}</td>
                                        <td><span class="cs-note">{stakeholder(conf?.owner ?? '')} {conf ? `· ${conf.owner_state}` : ''}</span>
                                            {#if !ow}<button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => rtOwnerSet(sc.key, {})}>Record the owner's confirmation</button>
                                            {:else}<div class="hb-actions">
                                                <input type="text" maxlength="120" placeholder="Owner's name" value={ow.owner} disabled={hbBusy} aria-label="Owner of {sc.key}" oninput={(e) => rtOwnerSet(sc.key, { owner: (e.currentTarget as HTMLInputElement).value })} />
                                                <select value={ow.method} disabled={hbBusy} aria-label="How the owner of {sc.key} confirmed" onchange={(e) => rtOwnerSet(sc.key, { method: (e.currentTarget as HTMLSelectElement).value })}><option value="">how…</option><option value="meeting">meeting</option><option value="email">email</option><option value="other">other</option></select>
                                                <input type="date" value={ow.on} disabled={hbBusy} aria-label="Date the owner of {sc.key} confirmed" oninput={(e) => rtOwnerSet(sc.key, { on: (e.currentTarget as HTMLInputElement).value })} />
                                                <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => rtOwnerSet(sc.key, null)}>Cancel</button>
                                                <span class="cs-note">shown as “confirmed on behalf of” the owner, never as the owner's own validation</span>
                                            </div>{/if}</td></tr>
                                    <tr><td colspan="6">
                                        {#if !ed}<button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} aria-label="Set the rating of {sc.key} yourself" onclick={() => { rtEdits = { ...rtEdits, [sc.key]: { reason: '' } }; }}>Set the rating yourself</button>
                                            {#if r?.inherent?.source?.startsWith('kept from')}<button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} aria-label="Propose the inherent rating of {sc.key} again" onclick={() => inherentAgain(sc.key)}>Propose the inherent again (AI)</button>{/if}
                                        {:else}<div class="hb-actions">
                                            {#each ['inherent', 'current'] as stage (stage)}
                                                <span class="cs-note">{stage}</span>
                                                <select value={ed[stage]?.likelihood ?? r?.[stage]?.likelihood ?? ''} disabled={hbBusy} aria-label="{stage} likelihood of {sc.key}" onchange={(e) => rtEdit(sc.key, stage, 'likelihood', (e.currentTarget as HTMLSelectElement).value)}><option value="">likelihood…</option>{#each rd.matrix?.likelihood ?? [] as l (l)}<option value={l}>{l}</option>{/each}</select>
                                                <select value={ed[stage]?.impact ?? r?.[stage]?.impact ?? ''} disabled={hbBusy} aria-label="{stage} impact of {sc.key}" onchange={(e) => rtEdit(sc.key, stage, 'impact', (e.currentTarget as HTMLSelectElement).value)}><option value="">impact…</option>{#each rd.matrix?.impact ?? [] as l (l)}<option value={l}>{l}</option>{/each}</select>
                                            {/each}
                                            <input type="text" maxlength="300" placeholder="Reason (10 characters or more)" value={ed.reason ?? ''} disabled={hbBusy} aria-label="Reason for the rating of {sc.key}" oninput={(e) => { rtEdits = { ...rtEdits, [sc.key]: { ...rtEdits[sc.key], reason: (e.currentTarget as HTMLInputElement).value } }; }} />
                                            <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => { const n = { ...rtEdits }; delete n[sc.key]; rtEdits = n; }}>Cancel</button>
                                            <span class="cs-note">current may be lower than inherent only on an axis a verified control lowers (Q3)</span>
                                        </div>{/if}</td></tr>
                                {/each}</tbody>
                            </table>
                            <div class="hb-actions">
                                <button type="button" class="hb-btn" disabled={Boolean(whyConfirmRatings())} title={whyConfirmRatings()} onclick={confirmRatings}>Confirm the ratings (step 17)</button>
                                {#if whyConfirmRatings()}<span class="hb-why">{whyConfirmRatings()}</span>{/if}
                            </div>
                        {/if}
                        {#if hbCase.ratings}
                            {@const rt = hbCase.ratings}
                            <p class="cs-note">Confirmed by {rt.confirmed_by_email} on {personDate(rt.confirmed_at)} · methodology {rt.methodology.ref_id} v{rt.methodology.version} · current by level: {Object.entries(rt.current_by_level).map(([k, n]) => `${k}: ${n}`).join(' · ')} · {rt.note}</p>
                            {#each [['Inherent', rt.inherent_matrix], ['Current residual', rt.current_matrix]] as [title, cells] (title)}
                                <table class="ss-files" aria-label="{title} risk matrix">
                                    <thead><tr><th>{title}: likelihood ↓ / impact →</th>{#each rt.matrix.impact as im (im)}<th>{im}</th>{/each}</tr></thead>
                                    <tbody>{#each [...rt.matrix.likelihood.keys()].reverse() as p (p)}<tr><td>{rt.matrix.likelihood[p]}</td>{#each rt.matrix.grid[p] as level, k (k)}<td><span class="cs-note">{level}</span>{(cells as any)[p][k].map((x: Record<string, any>) => `${x.key}${x.provisional ? ' (provisional)' : ''}`).join(', ')}</td>{/each}</tr>{/each}</tbody>
                                </table>
                            {/each}
                            {#if rt.requests.length}
                                <table class="ss-files">
                                    <thead><tr><th>Key</th><th>Risk owner validation request (step 17)</th><th>Owner</th></tr></thead>
                                    <tbody>{#each rt.requests as q (q.key)}<tr><td>{q.key}</td><td>{q.text}</td><td>{stakeholder(q.owner)}<span class="cs-note">{q.owner_note}</span></td></tr>{/each}</tbody>
                                </table>
                            {/if}
                        {/if}
                    {/if}
                </div>
                <div class="hb-step" aria-label="Step 18 risk treatment">
                    <h3>Step 18 · Risk treatment {#if hbCase.treatment}<span class="status-pill">Confirmed v{hbCase.treatment.version}</span>{/if} <span class="footnote">HB p.19–20 · “Do not choose alone” · target = estimate after the proposed measures, not actual reduction (HB p.17)</span></h3>
                    {#if !hbCase.ratings}
                        <p class="hb-why">Confirm the ratings first (step 17).</p>
                    {:else if !hbCase.treatment_overview?.ready}
                        <p class="hb-why">{hbCase.treatment_overview?.reason}</p>
                    {:else}
                        {@const ov = hbCase.treatment_overview}
                        {#if ov.banner?.text}<p><span class="hb-warn">ratings to review</span> <span class="cs-note" role="status">{ov.banner.text}</span></p>{/if}
                        <p class="cs-note">Methodology in force: {ov.methodology.ref_id} v{ov.methodology.version} (appetite and who may accept each level) · reference date {ov.reference_date} · {ov.note}</p>
                        <div class="hb-actions">
                            <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => draftTreatment(false)}>{hbCase.treatment_draft ? 'Continue / refresh the treatment proposals' : 'Propose the treatments (AI, one risk at a time; code checks)'}</button>
                            {#if hbCase.treatment_draft && hbCase.treatment_draft.progress.done >= hbCase.treatment_draft.progress.total}<button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => draftTreatment(true)}>Start again (stored results are reused)</button>{/if}
                            {#if trProgress}<span class="cs-note" role="status">{trProgress}</span>{/if}
                        </div>
                        {#if (hbCase.treatment_draft?.needs_review ?? []).length}<p><span class="hb-warn">needs review</span> <span class="cs-note">no valid answer after two attempts: {hbCase.treatment_draft.needs_review.join(', ')} · set the treatment yourself</span></p>{/if}
                        <table class="ss-files">
                            <thead><tr><th>#</th><th>Risk</th><th>Current residual (step 17)</th><th>Appetite and who may accept (HB p.12)</th><th>Treatment</th><th>Decision basis (HB p.19)</th><th>Risk owner (Q6)</th></tr></thead>
                            <tbody>{#each ov.rows as r (r.key)}
                                {@const plan = trPlan(r.key)}
                                {@const ed = trDecisions[r.key]}
                                {@const conf = trConfirmed(r.key)}
                                {@const ow = trOwner[r.key]}
                                <tr><td>{r.priority}</td>
                                    <td><strong>{r.key}</strong> {r.name}<span class="cs-note">rated under {r.rated_under}{r.recorded_treatment ? ` · register treatment: ${r.recorded_treatment}` : ''}</span>
                                        {#each r.existing_acceptances ?? [] as ra (ra.record_id)}<span class="cs-note"><span class="hb-warn">platform acceptance</span> {ra.text}</span>{/each}</td>
                                    <td>{r.current.likelihood} × {r.current.impact} = <strong>{r.current.level}</strong>{#if r.provisional}<span class="cs-note">{r.provisional}</span>{/if}<span class="cs-note">{r.rating_validated ? 'rating validated by the owner' : 'rating not validated by the owner: proposal only (Q7)'}</span></td>
                                    <td><span class="cs-note">{r.rule.appetite}</span><span class="cs-note">accepted by: {r.rule.accepted_by_text}</span>{#if r.urgent}<span class="hb-warn">urgently addressed</span>{/if}</td>
                                    <td>{#if plan}
                                            <strong>{plan.strategy}</strong>{plan.combined_with ? ` + ${plan.combined_with}` : ''} <span class="cs-note">{plan.source}</span>
                                            <span class="cs-note">{plan.reason}</span>
                                            {#if plan.target}<span class="cs-note">target: {plan.target.likelihood} × {plan.target.impact} = {plan.target.level}{(plan.target.code_notes ?? []).length ? ` · ${plan.target.code_notes.join('; ')}` : ''}</span>{:else if plan.target_na}<span class="cs-note">target: not applicable to the avoided activity after verified cessation (HB p.20)</span>{/if}
                                            {#each plan.notes ?? [] as n (n)}<span class="cs-note">{n}</span>{/each}
                                            {#each plan.code_repairs ?? [] as n (n)}<span class="cs-note">code repair: {n}</span>{/each}
                                            {#if plan.avoid}<span class="cs-note">alternative's risk: {plan.avoid.alternative_risk} · enforcement: {plan.avoid.enforcement}</span>{/if}
                                            {#each plan.document_needs ?? [] as d (d.kind + d.title)}<span class="cs-note">document need: {d.kind} “{d.title}” (drafted at steps 34–36)</span>{/each}
                                        {:else if trPending().includes(r.key)}<span class="hb-warn">treatment pending</span> <span class="cs-note">no valid AI proposal after two attempts (needs review): set the treatment yourself, or start the proposals again</span>
                                        {:else}<span class="cs-note">no proposal yet</span>{/if}
                                        <ol class="un-list">{#each trActions(r.key) as a, i (i)}
                                            {@const asg = trActionAssigned(r.key, i)}
                                            <li>{#if ed?.actions}
                                                    <input type="text" maxlength="240" placeholder="Specific action (never a vague task)" value={a.action} disabled={hbBusy} aria-label="Action {i + 1} of {r.key}" oninput={(e) => trSetAction(r.key, i, 'action', (e.currentTarget as HTMLInputElement).value)} />
                                                    <select value={a.addresses} disabled={hbBusy} aria-label="What action {i + 1} of {r.key} addresses" onchange={(e) => trSetAction(r.key, i, 'addresses', (e.currentTarget as HTMLSelectElement).value)}>{#each r.addresses as x (x.key)}<option value={x.key}>{x.text}</option>{/each}</select>
                                                    <select value={a.role} disabled={hbBusy} aria-label="Role of action {i + 1} of {r.key}" onchange={(e) => trSetAction(r.key, i, 'role', (e.currentTarget as HTMLSelectElement).value)}><option value="">role…</option>{#each hbCase.raci?.stakeholders ?? [] as st (st.key)}<option value={st.key}>{st.role}</option>{/each}</select>
                                                    <input type="text" maxlength="200" placeholder="Closure evidence" value={a.closure_evidence} disabled={hbBusy} aria-label="Closure evidence of action {i + 1} of {r.key}" oninput={(e) => trSetAction(r.key, i, 'closure_evidence', (e.currentTarget as HTMLInputElement).value)} />
                                                {:else}
                                                    {a.id ? `${a.id} · ` : ''}{a.action} <span class="cs-note">addresses {a.addresses_text ?? a.addresses} · {a.role_text ?? stakeholder(a.role)}{a.duration_days ? ` · ${a.duration_days} days` : ''} · closure evidence: {a.closure_evidence}{a.success_criteria ? ` · success: ${a.success_criteria}` : ''}{a.resources ? ` · resources: ${a.resources}` : ''}{(a.depends_on ?? []).length ? ` · after action ${a.depends_on.map((d: number) => d + 1).join(', ')}` : ''}</span>
                                                {/if}
                                                <span class="cs-note">
                                                    <select value={asg.person} disabled={hbBusy} aria-label="Person responsible for action {i + 1} of {r.key}" onchange={(e) => trSetAssign(r.key, i, 'person', (e.currentTarget as HTMLSelectElement).value)}><option value="">person…</option>{#each hbCase.raci?.stakeholders ?? [] as st (st.key)}<option value={st.key}>{st.person}</option>{/each}</select>
                                                    <input type="date" value={asg.due} disabled={hbBusy} aria-label="Deadline of action {i + 1} of {r.key}" oninput={(e) => trSetAssign(r.key, i, 'due', (e.currentTarget as HTMLInputElement).value)} /><span class="hb-iso" aria-hidden="true">{isoDay(asg.due) || 'YYYY-MM-DD'}</span>
                                                </span></li>
                                        {/each}</ol>
                                        {#if !ed}<button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} aria-label="Set the treatment of {r.key} yourself" onclick={() => trEdit(r.key, {})}>Set the treatment yourself</button>
                                        {:else}<div class="hb-actions">
                                            <select value={ed.strategy} disabled={hbBusy} aria-label="Strategy of {r.key}" onchange={(e) => trEdit(r.key, { strategy: (e.currentTarget as HTMLSelectElement).value })}><option value="">strategy…</option>{#each ov.strategies as st (st.key)}<option value={st.key} disabled={st.key === 'accept' && (Boolean(r.provisional) || r.rule.accepted_by === 'not_acceptable')}>{st.key}: {st.meaning}</option>{/each}</select>
                                            <select value={ed.target?.likelihood ?? ''} disabled={hbBusy} aria-label="Target likelihood of {r.key}" onchange={(e) => trEdit(r.key, { target: { ...(ed.target ?? {}), likelihood: (e.currentTarget as HTMLSelectElement).value } })}><option value="">target likelihood…</option>{#each hbCase.ratings.matrix.likelihood as l (l)}<option value={l}>{l}</option>{/each}</select>
                                            <select value={ed.target?.impact ?? ''} disabled={hbBusy} aria-label="Target impact of {r.key}" onchange={(e) => trEdit(r.key, { target: { ...(ed.target ?? {}), impact: (e.currentTarget as HTMLSelectElement).value } })}><option value="">target impact…</option>{#each hbCase.ratings.matrix.impact as l (l)}<option value={l}>{l}</option>{/each}</select>
                                            <input type="text" maxlength="500" placeholder="Reason (20 characters or more)" value={ed.reason ?? ''} disabled={hbBusy} aria-label="Reason for the treatment of {r.key}" oninput={(e) => trEdit(r.key, { reason: (e.currentTarget as HTMLInputElement).value })} />
                                            <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => trAddAction(r.key, r)}>Add an action</button>
                                            <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => trEdit(r.key, null)}>Cancel</button>
                                        </div>{/if}</td>
                                    <td>{#each TR_BASIS as [f, label] (f)}<input type="text" maxlength="300" placeholder={label} value={trBasis[r.key]?.[f] ?? conf?.basis?.[f] ?? ''} disabled={hbBusy} aria-label="{label} of {r.key}" oninput={(e) => { trBasis = { ...trBasis, [r.key]: { ...(trBasis[r.key] ?? {}), [f]: (e.currentTarget as HTMLInputElement).value } }; }} />{/each}
                                        <span class="cs-note">mandatory requirements: {r.requirements.length ? r.requirements.join(', ') : 'none linked'}</span></td>
                                    <td>{stakeholder(r.owner.key)}{#if conf}<span class="cs-note">{conf.owner_state}</span>{/if}
                                        {#if r.rating_validated}
                                            {#if !ow}<button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => trOwnerSet(r.key, {})}>Record the owner's validation</button>
                                            {:else}<div class="hb-actions">
                                                <input type="text" maxlength="120" placeholder="Owner's name" value={ow.owner} disabled={hbBusy} aria-label="Owner of the treatment of {r.key}" oninput={(e) => trOwnerSet(r.key, { owner: (e.currentTarget as HTMLInputElement).value })} />
                                                <select value={ow.method} disabled={hbBusy} aria-label="How the owner validated the treatment of {r.key}" onchange={(e) => trOwnerSet(r.key, { method: (e.currentTarget as HTMLSelectElement).value })}><option value="">how…</option><option value="meeting">meeting</option><option value="email">email</option><option value="other">other</option></select>
                                                <input type="date" value={ow.on} disabled={hbBusy} aria-label="Date the owner validated the treatment of {r.key}" oninput={(e) => trOwnerSet(r.key, { on: (e.currentTarget as HTMLInputElement).value })} />
                                                <button type="button" class="hb-btn hb-btn-secondary" disabled={hbBusy} onclick={() => trOwnerSet(r.key, null)}>Cancel</button>
                                            </div>{/if}
                                        {/if}</td></tr>
                            {/each}</tbody>
                        </table>
                        <div class="hb-actions">
                            <button type="button" class="hb-btn" disabled={Boolean(whyConfirmTreatment())} title={whyConfirmTreatment()} onclick={confirmTreatment}>Confirm the treatment plan (step 18)</button>
                            {#if whyConfirmTreatment()}<span class="hb-why">{whyConfirmTreatment()}</span>{/if}
                            {#if trPending().length}<span class="hb-warn" role="note">treatment pending</span> <span class="cs-note">{trPending().join(', ')}: no valid AI proposal (needs review). Confirming keeps them listed as "treatment pending" with no plan, no RTP and no target; set the treatment yourself to include them.</span>{/if}
                        </div>
                        {#if hbCase.treatment}
                            {@const tp = hbCase.treatment}
                            <p class="cs-note">Confirmed by {tp.confirmed_by_email} on {personDate(tp.confirmed_at)} · methodology {tp.methodology.ref_id} v{tp.methodology.version} · ratings v{tp.ratings_version} · {tp.rows.length} treatment plans{(tp.pending ?? []).length ? ` · ${tp.pending.length} treatment pending` : ''} · findings: 0 · nothing written to the platform · {tp.note}</p>
                            {#if (tp.pending ?? []).length}<p role="note"><span class="hb-warn">treatment pending</span> <span class="cs-note">{tp.pending.map((r: Record<string, any>) => r.key).join(', ')}: {tp.pending[0].status}. No plan, no RTP and no target for them; their current rating is in the current matrix.</span></p>{/if}
                            <table class="ss-files" aria-label="Risk treatment plans">
                                <thead><tr><th>RTP</th><th>Related risk</th><th>Current / target</th><th>Strategy</th><th>Risk owner</th><th>Coordinator</th><th>Status</th><th>Actions</th></tr></thead>
                                <tbody>{#each tp.rows as r (r.key)}<tr><td>{r.rtp}</td><td>{r.key} {r.name}</td>
                                    <td>{r.current.level} / {r.target ? r.target.level : 'not applicable (avoided activity)'}</td>
                                    <td>{r.strategy}{r.combined_with ? ` + ${r.combined_with}` : ''}{#if r.acceptance_needed}<span class="cs-note">{r.acceptance_needed}</span>{/if}</td>
                                    <td>{r.risk_owner.person ?? stakeholder(r.risk_owner.key)}<span class="cs-note">{r.owner_state}</span></td>
                                    <td>{r.coordinator.person}</td><td>{r.status}</td><td>{r.action_ids.join(', ')}</td></tr>{/each}
                                    {#each tp.pending ?? [] as r (r.key)}<tr><td>—</td><td>{r.key} {r.name}</td><td>{r.current.level} / —</td><td colspan="5"><span class="hb-warn">treatment pending</span> <span class="cs-note">{r.status}</span></td></tr>{/each}</tbody>
                            </table>
                            {#if tp.actions.length}
                                <table class="ss-files" aria-label="Treatment actions">
                                    <thead><tr><th>ID</th><th>Action</th><th>Risks</th><th>Responsible</th><th>Deadline</th><th>Closure evidence</th><th>Success criteria · resources · after</th></tr></thead>
                                    <tbody>{#each tp.actions as a (a.id)}<tr><td>{a.id}</td><td>{a.action}<span class="cs-note">addresses {a.addresses_text}</span></td><td>{a.risks.join(', ')}</td>
                                        <td>{a.person_name ?? '—'}<span class="cs-note">{a.role_text}</span></td><td>{a.due ?? '—'}{#each a.flags ?? [] as f (f)}<span class="hb-warn">{f}</span>{/each}</td>
                                        <td>{a.closure_evidence}</td><td><span class="cs-note">{a.success_criteria || '—'} · {a.resources || '—'}{(a.depends_on_ids ?? []).length ? ` · after ${a.depends_on_ids.join(', ')}` : ''}</span></td></tr>{/each}</tbody>
                                </table>
                            {/if}
                            {#if tp.document_needs.length}
                                <table class="ss-files" aria-label="Document needs">
                                    <thead><tr><th>Document need</th><th>Risks</th><th>When</th></tr></thead>
                                    <tbody>{#each tp.document_needs as d (d.kind + d.title)}<tr><td>{d.kind}: {d.title}<span class="cs-note">{d.reason}</span></td><td>{d.risks.join(', ')}</td><td>{d.when}</td></tr>{/each}</tbody>
                                </table>
                            {/if}
                            {#each [['Current residual', tp.current_matrix, 'provisional'], ['Target', tp.target_matrix, 'final']] as [title, cells, flag] (title)}
                                <table class="ss-files" aria-label="{title} risk matrix (step 18)">
                                    <thead><tr><th>{title}: likelihood ↓ / impact →</th>{#each tp.matrix.impact as im (im)}<th>{im}</th>{/each}</tr></thead>
                                    <tbody>{#each [...tp.matrix.likelihood.keys()].reverse() as p (p)}<tr><td>{tp.matrix.likelihood[p]}</td>{#each tp.matrix.grid[p] as level, k (k)}<td><span class="cs-note">{level}</span>{(cells as any)[p][k].map((x: Record<string, any>) => flag === 'final' ? `${x.key}${x.final ? '' : ' (proposal)'}` : `${x.key}${x.provisional ? ' (provisional)' : ''}`).join(', ')}</td>{/each}</tr>{/each}</tbody>
                                </table>
                            {/each}
                            {#if tp.requests.length}
                                <table class="ss-files">
                                    <thead><tr><th>Key</th><th>Risk owner validation request (step 18)</th><th>Owner</th></tr></thead>
                                    <tbody>{#each tp.requests as q (q.key)}<tr><td>{q.key}</td><td>{q.text}</td><td>{stakeholder(q.owner)}</td></tr>{/each}</tbody>
                                </table>
                            {/if}
                            {#each tp.rows.filter((r: Record<string, any>) => r.strategy === 'accept') as r (r.key)}
                                {@const f = acFields[r.key] ?? {}}
                                <div class="hb-mandate" aria-label="Acceptance request for {r.key}">
                                    <p><strong>Acceptance of {r.key}</strong> · {r.acceptance_needed}{#if r.urgent} · <span class="hb-warn">urgently addressed</span>{/if} · {ACCEPT_HINT}</p>
                                    {#if r.provisional}<p class="hb-why">No acceptance while the current rating is provisional (Q3): {r.provisional}</p>
                                    {:else if !r.final}<p class="hb-why">The risk owner has not validated the rating (step 17): no acceptance yet (Q7).</p>
                                    {:else}
                                        {#each [['justification', 'Reasons for accepting'], ['remaining_risk', 'Remaining risk'], ['conditions', 'Conditions'], ['monitoring', 'Monitoring']] as [name, label] (name)}
                                            <label class="hb-field">{label}<input type="text" maxlength="500" value={f[name] ?? ''} disabled={hbBusy} oninput={(e) => { acFields = { ...acFields, [r.key]: { ...(acFields[r.key] ?? {}), [name]: (e.currentTarget as HTMLInputElement).value } }; }} /></label>
                                        {/each}
                                        <label class="hb-field">Review / expiry date<input type="date" value={f.review_date ?? ''} disabled={hbBusy} oninput={(e) => { acFields = { ...acFields, [r.key]: { ...(acFields[r.key] ?? {}), review_date: (e.currentTarget as HTMLInputElement).value } }; }} /><span class="hb-iso" aria-hidden="true">{isoDay(f.review_date) || 'YYYY-MM-DD'}</span></label>
                                        <div class="hb-actions">
                                            <button type="button" class="hb-btn" disabled={Boolean(whyRequestAcceptance(r.key))} title={whyRequestAcceptance(r.key)} onclick={() => requestAcceptance(r.key)}>Send the acceptance request</button>
                                            {#if whyRequestAcceptance(r.key)}<span class="hb-why">{whyRequestAcceptance(r.key)}</span>{/if}
                                        </div>
                                    {/if}
                                </div>
                            {/each}
                        {/if}
                        {#if (hbCase.acceptances ?? []).length}
                            <table class="ss-files" aria-label="Risk acceptance requests">
                                <thead><tr><th>Request</th><th>Risk</th><th>Approver</th><th>Status</th><th>In force</th></tr></thead>
                                <tbody>{#each hbCase.acceptances as a (a.flow_id)}<tr><td>{a.ref_id}</td><td>{a.risk} · {a.rating.level}{#if a.urgent} <span class="hb-warn">urgently addressed</span>{/if}</td><td>{a.approver}</td><td><span class="status-pill">{a.status}</span></td><td>{a.state.in_force ? 'yes' : 'no'}<span class="cs-note">{a.state.reason}</span></td></tr>{/each}</tbody>
                            </table>
                        {/if}
                    {/if}
                </div>
            {/if}
            {#if ssDomainId && unFrameworkId}
                <div class="ds-part" aria-label="Checks and discovered issues">
                    <h3>Checks &amp; discovered issues <span class="status-pill">Preview</span> <span class="footnote">drafts only · not saved · these checks move to their handbook steps later</span></h3>
                    <p class="cs-note">The AI chooses which check fits a file and a requirement; the code runs every check exactly and returns the exact rows. Thresholds are the confirmed assessment criteria above; every date-based check uses the scope's reference date{hbCase?.reference_date ? ` (${hbCase.reference_date})` : ''}, never today's date. A person decides: nothing here is a compliance decision.</p>
                    <div class="hb-actions">
                        <button type="button" class="hb-btn" disabled={Boolean(whyDiscover())} title={whyDiscover()} onclick={() => void runDiscovery()}>
                            {dsBusy ? 'Running checks…' : 'Discover issues from the data (AI chooses, code checks)'}
                        </button>
                        {#if dsPlans.length}<button type="button" class="hb-btn hb-btn-secondary" disabled={Boolean(whyDiscover())} title={whyDiscover()} onclick={() => void rerunWithAssumptions()}>Run the stored checks again (no AI)</button>{/if}
                        {#if whyDiscover()}<span class="hb-why">{whyDiscover()}</span>{/if}
                    </div>
                    {#if dsTotal && (dsBusy || dsStep)}<progress class="sico-progress" max={dsTotal} value={dsStep} aria-label="Discovery progress">{dsStep} of {dsTotal}</progress>{/if}
                    {#if dsProgress}<p class="footnote" role="status">{dsProgress}</p>{/if}
                    {#if dsError}<p class="message error" role="alert">{dsError}</p>{/if}
                    {#if dsResult}
                        <ul class="pa-result-counts ss-counts">
                            <li class="pa-count pa-tbc"><strong>{dsResult.counts.checks}</strong><span>Checks run</span></li>
                            <li class="pa-count pa-tbc"><strong>{dsResult.counts.findings ?? dsResult.counts.failed}</strong><span>Potential findings</span></li>
                            <li class="pa-count pa-tbc"><strong>{dsResult.counts.clarifications ?? 0}</strong><span>Need clarification</span></li>
                            <li class="pa-count pa-tbc"><strong>{dsResult.counts.evidence_supports ?? 0}</strong><span>Evidence supports</span></li>
                            <li class="pa-count pa-tbc"><strong>{dsResult.counts.requirements_not_assessed}</strong><span>Not assessed</span></li>
                        </ul>
                        <table class="ss-files ds-table">
                            <thead><tr><th>Requirement</th><th>Check</th><th>Files</th><th>Assumption</th><th>Result</th><th>Counts</th></tr></thead>
                            <tbody>
                                {#each dsResult.checks as c (c.plan.id)}
                                    <tr>
                                        <td><strong>{c.plan.requirement_ref}</strong> {c.plan.requirement_name}</td>
                                        <td>{c.plan.check_type}{#if c.plan.fail_when}<span class="cs-note ds-when">{c.plan.fail_when}</span>{/if}{#if c.plan.reason}<span class="cs-note">{c.plan.reason}</span>{/if}</td>
                                        <td>{checkFiles(c)}</td>
                                        <td>{checkAssumption(c)}</td>
                                        <td class={c.result.outcome === 'fail' ? 'ds-fail' : c.result.outcome === 'pass' ? 'ds-pass' : ''}>{c.result.outcome}</td>
                                        <td class="cs-note">{countsText(c.result.counts)}</td>
                                    </tr>
                                {/each}
                            </tbody>
                        </table>
                        <div class="un-drafts" aria-label="Finding and observation drafts">
                            {#each dsResult.drafts as d, i (i)}
                                <article class="sico-case-draft">
                                    {#if d.kind === 'potential_finding'}
                                        <h4>Potential finding: {d.headline} <span class="footnote">draft · status {d.finding_status} · not saved{d.merged_checks > 1 ? ` · ${d.merged_checks} checks merged` : ''}</span></h4>
                                        <dl class="cs-rating">
                                            <dt>Primary requirement</dt><dd><strong>{d.requirement.ref_id}</strong> {d.requirement.name}</dd>
                                            {#if d.related_requirements?.length}<dt>Related requirements</dt><dd>{d.related_requirements.map((r: Record<string, any>) => `${r.ref_id} ${r.name}`).join(' · ')}</dd>{/if}
                                            <dt>Criterion</dt><dd>{#each (d.criteria ?? [d.criterion]) as cr, k (k)}<span class="ds-line">{cr.text}</span>{/each}</dd>
                                            <dt>Condition</dt><dd>{#each (d.conditions ?? [d.condition]) as cond, k (k)}<span class="ds-line">{cond}</span>{/each}</dd>
                                            <dt>Potential impact</dt><dd>{d.potential_impact}</dd>
                                            <dt>Evidence</dt>
                                            <dd>{d.evidence.files.join(' + ')} · {d.evidence.total} source unit{d.evidence.total === 1 ? '' : 's'}{d.evidence.total > d.evidence.units.length ? ` (first ${d.evidence.units.length} shown)` : ''}
                                                <ul class="un-list">
                                                    {#each d.evidence.units as u, j (j)}
                                                        {@const key = `${i}:${j}`}
                                                        <li>
                                                            <button type="button" class="ds-locator" aria-expanded={dsOpenUnit === key} onclick={() => { dsOpenUnit = dsOpenUnit === key ? '' : key; }}>{u.file_id} · {u.file} · {locatorText(u.locator)}</button>
                                                            {#if dsOpenUnit === key}
                                                                <span class="cs-note">{u.text}</span>
                                                                <button type="button" class="ds-locator" onclick={() => previewScopeFile(String(u.evidence_id))}>Open the file preview</button>
                                                            {/if}
                                                        </li>
                                                    {/each}
                                                </ul>
                                            </dd>
                                        </dl>
                                    {:else if d.kind === 'needs_clarification'}
                                        <h4>Needs clarification: {d.requirement.ref_id} {d.requirement.name} <span class="footnote">question for the reviewer · not a finding · not saved</span></h4>
                                        <p>{d.question}</p>
                                        {#if d.related_requirements?.length}<p class="cs-note"><strong>Related requirements:</strong> {d.related_requirements.map((r: Record<string, any>) => `${r.ref_id} ${r.name}`).join(' · ')}</p>{/if}
                                        <p class="cs-note">{d.evidence.files.join(' + ')} · {d.evidence.total} source unit{d.evidence.total === 1 ? '' : 's'}: {d.evidence.units.slice(0, 8).map((u: Record<string, any>) => locatorText(u.locator)).join(', ')}{d.evidence.total > 8 ? '…' : ''}</p>
                                    {:else}
                                        <h4>Evidence supports {d.requirement.ref_id} <span class="footnote">observation · not saved</span></h4>
                                        <p>{d.text}</p>
                                        {#if d.why}<p class="cs-note"><strong>Why this is evidence:</strong> {d.why}</p>{/if}
                                        {#if d.related_requirements?.length}<p class="cs-note"><strong>Related requirements:</strong> {d.related_requirements.map((r: Record<string, any>) => `${r.ref_id} ${r.name}`).join(' · ')}</p>{/if}
                                        <p class="cs-note">{d.criterion.text} · {d.evidence.files.join(' + ')}</p>
                                    {/if}
                                    <p class="cs-note">{d.note}</p>
                                </article>
                            {/each}
                        </div>
                        {#if dsResult.not_assessed?.refs?.length}
                            <details class="cs-skipped"><summary>Not assessed here ({dsResult.not_assessed.refs.length} requirements)</summary>
                                <p class="cs-note">{dsResult.not_assessed.note}</p>
                                <p class="cs-note">{dsResult.not_assessed.refs.join(', ')}</p>
                            </details>
                        {/if}
                    {/if}
                    {#if dsPlanned.some((p) => p.dropped?.length || p.error || p.skipped || p.plan_state)}
                        <details class="cs-skipped"><summary>Dropped plans and files without checks</summary>
                            <ul>
                                {#each dsPlanned as p (p.file)}
                                    {#if p.error || p.skipped || p.plan_state}<li>{p.file} {p.name}: {p.error ?? p.skipped ?? p.plan_state}</li>{/if}
                                    {#each p.dropped ?? [] as d, j (j)}<li>{p.file} {p.name}: {d.reason}{d.plan?.requirement_ref ? ` (${d.plan.requirement_ref})` : ''}</li>{/each}
                                {/each}
                            </ul>
                        </details>
                    {/if}
                </div>
            {/if}
            {/if}
        </section>
        {#if flowBEnabled}
        <section class="report" aria-label="Build a GRC case" id="start-grc-case">
            <div class="report-head">
                <h2>Build a GRC case</h2>
                <span class="status-pill">One workflow · Your existing SICO GRC library</span>
            </div>
            <p class="report-intro">Enter three details to generate structured GRC case drafts across SICO’s 16 activities, including proposed assets, risks, controls, policies, evidence requests, tasks and reports. Nothing is saved while drafts are generated; after review, accepted drafts can be saved to SICO from “Review &amp; save to SICO”. Drafts do not establish compliance.</p>
            <form class="workflow-form" onsubmit={(event) => { event.preventDefault(); void generateNewCaseDrafts(true); }}>
                <label>1. Organization
                    <input name="organization_name" bind:value={organization} disabled={draftedCaseBusy} required minlength="2" maxlength="150" placeholder="Organization name (new or existing)" />
                </label>
                <label>2. Framework
                    <div class="framework-picker">
                        <input name="framework_name" bind:value={frameworkSearch} disabled={draftedCaseBusy} required minlength="2" maxlength="150"
                            placeholder="Type a framework name, e.g. ISO 27001" autocomplete="off"
                            role="combobox" aria-autocomplete="list" aria-expanded={frameworkPickerOpen} aria-controls="framework-picker-list"
                            aria-activedescendant={frameworkPickerIndex >= 0 ? `framework-option-${frameworkPickerIndex}` : undefined}
                            onfocus={openFrameworkPicker} onclick={openFrameworkPicker}
                            oninput={() => { frameworkPickerOpen = true; frameworkShowAll = false; frameworkPickerIndex = -1; frameworkNotLoaded = null; }}
                            onkeydown={frameworkPickerKey}
                            onblur={() => { frameworkPickerOpen = false; frameworkPickerIndex = -1; }} />
                        {#if frameworkPickerOpen && !draftedCaseBusy}
                            <!-- Clicks inside a <label> would re-activate the input and reopen the list. -->
                            <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
                            <div class="framework-picker-panel" onclick={(event) => event.preventDefault()}>
                                <p class="framework-picker-hint">Start typing the framework name, then select it from the list.</p>
                                {#if !frameworkShowAll && !frameworkSearch.trim()}
                                    <button type="button" class="framework-show-all"
                                        onmousedown={(event) => event.preventDefault()}
                                        onclick={() => { frameworkShowAll = true; frameworkPickerIndex = -1; }}>Show all frameworks</button>
                                {/if}
                                <div id="framework-picker-list" role="listbox" aria-label="Frameworks in your SICO library">
                                    {#each frameworkMatchesShown as choice, i (choice.library_id || `loaded|${choice.name}|${choice.reference}`)}
                                        <div id={`framework-option-${i}`} class="framework-picker-option" class:active={i === frameworkPickerIndex}
                                            class:not-loaded={!choice.loaded}
                                            role="option" tabindex="-1" aria-selected={i === frameworkPickerIndex}
                                            onmousedown={(event) => { event.preventDefault(); pickFramework(choice); }}
                                            onclick={(event) => event.preventDefault()}
                                            onkeydown={(event) => { if (event.key === 'Enter') pickFramework(choice); }}>
                                            <span>{choice.name}</span>
                                            {#if !choice.loaded}
                                                <span class="framework-picker-tag">{choice.locale ? `${choice.locale.toUpperCase()} · ` : ''}Not loaded</span>
                                            {/if}
                                        </div>
                                    {/each}
                                </div>
                                {#if frameworkChoices.length && frameworkSearch.trim() && !frameworkMatchesShown.length}
                                    <p class="framework-picker-empty">No framework in your SICO library matches "{frameworkSearch.trim()}".</p>
                                {/if}
                            </div>
                        {/if}
                    </div>
                </label>
                {#if frameworkNotLoaded}
                    <p class="framework-not-loaded" role="status">
                        "{frameworkNotLoaded.name}" is in SICO's Libraries but is not loaded yet. Load it from Libraries first, then select it here.
                        <a href={`/stored-libraries/${frameworkNotLoaded.library_id}`} target="_blank" rel="noopener">Open it in Libraries</a>
                    </p>
                {/if}
                <label>3. GRC case objective
                    <textarea name="problem" bind:value={instruction} disabled={draftedCaseBusy} required minlength="20" maxlength="4000" rows="4" placeholder="Create a complete new GRC case with proposed assets, controls, risks, policy drafts, evidence requests, remediation and reports."></textarea>
                </label>
                {#if qualityDrafts.length === 0}
                    {#if !draftedCaseBusy && qualityIssues.length && draftedCaseScope === qualityScopeKey()}
                        <button type="button" onclick={() => void generateNewCaseDrafts(false)}>Resume failed draft with a different focus</button>
                    {:else}
                        <button type="submit" disabled={draftedCaseBusy || instruction.trim().length < 20 || !organization.trim() || !frameworkSearch.trim()}>
                            {draftedCaseBusy ? 'Generating GRC case drafts…' : 'Build GRC case with AI'}
                        </button>
                    {/if}
                {/if}
                {#if (draftedCaseBusy || qualityDrafts.length > 0 || authorizedFrameworkSource) && authorizedFrameworkSource?.framework_id}
                    <div class="pre-assessment" aria-label="SICO AI Pre-Assessment">
                        <button type="button" disabled={draftedCaseBusy || preAssessBusy} onclick={() => void runPreAssessment()}>
                            {preAssessBusy ? 'Running AI Pre-Assessment…' : 'Run AI Pre-Assessment'}
                        </button>
                        {#if preAssessBusy}
                            <div class="framework-meter"><div class="framework-meter-fill" style={`width: ${preAssessSteps ? Math.round(preAssessStep / preAssessSteps * 100) : 0}%`}></div></div>
                            <p class="footnote">Step {Math.min(preAssessStep + 1, preAssessSteps)} of {preAssessSteps} · Nothing is saved until the last step.</p>
                        {/if}
                        {#if preAssessResult}
                            <section class="pa-result" role="status" aria-label="Pre-assessment result">
                                <div class="pa-result-head">
                                    <div>
                                        <span class="pa-result-label">Pre-assessment saved</span>
                                        <strong class="pa-result-id">{preAssessResult.ref_id}</strong>
                                        <span class="pa-result-version">v{preAssessResult.version}</span>
                                    </div>
                                    <a class="pa-result-open" href={`/compliance-assessments/${preAssessResult.audit_id}`}>Open the audit</a>
                                </div>
                                <ul class="pa-result-counts">
                                    <li class="pa-count pa-nc"><strong>{preAssessResult.summary.non_compliant}</strong><span>Non-compliant</span></li>
                                    <li class="pa-count pa-partial"><strong>{preAssessResult.summary.partially_compliant}</strong><span>Partially compliant</span></li>
                                    <li class="pa-count pa-tbc"><strong>{preAssessResult.summary.to_be_confirmed + preAssessResult.summary.potential_gap}</strong><span>To be confirmed</span></li>
                                    <li class="pa-count pa-na"><strong>{preAssessResult.summary.not_applicable}</strong><span>Not applicable</span></li>
                                </ul>
                                <p class="pa-result-note">Preliminary results from the objective only. Every result is in review; "Not applicable" marks requirements the objective does not cover — confirm or change them in the audit.</p>
                            </section>
                        {/if}
                        {#if preAssessError}<p class="message error" role="alert">{preAssessError}</p>{/if}
                    </div>
                {/if}
                <label class="checkpoint-upload">Restore an earlier draft session from a JSON checkpoint
                    <input type="file" accept=".json,application/json" disabled={draftedCaseBusy} onchange={(event) => { void importQualityCheckpoint(event); }} />
                </label>
            </form>
            {#if draftedCaseError}<p class="message error" role="alert">{draftedCaseError}</p>{/if}
            {#if draftedCaseNotice}<p class="message" role="status">{draftedCaseNotice}</p>{/if}
            {#if !draftedCaseBusy && qualityDrafts.length > 0 && authorizedFrameworkSource?.framework_id}
                <section class="pa-result cs-panel" aria-label="Review and save to SICO">
                    <div class="pa-result-head">
                        <div>
                            <span class="pa-result-label">Review &amp; save to SICO</span>
                            <strong class="pa-result-id">{qualityDrafts.length} accepted drafts</strong>
                        </div>
                        {#if !saveScope}
                            <button type="button" class="pa-result-open" disabled={saveBusy} onclick={openCaseSave}>
                                {saveBusy ? 'Loading…' : 'Review drafts for saving'}
                            </button>
                        {/if}
                    </div>
                    {#if saveScope}
                        {#if (saveScope.domains ?? []).length === 0}
                            <p class="cs-off" role="status">No organization (domain) is available to save into. Run the AI Pre-Assessment or create the domain first.</p>
                        {:else}
                            <div class="cs-scope">
                                <label>Organization (domain)
                                    <select bind:value={saveDomainId} disabled={saveBusy} onchange={() => changeCaseSaveScope(true)}>
                                        {#each saveScope.domains as domain (domain.id)}<option value={domain.id}>{domain.name}</option>{/each}
                                    </select>
                                </label>
                                <label>Risk assessment
                                    <select bind:value={saveRiskAssessmentId} disabled={saveBusy} onchange={() => changeCaseSaveScope(false)}>
                                        <option value="">None (risks are not saved)</option>
                                        {#each saveDomain()?.risk_assessments ?? [] as ra (ra.id)}
                                            <option value={ra.id}>{ra.name} · {ra.matrix ?? 'no matrix'}{ra.rates_proposals ? ' · rates proposals' : ''}</option>
                                        {/each}
                                    </select>
                                </label>
                                <label>Audit (optional)
                                    <select bind:value={saveAuditId} disabled={saveBusy} onchange={() => changeCaseSaveScope(false)}>
                                        <option value="">None</option>
                                        {#each saveDomain()?.audits ?? [] as audit (audit.id)}<option value={audit.id}>{audit.name}</option>{/each}
                                    </select>
                                </label>
                            </div>
                        {/if}
                        {#if saveScope.commits_disabled_message}
                            <p class="cs-off" role="status">{saveScope.commits_disabled_message}</p>
                        {/if}
                    {/if}
                    {#if savePlan}
                        <div class="cs-stages">
                            {#each savePlan.stages as stage (stage.stage)}
                                <div class={`cs-stage cs-${stage.state}`}>
                                    <div class="cs-stage-head">
                                        <strong>{stage.label}</strong>
                                        <span class="cs-state">{stage.state === 'saved' ? 'Saved' : stage.state === 'pending' ? (stage.saved_count ? `${stage.unsaved_count} new — not saved yet` : 'Not saved yet') : 'Nothing to save'}</span>
                                        <span class="cs-count">{stage.will_save.length} to save · {stage.skipped.length} skipped</span>
                                    </div>
                                    {#if stage.will_save.length}
                                        <ul class="cs-items">
                                            {#each stage.will_save as item (item.draft_reference)}
                                                <li>
                                                    <span class="cs-ref">{item.draft_reference}</span>
                                                    <span class="cs-title">{item.title}</span>
                                                    {#if item.saved && item.native}<a class="cs-link" href={item.native.url}>Open {item.native.kind}</a>{/if}
                                                    {#if !item.saved && stage.saved_count}<span class="cs-new">Not saved yet</span>{/if}
                                                    {#if item.note}<span class="cs-note">{item.note}</span>{/if}
                                                    {#if item.rating}
                                                        <dl class="cs-rating">
                                                            <dt>Likelihood</dt><dd>{proposedText(item.rating.likelihood)}</dd>
                                                            <dt>Impact</dt><dd>{proposedText(item.rating.impact)}</dd>
                                                            <dt>Inherent</dt><dd>{proposedText(item.rating.inherent_level)}</dd>
                                                            <dt>Current</dt><dd>Not rated – needs evidence</dd>
                                                            <dt>Treatment</dt><dd>{proposedText(item.rating.treatment)}</dd>
                                                            <dt>Target</dt><dd>{item.rating.target_level ? `Proposed: ${item.rating.target_likelihood} / ${item.rating.target_impact} (${item.rating.target_level})` : 'Not rated'}</dd>
                                                        </dl>
                                                        {#if item.rating.note}<span class="cs-note">{item.rating.note}</span>{/if}
                                                    {/if}
                                                </li>
                                            {/each}
                                        </ul>
                                    {/if}
                                    {#if stage.skipped.length}
                                        <details class="cs-skipped"><summary>Skipped ({stage.skipped.length})</summary>
                                            <ul>{#each stage.skipped as item (item.draft_reference)}<li><span class="cs-ref">{item.draft_reference}</span> {item.title !== item.draft_reference ? item.title : ''} — {item.reason_text}</li>{/each}</ul>
                                        </details>
                                    {/if}
                                </div>
                            {/each}
                            {#if (savePlan.out_of_scope ?? []).length}
                                <details class="cs-skipped"><summary>Not saved by this panel ({savePlan.out_of_scope.length})</summary>
                                    <ul>{#each savePlan.out_of_scope as item (item.draft_reference)}<li><span class="cs-ref">{item.draft_reference}</span> {item.title} — {item.reason_text}</li>{/each}</ul>
                                </details>
                            {/if}
                        </div>
                        {#if savePreview}
                            <div class="cs-preview" role="status">
                                <strong>Preview: {stageLabel(savePreview.stage)}</strong>
                                <span class="cs-digest">Digest {String(savePreview.prepared_digest ?? '').slice(0, 12)}…</span>
                                {#each savePreview.reviewer_notes ?? [] as note}<p class="cs-warn">{note}</p>{/each}
                                {#each savePreview.blocking_errors ?? [] as issue}<p class="message error">{issue.detail || issue.code}</p>{/each}
                                {#if (savePreview.warnings ?? []).length}
                                    <details><summary>Warnings ({savePreview.warnings.length})</summary>
                                        <ul>{#each savePreview.warnings as issue}<li>{issue.detail || issue.code}</li>{/each}</ul>
                                    </details>
                                {/if}
                                {#if savePreview.can_save}
                                    <label class="cs-confirm"><input type="checkbox" bind:checked={saveConfirmed} disabled={saveBusy} /> I reviewed exactly this preview.</label>
                                {:else if savePreview.save_disabled_message}
                                    <p class="cs-off">{savePreview.save_disabled_message}</p>
                                {/if}
                                <button type="button" class="pa-result-open" disabled={saveBusy || !savePreview.can_save || !saveConfirmed} onclick={approveAndSaveStage}>
                                    {saveBusy ? 'Saving…' : `Approve & save ${stageLabel(savePreview.stage)}`}
                                </button>
                            </div>
                        {:else if savePlan.next_stage}
                            <button type="button" class="pa-result-open cs-action" disabled={saveBusy} onclick={previewCaseSaveStage}>
                                {saveBusy ? 'Preparing…' : `Preview ${savePlan.stages.find((s: Record<string, any>) => s.stage === savePlan?.next_stage)?.saved_count ? 'new ' : ''}${stageLabel(savePlan.next_stage)}${savePlan.stages.find((s: Record<string, any>) => s.stage === savePlan?.next_stage)?.saved_count ? ' drafts' : ''}`}
                            </button>
                        {:else}
                            <p class="pa-result-note">Every stage with drafts to save is saved.</p>
                        {/if}
                        <p class="pa-result-note">Saved records stay proposals: controls to do, evidence requested, findings identified, risks with proposed ratings only. Nothing is verified by evidence.</p>
                    {/if}
                    {#if saveNotice}<p class="message" role="status">{saveNotice}</p>{/if}
                    {#if saveError}<p class="message error" role="alert">{saveError}</p>{/if}
                </section>
            {/if}
            {#if draftedCaseBusy || qualityDrafts.length > 0 || authorizedFrameworkSource}
                <div class="framework-coverage" aria-label="New SICO GRC case draft results">
                    <div class="framework-coverage-title">
                        <h3>Generated GRC case drafts — {qualityDrafts.filter(r => r.provenance === 'qwen_quality_single_authenticated_v7').length} new AI-generated drafts</h3>
                        <span class="footnote">Saved only after your review · No compliance verdict</span>
                    </div>
                    <p class="source-note">{frameworkSourceSummary || 'Framework catalog not loaded yet.'}</p>
                    <p class="footnote">Framework, assessment charter and business scope are inputs to confirm, not model-generated assessment results.</p>
                    {#if casePlan}
                        <div class="case-plan" aria-label="Draft plan from the objective">
                            <p class="footnote">Draft plan from the objective: {casePlan.total} drafts. Every asset below is quoted from the objective; the code counts, not the model.</p>
                            {#if casePlan.assets.length}
                                <ul class="case-plan-assets">
                                    {#each casePlan.assets as asset}<li>{asset.name} — “{asset.quote}”</li>{/each}
                                </ul>
                            {:else}
                                <p class="footnote">No asset is named in the objective.</p>
                            {/if}
                            <ul class="case-plan-counts">
                                {#each generationOrder as n}
                                    <li>{ACTIVITY_LABELS[n]}: {casePlan.counts[String(n)] ?? 0}{(casePlan.counts[String(n)] ?? 0) === 0 ? ' — nothing stated in the objective' : ''}</li>
                                {/each}
                            </ul>
                        </div>
                        <div class="framework-meter"><div class="framework-meter-fill" style={`width: ${casePlan.total ? Math.round(planDoneCount() / casePlan.total * 100) : 100}%`}></div></div>
                        <p class="footnote">Planned drafts done: {planDoneCount()}/{casePlan.total}. This does not indicate framework requirement coverage.</p>
                    {:else}
                        {#if casePlanNote}<p class="footnote" role="status">{casePlanNote}</p>{/if}
                        <div class="framework-meter"><div class="framework-meter-fill" style={`width: ${Math.round(generationOrder.filter(n => qualityDrafts.some(r => r.activity_number === n)).length / firstPassTarget * 100)}%`}></div></div>
                        <p class="footnote">First-pass areas with drafts: {generationOrder.filter(n => qualityDrafts.some(r => r.activity_number === n)).length}/{firstPassTarget}. This does not indicate framework requirement coverage.</p>
                    {/if}
                    <div class="framework-actions">
                        {#if draftedCaseBusy}
                            <span class="footnote">{casePlan ? `Draft ${Math.min(planDoneCount() + 1, casePlan.total)} of ${casePlan.total}` : `Generating activity ${currentGeneratingActivity} of 16`} · Reviewing each draft individually.</span>
                            <button type="button" onclick={() => { stopAfterPhase = true; }}>Pause after current request</button>
                        {:else}
                            {#if casePlan ? planDoneCount() < casePlan.total : generationOrder.some(n => !qualityDrafts.some(r => r.activity_number === n))}
                                <button type="button" onclick={() => void generateNewCaseDrafts(false)}>Resume automatic generation</button>
                            {/if}
                            <button type="button" onclick={() => void generateNewCaseDrafts(true)}>Start a new case</button>
                        {/if}
                        {#if qualityDrafts.length}
                            <button type="button" onclick={downloadQualityCheckpoint}>Download checkpoint</button>
                            {#if !casePlan && !draftedCaseBusy && generationOrder.every(n => qualityDrafts.filter(r => r.activity_number === n).length >= targetDraftsPerActivity) && targetDraftsPerActivity < 12}
                                <button type="button" onclick={() => { targetDraftsPerActivity += 1; saveLocalDraftCheckpoint(); void generateNewCaseDrafts(false); }}>Generate more across all activities</button>
                            {/if}
                        {/if}
                        {#if authorizedFrameworkSource?.complete_source_snapshot}
                            <button type="button" onclick={downloadAuthorizedRequirementSource}>Download framework requirements</button>
                        {/if}
                    </div>
                    {#if lastAttemptInfo}<p class="footnote" role="status">{lastAttemptInfo}</p>{/if}
                    {#if attemptHistory.length}
                        <details class="generation-timing">
                            <summary>Generation request history ({attemptHistory.length} most recent)</summary>
                            <ul>
                                {#each [...attemptHistory].reverse() as attempt}
                                    <li>Activity {attempt.activity}, draft {attempt.index}: {attempt.outcome === 'accepted' ? 'Accepted' : 'Rejected'} · {attempt.elapsed_seconds}s · {attempt.detail}</li>
                                {/each}
                            </ul>
                        </details>
                    {/if}
                    {#if localCheckpointInfo}<p class="footnote">{localCheckpointInfo}</p>{/if}
                    {#each qualityDrafts as item (item.draft.draft_reference)}
                        <article class="sico-case-draft">
                            <h4>{item.draft.title} <span class="footnote">{item.draft.draft_reference}</span></h4>
                            <p class="footnote">Activity {item.activity_number}: {item.activity_name} · SICO Module: {displayFieldLabel(item.target_existing_sico_model)} · {item.provenance === 'qwen_quality_single_authenticated_v7' ? 'AI-generated draft · Pending verification' : 'Imported draft · Review required'}</p>
                            <p>{item.draft.content}</p>
                            <dl>
                                {#each item.draft.proposed_attributes ?? [] as attr}
                                    <div><dt>{displayFieldLabel(attr.field)}</dt><dd>{attr.proposed_value}</dd></div>
                                {/each}
                            </dl>
                            <p><strong>Evidence to Request:</strong> {item.draft.evidence_request}</p>
                            <p><strong>Verification Question:</strong> {item.draft.verification_question}</p>
                            {#if item.draft.related_draft_references?.length}
                                <p><strong>Related Drafts:</strong> {item.draft.related_draft_references.join(', ')}</p>
                            {/if}
                            <p class="footnote">Hypothetical, unsaved. Not verified organization data or proof of compliance.</p>
                        </article>
                    {/each}
                </div>
            {/if}
            <p class="footnote">These are proposed drafts structured around existing SICO GRC models. They have not been verified against the organization or saved as business records.</p>
        </section>
        {/if}
        <footer>SICO AI · Handbook case: objective (Step 1) and mandate (Step 2) are saved in SICO · Organization records and files are read only under an accepted mandate · AI drafts are never approvals.</footer>
    </div>
</div>

<style>
    .workspace{min-height:100vh;background:radial-gradient(ellipse at 60% 0%,#123950 0,transparent 46%),#080f20;color:#e9f4ff;font-family:inherit}
    .shell{max-width:1060px;margin:auto;padding:34px 28px 65px}
    .topbar{display:flex;gap:12px;align-items:center}.logo{display:grid;place-items:center;width:42px;height:42px;border:1px solid #438c8c;border-radius:12px;background:#12404a;font-size:25px;color:#78e2ce}.topbar strong{display:block;font-size:17px;letter-spacing:.08em}.topbar small{font-size:10px;letter-spacing:.14em;color:#a2b7cb}.scope-pill,.status-pill{margin-left:auto;font-size:12px;color:#a3eadc;border:1px solid #37636a;border-radius:30px;padding:8px 12px}
    .hero{margin:65px auto 32px;max-width:760px;text-align:center}.eyebrow{font-size:11px;letter-spacing:.16em;color:#72d9c4;font-weight:800}.hero h1{font-size:clamp(32px,5vw,56px);letter-spacing:-.04em;line-height:1.13;margin:14px 0}.hero em{font-style:normal;color:#71e0cb}.hero>p:last-child{color:#adbed1;line-height:1.75}
    .prompt-form{background:#121f34;border:1px solid #355166;border-radius:18px;padding:16px;box-shadow:0 20px 60px #0005}.prompt-form textarea{width:100%;box-sizing:border-box;border:0;resize:vertical;background:transparent;color:#edf6ff;padding:14px;font:inherit;font-size:15px;line-height:1.7;min-height:145px;outline:none}.prompt-form textarea::placeholder{color:#8ea4bd}.context-row{border-top:1px solid #314359;padding:14px 12px 10px}.context-row label{display:block;color:#cde0eb;font-size:13px;font-weight:700;margin-bottom:8px}.context-row input{background:#0e192b;color:#f4f8ff;border:1px solid #426176;border-radius:9px;padding:11px 12px;width:100%;box-sizing:border-box;font:inherit;font-size:14px}.help{display:block;color:#90a9c2;font-size:12px;margin-top:7px}.prompt-footer{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:13px 10px 3px;color:#9db4c8;font-size:12px}.prompt-footer button{background:#73e2c9;border:0;border-radius:10px;color:#092a31;font:inherit;font-weight:750;font-size:14px;padding:13px 22px;cursor:pointer}.prompt-footer button:disabled{opacity:.5;cursor:not-allowed}
    .examples{margin-top:42px}.examples h2{font-size:15px;color:#aabdd0;font-weight:500}.example-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.example-grid button{cursor:pointer;color:#dbe9f6;text-align:left;background:#14243b;border:1px solid #354b65;border-radius:13px;padding:17px;font:inherit;font-size:13px;line-height:1.55}.example-grid button span{color:#7de4d0;margin-left:8px}.example-grid button:hover{border-color:#67c8b8}
    .message{margin-top:25px;padding:17px;border-radius:12px;border:1px solid #3d6572;color:#cfe6ed;background:#183643}.message.error{border-color:#975c58;background:#3a2226}.message p{margin-bottom:0}.report{margin-top:50px}.report-head{display:flex;justify-content:space-between;align-items:center;gap:18px}.report-head h2{font-size:29px;margin:8px 0}.report-intro{color:#b1c1d3;line-height:1.7;margin:18px 0}.status-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:23px 0}.status-item,.report-card{border:1px solid #33485f;background:#132137;border-radius:13px;padding:19px}.status-item span{display:block;font-size:12px;color:#9eb4c9;margin-bottom:9px}.status-item strong{font-size:15px}.finding-alert{border:1px solid #b58e44;background:#342c1b;color:#f3deaf;border-radius:13px;padding:19px 21px;margin:22px 0}.finding-alert h3{margin:0 0 10px;font-size:17px}.finding-alert p{font-size:14px;line-height:1.6}.finding-alert p:last-child{margin-bottom:0}.finding-alert code{overflow-wrap:anywhere;font-size:12px}
    .report-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.report-card{min-width:0;padding:22px}.report-card h3{font-size:18px;margin:0 0 15px;color:#e9f6f8}.report-card p,.report-card li{font-size:14px;line-height:1.7;color:#bfd1e4;overflow-wrap:anywhere}.report-card strong{color:#edf7ff}.records,.notes{padding-left:20px;margin:0}.records li,.notes li{margin-bottom:11px}.footnote{color:#91aabc!important;font-size:12px!important}.technical{margin-top:22px;border:1px solid #31495c;border-radius:12px;padding:15px;color:#a7bdd1}.technical summary{cursor:pointer}.technical p{font-size:12px}.technical pre{font-size:11px;max-height:340px;white-space:pre-wrap;overflow-wrap:anywhere;overflow:auto;background:#081221;padding:14px;border-radius:8px}footer{border-top:1px solid #304354;color:#839ab1;font-size:12px;margin-top:55px;padding-top:23px}.sr-only{position:absolute;width:1px;height:1px;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap}
    @media(max-width:800px){.shell{padding:23px 16px 50px}.scope-pill{display:none}.hero{margin:50px auto 25px}.example-grid,.report-grid,.status-grid{grid-template-columns:1fr}.report-head{flex-direction:column;align-items:flex-start}.prompt-footer{flex-direction:column;align-items:stretch}.prompt-footer button{width:100%}}
.workflow-form{margin-top:14px;padding:15px;border:1px solid #314b61;border-radius:12px;display:grid;gap:12px;background:#111e30}.workflow-form h3{margin:0;font-size:15px}.workflow-form label{display:grid;gap:6px;font-size:13px;color:#d2e6ef}.workflow-form input:not([type="checkbox"]),.workflow-form textarea,.workflow-form select{min-width:0;width:100%;box-sizing:border-box;padding:10px;background:#0e192b;color:#eef6ff;border:1px solid #46637a;border-radius:8px;font:inherit}.workflow-form button{justify-self:start;border:0;border-radius:9px;padding:11px 16px;font:inherit;font-weight:700;background:#73e2c9;color:#082630;cursor:pointer}.workflow-form button:disabled{opacity:.45;cursor:not-allowed}.workflow-form .confirmation{display:flex;align-items:center;gap:9px}.framework-coverage .confirmation{display:flex;align-items:center;gap:10px;padding:16px 0;font-size:13px}.framework-coverage button{border:0;border-radius:9px;background:#73e2c9;color:#082630;padding:12px 16px;font:inherit;font-weight:700;cursor:pointer;margin-top:10px}.framework-coverage button:disabled{opacity:.45;cursor:not-allowed}.framework-coverage textarea{width:100%;background:#0e192b;color:#eef6ff;border:1px solid #46637a;border-radius:8px;padding:11px;box-sizing:border-box;font:inherit}
    .framework-actions { display:flex; flex-wrap:wrap; gap:10px; align-items:center; margin:12px 0; }
    .framework-actions button { flex:0 1 auto; }
    .framework-coverage { margin:20px 0 16px; padding:16px; border:1px solid rgba(134,185,174,.25); border-radius:12px; }
    .framework-coverage-title { display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; margin-bottom:12px; }
    .pre-assessment { display:grid; gap:8px; }
    .pa-result { margin-top:6px; padding:18px; border:1px solid #355166; border-radius:13px; background:#132137; }
    .pa-result-head { display:flex; justify-content:space-between; align-items:center; gap:14px; flex-wrap:wrap; }
    .pa-result-label { display:block; font-size:12px; color:#9eb4c9; letter-spacing:.04em; margin-bottom:4px; }
    .pa-result-id { font-size:20px; color:#e9f6f8; letter-spacing:.02em; }
    .pa-result-version { margin-left:8px; font-size:12px; color:#9eb4c9; }
    .pa-result-open { background:#73e2c9; color:#082630; border-radius:9px; padding:11px 18px; font-weight:750; font-size:14px; text-decoration:none; }
    .pa-result-open:hover { background:#8cecd6; }
    .pa-result-counts { list-style:none; margin:16px 0 0; padding:0; display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:10px; }
    .pa-count { border-radius:10px; padding:12px; border:1px solid; display:grid; gap:4px; }
    .pa-count strong { font-size:22px; line-height:1; }
    .pa-count span { font-size:12px; }
    .pa-nc { border-color:#975c58; background:#3a2226; color:#f4b8b1; }
    .pa-partial { border-color:#b58e44; background:#342c1b; color:#f3deaf; }
    .pa-tbc { border-color:#4b78a8; background:#18283f; color:#b9d6f5; }
    .pa-na { border-color:#4d5b6a; background:#1b2330; color:#b8c3cf; }
    .pa-result-note { margin:12px 0 0; font-size:12px; line-height:1.6; color:#9eb4c9; }
    @media(max-width:800px){ .pa-result-counts { grid-template-columns:repeat(2,minmax(0,1fr)); } }
    .cs-panel { margin-top:14px; display:grid; gap:12px; }
    .cs-panel button.pa-result-open { border:0; cursor:pointer; }
    .cs-panel button.pa-result-open:disabled { opacity:.5; cursor:not-allowed; }
    .cs-action { justify-self:start; }
    .cs-scope { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:10px; }
    .cs-scope label { display:grid; gap:4px; font-size:12px; color:#9eb4c9; }
    .cs-off { margin:0; padding:10px 12px; border-radius:10px; border:1px solid #b58e44; background:#342c1b; color:#f3deaf; font-size:13px; }
    .cs-stages { display:grid; gap:10px; }
    .cs-stage { border:1px solid #355166; border-radius:10px; padding:12px; background:#0f1b2d; }
    .cs-saved { border-color:#3f8f7d; }
    .cs-stage-head { display:flex; gap:12px; align-items:baseline; flex-wrap:wrap; }
    .cs-state { font-size:12px; color:#9eb4c9; }
    .cs-saved .cs-state { color:#73e2c9; }
    .cs-count { font-size:12px; color:#9eb4c9; margin-left:auto; }
    .cs-items { list-style:none; margin:10px 0 0; padding:0; display:grid; gap:8px; }
    .cs-items li { display:flex; flex-wrap:wrap; gap:8px; align-items:baseline; font-size:13px; color:#dbe8f2; }
    .cs-ref { font-family:monospace; font-size:12px; color:#9eb4c9; }
    .cs-link { color:#73e2c9; font-size:12px; font-weight:700; }
    .ss-section { display:grid; gap:12px; }
    .ss-purpose { display:grid; gap:4px; font-size:12px; color:#9eb4c9; }
    .ss-purpose textarea, .cs-scope input { width:100%; box-sizing:border-box; padding:8px; background:#0e192b; color:#eef6ff; border:1px solid #46637a; border-radius:8px; font:inherit; }
    .un-drafts { display:grid; gap:10px; }
    .ds-part { margin-top:16px; display:grid; gap:10px; }
    .sico-progress { width:100%; height:8px; accent-color:#8fd3ff; }
    .ds-part h3 { margin:0; font-size:15px; }
    .ds-table td { vertical-align:top; }
    .ds-table .cs-note { display:block; }
    .ds-value { width:90px; padding:4px 6px; color:#ffffff; background:#0b1f30; border:1px solid #8fd3ff; border-radius:4px; font-weight:700; font-size:14px; }
    .ds-value:focus { outline:2px solid #8fd3ff; outline-offset:1px; }
    .ds-line { display:block; }
    .ds-when { color:#cfe6f5; font-style:italic; }
    .ds-fail { color:#ffb4a8; font-weight:600; }
    .ds-pass { color:#9fe0b8; font-weight:600; }
    .ds-locator { background:none; border:0; padding:0; color:#8fd3ff; text-decoration:underline; cursor:pointer; font:inherit; text-align:left; }
    .un-list { margin:6px 0; padding-left:18px; display:grid; gap:6px; font-size:13px; color:#dbe8f2; }
    .un-list .cs-note, .cs-rating .cs-note { display:block; }
    .ss-section h2 { margin:0; }
    .hb-inputs { display:grid; grid-template-columns:max-content minmax(0,1fr); gap:4px 12px; margin:0; }
    .ss-section .cs-scope > label { min-width:0; }
    .ss-section select, .ss-section input:not([type="checkbox"]):not([type="file"]), .ss-section textarea {
        width:100%; min-width:0; max-width:100%; box-sizing:border-box; padding:8px; background:#0e192b; color:#eef6ff;
        border:1px solid #46637a; border-radius:8px; font:inherit; color-scheme:dark; text-overflow:ellipsis; }
    .ss-section select:disabled, .ss-section input:disabled, .ss-section textarea:disabled { opacity:.6; }
    .hb-actions { display:flex; flex-wrap:wrap; align-items:center; gap:8px 12px; }
    .hb-btn { border:0; border-radius:9px; padding:11px 18px; font:inherit; font-weight:750; font-size:14px; background:#73e2c9; color:#082630; cursor:pointer; }
    .hb-btn:hover:not(:disabled) { background:#8cecd6; }
    .hb-btn-secondary { background:#172d42; color:#e6f3fd; border:1px solid #46637a; font-weight:650; }
    .hb-btn-secondary:hover:not(:disabled) { background:#1e3a55; }
    .hb-btn-danger { background:#3a2226; color:#f4b8b1; border:1px solid #975c58; font-weight:650; }
    .hb-btn-danger:hover:not(:disabled) { background:#4a2a2f; }
    .hb-btn:disabled { opacity:.45; cursor:not-allowed; }
    .hb-why { font-size:12px; color:#f3deaf; }
    .hb-iso { margin-left:6px; font-size:12px; color:#9eb4c9; font-variant-numeric:tabular-nums; white-space:nowrap; }
    .hb-warn { font-size:12px; color:#f3deaf; font-weight:650; }
    .hb-removed { border:1px solid #6b5a2a; border-radius:8px; padding:8px 12px; background:#1d1a10; font-size:12px; color:#d9c9a0; }
    .hb-removed summary { cursor:pointer; font-weight:650; }
    .hb-removed ul { margin:6px 0 0; padding-left:18px; }
    .hb-from-case { margin:0; font-size:13px; color:#b1c1d3; }
    .hb-inputs dt { font-weight:600; }
    .hb-inputs dd { margin:0; }
    .hb-approved, .hb-mandate { border:1px solid #d7dde8; border-radius:8px; padding:10px 12px; display:grid; gap:6px; }
    .hb-approved p, .hb-mandate p { margin:0; }
    .hb-events { margin:0; padding-left:18px; font-size:.85rem; }
    .hb-request { white-space:pre-wrap; font-size:.85rem; margin:0; }
    .hb-step { border:1px solid #2f4a61; border-radius:10px; padding:12px 14px; display:grid; gap:8px; margin:10px 0; }
    .hb-step h3 { margin:0; font-size:15px; }
    .hb-grid { display:grid; grid-template-columns:repeat(auto-fit, minmax(220px, 1fr)); gap:8px 12px; }
    .hb-field { display:grid; gap:4px; font-size:13px; text-transform:none; }
    .ss-counts { margin-top:4px; }
    .ss-files { width:100%; border-collapse:collapse; font-size:13px; color:#dbe8f2; }
    .ss-files th { text-align:left; font-size:12px; color:#9eb4c9; font-weight:600; padding:6px 8px; border-bottom:1px solid #355166; }
    .ss-files td { padding:8px; border-bottom:1px solid #1f3247; vertical-align:top; }
    .ss-files td strong { display:block; }
    .ss-read { color:#73e2c9; font-weight:700; font-size:12px; }
    .ss-preview-btn { border:0; border-radius:8px; padding:6px 12px; background:#73e2c9; color:#082630; font-weight:700; cursor:pointer; }
    .ss-preview-btn:disabled { opacity:.5; cursor:not-allowed; }
    .ss-units { margin:0; padding-left:20px; display:grid; gap:4px; font-size:12px; color:#dbe8f2; }
    .cs-new { font-size:11px; padding:2px 8px; border-radius:999px; border:1px solid #b58e44; color:#f3deaf; background:#342c1b; }
    .cs-note { flex-basis:100%; font-size:12px; color:#9eb4c9; }
    .cs-rating { flex-basis:100%; margin:4px 0 0; display:grid; grid-template-columns:repeat(6,auto minmax(0,1fr)); gap:4px 8px; font-size:12px; }
    .cs-rating dt { color:#9eb4c9; }
    .cs-rating dd { margin:0; color:#e9f6f8; }
    .cs-rating.cs-stack { grid-template-columns:fit-content(240px) minmax(0,1fr); gap:6px 16px; }
    .cs-rating.cs-stack dd { overflow-wrap:anywhere; }
    .hb-step td > .cs-note { display:block; }
    .cs-skipped { font-size:12px; color:#9eb4c9; margin-top:8px; }
    .cs-skipped ul { margin:6px 0 0; padding-left:18px; display:grid; gap:4px; }
    .cs-preview { display:grid; gap:8px; padding:12px; border:1px solid #4b78a8; border-radius:10px; background:#18283f; }
    .cs-digest { font-family:monospace; font-size:12px; color:#9eb4c9; }
    .cs-warn { margin:0; padding:8px 10px; border-radius:8px; border:1px solid #b58e44; background:#342c1b; color:#f3deaf; font-size:12px; }
    .cs-confirm { display:flex; gap:8px; align-items:center; font-size:13px; color:#dbe8f2; }
    @media(max-width:800px){ .cs-scope { grid-template-columns:1fr; } .cs-rating { grid-template-columns:auto minmax(0,1fr); } }
    .case-plan { margin: 8px 0; }
    .case-plan-assets, .case-plan-counts { margin: 4px 0 8px; padding-left: 18px; font-size: 13px; line-height: 1.5; color: #c9dbe8; }
    .case-plan-counts { columns: 2; }
    .framework-meter { height:12px; border-radius:99px; background:rgba(150,170,185,.23); overflow:hidden; }
    .framework-meter-fill { height:100%; background:#61d8bc; border-radius:99px; transition:width .25s ease; }
    .review-more{margin-top:14px;border:1px solid #46637a;background:#172d42;color:#e6f3fd;padding:12px 16px;border-radius:9px;cursor:pointer}
    .checkpoint-label{display:grid;gap:10px;font-size:13px;margin-top:14px}
    .checkpoint-label input{color:#d0e7ed}
    #start-grc-case{margin-top:55px}
    .sico-case-draft{padding:15px;margin:12px 0;background:#0d1c30;border:1px solid #35566c;border-radius:9px}
    .sico-case-draft h4{margin:0 0 10px;color:#9ef0dd}
    .sico-case-draft p{line-height:1.65;color:#c4d8e6}
    .sico-case-draft dl{display:grid;gap:8px;margin:12px 0}
    .sico-case-draft dl div{display:grid;grid-template-columns:minmax(120px,32%) 1fr;gap:10px;border-bottom:1px solid #254052;padding-bottom:7px}
    .sico-case-draft dt{color:#93bece;font-weight:700}
    .sico-case-draft dd{margin:0;color:#e5f0f4;overflow-wrap:anywhere}
    /* SICO AI Next: display-only refinement. No generation, storage or API changes. */
    .report-intro{max-width:82ch;font-size:15px;line-height:1.8;color:#c1d4e0}
    .report-head h2{font-size:clamp(25px,3vw,32px);letter-spacing:-.025em}
    .workflow-form{padding:20px;gap:15px}
    .workflow-form label{font-weight:650;line-height:1.45}
    .workflow-form input:focus-visible,.workflow-form textarea:focus-visible{outline:2px solid #78dfcc;outline-offset:2px}
    .sico-case-draft{padding:20px 22px;margin:14px 0;background:#102139;border-color:#36536b;border-radius:12px;box-shadow:0 3px 10px #0002}
    .sico-case-draft h4{font-size:16px;line-height:1.5;letter-spacing:-.01em;color:#80e6d2}
    .sico-case-draft p{font-size:14px;line-height:1.7;margin:10px 0;color:#d0dfea;overflow-wrap:anywhere}
    .sico-case-draft p strong{color:#e7f3f9}
    .sico-case-draft dl{gap:0;margin:16px 0}
    .sico-case-draft dl div{grid-template-columns:minmax(145px,32%) minmax(0,1fr);align-items:start;gap:14px;padding:9px 0;border-bottom:1px solid #29445a}
    .sico-case-draft dt{color:#aecbdb;font-weight:700;font-size:13px;line-height:1.5}
    .sico-case-draft dd{font-size:14px;line-height:1.55}
    .sico-case-draft .footnote{line-height:1.6}
    .framework-picker{position:relative}
    .framework-picker-panel{position:absolute;z-index:20;left:0;right:0;top:calc(100% + 4px);max-height:300px;overflow-y:auto;background:#0e192b;border:1px solid #46637a;border-radius:8px;box-shadow:0 10px 24px rgba(0,0,0,.45);font-weight:400}
    .framework-picker-hint,.framework-picker-empty{margin:0;padding:9px 12px;font-size:12.5px;line-height:1.45;color:#9fb8c8}
    .framework-picker-hint{border-bottom:1px solid #2a4157}
    .framework-picker-option{padding:9px 12px;font-size:14px;color:#eef6ff;cursor:pointer}
    .framework-picker-option:hover,.framework-picker-option.active{background:#1b3149}
    .framework-picker-option{display:flex;justify-content:space-between;gap:10px;align-items:baseline}
    .framework-show-all{display:block;margin:8px 12px;padding:6px 12px;font:inherit;font-size:13px;font-weight:650;color:#78dfcc;background:transparent;border:1px solid #3c6b72;border-radius:999px;cursor:pointer}
    .framework-show-all:hover,.framework-show-all:focus-visible{background:#163142}
    .framework-picker-option.not-loaded{color:#a9bfcd}
    .framework-picker-tag{flex:none;font-size:11.5px;color:#8fa9ba;border:1px solid #35506a;border-radius:999px;padding:1px 8px;white-space:nowrap}
    .framework-not-loaded{margin:-4px 0 0;padding:9px 12px;font-size:13px;line-height:1.5;color:#f1d9a8;background:#2a2412;border:1px solid #6b5a2a;border-radius:8px}
    .framework-not-loaded a{color:#78dfcc;font-weight:650;margin-inline-start:4px}
    @media(max-width:600px){.workflow-form{padding:14px}.sico-case-draft{padding:15px}.sico-case-draft dl div{grid-template-columns:1fr;gap:3px;padding:10px 0}}
</style>
