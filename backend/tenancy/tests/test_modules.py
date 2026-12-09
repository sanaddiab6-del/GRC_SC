"""T11: module keys outside the registry are refused; membership modules are a subset of the
tenant's (spec §2, §3, §5; design §9.3). Mapped flags must be real existing feature flags."""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from tenancy.modules import MODULE_KEYS, MODULES, validate_modules

SPEC_SECTION_10 = {
    "Compliance management, framework libraries and compliance assessments",
    "Risk management",
    "Asset management",
    "Policy and procedure management",
    "Control management",
    "Evidence management",
    "Findings and remediation",
    "Audits",
    "Tasks and projects",
    "Business continuity",
    "Third-party risk management",
    "Dashboards and reports",
    "AI-assisted GRC functionality",
}


def test_registry_is_exactly_the_section_10_modules():
    assert {m["label"] for m in MODULES.values()} == SPEC_SECTION_10


def test_mapped_flags_exist_in_the_feature_flag_settings():
    from global_settings.serializers import FeatureFlagsSerializer

    known = set(FeatureFlagsSerializer().fields)
    for key, module in MODULES.items():
        assert set(module["feature_flags"]) <= known, key
    flat = [f for m in MODULES.values() for f in m["feature_flags"]]
    assert len(flat) == len(set(flat)), "a flag is mapped to two modules"


def test_valid_lists_are_accepted():
    assert validate_modules([]) == []
    assert validate_modules(["compliance", "audits"]) == ["compliance", "audits"]
    assert validate_modules(["audits"], allowed=["compliance", "audits"]) == ["audits"]


@pytest.mark.parametrize(
    "value",
    [["privacy"], ["compliance", "compliance"], "compliance", [1], None],
)
def test_invalid_lists_are_refused(value):
    with pytest.raises(ValidationError):
        validate_modules(value)


def test_membership_modules_must_be_within_the_tenant_modules():
    with pytest.raises(ValidationError):
        validate_modules(["risk_management"], allowed=["compliance"])
    assert "privacy" not in MODULE_KEYS  # not a §10 module: stays platform-wide only
