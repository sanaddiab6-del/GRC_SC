"""Phase 3 design §5 / P3-T17 (modules part): rule B4. A module is enabled for a request in tenant
T when it is in T's modules AND in the caller's membership modules (Q-P3-13)."""

from __future__ import annotations

import pytest

from core.models import AppliedControl, Asset, TaskTemplate
from core.utils import RoleCodename as RC
from iam.models import Folder, RoleAssignment
from tenancy import services
from tenancy.boundary import selected_tenant
from tenancy.modules import MODULE_MODELS, module_of

from .helpers import can, make_folder, make_platform_admin, make_user, role, token_client

pytestmark = pytest.mark.django_db

ALL = ["compliance", "risk_management", "asset_management", "policy_management",
       "control_management", "dashboards_reports", "ai_assisted_grc"]


@pytest.fixture
def world():
    admin = make_platform_admin()
    full = make_user("full")
    ncsc = services.provision_tenant(
        admin, name="NCSC", identifier="ncsc", initial_admin=full,
        default_entity_name="Ministry of Finance", modules=ALL,
    )
    folder = ncsc.default_entity.folder
    no_assets = make_user("no-assets")
    services.create_membership(admin, tenant=ncsc, user=no_assets, roles=[role(RC.TENANT_ADMINISTRATOR)],
                               all_entities=True, modules=[m for m in ALL if m != "asset_management"])
    controls_only = make_user("controls-only")
    services.create_membership(admin, tenant=ncsc, user=controls_only, roles=[role(RC.TENANT_ADMINISTRATOR)],
                               all_entities=True, modules=[m for m in ALL if m not in ("policy_management", "ai_assisted_grc")])
    asset = Asset.objects.create(name="Server", folder=folder)
    policy = AppliedControl.objects.create(name="Access policy", category="policy", folder=folder)
    control = AppliedControl.objects.create(name="Firewall", category="technical", folder=folder)
    task = TaskTemplate.objects.create(name="Review", folder=folder)
    legacy = make_folder("Legacy domain")
    return dict(admin=admin, ncsc=ncsc, folder=folder, full=full, no_assets=no_assets,
                controls_only=controls_only, asset=asset, policy=policy, control=control, task=task, legacy=legacy)


def _ids(user, model, tenant):
    with selected_tenant(tenant.pk):
        return set(RoleAssignment.get_accessible_object_ids(Folder.get_root_folder(), user, model)[0])


def test_model_map():
    assert module_of("core.asset") == "asset_management"
    assert module_of("ebios_rm.ebiosrmstudy") == "risk_management"
    assert module_of("core.appliedcontrol") == "core.appliedcontrol"
    assert module_of("iam.folder") is None and module_of("core.comment") is None
    assert "audits" not in MODULE_MODELS  # Q-P3-4: no models of its own


def test_membership_level(world):
    w = world
    assert w["asset"].pk in _ids(w["full"], Asset, w["ncsc"])
    assert w["asset"].pk not in _ids(w["no_assets"], Asset, w["ncsc"])
    assert not can(w["no_assets"], "add_asset", w["folder"])
    assert can(w["no_assets"], "add_riskassessment", w["folder"])


def test_tenant_level(world):
    w = world  # tasks_projects is not in the tenant's modules: nobody sees tasks there
    from core.models import TaskTemplate as TT

    assert w["task"].pk not in _ids(w["full"], TT, w["ncsc"])
    assert not can(w["full"], "add_tasktemplate", w["folder"])


def test_policy_and_control_rows(world):
    w = world
    assert {w["policy"].pk, w["control"].pk} <= _ids(w["full"], AppliedControl, w["ncsc"])
    visible = _ids(w["controls_only"], AppliedControl, w["ncsc"])
    assert w["control"].pk in visible and w["policy"].pk not in visible
    from core.models import Policy

    assert w["policy"].pk not in _ids(w["controls_only"], Policy, w["ncsc"])


def test_policy_write_refused_through_the_api(world):
    w = world
    client = token_client(w["controls_only"], w["ncsc"])
    body = {"name": "New policy", "category": "policy", "folder": str(w["folder"].pk)}
    assert client.post("/api/applied-controls/", body, format="json").status_code == 403
    body["category"] = "technical"
    assert client.post("/api/applied-controls/", body, format="json").status_code == 201
    response = client.patch(f"/api/applied-controls/{w['control'].pk}/", {"category": "policy"}, format="json")
    assert response.status_code == 403
    assert AppliedControl.objects.filter(category="policy").count() == 1


def test_endpoints_without_a_model(world):
    w = world
    # ai_assisted_grc not in controls_only's membership: every /api/ai/ path is refused
    refused = "This module is not enabled for you in this tenant."
    response = token_client(w["controls_only"], w["ncsc"]).get("/api/ai/onboarding/case-intake/")
    assert response.status_code == 403 and response.json()["detail"] == refused
    response = token_client(w["full"], w["ncsc"]).get("/api/ai/onboarding/case-intake/")
    assert response.json().get("detail") != refused  # reaches the view (which decides by itself)
    assert token_client(w["full"], w["ncsc"]).get("/api/get_counters/").status_code == 200
    assert token_client(w["controls_only"], w["ncsc"]).get("/api/get_counters/").status_code == 200


def test_legacy_scope_is_unchanged(world):
    w = world
    legacy_asset = Asset.objects.create(name="Legacy server", folder=w["legacy"])
    with selected_tenant(None):
        ids = RoleAssignment.get_accessible_object_ids(Folder.get_root_folder(), w["admin"], Asset)[0]
    assert legacy_asset.pk in ids


def test_published_record_in_a_tenant_ancestor_follows_the_module(world):
    w = world
    published = Asset.objects.create(name="Published", folder=w["ncsc"].folder, is_published=True)
    sub_member = make_user("sub")
    services.create_membership(w["admin"], tenant=w["ncsc"], user=sub_member, roles=[role(RC.READER)],
                               entities=[w["ncsc"].default_entity], modules=["compliance"])
    assert published.pk not in _ids(sub_member, Asset, w["ncsc"])
    services.update_membership(w["admin"], sub_member.tenant_memberships.get(), modules=["asset_management"])
    assert published.pk in _ids(sub_member, Asset, w["ncsc"])
