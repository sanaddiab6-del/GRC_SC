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
