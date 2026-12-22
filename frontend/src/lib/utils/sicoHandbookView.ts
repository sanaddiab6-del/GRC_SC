// Small display helpers of the handbook case page (/sico-ai-next).

// A date input keeps the browser's own picker, whose display follows the browser locale (e.g. mm/dd/yyyy).
// The ISO value YYYY-MM-DD is shown next to it, the same format as every other date on the page.
export function isoDay(value: unknown): string {
    if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return '';
    const [y, m, d] = value.split('-').map(Number);
    const at = new Date(Date.UTC(y, m - 1, d));
    return at.getUTCFullYear() === y && at.getUTCMonth() === m - 1 && at.getUTCDate() === d ? value : '';
}

// The native approval flows of a case (mandate step 2, scope step 5, risk methodology step 12, risk acceptance
// step 18).
export function flowLabel(kind: unknown): string {
    if (kind === 'methodology_next') return 'Risk methodology (new version)';
    if (kind === 'acceptance') return 'Risk acceptance';
    return kind === 'scope' ? 'Scope' : kind === 'methodology' ? 'Risk methodology' : 'Mandate';
}

// Step 11: confirmation stays allowed with unrated assets, but the page says how many have no criticality yet.
// Not a handbook rule (open item (d), decided 2026-12-19): a warning only.
export function criticalityPending(rows: { criticality?: string | null }[] | undefined): string {
    const all = rows ?? [];
    const pending = all.filter((r) => !r.criticality).length;
    return pending ? `${pending} of ${all.length} assets not rated — criticality pending` : '';
}
