// The handbook case actions the SICO AI page may send through its server action (+page.server.ts). It must list
// every action of the backend endpoint (ai_onboarding/handbook_case_views.py, ACTIONS): an action missing here is
// answered "Unknown request." and never reaches the backend (S4, 2026-12-17). sicoHandbookActions.test.ts compares
// the two lists.
export const HANDBOOK_ACTIONS: readonly string[] = [
    'get', 'start', 'draft_objective', 'approve_objective', 'draft_mandate', 'submit_mandate', 'decide',
    // S2: steps 3-5
    'confirm_profile', 'propose_obligations', 'confirm_register', 'scope_draft', 'confirm_criteria', 'submit_scope',
    // S3: steps 6-7
    'raci_draft', 'confirm_raci', 'plan_draft', 'confirm_plan',
    // S4: steps 8-11
    'governance_draft', 'confirm_governance', 'documents_draft', 'map_clauses', 'confirm_documents',
    'assets_draft', 'propose_assets', 'confirm_assets', 'confirm_criticality_rule', 'classification_draft',
    'confirm_classification',
    // S5: steps 12-15
    'methodology_draft', 'submit_methodology', 'threats_draft', 'confirm_threats',
    'weaknesses_draft', 'confirm_weaknesses', 'propose_weaknesses',
    'scenarios_draft', 'confirm_scenarios',
    // S6: steps 16-17
    'controls_draft', 'set_check_plan', 'run_checks', 'control_links', 'confirm_controls', 'ratings_draft',
    'confirm_ratings',
    // S7: step 18
    'treatment_draft', 'confirm_treatment', 'request_acceptance'
];
