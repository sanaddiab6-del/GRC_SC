"""Tenant module registry (spec v1.0 §2/§3 "available modules"; design §9.3).

The keys are the modules listed in spec §10. Each maps to the existing feature-flag keys whose
features belong to it; a module with no flag today maps to none (nothing is invented). Phase 2
stores and validates module lists; enforcing them (§6 factor 5) is Phase 3.
"""

from __future__ import annotations

from typing import Iterable

from django.core.exceptions import ValidationError

MODULES: dict[str, dict] = {
    "compliance": {
        "label": "Compliance management, framework libraries and compliance assessments",
        "feature_flags": ["compliance"],
    },
    "risk_management": {
        "label": "Risk management",
        "feature_flags": [
            "risk_acceptances",
            "inherent_risk",
            "ebiosrm",
            "quantitative_risk_studies",
            "scoring_assistant",
            "vulnerabilities",
        ],
    },
    "asset_management": {"label": "Asset management", "feature_flags": []},
    "policy_management": {"label": "Policy and procedure management", "feature_flags": []},
    "control_management": {"label": "Control management", "feature_flags": ["exceptions"]},
    "evidence_management": {"label": "Evidence management", "feature_flags": []},
    "findings_remediation": {"label": "Findings and remediation", "feature_flags": ["follow_up"]},
    "audits": {"label": "Audits", "feature_flags": ["auditee_mode"]},
    "tasks_projects": {
        "label": "Tasks and projects",
        "feature_flags": ["tasks", "project_management"],
    },
    "business_continuity": {"label": "Business continuity", "feature_flags": ["bia"]},
    "third_party_risk": {
        "label": "Third-party risk management",
        "feature_flags": ["tprm", "contracts"],
    },
    "dashboards_reports": {
        "label": "Dashboards and reports",
        "feature_flags": ["metrology", "reports", "advanced_analytics"],
    },
    "ai_assisted_grc": {"label": "AI-assisted GRC functionality", "feature_flags": []},
}

MODULE_KEYS = frozenset(MODULES)


def validate_modules(value, *, allowed: Iterable[str] | None = None, field: str = "modules") -> list[str]:
    """Return the module list unchanged if valid; raise ValidationError otherwise.

    Every key must be in the registry, appear once, and (when `allowed` is given, e.g. for a
    membership) be one of the allowed keys (the tenant's modules).
    """
    if not isinstance(value, list) or not all(isinstance(k, str) for k in value):
        raise ValidationError({field: "Give a list of module keys."})
    if len(set(value)) != len(value):
        raise ValidationError({field: "A module is listed more than once."})
    unknown = sorted(set(value) - MODULE_KEYS)
    if unknown:
        raise ValidationError({field: f"Unknown module(s): {', '.join(unknown)}."})
    if allowed is not None:
        outside = sorted(set(value) - set(allowed))
        if outside:
            raise ValidationError(
                {field: f"Not available in this tenant: {', '.join(outside)}."}
            )
    return list(value)


# ---------------------------------------------------------------- Phase 3: enforcement (design §5)

# §5.3: models of each module. "app.*" = every model of that app. AppliedControl is shared by
# policy_management (category "policy") and control_management (other categories): the row's
# category decides (APPLIED_CONTROL). Models in no module are platform core: always enabled.
# `audits` has no models of its own (Q-P3-4).
MODULE_MODELS: dict[str, frozenset[str]] = {
    "compliance": frozenset({
        "core.complianceassessment", "core.requirementassessment", "core.requirementassignment",
        "core.requirementassignmentevent", "core.statementofapplicability", "core.soaentry",
        "core.campaign",
    }),
    "risk_management": frozenset({
        "core.riskassessment", "core.riskscenario", "core.riskacceptance", "core.threat",
        "core.vulnerability", "ebios_rm.*", "crq.*",
    }),
    "asset_management": frozenset({"core.asset"}),
    "policy_management": frozenset({"core.policy"}),
    "control_management": frozenset({"core.securityexception"}),
    "evidence_management": frozenset({"core.evidence", "core.evidencerevision"}),
    "findings_remediation": frozenset({"core.findingsassessment", "core.finding"}),
    "tasks_projects": frozenset({"core.tasktemplate", "core.tasknode", "pmbok.*"}),
    "business_continuity": frozenset({"resilience.*"}),
    "third_party_risk": frozenset({"tprm.*"}),
    "dashboards_reports": frozenset({"metrology.*"}),
    "ai_assisted_grc": frozenset({"ai_onboarding.*"}),
}

APPLIED_CONTROL = "core.appliedcontrol"
POLICY_CATEGORY = "policy"

# §5.2: endpoints that have no model, gated by URL prefix (under /api/).
MODULE_PATH_PREFIXES: dict[str, tuple[str, ...]] = {
    "ai_assisted_grc": ("/api/ai/",),
    "dashboards_reports": (
        "/api/metrology/", "/api/get_counters/", "/api/get_metrics/", "/api/get_audits_metrics/",
        "/api/get_combined_assessments_status/", "/api/get_governance_calendar_data/",
        "/api/agg_data/", "/api/composer_data/",
    ),
}

_BY_MODEL: dict[str, str] = {}
_BY_APP: dict[str, str] = {}
for _module, _labels in MODULE_MODELS.items():
    for _label in _labels:
        if _label.endswith(".*"):
            _BY_APP[_label[:-2]] = _module
        else:
            _BY_MODEL[_label] = _module


def module_of(model_label: str | None) -> str | None:
    """The module of a model label (`app.model`), APPLIED_CONTROL for the shared policy/control
    model, or None for platform-core models."""
    if not model_label:
        return None
    if model_label == APPLIED_CONTROL:
        return APPLIED_CONTROL
    if model_label in _BY_MODEL:
        return _BY_MODEL[model_label]
    return _BY_APP.get(model_label.split(".", 1)[0])


def module_of_applied_control(category: str | None) -> str:
    return "policy_management" if category == POLICY_CATEGORY else "control_management"


def module_of_path(path: str) -> str | None:
    for module, prefixes in MODULE_PATH_PREFIXES.items():
        if path.startswith(prefixes):
            return module
    return None
