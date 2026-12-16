/** SICO AI Next: authenticated AI generation with approval-gated GRC case execution. */
import { fail } from '@sveltejs/kit';
import type { Actions, PageServerLoad } from './$types';
import {
    AI_ONBOARDING_SESSION_EXPIRED,
    fetchAiOnboardingBackend,
    hasAiOnboardingSession
} from '$lib/utils/aiOnboardingProxy';

function backendMessage(value: unknown): string {
    if (value !== null && typeof value === 'object' && !Array.isArray(value)) {
        const data = value as Record<string, unknown>;
        for (const key of ['detail', 'error', 'message']) {
            if (typeof data[key] === 'string' && (data[key] as string).trim()) {
                return (data[key] as string).slice(0, 500);
            }
        }
    }
    return 'The SICO AI backend could not prepare a workflow plan.';
}

// Allowlisted shape of a previous quality-draft rejection (codes only, no generated text).
function parsePreviousRejection(raw: unknown): Record<string, unknown> | null {
    try {
        const text = String(raw ?? '');
        if (!text || text === 'null' || text.length > 600) return null;
        const value = JSON.parse(text);
        if (!value || typeof value.failure_reason !== 'string' ||
            !/^[a-z][a-z0-9_]{1,63}$/.test(value.failure_reason)) return null;
        const out: Record<string, unknown> = { failure_reason: value.failure_reason };
        if (Array.isArray(value.path)) {
            out.path = value.path.slice(0, 8).map((p: unknown) => String(p).slice(0, 40));
        }
        if (typeof value.rule === 'string' && /^[A-Za-z]{1,30}$/.test(value.rule)) out.rule = value.rule;
        return out;
    } catch {
        return null;
    }
}

// The app bar and the breadcrumb read the page title from the load data.
export const load: PageServerLoad = async () => ({ title: 'SICO AI' });

export const actions = {
    // Names of the frameworks this user may read, for the framework picker. Same
    // readable() rule as exact matching; names and references only.
    framework_choices: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { source_error: 'Sign in again.' });
        try {
            const response = await fetchAiOnboardingBackend(
                event, '/ai/workforce/assistant/framework-source/choices/', {}
            );
            const data = await response.json().catch(() => ({}));
            if (!response.ok) return fail(response.status, { source_error: backendMessage(data) });
            const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
            const frameworks = (Array.isArray(data.frameworks) ? data.frameworks : [])
                .filter((f: unknown) => typeof (f as { name?: unknown })?.name === 'string')
                .slice(0, 600)
                .map((f: { name: string; reference?: unknown; loaded?: unknown; library_id?: unknown; locale?: unknown }) => ({
                    name: f.name.slice(0, 150),
                    reference: typeof f.reference === 'string' ? f.reference.slice(0, 100) : '',
                    loaded: f.loaded === true,
                    // Only a real stored-library id may become a link to Libraries.
                    library_id: typeof f.library_id === 'string' && uuid.test(f.library_id) ? f.library_id : '',
                    locale: typeof f.locale === 'string' ? f.locale.replace(/[^a-z-]/gi, '').slice(0, 10) : ''
                }))
                .filter((f: { loaded: boolean; library_id: string }) => f.loaded || f.library_id);
            return { framework_choices: frameworks };
        } catch {
            return fail(502, { source_error: 'Could not reach the authorized framework catalog.' });
        }
    },
    // Uses the logged-in SICO user and existing RBAC-filtered RequirementNode catalog.
    framework_source_page: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { source_error: 'Sign in again.' });
        const form = await event.request.formData();
        const framework_name = String(form.get('framework_name') ?? '').trim();
        const cursor = String(form.get('cursor') ?? '');
        if (framework_name.length < 2 || framework_name.length > 150 || cursor.length > 2048) {
            return fail(400, { source_error: 'Provide the exact authorized framework.' });
        }
        try {
            const response = await fetchAiOnboardingBackend(
                event, '/ai/workforce/assistant/framework-source/page/',
                { framework_name, page_size: 25, cursor }
            );
            const data = await response.json().catch(() => ({}));
            if (!response.ok) return fail(response.status, { source_error: backendMessage(data) });
            if (data.business_records_written !== false || !Array.isArray(data.requirements) ||
                typeof data.coverage?.accessible_total !== 'number' ||
                typeof data.coverage?.complete !== 'boolean') {
                return fail(502, { source_error: 'The authorized framework catalog response was invalid.' });
            }
            return { framework_source_page: data };
        } catch {
            return fail(502, { source_error: 'Could not reach the authorized framework catalog.' });
        }
    },
    // Creation-first: generate NEW unsaved, structured GRC drafts through SICO Qwen.
    case_draft_phase: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { case_draft_error: 'Sign in again.' });
        const form = await event.request.formData();
        const payload = {
            organization_name: String(form.get('organization_name') ?? '').trim(),
            framework_name: String(form.get('framework_name') ?? '').trim(),
            problem: String(form.get('problem') ?? '').trim(),
            phase: Number(form.get('phase') ?? -1)
        };
        if (payload.organization_name.length < 2 || payload.organization_name.length > 150 ||
            payload.framework_name.length < 2 || payload.framework_name.length > 150 ||
            payload.problem.length < 20 || payload.problem.length > 4000 ||
            !Number.isInteger(payload.phase) || payload.phase < 0 || payload.phase > 3) {
            return fail(400, { case_draft_error: 'Provide a company, framework, objective and valid phase.' });
        }
        try {
            const response = await fetchAiOnboardingBackend(
                event, '/ai/workforce/assistant/case-draft/phase/', payload
            );
            const data = await response.json().catch(() => ({}));
            if (!response.ok) return fail(response.status, { case_draft_error: backendMessage(data) });
            if (data.business_records_written !== false || data.generated_by_model !== true ||
                data.phase !== payload.phase || !Array.isArray(data.activities) || data.activities.length !== 4 ||
                data.activities.some((stage: any) => !Array.isArray(stage?.drafts) || !stage.drafts.length ||
                    stage.write_service_execution !== 'not_called' ||
                    stage.drafts.some((draft: any) => draft.status !== 'new_unsaved_ai_draft_pending_verification'))) {
                return fail(502, { case_draft_error: 'The draft generator response failed SICO validation.' });
            }
            return { case_draft_phase: data };
        } catch {
            return fail(502, { case_draft_error: 'Could not reach the SICO case-draft service.' });
        }
    },
    // Same one-record-at-a-time Qwen generation as the successful HTML runner.
    quality_draft_one: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { case_draft_error: 'Sign in again.' });
        const form = await event.request.formData();
        let previous_drafts: unknown;
        try {
            const raw = String(form.get('previous_drafts') ?? '[]');
            if (raw.length > 30000) throw new Error('Too much context');
            previous_drafts = JSON.parse(raw);
            if (!Array.isArray(previous_drafts) || previous_drafts.length > 45) throw new Error('Invalid context');
        } catch {
            return fail(400, { case_draft_error: 'Invalid prior-draft checkpoint context.' });
        }
        const payload = {
            organization_name: String(form.get('organization_name') ?? '').trim(),
            framework_name: String(form.get('framework_name') ?? '').trim(),
            problem: String(form.get('problem') ?? '').trim(),
            activity_number: Number(form.get('activity_number')),
            draft_index: Number(form.get('draft_index')),
            source_digest: String(form.get('source_digest') ?? ''),
            requirement_reference: String(form.get('requirement_reference') ?? '').trim(),
            previous_drafts,
            focus_attempt: Number(form.get('focus_attempt') ?? 0),
            previous_rejection: parsePreviousRejection(form.get('previous_rejection')),
            // Case plan (optional): the backend verifies the quote and the parent again.
            planned_subject: String(form.get('planned_subject') ?? '').trim().slice(0, 120),
            planned_quote: String(form.get('planned_quote') ?? '').trim().slice(0, 600),
            parent_reference: String(form.get('parent_reference') ?? '').trim(),
            criterion_reference: String(form.get('criterion_reference') ?? '').trim().slice(0, 100),
            in_case_plan: form.get('in_case_plan') === 'true',
            // The case plan's weaknesses; the backend checks each one against the objective again.
            stated_weaknesses: planWeaknesses(form.get('stated_weaknesses'))
        };
        if (payload.parent_reference && !CASE_PLAN_REF.test(payload.parent_reference)) {
            return fail(400, { case_draft_error: 'Invalid planned parent draft.' });
        }
        if (payload.organization_name.length < 2 || payload.organization_name.length > 150 ||
            payload.framework_name.length < 2 || payload.framework_name.length > 150 ||
            payload.problem.length < 20 || payload.problem.length > 4000 ||
            !Number.isInteger(payload.activity_number) || payload.activity_number < 1 || payload.activity_number > 16 ||
            !Number.isInteger(payload.draft_index) || payload.draft_index < 1 || payload.draft_index > 12 ||
            !/^[0-9a-f]{64}$/.test(payload.source_digest) ||
            payload.requirement_reference.length > 100 ||
            !Number.isInteger(payload.focus_attempt) || payload.focus_attempt < 0 || payload.focus_attempt > 30) {
            return fail(400, { case_draft_error: 'Invalid case scope, framework digest or draft index.' });
        }
        try {
            const response = await fetchAiOnboardingBackend(event, '/ai/workforce/assistant/case-draft/quality-one/', payload);
            const data = await response.json().catch(() => ({}));
            if (!response.ok) return fail(response.status, { case_draft_error:
                `${backendMessage(data)} ${typeof data.failure_reason === 'string' ? '(' + data.failure_reason.slice(0, 80) + ')' : ''}`,
                // Returned to the page only so the next Resume can tell the model why it was rejected.
                rejection: parsePreviousRejection(JSON.stringify({
                    failure_reason: data.failure_reason,
                    path: data.validation_failure?.path,
                    rule: data.validation_failure?.rule
                })) });
            if (data.business_records_written !== false || data.quality_contract_checked !== true ||
                data.activity_number !== payload.activity_number ||
                data.source_digest !== payload.source_digest ||
                data.draft?.draft_reference !== `draft-${String(payload.activity_number).padStart(2, '0')}-${String(payload.draft_index).padStart(2, '0')}`) {
                return fail(502, { case_draft_error: 'SICO could not verify the new quality-gated draft.' });
            }
            return { quality_draft_one: data };
        } catch {
            return fail(502, { case_draft_error: 'One draft request failed. Previous drafts remain in your checkpoint.' });
        }
    },
    run: async (event) => {
        if (!hasAiOnboardingSession(event)) {
            return fail(401, { error: backendMessage(AI_ONBOARDING_SESSION_EXPIRED) });
        }
        const body = await event.request.formData();
        const instruction = String(body.get('scenario_text') ?? '').trim();
        const organization_hint = String(body.get('organization_hint') ?? '').trim();
        if (instruction.length < 20 || instruction.length > 12000) {
            return fail(400, { error: 'Describe the GRC task in 20 to 12,000 characters.' });
        }
        if (organization_hint.length > 150) {
            return fail(400, { error: 'Organization name is too long.' });
        }
        try {
            const payload = { instruction, organization_hint };
            // Independent requests: a planning failure must not discard an execution trace.
            const [planning, execution] = await Promise.allSettled([
                fetchAiOnboardingBackend(event, '/ai/workforce/assistant/plan/', payload)
                    .then(async (response) => ({ ok: response.ok, data: await response.json() })),
                fetchAiOnboardingBackend(event, '/ai/workforce/assistant/execute/', payload)
                    .then(async (response) => ({ ok: response.ok, data: await response.json() }))
            ]);
            const planResult = planning.status === 'fulfilled' ? planning.value : null;
            const agentResult = execution.status === 'fulfilled' ? execution.value : null;
            const validPlan = planResult?.ok && Array.isArray(planResult.data?.steps)
                && planResult.data.provider_mode === 'configured_local_provider';
            const validAgent = agentResult?.ok && Array.isArray(agentResult.data?.trace)
                && agentResult.data.mode === 'model_driven_read_only_agent';
            return {
                sico_plan: validPlan ? planResult?.data : null,
                sico_agent: validAgent ? agentResult?.data : null,
                plan_error: validPlan ? null : backendMessage(planResult?.data),
                agent_error: validAgent ? null : agentResult
                    ? backendMessage(agentResult.data) : 'Unable to reach the agent execution backend.',
                sico_run: {
                    planning: validPlan ? 'completed' : 'failed',
                    execution: validAgent ? agentResult?.data.status : 'unavailable',
                    advisory_only: !validAgent,
                    grc_business_records_written: false
                }
            };
        } catch {
            return fail(502, { error: 'Unable to reach the SICO AI planning backend.' });
        }
    },
    requirement_review: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { control_error: 'Sign in again.' });
        const form = await event.request.formData();
        const action = String(form.get('action') ?? '').trim();
        const engagement_id = String(form.get('engagement_id') ?? '').trim();
        if (!['status', 'generate_and_save'].includes(action) ||
            (engagement_id && !/^[0-9a-fA-F-]{36}$/.test(engagement_id))) {
            return fail(400, { control_error: 'Invalid saved case reference or action.' });
        }
        try {
            const response = await fetchAiOnboardingBackend(
                event, '/ai/workforce/assistant/lifecycle/requirements/review/', {
                    action, ...(engagement_id ? { engagement_id } : {}),
                    confirm_preliminary_write: action === 'generate_and_save' && form.get('confirm_preliminary_write') === 'true'
                }
            );
            const result = await response.json().catch(() => ({}));
            if (!response.ok) return fail(response.status, { control_error: backendMessage(result) });
            if (action === 'status') {
                if (!result?.progress?.case_id || !Array.isArray(result.progress.saved_reviews))
                    return fail(502, { control_error: 'Saved audit progress could not be verified.' });
            } else if (result?.business_records_written !== true || result?.verified !== true ||
                       result?.record?.result !== 'not_assessed') {
                return fail(502, { control_error: 'The GRC control save could not be verified.' });
            }
            return { control_review: result };
        } catch {
            return fail(502, { control_error: 'Could not reach the control-review service.' });
        }
    },
    // Activity 1 v3: full authorized framework coverage, one read-only Qwen batch.
    // Reuses the existing permission-checked generate-one endpoint. No GRC writes.
    ai_framework_batch: async (event) => {
        if (!hasAiOnboardingSession(event)) {
            return fail(401, { framework_batch_error: 'Sign in again.' });
        }
        const body = await event.request.formData();
        const payload = {
            organization_name: String(body.get('organization_name') ?? '').trim(),
            framework_name: String(body.get('framework_name') ?? '').trim(),
            problem: String(body.get('problem') ?? '').trim(),
            activity_number: 1,
            full_framework_batch: true,
            framework_batch_size: Number(body.get('framework_batch_size') ?? 2),
            framework_cursor: String(body.get('framework_cursor') ?? ''),
            framework_business_context: String(body.get('framework_business_context') ?? '').trim()
        };
        if (payload.organization_name.length < 2 || payload.organization_name.length > 150 ||
            payload.framework_name.length < 2 || payload.framework_name.length > 150 ||
            payload.problem.length < 20 || payload.problem.length > 4000 ||
            !Number.isInteger(payload.framework_batch_size) ||
            payload.framework_batch_size < 1 || payload.framework_batch_size > 3 ||
            payload.framework_cursor.length > 2048 ||
            payload.framework_business_context.length > 1200) {
            return fail(400, { framework_batch_error: 'Provide a valid organization, exact selected framework, objective, and batch size.' });
        }
        try {
            const response = await fetchAiOnboardingBackend(
                event, '/ai/workforce/assistant/lifecycle/generate-one/', payload
            );
            const data = await response.json().catch(() => ({}));
            if (!response.ok) {
                const kind = typeof data?.error_kind === 'string' ? data.error_kind.slice(0, 80) : '';
                return fail(response.status, {
                    framework_batch_error: (kind ? `${kind}: ` : '') + backendMessage(data)
                });
            }
            if (data.activity_number !== 1 || data.business_records_written !== false ||
                data.compliance_verdict !== 'not_established' ||
                !data.framework_batch || data.framework_batch.business_records_written !== false) {
                return fail(502, { framework_batch_error: 'Read-only Activity 1 response could not be verified.' });
            }
            const batch = data.framework_batch;
            if (batch.status === 'partial' || batch.status === 'complete') {
                if (data.generated_by_model !== true ||
                    !Array.isArray(batch.requirement_reviews) || !batch.requirement_reviews.length ||
                    typeof batch.coverage?.accessible_total !== 'number') {
                    return fail(502, { framework_batch_error: 'The full-framework batch was not validated.' });
                }
            } else if (typeof batch.status !== 'string' || !Array.isArray(batch.requirement_reviews) ||
                batch.requirement_reviews.length !== 0) {
                return fail(502, { framework_batch_error: 'Framework matching response was invalid.' });
            }
            return { ai_framework_batch: data };
        } catch {
            return fail(502, { framework_batch_error: 'The full-framework batch could not reach the backend. Previous progress remains available.' });
        }
    },
    ai_sixteen_item: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { ai_sixteen_error: 'Sign in again.' });
        const form = await event.request.formData();
        const payload = {
            organization_name: String(form.get('organization_name') ?? '').trim(),
            framework_name: String(form.get('framework_name') ?? '').trim(),
            problem: String(form.get('problem') ?? '').trim(),
            activity_number: Number(form.get('activity_number') ?? 0),
            case_context: String(form.get('case_context') ?? '')
        };
        if (payload.organization_name.length < 2 || payload.organization_name.length > 150 ||
            payload.framework_name.length < 2 || payload.framework_name.length > 150 ||
            payload.problem.length < 20 || payload.problem.length > 4000 ||
            payload.case_context.length > 5500 ||
            !Number.isInteger(payload.activity_number) || payload.activity_number < 1 || payload.activity_number > 16) {
            return fail(400, { ai_sixteen_error: 'Enter a valid organization, framework, problem and activity number.' });
        }
        try {
            const response = await fetchAiOnboardingBackend(
                event, '/ai/workforce/assistant/lifecycle/generate-one/', payload
            );
            const data = await response.json().catch(() => ({}));
            if (!response.ok) return fail(response.status, { ai_sixteen_error: backendMessage(data) });
            if (data.generated_by_model !== true || data.activity_number !== payload.activity_number ||
                data.activity?.number !== payload.activity_number ||
                typeof data.activity.analysis !== 'string') {
                return fail(502, { ai_sixteen_error: 'The requested activity failed draft validation.' });
            }
            return { ai_sixteen_item: data };
        } catch {
            return fail(502, { ai_sixteen_error: 'Draft generation could not finish. Previously generated activities remain visible.' });
        }
    },
    ai_sixteen_phase: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { ai_sixteen_error: 'Sign in again.' });
        const form = await event.request.formData();
        const payload = {
            organization_name: String(form.get('organization_name') ?? '').trim(),
            framework_name: String(form.get('framework_name') ?? '').trim(),
            problem: String(form.get('problem') ?? '').trim(),
            phase: Number(form.get('phase') ?? -1)
        };
        if (payload.organization_name.length < 2 || payload.organization_name.length > 150 ||
            payload.framework_name.length < 2 || payload.framework_name.length > 150 ||
            payload.problem.length < 20 || payload.problem.length > 4000 ||
            !Number.isInteger(payload.phase) || payload.phase < 0 || payload.phase > 3) {
            return fail(400, { ai_sixteen_error: 'Enter the company, framework, problem and a valid generation phase.' });
        }
        try {
            const response = await fetchAiOnboardingBackend(
                event, '/ai/workforce/assistant/lifecycle/generate-four/', payload
            );
            const data = await response.json().catch(() => ({}));
            if (!response.ok) return fail(response.status, { ai_sixteen_error: backendMessage(data) });
            if (data.generated_by_model !== true || data.phase !== payload.phase ||
                !Array.isArray(data.activities) || data.activities.length !== 4) {
                return fail(502, { ai_sixteen_error: 'AI output did not contain four validated activities.' });
            }
            return { ai_sixteen_phase: data };
        } catch {
            return fail(502, { ai_sixteen_error: 'The generation request failed. Previously generated activities remain visible.' });
        }
    },
    lifecycle_intake: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { lifecycle_error: 'Sign in again.' });
        const body = await event.request.formData();
        const skipLegacyGeneration = body.get('skip_legacy_generation') === 'yes';
        const payload = {
            organization_name: String(body.get('organization_name') ?? '').trim(),
            framework_name: String(body.get('framework_name') ?? '').trim(),
            problem: String(body.get('problem') ?? '').trim(),
            selected_framework_id: String(body.get('selected_framework_id') ?? '').trim() || undefined,
            selected_organization_id: String(body.get('selected_organization_id') ?? '').trim() || undefined
        };
        if (payload.organization_name.length < 2 || payload.organization_name.length > 150 ||
            payload.framework_name.length < 2 || payload.framework_name.length > 150 ||
            payload.problem.length < 20 || payload.problem.length > 4000)
            return fail(400, { lifecycle_error: 'Enter an existing organization, loaded framework, and a problem of at least 20 characters.' });
        try {
            const r = await fetchAiOnboardingBackend(event, '/ai/workforce/assistant/lifecycle/intake/', payload);
            const data = await r.json().catch(() => ({}));
            if (!r.ok) {
                if (data?.status === 'needs_exact_selection' && Array.isArray(data?.frameworks))
                    return { lifecycle_choices: data };
                return fail(r.status, { lifecycle_error: backendMessage(data) });
            }
            if (!data.engagement_id || !data.review?.operation_payload || !data.prepared_digest)
                return fail(502, { lifecycle_error: 'Could not verify the reviewable GRC case.' });
            // The new sixteen-stage generator already ran: do not invoke the old
            // oversized single-model report again when preparing case records.
            let generated: Record<string, any> | null = null;
            let generationError = '';
            if (!skipLegacyGeneration) {
            try {
                const g = await fetchAiOnboardingBackend(
                    event, '/ai/workforce/assistant/lifecycle/generate/',
                    { engagement_id: String(data.engagement_id) }
                );
                const response = await g.json().catch(() => ({}));
                if (g.ok && response?.generated_by_model === true && response?.report)
                    generated = response;
                else generationError = backendMessage(response);
            } catch {
                generationError = 'Local AI generation was unavailable; no fabricated response was substituted.';
            }
            }
            return { workflow_prepared: data, generated_assessment: generated, generation_error: generationError };
        } catch {
            return fail(502, { lifecycle_error: 'Could not prepare the case using the loaded GRC records.' });
        }
    },
    workflow_options: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { workflow_error: 'Sign in again to access GRC records.' });
        const body = await event.request.formData();
        const input = {
            organization_query: String(body.get('organization_query') ?? '').trim().slice(0, 150),
            framework_query: String(body.get('framework_query') ?? '').trim().slice(0, 100),
            folder_id: String(body.get('folder_id') ?? '').trim() || undefined
        };
        try {
            const r = await fetchAiOnboardingBackend(event, '/ai/workforce/assistant/workflow/options/', input);
            const data = await r.json().catch(() => ({}));
            if (!r.ok) return fail(r.status, { workflow_error: backendMessage(data) });
            return { workflow_options: data };
        } catch {
            return fail(502, { workflow_error: 'Unable to retrieve authorized GRC options.' });
        }
    },
    workflow_prepare: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { workflow_error: 'Sign in again.' });
        const body = await event.request.formData();
        const payload = {
            instruction: String(body.get('instruction') ?? '').trim(),
            assessment_name: String(body.get('assessment_name') ?? '').trim(),
            folder_id: String(body.get('folder_id') ?? '').trim(),
            framework_id: String(body.get('framework_id') ?? '').trim(),
            perimeter_id: String(body.get('perimeter_id') ?? '').trim() || undefined,
            new_perimeter_name: String(body.get('new_perimeter_name') ?? '').trim() || undefined,
            risk_matrix_id: String(body.get('risk_matrix_id') ?? '').trim() || undefined
        };
        if (payload.instruction.length < 20 || payload.instruction.length > 4000 ||
            payload.assessment_name.length < 4 || payload.assessment_name.length > 200 ||
            !/^[0-9a-fA-F-]{36}$/.test(payload.folder_id) ||
            !/^[0-9a-fA-F-]{36}$/.test(payload.framework_id)) {
            return fail(400, { workflow_error: 'Confirm a real organization, framework, and assessment name.' });
        }
        try {
            const r = await fetchAiOnboardingBackend(event, '/ai/workforce/assistant/lifecycle/start/', payload);
            const data = await r.json().catch(() => ({}));
            if (!r.ok) return fail(r.status, { workflow_error: backendMessage(data) });
            if (!data.engagement_id || !data.review?.operation_payload || !data.prepared_digest)
                return fail(502, { workflow_error: 'The backend did not provide a reviewable operation.' });
            return { workflow_prepared: data };
        } catch {
            return fail(502, { workflow_error: 'Could not prepare the real GRC operation.' });
        }
    },
    workflow_review: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { workflow_error: 'Sign in again.' });
        const body = await event.request.formData();
        const engagement_id = String(body.get('engagement_id') ?? '').trim();
        if (!/^[0-9a-fA-F-]{36}$/.test(engagement_id)) return fail(400, { workflow_error: 'Invalid engagement ID.' });
        try {
            const r = await fetchAiOnboardingBackend(event, '/ai/workforce/assistant/workflow/review/', { engagement_id });
            const data = await r.json().catch(() => ({}));
            if (!r.ok) return fail(r.status, { workflow_error: backendMessage(data) });
            return { workflow_review: data };
        } catch {
            return fail(502, { workflow_error: 'Could not retrieve the verified review.' });
        }
    },
    workflow_approve: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { workflow_error: 'Sign in again.' });
        const body = await event.request.formData();
        const engagement_id = String(body.get('engagement_id') ?? '').trim();
        const prepared_digest = String(body.get('prepared_digest') ?? '').trim();
        if (!/^[0-9a-fA-F-]{36}$/.test(engagement_id) || !/^[0-9a-f]{64}$/.test(prepared_digest) ||
            body.get('confirm_reviewed') !== 'yes')
            return fail(400, { workflow_error: 'Read the exact proposal and explicitly confirm it.' });
        try {
            const r = await fetchAiOnboardingBackend(event, '/ai/workforce/assistant/workflow/approve/',
                { engagement_id, prepared_digest, confirm_reviewed: true });
            const data = await r.json().catch(() => ({}));
            if (!r.ok) return fail(r.status, { workflow_error: backendMessage(data) });
            // The user explicitly approved creation of these exact records. The
            // existing case-only writer is now the NEXT operation, not a second
            // manually navigated wizard. It verifies the stored approval, RBAC,
            // scope, digest, transaction and idempotency independently.
            if (data?.approved === true && data?.commit_enabled === true) {
                try {
                    const saved = await fetchAiOnboardingBackend(
                        event, '/ai/workforce/assistant/workflow/commit/',
                        { engagement_id, prepared_digest, confirm_reviewed: true }
                    );
                    const result = await saved.json().catch(() => ({}));
                    if (!saved.ok || result?.business_records_written !== true ||
                        !Array.isArray(result?.created_objects)) {
                        return {
                            workflow_approved: data,
                            workflow_error: 'Approval was recorded, but case creation was blocked: ' +
                                backendMessage(result) + '. No second approval is required.'
                        };
                    }
                    return { workflow_approved: data, workflow_committed: result };
                } catch {
                    return { workflow_approved: data, workflow_error: 'Approval was recorded. Case save could not be verified; do not start another case.' };
                }
            }
            return {
                workflow_approved: data,
                workflow_error: 'Approval recorded, but the restricted case writer is disabled. No GRC case was saved.'
            };
        } catch {
            return fail(502, { workflow_error: 'Could not record human approval.' });
        }
    },
    workflow_commit: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { workflow_error: 'Sign in again.' });
        const body = await event.request.formData();
        const engagement_id = String(body.get('engagement_id') ?? '').trim();
        const prepared_digest = String(body.get('prepared_digest') ?? '').trim();
        if (!/^[0-9a-fA-F-]{36}$/.test(engagement_id) || !/^[0-9a-f]{64}$/.test(prepared_digest) ||
            body.get('confirm_reviewed') !== 'yes')
            return fail(400, { workflow_error: 'A separate explicit confirmation is required to save records.' });
        try {
            const r = await fetchAiOnboardingBackend(event, '/ai/workforce/assistant/workflow/commit/',
                { engagement_id, prepared_digest, confirm_reviewed: true });
            const data = await r.json().catch(() => ({}));
            if (!r.ok) return fail(r.status, { workflow_error: backendMessage(data) });
            if (!data.business_records_written || !Array.isArray(data.created_objects))
                return fail(502, { workflow_error: 'The GRC writer did not verify saved records.' });
            return { workflow_committed: data };
        } catch {
            return fail(502, { workflow_error: 'Unable to verify the saved GRC records.' });
        }
    },
    workflow_resume: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { workflow_error: 'Sign in again.' });
        const body = await event.request.formData();
        const engagement_id = String(body.get('engagement_id') ?? '').trim();
        if (!/^[0-9a-fA-F-]{36}$/.test(engagement_id)) return fail(400, { workflow_error: 'Invalid engagement ID.' });
        try {
            const r = await fetchAiOnboardingBackend(event, '/ai/workforce/assistant/workflow/resume/', { engagement_id });
            const data = await r.json().catch(() => ({}));
            if (!r.ok) return fail(r.status, { workflow_error: backendMessage(data) });
            return { workflow_resumed: data };
        } catch {
            return fail(502, { workflow_error: 'Could not read the saved workflow status.' });
        }
    },
    lifecycle_status: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { lifecycle_error: 'Sign in again.' });
        const body = await event.request.formData();
        const engagement_id = String(body.get('engagement_id') ?? '').trim();
        if (!/^[0-9a-fA-F-]{36}$/.test(engagement_id)) return fail(400, { lifecycle_error: 'Enter the saved engagement ID.' });
        try {
            const r = await fetchAiOnboardingBackend(event, '/ai/workforce/assistant/lifecycle/status/', { engagement_id });
            const data = await r.json().catch(() => ({}));
            if (!r.ok) return fail(r.status, { lifecycle_error: backendMessage(data) });
            return { lifecycle_status: data };
        } catch { return fail(502, { lifecycle_error: 'Could not load saved GRC lifecycle.' }); }
    },
    lifecycle_next: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { lifecycle_error: 'Sign in again.' });
        const body = await event.request.formData();
        const engagement_id = String(body.get('engagement_id') ?? '').trim();
        if (!/^[0-9a-fA-F-]{36}$/.test(engagement_id)) return fail(400, { lifecycle_error: 'Select a saved engagement.' });
        try {
            const r = await fetchAiOnboardingBackend(event, '/ai/workforce/assistant/lifecycle/next/', {
                engagement_id, human_facts: String(body.get('human_facts') ?? '').trim().slice(0, 1200)
            });
            const data = await r.json().catch(() => ({}));
            if (!r.ok) return fail(r.status, { lifecycle_error: backendMessage(data) });
            return { lifecycle_next: data };
        } catch { return fail(502, { lifecycle_error: 'AI could not safely prepare the next stage.' }); }
    },
    lifecycle_stage_approve: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { lifecycle_error: 'Sign in again.' });
        const body = await event.request.formData();
        const payload = {
            engagement_id: String(body.get('engagement_id') ?? ''),
            stage: String(body.get('stage') ?? ''),
            prepared_digest: String(body.get('prepared_digest') ?? ''),
            confirm_reviewed: body.get('confirm_reviewed') === 'yes'
        };
        if (!payload.confirm_reviewed || !/^[a-f0-9]{64}$/.test(payload.prepared_digest))
            return fail(400, { lifecycle_error: 'Review the exact proposal before approval.' });
        try {
            const r = await fetchAiOnboardingBackend(event, '/ai/workforce/assistant/lifecycle/approve/', payload);
            const data = await r.json().catch(() => ({}));
            if (!r.ok) return fail(r.status, { lifecycle_error: backendMessage(data) });
            return { lifecycle_stage_approved: data };
        } catch { return fail(502, { lifecycle_error: 'Could not record the stage approval.' }); }
    },
    lifecycle_stage_commit: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { lifecycle_error: 'Sign in again.' });
        const body = await event.request.formData();
        const payload = {
            engagement_id: String(body.get('engagement_id') ?? ''),
            stage: String(body.get('stage') ?? ''),
            prepared_digest: String(body.get('prepared_digest') ?? ''),
            confirm_reviewed: body.get('confirm_reviewed') === 'yes'
        };
        if (!payload.confirm_reviewed || !/^[a-f0-9]{64}$/.test(payload.prepared_digest))
            return fail(400, { lifecycle_error: 'A separate final confirmation is required.' });
        try {
            const r = await fetchAiOnboardingBackend(event, '/ai/workforce/assistant/lifecycle/commit/', payload);
            const data = await r.json().catch(() => ({}));
            if (!r.ok) return fail(r.status, { lifecycle_error: backendMessage(data) });
            if (data.business_records_written !== true) return fail(502, { lifecycle_error: 'The original GRC writer did not confirm its operation.' });
            return { lifecycle_stage_committed: data };
        } catch { return fail(502, { lifecycle_error: 'Could not verify the GRC stage save.' }); }
    },
    // SICO AI Pre-Assessment: extract facts, judge one fact per request, then commit a new
    // audit. The backend re-checks everything at commit; these actions only pass data on.
    pre_assessment_extract: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { pre_assessment_error: 'Sign in again.' });
        const form = await event.request.formData();
        const payload = {
            framework_id: String(form.get('framework_id') ?? ''),
            organization_name: String(form.get('organization_name') ?? '').trim(),
            objective: String(form.get('objective') ?? '').trim()
        };
        if (!PRE_ASSESSMENT_UUID.test(payload.framework_id) || payload.organization_name.length < 2 ||
            payload.organization_name.length > 150 || payload.objective.length < 20 || payload.objective.length > 4000) {
            return fail(400, { pre_assessment_error: 'Enter organization, framework and objective first.' });
        }
        try {
            const response = await fetchAiOnboardingBackend(event, '/ai/workforce/assistant/pre-assessment/extract/', payload);
            const data = await response.json().catch(() => ({}));
            if (!response.ok) return fail(response.status, { pre_assessment_error: preAssessmentMessage(data) });
            if (data.business_records_written !== false || !Array.isArray(data.facts)) {
                return fail(502, { pre_assessment_error: 'SICO could not verify the extracted facts.' });
            }
            return { pre_assessment_extract: { facts: data.facts.slice(0, PRE_ASSESSMENT_MAX_FACTS).map(preAssessmentFact) } };
        } catch {
            return fail(502, { pre_assessment_error: 'The AI pre-assessment could not read the objective. Nothing was saved.' });
        }
    },
    pre_assessment_judge: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { pre_assessment_error: 'Sign in again.' });
        const form = await event.request.formData();
        let fact: Record<string, unknown>;
        try {
            const raw = String(form.get('fact') ?? '');
            if (raw.length > 3000) throw new Error('too long');
            fact = preAssessmentFact(JSON.parse(raw));
        } catch {
            return fail(400, { pre_assessment_error: 'Invalid fact.' });
        }
        const payload = {
            framework_id: String(form.get('framework_id') ?? ''),
            objective: String(form.get('objective') ?? '').trim(),
            fact_index: Number(form.get('fact_index')),
            fact
        };
        if (!PRE_ASSESSMENT_UUID.test(payload.framework_id) || payload.objective.length < 20 ||
            payload.objective.length > 4000 || !Number.isInteger(payload.fact_index) ||
            payload.fact_index < 0 || payload.fact_index >= PRE_ASSESSMENT_MAX_FACTS) {
            return fail(400, { pre_assessment_error: 'Invalid pre-assessment step.' });
        }
        try {
            const response = await fetchAiOnboardingBackend(event, '/ai/workforce/assistant/pre-assessment/judge/', payload);
            const data = await response.json().catch(() => ({}));
            if (!response.ok) return fail(response.status, { pre_assessment_error: preAssessmentMessage(data) });
            if (data.business_records_written !== false || data.fact_index !== payload.fact_index ||
                !Array.isArray(data.judgements)) {
                return fail(502, { pre_assessment_error: 'SICO could not verify the AI judgement.' });
            }
            return { pre_assessment_judge: { fact_index: data.fact_index, judgements: data.judgements.slice(0, 12).map(preAssessmentJudgement) } };
        } catch {
            return fail(502, { pre_assessment_error: 'One AI pre-assessment step failed. Nothing was saved.' });
        }
    },
    // Step 1 "Understand the organization": inputs, context, one gated draft per request (no write).
    understand: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { understand_error: 'Sign in again.' });
        const form = await event.request.formData();
        const action = String(form.get('action') ?? '');
        if (!['inputs', 'context', 'draft', 'merge_profile'].includes(action)) return fail(400, { understand_error: 'Unknown request.' });
        const payload: Record<string, unknown> = { action };
        for (const key of ['domain_id', 'perimeter_id', 'framework_id', 'case_id']) {
            const value = String(form.get(key) ?? '');
            if (PRE_ASSESSMENT_UUID.test(value)) payload[key] = value;
        }
        const type = String(form.get('assessment_type') ?? '');
        if (type) payload.assessment_type = type.slice(0, 40);
        payload.custom_type = String(form.get('custom_type') ?? '').trim().slice(0, 120);
        payload.purpose = String(form.get('purpose') ?? '').trim().slice(0, 2000);
        const kind = String(form.get('kind') ?? '');
        if (kind) payload.kind = kind.slice(0, 20);
        const asset = String(form.get('asset_cite') ?? '');
        if (/^A\d{1,3}$/.test(asset)) payload.asset_cite = asset;
        if (action === 'merge_profile') {
            // Department statements; the backend checks every one again (no model call).
            try {
                const raw = String(form.get('statements') ?? '[]');
                if (raw.length > 60000) throw new Error('too long');
                const list = JSON.parse(raw);
                if (!Array.isArray(list) || list.length > 80) throw new Error('invalid');
                payload.statements = list.map((x: any) => ({ text: String(x?.text ?? '').slice(0, 300),
                    source_key: String(x?.source_key ?? '').slice(0, 60), topic: String(x?.topic ?? '').slice(0, 20),
                    department: String(x?.department ?? '').slice(0, 80) }));
            } catch {
                return fail(400, { understand_error: 'Invalid department statements.' });
            }
        }
        if (action === 'draft' && payload.kind === 'asset' && form.get('profile_statements')) {
            // Accepted profile statements; the backend re-checks them and keeps those about this asset.
            try {
                const raw = String(form.get('profile_statements') ?? '[]');
                if (raw.length > 60000) throw new Error('too long');
                const list = JSON.parse(raw);
                if (!Array.isArray(list) || list.length > 80) throw new Error('invalid');
                payload.profile_statements = list.map((x: any) => ({ text: String(x?.text ?? '').slice(0, 300),
                    source_key: String(x?.source_key ?? '').slice(0, 60) }));
            } catch {
                return fail(400, { understand_error: 'Invalid profile statements.' });
            }
        }
        try {
            const response = await fetchAiOnboardingBackend(event, '/ai/workforce/understand/', payload);
            const data = await response.json().catch(() => ({}));
            if (!response.ok) return fail(response.status, { understand_error: caseSaveMessage(data) });
            return { understand: data };
        } catch {
            return fail(502, { understand_error: 'SICO could not prepare the draft.' });
        }
    },
    // Step 2 "Checks & discovered issues": the code runs the checks the model chose (drafts only, no write).
    discover: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { discover_error: 'Sign in again.' });
        const form = await event.request.formData();
        const action = String(form.get('action') ?? '');
        if (!['assumptions', 'files', 'plan', 'run'].includes(action)) return fail(400, { discover_error: 'Unknown request.' });
        const payload: Record<string, unknown> = { action };
        for (const key of ['domain_id', 'perimeter_id', 'framework_id', 'case_id']) {
            const value = String(form.get(key) ?? '');
            if (PRE_ASSESSMENT_UUID.test(value)) payload[key] = value;
        }
        const fileId = String(form.get('file_id') ?? '');
        if (/^F\d{1,4}$/.test(fileId)) payload.file_id = fileId;
        try {
            // Plans come back from this page; the backend validates every one again before running it.
            const plans = JSON.parse(String(form.get('plans') ?? '[]').slice(0, 400000));
            if (!Array.isArray(plans) || plans.length > 200) throw new Error('invalid');
            payload.plans = plans.filter((p: unknown) => p && typeof p === 'object' && !Array.isArray(p));
            const edits = JSON.parse(String(form.get('assumptions') ?? '{}').slice(0, 4000));
            if (!edits || typeof edits !== 'object' || Array.isArray(edits)) throw new Error('invalid');
            payload.assumptions = Object.fromEntries(Object.entries(edits).slice(0, 30)
                .map(([k, v]) => [String(k).slice(0, 60), String(v ?? '').slice(0, 12)]));
        } catch {
            return fail(400, { discover_error: 'The checks could not run: invalid checks or assumptions. Nothing was saved.' });
        }
        try {
            const response = await fetchAiOnboardingBackend(event, '/ai/workforce/discover-issues/', payload);
            const data = await response.json().catch(() => ({}));
            if (!response.ok) return fail(response.status, { discover_error: discoverMessage(data, response.status) });
            return { discover: data };
        } catch {
            return fail(502, { discover_error: 'SICO could not reach the checks service. Nothing was saved.' });
        }
    },
    // Scope & sources (read-only, no model): organizations, records in scope, file preview.
    scope_sources: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { scope_sources_error: 'Sign in again.' });
        const form = await event.request.formData();
        const action = String(form.get('action') ?? '');
        if (!['organizations', 'resolve', 'preview'].includes(action)) {
            return fail(400, { scope_sources_error: 'Unknown request.' });
        }
        const payload: Record<string, unknown> = { action };
        for (const key of ['domain_id', 'perimeter_id', 'evidence_id', 'case_id']) {
            const value = String(form.get(key) ?? '');
            if (PRE_ASSESSMENT_UUID.test(value)) payload[key] = value;
        }
        try {
            const response = await fetchAiOnboardingBackend(event, '/ai/workforce/scope-sources/', payload);
            const data = await response.json().catch(() => ({}));
            if (!response.ok) return fail(response.status, { scope_sources_error: caseSaveMessage(data) });
            return { scope_sources: data };
        } catch {
            return fail(502, { scope_sources_error: 'SICO could not read the scope.' });
        }
    },
    // Handbook steps 1-2: the server-side case, its objective and its mandate (native validation flow).
    // The backend decides everything (who may approve, R1); this action only passes allowlisted fields.
    handbook_case: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { handbook_error: 'Sign in again.' });
        const form = await event.request.formData();
        let raw: Record<string, unknown>;
        try {
            const text = String(form.get('payload') ?? '{}');
            if (text.length > 60000) throw new Error('too long');
            raw = JSON.parse(text);
            if (!raw || typeof raw !== 'object' || Array.isArray(raw)) throw new Error('invalid');
        } catch {
            return fail(400, { handbook_error: 'Invalid request.' });
        }
        const action = String(raw.action ?? '');
        if (!HANDBOOK_ACTIONS.includes(action)) return fail(400, { handbook_error: 'Unknown request.' });
        const payload: Record<string, unknown> = { action };
        for (const key of ['case_id', 'flow_id', 'domain_id', 'framework_id', 'approver_id']) {
            const value = String(raw[key] ?? '');
            if (PRE_ASSESSMENT_UUID.test(value)) payload[key] = value;
        }
        const texts: [string, number][] = [['assessment_type', 40], ['custom_type', 120], ['objective_text', 2000],
            ['text', 2000], ['sponsor_role', 120], ['decision', 20], ['notes', 1000]];
        for (const [key, max] of texts) if (raw[key] !== undefined) payload[key] = String(raw[key] ?? '').slice(0, max);
        if (/^\d{4}-\d{2}-\d{2}$/.test(String(raw.valid_until ?? ''))) payload.valid_until = String(raw.valid_until);
        if (Array.isArray(raw.expected_outputs)) {
            payload.expected_outputs = raw.expected_outputs.slice(0, 12).map((x) => String(x ?? '').slice(0, 200));
        }
        if (raw.fields && typeof raw.fields === 'object' && !Array.isArray(raw.fields)) {
            const fields = raw.fields as Record<string, unknown>;
            payload.fields = Object.fromEntries(HANDBOOK_MANDATE_FIELDS.map((k) => [k, String(fields[k] ?? '').slice(0, 800)]));
        }
        // Steps 3-5 (S2): the fields of one action as an object; the backend validates every value.
        if (raw.data && typeof raw.data === 'object' && !Array.isArray(raw.data)) payload.data = raw.data;
        try {
            const response = await fetchAiOnboardingBackend(event, '/ai/workforce/handbook-case/', payload);
            const data = await response.json().catch(() => ({}));
            if (!response.ok) return fail(response.status, { handbook_error: caseSaveMessage(data) });
            return { handbook_case: data };
        } catch {
            return fail(502, { handbook_error: 'SICO could not reach the case service. Nothing was changed.' });
        }
    },
    // Review & save to SICO (2026-12-03): plan / preview / save one stage of the accepted case
    // drafts through the backend adapter and the engagement prepare -> approve -> commit path.
    case_save_scope: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { case_save_error: 'Sign in again.' });
        const form = await event.request.formData();
        const payload: Record<string, unknown> = {
            organization_name: String(form.get('organization_name') ?? '').trim().slice(0, 150)
        };
        const frameworkId = String(form.get('framework_id') ?? '');
        if (PRE_ASSESSMENT_UUID.test(frameworkId)) payload.framework_id = frameworkId;
        try {
            const response = await fetchAiOnboardingBackend(event, '/ai/workforce/case-drafts/save/scope/', payload);
            const data = await response.json().catch(() => ({}));
            if (!response.ok) return fail(response.status, { case_save_error: caseSaveMessage(data) });
            return { case_save_scope: data };
        } catch {
            return fail(502, { case_save_error: 'SICO could not list where the case can be saved.' });
        }
    },
    case_save_review: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { case_save_error: 'Sign in again.' });
        const form = await event.request.formData();
        let drafts: unknown;
        try {
            const raw = String(form.get('drafts') ?? '[]');
            if (raw.length > 250000) throw new Error('too long');
            drafts = JSON.parse(raw);
            if (!Array.isArray(drafts) || drafts.length > 60) throw new Error('invalid');
        } catch {
            return fail(400, { case_save_error: 'Invalid case drafts.' });
        }
        const action = String(form.get('action') ?? '');
        const uuid = (key: string) => {
            const value = String(form.get(key) ?? '');
            return PRE_ASSESSMENT_UUID.test(value) ? value : null;
        };
        const payload: Record<string, unknown> = {
            action,
            folder_id: uuid('folder_id'),
            risk_assessment_id: uuid('risk_assessment_id'),
            compliance_assessment_id: uuid('compliance_assessment_id'),
            framework_id: uuid('framework_id'),
            organization_name: String(form.get('organization_name') ?? '').trim().slice(0, 150),
            objective: String(form.get('objective') ?? '').trim().slice(0, 4000),
            drafts
        };
        if (!['plan', 'preview', 'save'].includes(action) || !payload.folder_id) {
            return fail(400, { case_save_error: 'Choose where to save the case first.' });
        }
        if (action === 'save') {
            payload.stage = String(form.get('stage') ?? '').slice(0, 40);
            payload.prepared_digest = String(form.get('prepared_digest') ?? '').slice(0, 64);
            payload.confirm_reviewed = form.get('confirm_reviewed') === 'true';
        }
        try {
            const response = await fetchAiOnboardingBackend(event, '/ai/workforce/case-drafts/save/review/', payload);
            const data = await response.json().catch(() => ({}));
            if (!response.ok) return fail(response.status, { case_save_error: caseSaveMessage(data) });
            return { case_save_review: data };
        } catch {
            return fail(502, { case_save_error: 'SICO could not review the case. Nothing was saved.' });
        }
    },
    pre_assessment_commit: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { pre_assessment_error: 'Sign in again.' });
        const form = await event.request.formData();
        let facts: unknown[];
        let judgements: unknown[];
        try {
            const rawFacts = String(form.get('facts') ?? '[]');
            const rawJudgements = String(form.get('judgements') ?? '[]');
            if (rawFacts.length > 20000 || rawJudgements.length > 60000) throw new Error('too long');
            facts = JSON.parse(rawFacts);
            judgements = JSON.parse(rawJudgements);
            if (!Array.isArray(facts) || facts.length < 1 || facts.length > PRE_ASSESSMENT_MAX_FACTS ||
                !Array.isArray(judgements) || judgements.length > PRE_ASSESSMENT_MAX_FACTS) throw new Error('invalid');
            facts = facts.map(preAssessmentFact);
            judgements = judgements.map((group: any) => ({
                fact_index: Number(group?.fact_index),
                items: (Array.isArray(group?.items) ? group.items : []).slice(0, 12).map(preAssessmentJudgement)
            }));
        } catch {
            return fail(400, { pre_assessment_error: 'Invalid pre-assessment data.' });
        }
        const payload = {
            framework_id: String(form.get('framework_id') ?? ''),
            organization_name: String(form.get('organization_name') ?? '').trim(),
            objective: String(form.get('objective') ?? '').trim(),
            facts,
            judgements
        };
        if (!PRE_ASSESSMENT_UUID.test(payload.framework_id) || payload.organization_name.length < 2 ||
            payload.organization_name.length > 150 || payload.objective.length < 20 || payload.objective.length > 4000) {
            return fail(400, { pre_assessment_error: 'Invalid pre-assessment scope.' });
        }
        try {
            const response = await fetchAiOnboardingBackend(event, '/ai/workforce/assistant/pre-assessment/commit/', payload);
            const data = await response.json().catch(() => ({}));
            if (!response.ok) return fail(response.status, { pre_assessment_error: preAssessmentMessage(data) });
            if (data.business_records_written !== true || !PRE_ASSESSMENT_UUID.test(String(data.audit?.id ?? ''))) {
                return fail(502, { pre_assessment_error: 'SICO could not confirm the new audit.' });
            }
            const summary = data.summary ?? {};
            const count = (key: string) => (Number.isInteger(summary[key]) ? summary[key] : 0);
            return {
                pre_assessment_commit: {
                    audit_id: data.audit.id,
                    ref_id: String(data.audit.ref_id ?? '').slice(0, 100),
                    name: String(data.audit.name ?? '').slice(0, 200),
                    version: String(data.audit.version ?? '').slice(0, 20),
                    summary: {
                        non_compliant: count('non_compliant'),
                        partially_compliant: count('partially_compliant'),
                        potential_gap: count('potential_gap'),
                        to_be_confirmed: count('to_be_confirmed'),
                        not_applicable: count('not_applicable_untouched'),
                        not_assessed_untouched: count('not_assessed_untouched')
                    }
                }
            };
        } catch {
            return fail(502, { pre_assessment_error: 'The pre-assessment could not be saved. Nothing was saved.' });
        }
    },
    // Case plan: assets named in the objective and the number of drafts per activity.
    // One model call in the backend; the code there verifies quotes and counts. No write.
    case_plan_assets: async (event) => {
        if (!hasAiOnboardingSession(event)) return fail(401, { case_draft_error: 'Sign in again.' });
        const form = await event.request.formData();
        const payload = {
            framework_id: String(form.get('framework_id') ?? ''),
            organization_name: String(form.get('organization_name') ?? '').trim(),
            objective: String(form.get('objective') ?? '').trim()
        };
        if (!PRE_ASSESSMENT_UUID.test(payload.framework_id) || payload.organization_name.length < 2 ||
            payload.organization_name.length > 150 || payload.objective.length < 20 || payload.objective.length > 4000) {
            return fail(400, { case_draft_error: 'Enter organization, framework and objective first.' });
        }
        try {
            const response = await fetchAiOnboardingBackend(event, '/ai/workforce/assistant/case-plan/assets/', payload);
            const data = await response.json().catch(() => ({}));
            if (!response.ok) return fail(response.status, { case_draft_error: preAssessmentMessage(data) });
            const plan = casePlanFrom(data);
            if (data.business_records_written !== false || !plan) {
                return fail(502, { case_draft_error: 'SICO could not verify the draft plan.' });
            }
            return { case_plan: plan };
        } catch {
            return fail(502, { case_draft_error: 'The draft plan could not be read from the objective.' });
        }
    },
} satisfies Actions;

// A safety bound for a plan from the backend; the real limit is MAX_TOTAL_DRAFTS there.
const CASE_PLAN_MAX_SLOTS = 80;

const CASE_PLAN_REF = /^draft-(?:0[1-9]|1[0-6])-(?:0[1-9]|1[0-2])$/;

// Only the plan fields the page uses, checked against the backend's limits.
function casePlanFrom(data: Record<string, any>): Record<string, unknown> | null {
    if (!Array.isArray(data?.slots) || !Array.isArray(data?.assets) || typeof data?.activity_counts !== 'object') return null;
    const slots = data.slots.slice(0, CASE_PLAN_MAX_SLOTS).map((s: any) => ({
        activity: Number(s?.activity), index: Number(s?.index),
        draft_reference: String(s?.draft_reference ?? ''),
        subject: s?.subject ? String(s.subject).slice(0, 120) : null,
        quote: s?.quote ? String(s.quote).slice(0, 600) : null,
        parent_reference: s?.parent_reference ? String(s.parent_reference) : null,
        // The framework requirement chosen by the backend search (reviews and finding criteria).
        requirement_reference: s?.requirement_reference ? String(s.requirement_reference).slice(0, 100) : null
    }));
    const valid = slots.every((s: any) => Number.isInteger(s.activity) && s.activity >= 4 && s.activity <= 16 &&
        Number.isInteger(s.index) && s.index >= 1 && s.index <= 12 &&
        s.draft_reference === `draft-${String(s.activity).padStart(2, '0')}-${String(s.index).padStart(2, '0')}` &&
        (s.parent_reference === null || CASE_PLAN_REF.test(s.parent_reference)));
    if (!valid || slots.length !== data.slots.length) return null;
    const counts: Record<string, number> = {};
    for (let n = 4; n <= 16; n++) {
        const value = Number(data.activity_counts[String(n)] ?? 0);
        if (!Number.isInteger(value) || value < 0 || value > 12) return null;
        counts[String(n)] = value;
    }
    return {
        counts,
        total: slots.length,
        slots,
        assets: data.assets.slice(0, 6).map((a: any) => ({
            name: String(a?.name ?? '').slice(0, 80), quote: String(a?.quote ?? '').slice(0, 300)
        })),
        weaknesses: planWeaknesses(JSON.stringify(Array.isArray(data.weaknesses) ? data.weaknesses : []))
    };
}

// What the model read as a weakness in the objective; only these fields, with the backend's limits.
function planWeaknesses(raw: unknown): { sentence: string; subject_words: string; weakness_type: string }[] {
    try {
        const value = JSON.parse(String(raw ?? '[]'));
        if (!Array.isArray(value)) return [];
        return value.slice(0, 12).filter((w: any) => w && typeof w === 'object').map((w: any) => ({
            sentence: String(w.sentence ?? '').slice(0, 600),
            subject_words: String(w.subject_words ?? '').slice(0, 200),
            weakness_type: String(w.weakness_type ?? '').slice(0, 40)
        }));
    } catch {
        return [];
    }
}

// Same limit as the backend (pre_assessment_service.MAX_FACTS).
const PRE_ASSESSMENT_MAX_FACTS = 13;

const PRE_ASSESSMENT_UUID =/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const HANDBOOK_ACTIONS = ['get', 'start', 'draft_objective', 'approve_objective', 'draft_mandate', 'submit_mandate', 'decide',
    'confirm_profile', 'propose_obligations', 'confirm_register', 'scope_draft', 'confirm_criteria',
    'submit_scope', 'raci_draft', 'confirm_raci', 'plan_draft', 'confirm_plan'];
const HANDBOOK_MANDATE_FIELDS = ['sponsor', 'authority', 'confidentiality', 'access_boundaries', 'testing_permissions', 'escalation'];

function preAssessmentMessage(data: Record<string, any>): string {
    const reason = typeof data?.failure_reason === 'string' ? ` (${data.failure_reason.slice(0, 80)})` : '';
    return `${backendMessage(data)}${reason}`;
}

// Only the fields the backend accepts, with its size limits; it verifies them again.
function preAssessmentFact(raw: any): Record<string, unknown> {
    return {
        quote: String(raw?.quote ?? '').slice(0, 600),
        claim_en: String(raw?.claim_en ?? '').slice(0, 600),
        topics: (Array.isArray(raw?.topics) ? raw.topics : []).slice(0, 2).map((t: unknown) => String(t).slice(0, 40)),
        uncertain: raw?.uncertain === true,
        judgeable: raw?.judgeable === true,
        // Extract v2: what the model read in the quote; the backend checks the words again.
        role: String(raw?.role ?? '').slice(0, 40),
        weakness_words: String(raw?.weakness_words ?? '').slice(0, 200),
        subject_words: String(raw?.subject_words ?? '').slice(0, 200),
        weakness_type: String(raw?.weakness_type ?? '').slice(0, 40)
    };
}

function preAssessmentJudgement(raw: any): Record<string, string> {
    return {
        ref_id: String(raw?.ref_id ?? '').slice(0, 40),
        relation: String(raw?.relation ?? '').slice(0, 40),
        violated_clause: String(raw?.violated_clause ?? '').slice(0, 600)
    };
}

// Step 2 errors have their own message (never the save panel's "case review was refused").
function discoverMessage(value: unknown, status: number): string {
    if (value !== null && typeof value === 'object' && !Array.isArray(value)) {
        const detail = (value as Record<string, unknown>).detail;
        if (typeof detail === 'string' && detail.trim()) return detail.slice(0, 500);
    }
    if (status === 403) return 'You may not run checks on this organization or framework. Nothing was saved.';
    if (status === 404) return 'The organization, scope, framework or file was not found. Nothing was saved.';
    return `The checks could not run (HTTP ${status}). Nothing was saved.`;
}

function caseSaveMessage(value: unknown): string {
    if (value !== null && typeof value === 'object' && !Array.isArray(value)) {
        const detail = (value as Record<string, unknown>).detail;
        if (typeof detail === 'string' && detail.trim()) return detail.slice(0, 500);
    }
    return 'The case review was refused. Nothing was saved.';
}
