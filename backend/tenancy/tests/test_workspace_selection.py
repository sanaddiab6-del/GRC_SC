"""Multi-tenancy Phase 6, step 1 (design docs/multi_tenant_phase6_design.md §3.2-§3.4):
P6-T2 entity selection header, P6-T4 refusal codes.

The entity is a request like the tenant: validated by the middleware on every call (selected
tenant, active entity, inside the caller's membership scope), otherwise 403. A valid entity only
narrows what the tenant selection already allows."""

from __future__ import annotations

import uuid

import pytest
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory

from core.context import focus_folder_id_var, selected_tenant_var
from core.models import Asset, ComplianceAssessment, Framework
from core.utils import RoleCodename as RC
from iam.models import Folder
from tenancy import services
from tenancy.middleware import (
    CODE_ENTITY,
    CODE_MODULE,
    CODE_TENANT,
    TENANT_EXEMPT_PATHS,
    TenantContextMiddleware,
)

from .helpers import make_platform_admin, make_user, role, token_client

pytestmark = pytest.mark.django_db

MODULES = ["compliance", "asset_management", "dashboards_reports"]


@pytest.fixture
def w():
    admin = make_platform_admin()
    ncsc_admin, bank_admin = make_user("ncsc-admin"), make_user("bank-admin")
    ncsc = services.provision_tenant(admin, name="NCSC", identifier="ncsc", initial_admin=ncsc_admin,
                                     default_entity_name="Ministry of Finance", modules=MODULES)
    bank = services.provision_tenant(admin, name="Banking Group", identifier="banking-group",
                                     initial_admin=bank_admin, default_entity_name="Bank A", modules=MODULES)
    mof = ncsc.default_entity
    moh = services.create_entity(admin, tenant=ncsc, name="Ministry of Health")
    for entity, tag in ((mof, "MoF"), (moh, "MoH"), (bank.default_entity, "Bank A")):
        Asset.objects.create(name=f"{tag} asset", folder=entity.folder)

    def member(tenant, roles, entities=(), all_entities=False, modules=MODULES):
        user = make_user("member")
        membership = services.create_membership(
            admin, tenant=tenant, user=user, roles=[role(r) for r in roles], entities=list(entities),
            all_entities=all_entities, modules=modules)
        return user, membership

    mof_user, mof_membership = member(ncsc, [RC.READER], entities=[mof])
    both, _ = member(ncsc, [RC.READER], all_entities=True)
    services.create_membership(admin, tenant=bank, user=both, roles=[role(RC.READER)], all_entities=True,
                               modules=MODULES)
    no_assets, _ = member(ncsc, [RC.READER], all_entities=True, modules=["compliance"])
    return dict(admin=admin, ncsc=ncsc, bank=bank, mof=mof, moh=moh, bank_a=bank.default_entity,
                ncsc_admin=ncsc_admin, mof_user=mof_user, mof_membership=mof_membership, both=both,
                no_assets=no_assets, member=member)


def client(user, tenant=None, entity=None):
    c = token_client(user, tenant)
    if entity is not None:
        c.defaults["HTTP_X_ENTITY_ID"] = str(getattr(entity, "pk", entity))
    return c


def assets(user, tenant=None, entity=None):
    response = client(user, tenant, entity).get("/api/assets/")
    assert response.status_code == 200, response.content
    return {a["name"] for a in response.json()["results"]}


def refusal(response, code):
    assert response.status_code == 403, response.content
    body = response.json()
    assert body["code"] == code and body["detail"]
    return body["detail"]


# ------------------------------------------------------------------- P6-T2 valid entity narrows

def test_entity_narrows_every_result_to_that_entity(w):
    admin, ncsc = w["ncsc_admin"], w["ncsc"]
    assert assets(admin, ncsc) == {"MoF asset", "MoH asset"}
    assert assets(admin, ncsc, w["mof"]) == {"MoF asset"}
    assert assets(admin, ncsc, w["moh"]) == {"MoH asset"}
    # a two-tenant user: the same entity header is meaningful only inside its own tenant
    assert assets(w["both"], w["bank"], w["bank_a"]) == {"Bank A asset"}
    assert assets(w["both"], ncsc, w["mof"]) == {"MoF asset"}


def test_entity_never_widens(w):
    """S2: with an entity, results are a subset of the tenant-only results, which are a subset of
    what the membership grants. The MoF-only user gets the same with or without MoF selected."""
    for user in (w["ncsc_admin"], w["mof_user"], w["both"]):
        whole = assets(user, w["ncsc"])
        for entity in (w["mof"], w["moh"]):
            response = client(user, w["ncsc"], entity).get("/api/assets/")
            if response.status_code == 200:
                assert {a["name"] for a in response.json()["results"]} <= whole
    assert assets(w["mof_user"], w["ncsc"]) == assets(w["mof_user"], w["ncsc"], w["mof"]) == {"MoF asset"}


def test_object_outside_the_selected_entity_is_not_found(w):
    moh_asset = Asset.objects.get(name="MoH asset")
    c = client(w["ncsc_admin"], w["ncsc"], w["mof"])
    assert c.get(f"/api/assets/{moh_asset.pk}/").status_code == 404
    assert c.patch(f"/api/assets/{moh_asset.pk}/", {"name": "x"}, format="json").status_code in (403, 404)
    assert Asset.objects.get(pk=moh_asset.pk).name == "MoH asset"


def test_create_with_a_shared_framework_works_with_an_entity_selected(w):
    """Design §3.2: shared catalogues in the root stay reachable with an entity selected."""
    framework = Framework.objects.create(name="Shared framework", folder=Folder.get_root_folder(),
                                         is_published=True)
    c = client(w["ncsc_admin"], w["ncsc"], w["mof"])
    perimeter = c.post("/api/perimeters/", {"name": "MoF perimeter", "folder": str(w["mof"].folder_id)},
                       format="json")
    assert perimeter.status_code == 201, perimeter.content
    created = c.post("/api/compliance-assessments/", {
        "name": "MoF assessment", "perimeter": perimeter.json()["id"], "framework": str(framework.pk),
    }, format="json")
    assert created.status_code == 201, created.content
    assessment = ComplianceAssessment.objects.get(pk=created.json()["id"])
    assert assessment.folder_id == w["mof"].folder_id
    # and a record cannot be created in the other entity while MoF is selected
    refused = c.post("/api/perimeters/", {"name": "x", "folder": str(w["moh"].folder_id)}, format="json")
    assert refused.status_code in (400, 403, 404)


# ------------------------------------------------------------------- P6-T2 invalid entity: 403

@pytest.mark.parametrize("case", [
    "garbage", "unknown", "other_tenant", "outside_scope", "suspended", "archived", "no_tenant_header",
    "tenant_folder",
])
def test_invalid_or_unauthorized_entity_is_refused(w, case):
    user, tenant, entity = w["mof_user"], w["ncsc"], str(w["mof"].pk)
    if case == "garbage":
        entity = "not-a-uuid"
    elif case == "unknown":
        entity = str(uuid.uuid4())
    elif case == "other_tenant":
        user, entity = w["both"], str(w["bank_a"].pk)  # both is a Bank member, but NCSC is selected
    elif case == "outside_scope":
        entity = str(w["moh"].pk)
    elif case in ("suspended", "archived"):
        services.set_entity_status(w["admin"], w["mof"], case)
    elif case == "no_tenant_header":
        tenant = None
    elif case == "tenant_folder":
        entity = str(w["ncsc"].pk)  # a tenant id is not an entity
    refusal(client(user, tenant, entity).get("/api/assets/"), CODE_ENTITY)


def test_scope_change_takes_effect_on_the_next_request(w):
    c = client(w["mof_user"], w["ncsc"], w["moh"])
    refusal(c.get("/api/assets/"), CODE_ENTITY)
    services.update_membership(w["admin"], w["mof_membership"], entities=[w["mof"], w["moh"]])
    assert assets(w["mof_user"], w["ncsc"], w["moh"]) == {"MoH asset"}


def test_tenant_refusal_comes_before_the_entity(w):
    services.set_membership_status(w["admin"], w["mof_membership"], "suspended")
    refusal(client(w["mof_user"], w["ncsc"], w["mof"]).get("/api/assets/"), CODE_TENANT)


def test_platform_administrator_cannot_select_an_entity(w):
    refusal(client(w["admin"], w["ncsc"], w["mof"]).get("/api/assets/"), CODE_TENANT)
    refusal(client(w["admin"], None, w["mof"]).get("/api/assets/"), CODE_ENTITY)


# ------------------------------------------------------------------- middleware unit behaviour

def _run(path="/api/assets/", user=None, tenant=None, entity=None, focus=None):
    seen = {}

    def get_response(request):
        seen["tenant"] = selected_tenant_var.get()
        seen["focus"] = focus_folder_id_var.get()
        return "passed"

    extra = {}
    if tenant is not None:
        extra["HTTP_X_TENANT_ID"] = str(tenant)
    if entity is not None:
        extra["HTTP_X_ENTITY_ID"] = str(entity)
    request = RequestFactory().get(path, **extra)
    request.user = user or AnonymousUser()
    token = focus_folder_id_var.set(focus)
    try:
        response = TenantContextMiddleware(get_response)(request)
        after = focus_folder_id_var.get()
    finally:
        focus_folder_id_var.reset(token)
    return response, seen.get("tenant"), seen.get("focus"), after


def test_entity_sets_the_focus_for_the_request_only(w):
    legacy_focus = uuid.uuid4()
    response, tenant, focus, after = _run(user=w["mof_user"], tenant=w["ncsc"].pk, entity=w["mof"].pk,
                                          focus=legacy_focus)
    assert response == "passed" and tenant == w["ncsc"].pk and focus == w["mof"].folder_id
    assert after == legacy_focus  # restored after the request


def test_without_entity_the_focus_is_untouched(w):
    legacy_focus = uuid.uuid4()
    response, tenant, focus, _ = _run(user=w["mof_user"], tenant=w["ncsc"].pk, focus=legacy_focus)
    assert response == "passed" and focus == legacy_focus


def test_unauthenticated_entity_header_reaches_the_views_without_selection(w):
    response, tenant, focus, _ = _run(tenant=w["ncsc"].pk, entity=w["mof"].pk)
    assert response == "passed" and tenant is None and focus is None


def test_exempt_paths_ignore_both_headers(w):
    response, tenant, focus, _ = _run("/api/csrf/", user=w["mof_user"], tenant="x", entity="y")
    assert response == "passed" and tenant is None and focus is None


# ------------------------------------------------------------------- P6-T4 refusal codes, exempt list

def test_refusals_keep_status_and_message_and_carry_a_code(w):
    assert refusal(client(w["mof_user"], w["bank"]).get("/api/assets/"), CODE_TENANT) == \
        "You do not have access to this tenant."
    response = token_client(w["mof_user"]).get("/api/assets/", HTTP_X_TENANT_ID="nope")
    assert refusal(response, CODE_TENANT) == "Invalid tenant identifier."
    assert refusal(client(w["mof_user"], w["ncsc"], w["moh"]).get("/api/assets/"), CODE_ENTITY) == \
        "You do not have access to this entity."
    # module refusal (endpoint without a model, design Phase 3 §5.2): same status and message
    response = client(w["no_assets"], w["ncsc"]).get("/api/ai/onboarding/case-intake/")
    assert refusal(response, CODE_MODULE) == "This module is not enabled for you in this tenant."


def test_current_user_is_no_longer_exempt_but_the_others_are():
    from core.focus_middleware import FOCUS_MODE_EXEMPT_PATHS

    assert "/api/iam/current-user/" in FOCUS_MODE_EXEMPT_PATHS  # focus list unchanged
    assert "/api/iam/current-user/" not in TENANT_EXEMPT_PATHS
    assert set(TENANT_EXEMPT_PATHS) == set(FOCUS_MODE_EXEMPT_PATHS) - {"/api/iam/current-user/"}


def test_current_user_validates_the_header(w):
    assert client(w["mof_user"], w["ncsc"]).get("/api/iam/current-user/").status_code == 200
    refusal(client(w["mof_user"], w["bank"]).get("/api/iam/current-user/"), CODE_TENANT)
    refusal(client(w["mof_user"], w["ncsc"], w["moh"]).get("/api/iam/current-user/"), CODE_ENTITY)
    assert client(w["mof_user"]).get("/api/iam/current-user/").status_code == 200
