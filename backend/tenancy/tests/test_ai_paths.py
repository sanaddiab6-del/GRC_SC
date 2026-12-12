"""Multi-tenancy Phase 3 step 10 (design §6 AI-generated content; P3-T14, P3-T15): every AI path
is mapped to its check; people and stored plan ids are re-checked against the tenant boundary."""

from __future__ import annotations

import ast
import os
import re

import pytest

from core.utils import RoleCodename as RC
from tenancy import services
from tenancy.boundary import selected_tenant, user_in_boundary

from .helpers import make_folder, make_platform_admin, make_user, role

# Functions that ask the RBAC engine (directly, or through ai_onboarding.rbac_context,
# engagement_service and handbook_case, which call it).
CHECKS = {
    "readable_domain", "_owned_case", "current_case", "case_gate", "mandate_gate", "authorized_engagement",
    "_folder_or_404", "_scoped_assessment", "_readable", "get_viewable_ids", "filter_visible",
    "is_visible_to_user", "is_object_readable", "get_accessible_object_ids", "is_access_allowed",
    "get_accessible_folder_ids", "case_in_force", "domains_in_force", "approvals_for",
}
# Paths that read no record at all: they turn the request's own text into a draft (no id, no query).
TEXT_ONLY = {
    "onboarding/case-intake/", "onboarding/remediation-actions/suggest/", "onboarding/risk-scenarios/suggest/",
    "onboarding/control-effectiveness/suggest/", "onboarding/audit-readiness/suggest/",
    "onboarding/audit-report/suggest/", "onboarding/final-review/suggest/", "workforce/assistant/plan/",
    "workforce/assistant/route/", "workforce/assistant/lifecycle/generate-four/",
}
GENERIC = {
    "get", "post", "put", "patch", "delete", "filter", "save", "create", "update", "first", "all", "exists",
    "values", "items", "append", "dict", "list", "set", "str", "len", "Response", "exclude", "order_by", "count",
    "copy", "join", "format", "strip", "lower", "pop", "setdefault", "extend", "add", "keys", "sorted",
    "isinstance", "getattr", "hasattr", "int", "float", "bool", "dispatch", "get_object", "get_queryset",
    "to_representation", "__init__",
}


def _ai_inventory():
    import ai_onboarding

    package = os.path.dirname(ai_onboarding.__file__)
    funcs, classes = {}, {}

    def called(node):
        names = set()
        for n in ast.walk(node):
            if isinstance(n, ast.Call):
                f = n.func
                name = f.id if isinstance(f, ast.Name) else getattr(f, "attr", None)
                if name:
                    names.add(name)
        return names

    for filename in os.listdir(package):
        if not filename.endswith(".py") or filename.startswith("test_"):
            continue
        tree = ast.parse(open(os.path.join(package, filename), encoding="utf-8").read())
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                funcs.setdefault(node.name, set()).update(called(node))
            elif isinstance(node, ast.ClassDef):
                methods = {i.name: called(i) for i in node.body if isinstance(i, ast.FunctionDef)}
                classes[node.name] = (methods, [b.id for b in node.bases if isinstance(b, ast.Name)])

    def class_calls(name, seen):
        if name in seen or name not in classes:
            return set()
        seen.add(name)
        methods, bases = classes[name]
        out = set().union(*methods.values()) if methods else set()
        for base in bases:
            out |= class_calls(base, seen)
        return out

    def reach(names):
        seen, frontier, hits = set(), set(names), set()
        for _ in range(7):
            following = set()
            for name in frontier:
                if name in CHECKS:
                    hits.add(name)
                if name in seen or name in GENERIC:
                    continue
                seen.add(name)
                following |= funcs.get(name, set())
                if name in classes:
                    following |= class_calls(name, set())
            frontier = following
        return hits

    urls = open(os.path.join(package, "urls.py"), encoding="utf-8").read()
    routes = re.findall(r"path\(\s*['\"]([^'\"]+)['\"]\s*,\s*(\w+)\.as_view", urls, re.S)
    inventory = {}
    for route, view in routes:
        methods, bases = classes.get(view, ({}, []))
        start = set()
        for owner in [methods] + [classes[b][0] for b in bases if b in classes]:
            for verb in ("get", "post", "put", "patch", "delete"):
                start |= owner.get(verb, set())
        inventory[route] = (view, reach(start))
    return inventory


def test_every_ai_path_is_mapped_to_a_check():
    inventory = _ai_inventory()
    assert len(inventory) == 74
    unchecked = {route for route, (_, hits) in inventory.items() if not hits}
    assert unchecked == TEXT_ONLY


def test_text_only_paths_read_no_record():
    import ai_onboarding

    package = os.path.dirname(ai_onboarding.__file__)
    for stem in ("case_intake", "remediation_action_suggestion", "risk_scenario_suggestion",
                 "control_effectiveness_suggestion", "audit_readiness_suggestion", "audit_report_suggestion",
                 "final_review_suggestion"):
        for part in ("service", "serializers", "guardrails", "provider"):
            path = os.path.join(package, f"{stem}_{part}.py")
            if os.path.exists(path):
                assert ".objects." not in open(path, encoding="utf-8").read(), path


@pytest.mark.django_db
def test_people_chosen_by_id_stay_inside_the_tenant():  # P3-T14, B6
    from ai_onboarding.handbook_case import approver_choices, boundary_user

    admin = make_platform_admin()
    ncsc_admin, ncsc_member, bank_admin = make_user("ncsc-admin"), make_user("ncsc-member"), make_user("bank-admin")
    ncsc = services.provision_tenant(admin, name="NCSC", identifier="ncsc", initial_admin=ncsc_admin,
                                     default_entity_name="Ministry of Finance", modules=["ai_assisted_grc"])
    services.provision_tenant(admin, name="Banking Group", identifier="banking-group", initial_admin=bank_admin,
                              default_entity_name="Bank A", modules=["ai_assisted_grc"])
    services.create_membership(admin, tenant=ncsc, user=ncsc_member, roles=[role(RC.READER)], all_entities=True,
                               modules=["ai_assisted_grc"])
    legacy_user = make_user("legacy")
    with selected_tenant(ncsc.pk):
        ids = {row["id"] for row in approver_choices(ncsc_admin)}
        assert str(ncsc_member.pk) in ids
        assert str(bank_admin.pk) not in ids and str(legacy_user.pk) not in ids and str(admin.pk) not in ids
        assert boundary_user(ncsc_admin, ncsc_member.pk) == ncsc_member
        assert boundary_user(ncsc_admin, bank_admin.pk) is None  # an approver from another tenant is refused
    with selected_tenant(None):  # legacy work: tenant-only users are not offered
        ids = {row["id"] for row in approver_choices(legacy_user)}
        assert str(admin.pk) in ids
        assert not {str(ncsc_admin.pk), str(ncsc_member.pk), str(bank_admin.pk)} & ids
        assert not user_in_boundary(legacy_user, bank_admin.pk)


@pytest.mark.django_db
def test_people_unchanged_without_tenants():
    from ai_onboarding.handbook_case import approver_choices

    a, b = make_user("a"), make_user("b")
    assert str(b.pk) in {row["id"] for row in approver_choices(a)}


@pytest.mark.django_db
def test_stored_flow_ids_are_rechecked():  # P3-T15, plan ids
    from ai_onboarding.handbook_case import case_flow
    from ai_onboarding.models import Engagement
    from core.models import ValidationFlow

    requester, approver = make_user("requester"), make_user("approver")
    home, elsewhere = make_folder("Home"), make_folder("Elsewhere")
    case = Engagement.objects.create(folder_id=home.pk, created_by_id=str(requester.pk), title="t", objective="o")
    own = ValidationFlow.objects.create(folder=home, requester=requester, approver=approver)
    foreign = ValidationFlow.objects.create(folder=elsewhere, requester=requester, approver=approver)
    assert case_flow(case, own.pk) == own
    assert case_flow(case, foreign.pk) is None
    assert case_flow(case, None) is None
