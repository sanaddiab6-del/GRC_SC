/**
 * SICO AI Next - "Scope & sources" section checkpoint (browser only).
 * Selections, Step 1 drafts and Step 2 discovery results are kept in sessionStorage after every change
 * and in the downloaded checkpoint JSON. Nothing here is stored in SICO, and restoring never calls a model.
 * A checkpoint file is untrusted: restore keeps the state only when every part the page renders is well
 * formed (a bad nested value would otherwise break the page on every reload of this tab).
 */
export const SCOPE_SOURCES_KEY = 'sico-ai-scope-sources-v1';
export const SCOPE_SOURCES_SCHEMA = 'sico-scope-sources-v1';
export const SCOPE_CLEAR_MESSAGE = 'This clears the current results on this page. Saved records in SICO are not affected.';

type Obj = Record<string, any>;
export type ScopeSourcesState = {
    schema: typeof SCOPE_SOURCES_SCHEMA;
    domain_id: string;
    perimeter_id: string;
    framework_id: string;
    assessment_type: string;
    custom_type: string;
    purpose: string;
    scope_result: Obj | null;
    scope_preview: Obj | null;
    understand_drafts: Obj[];
    understand_progress: string;
    understand_step: number;
    understand_total: number;
    assumptions: Obj[];
    assumption_edits: Record<string, string>;
    plans: Obj[];
    planned: Obj[];
    discovery_result: Obj | null;
    discovery_progress: string;
    discovery_step: number;
    discovery_total: number;
    busy: boolean;
};

export function emptyScopeSources(): ScopeSourcesState {
    return {
        schema: SCOPE_SOURCES_SCHEMA, domain_id: '', perimeter_id: '', framework_id: '',
        assessment_type: 'compliance_gap', custom_type: '', purpose: '', scope_result: null, scope_preview: null,
        understand_drafts: [], understand_progress: '', understand_step: 0, understand_total: 0,
        assumptions: [], assumption_edits: {}, plans: [], planned: [], discovery_result: null,
        discovery_progress: '', discovery_step: 0, discovery_total: 0, busy: false
    };
}

/** Results that "Start new assessment" or a change of organization/scope/framework would clear. */
export function hasScopeResults(s: Pick<ScopeSourcesState, 'understand_drafts' | 'plans' | 'planned' | 'discovery_result'>): boolean {
    return s.understand_drafts.length > 0 || s.plans.length > 0 || s.planned.length > 0 || s.discovery_result !== null;
}

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const MAX_ITEMS = 2000;
const isObj = (v: unknown): v is Obj => !!v && typeof v === 'object' && !Array.isArray(v);
const objs = (v: unknown): v is Obj[] => Array.isArray(v) && v.length <= MAX_ITEMS && v.every(isObj);
const optObjs = (v: unknown) => v === undefined || v === null || objs(v);
const arr = (v: unknown) => Array.isArray(v) && v.length <= MAX_ITEMS;
const text = (v: unknown, max: number) => (typeof v === 'string' ? v.slice(0, max) : '');
const count = (v: unknown) => (Number.isInteger(v) && Number(v) >= 0 && Number(v) <= 100000 ? Number(v) : 0);
const uuidOrEmpty = (v: unknown) => (typeof v === 'string' && UUID_RE.test(v) ? v : '');
const unique = (items: Obj[], key: (o: Obj) => unknown) => new Set(items.map(key)).size === items.length;
const located = (v: unknown) => objs(v) && v.every((u) => isObj(u.locator));
const withSources = (v: unknown) => objs(v) && v.every((s) => optObjs(s.sources) && (s.sources ?? []).every((x: Obj) => x.locator === undefined || x.locator === null || isObj(x.locator)));

function understandDraftOk(d: Obj): boolean {
    if (typeof d.kind !== 'string' || !optObjs(d.removed)) return false;
    if (d.failed) return true;
    switch (d.kind) {
        case 'objective': return true;
        case 'profile': return withSources(d.statements);
        case 'scope': return isObj(d.included) && arr(d.included.departments) && arr(d.included.assets) &&
            arr(d.included.suppliers) && arr(d.included.files) && optObjs(d.information_type_candidates) &&
            withSources(d.information_types) && objs(d.exclusions) && objs(d.missing_information) &&
            (d.missing_information_by_model === undefined || d.missing_information_by_model === null || isObj(d.missing_information_by_model));
        case 'asset': return isObj(d.owner) && (!d.owner.present || arr(d.owner.owners)) && isObj(d.ratings) &&
            ['confidentiality', 'integrity', 'availability'].every((k) => isObj(d.ratings[k]) && withSources([d.ratings[k]]));
        default: return false;
    }
}

function discoveryDraftOk(d: Obj): boolean {
    if (!isObj(d.requirement) || !isObj(d.evidence) || !arr(d.evidence.files) || !optObjs(d.related_requirements)) return false;
    if (d.kind === 'potential_finding') {
        return located(d.evidence.units) && (objs(d.criteria) || isObj(d.criterion)) && (arr(d.conditions) || d.condition !== undefined);
    }
    if (d.kind === 'needs_clarification') return located(d.evidence.units);
    return isObj(d.criterion);
}

function discoveryResultOk(r: unknown): r is Obj {
    return isObj(r) && isObj(r.counts) && objs(r.checks) && objs(r.drafts) &&
        r.checks.every((c) => isObj(c.plan) && isObj(c.result) && (c.plan.parameters === undefined || isObj(c.plan.parameters))) &&
        unique(r.checks, (c) => c.plan.id) && r.drafts.every(discoveryDraftOk) &&
        (r.not_assessed === undefined || r.not_assessed === null || (isObj(r.not_assessed) && (r.not_assessed.refs === undefined || arr(r.not_assessed.refs))));
}

function scopeResultOk(r: unknown): r is Obj {
    return isObj(r) && isObj(r.counts) && objs(r.files) && unique(r.files, (f) => f.evidence_id) &&
        r.files.every((f) => f.labels === undefined || f.labels === null || arr(f.labels));
}

function scopePreviewOk(r: unknown): r is Obj {
    return isObj(r) && isObj(r.file) && located(r.units);
}

/** The section state from a sessionStorage value or a checkpoint file; null when anything is malformed. */
export function parseScopeSources(raw: unknown): ScopeSourcesState | null {
    if (!isObj(raw) || raw.schema !== SCOPE_SOURCES_SCHEMA) return null;
    const drafts = raw.understand_drafts ?? [];
    const assumptions = raw.assumptions ?? [];
    const plans = raw.plans ?? [];
    const planned = raw.planned ?? [];
    if (!objs(drafts) || !drafts.every(understandDraftOk)) return null;
    if (!objs(assumptions) || !unique(assumptions, (a) => a.id)) return null;
    if (!objs(plans) || !objs(planned) || !unique(planned, (p) => p.file) || !planned.every((p) => optObjs(p.dropped))) return null;
    const result = raw.discovery_result ?? null;
    const scope = raw.scope_result ?? null;
    const preview = raw.scope_preview ?? null;
    if ((result !== null && !discoveryResultOk(result)) || (scope !== null && !scopeResultOk(scope)) ||
        (preview !== null && !scopePreviewOk(preview))) return null;
    const edits: Record<string, string> = {};
    if (isObj(raw.assumption_edits)) {
        for (const [k, v] of Object.entries(raw.assumption_edits).slice(0, 50)) {
            if (/^[a-z][a-z0-9_]{1,63}$/.test(k) && (typeof v === 'string' || typeof v === 'number')) edits[k] = String(v).slice(0, 12);
        }
    }
    const domain = uuidOrEmpty(raw.domain_id);
    return {
        schema: SCOPE_SOURCES_SCHEMA,
        domain_id: domain,
        perimeter_id: domain ? uuidOrEmpty(raw.perimeter_id) : '',
        framework_id: uuidOrEmpty(raw.framework_id),
        assessment_type: /^[a-z][a-z0-9_]{1,63}$/.test(String(raw.assessment_type ?? '')) ? String(raw.assessment_type) : 'compliance_gap',
        custom_type: text(raw.custom_type, 120),
        purpose: text(raw.purpose, 2000),
        scope_result: scope,
        scope_preview: preview,
        understand_drafts: drafts,
        understand_progress: text(raw.understand_progress, 300),
        understand_step: count(raw.understand_step),
        understand_total: count(raw.understand_total),
        assumptions,
        assumption_edits: edits,
        plans,
        planned,
        discovery_result: result,
        discovery_progress: text(raw.discovery_progress, 300),
        discovery_step: count(raw.discovery_step),
        discovery_total: count(raw.discovery_total),
        busy: raw.busy === true
    };
}
