"""Multi-tenancy Phase 4, step 2: entity management (design docs/multi_tenant_phase4_design.md §3,
§8; P4-T1 creation, P4-T2 rename, P4-T3 status and rule E2, P4-T5 assigning authorized users)."""

from __future__ import annotations

import pytest
from auditlog.models import LogEntry
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied

from core.models import Asset
from core.utils import RoleCodename as RC
from iam.models import Folder
from iam.snapshot_cache import CacheRegistry, VersionStore
from tenancy import services
from tenancy.boundary import TENANCY_CACHE_KEY, get_tenancy_state
from tenancy.models import TenantEntity

from .helpers import can, make_platform_admin, make_user, role, token_client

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
    return dict(admin=admin, ncsc=ncsc, bank=bank, mof=ncsc.default_entity, ncsc_admin=ncsc_admin,
                bank_admin=bank_admin)


def _member(w, tenant, roles, entities=(), all_entities=False):
    user = make_user("member")
    services.create_membership(w["admin"], tenant=tenant, user=user, roles=[role(r) for r in roles],
                               entities=list(entities), all_entities=all_entities, modules=MODULES)
    return user


def _create(user, tenant_header, tenant, name):
    return token_client(user, tenant_header).post(
        "/api/tenancy/entities/", {"tenant": str(tenant.pk), "name": name}, format="json")


def _assets(user, tenant):
    response = token_client(user, tenant).get("/api/assets/")
    assert response.status_code == 200
    return {a["name"] for a in response.json()["results"]}


# ------------------------------------------------------------------------------- P4-T1 creation

def test_tenant_administrator_creates_an_entity_with_its_folder_and_audit(w):
    response = _create(w["ncsc_admin"], w["ncsc"], w["ncsc"], "Ministry of Health")
    assert response.status_code == 201, response.content
    entity = TenantEntity.objects.get(pk=response.json()["id"])
    assert entity.tenant == w["ncsc"] and entity.status == "active"
    assert entity.folder.parent_folder == w["ncsc"].folder and entity.folder.name == "Ministry of Health"
    entry = LogEntry.objects.get(content_type=ContentType.objects.get_for_model(TenantEntity),
                                 object_pk=str(entity.pk), action=LogEntry.Action.CREATE)
    assert entry.actor == w["ncsc_admin"] and entry.additional_data["tenant_id"] == str(w["ncsc"].pk)
    duplicate = _create(w["ncsc_admin"], w["ncsc"], w["ncsc"], "ministry of health")
    assert duplicate.status_code == 400


def test_platform_administrator_may_create_an_entity(w):  # Q-P4-2
    assert _create(w["admin"], None, w["ncsc"], "Ministry of Health").status_code == 201


def test_others_may_not_create_an_entity(w):
    entity_admin = _member(w, w["ncsc"], [RC.ENTITY_ADMINISTRATOR], entities=[w["mof"]])
    reader = _member(w, w["ncsc"], [RC.READER], all_entities=True)
    for user, header in ((entity_admin, w["ncsc"]), (reader, w["ncsc"]), (w["bank_admin"], w["bank"])):
        assert _create(user, header, w["ncsc"], "Ministry of Health").status_code == 403
    assert not TenantEntity.objects.filter(name="Ministry of Health").exists()


def test_creation_is_atomic(w, monkeypatch):
    folders = Folder.objects.count()

    def fail(**kwargs):
        raise RuntimeError("injected failure after the folder")

    monkeypatch.setattr(TenantEntity.objects, "create", fail)
    with pytest.raises(RuntimeError):
        services.create_entity(w["ncsc_admin"], tenant=w["ncsc"], name="Ministry of Health")
    assert Folder.objects.count() == folders
    assert not Folder.objects.filter(name="Ministry of Health").exists()


# --------------------------------------------------------------------------------- P4-T2 rename

def test_rename_changes_entity_and_folder_and_no_tenant_change(w):
    client = token_client(w["ncsc_admin"], w["ncsc"])
    url = f"/api/tenancy/entities/{w['mof'].pk}/"
    assert client.patch(url, {"name": "Finance Ministry"}, format="json").status_code == 200
    w["mof"].refresh_from_db()
    assert w["mof"].name == "Finance Ministry" and w["mof"].folder.name == "Finance Ministry"
    assert client.patch(url, {"name": "X", "tenant": str(w["bank"].pk)}, format="json").status_code == 400
    assert client.put(url, {"name": "X"}, format="json").status_code == 405
    w["mof"].refresh_from_db()
    assert w["mof"].tenant == w["ncsc"] and w["mof"].name == "Finance Ministry"
    other = token_client(w["bank_admin"], w["bank"]).patch(url, {"name": "Mine"}, format="json")
    assert other.status_code == 404


# ------------------------------------------------------------------------- P4-T3 status and E2

@pytest.fixture
def two_ministries(w):
    moh = services.create_entity(w["admin"], tenant=w["ncsc"], name="Ministry of Health")
    Asset.objects.create(name="MoF server", folder=w["mof"].folder)
    Asset.objects.create(name="MoH server", folder=moh.folder)
    moh_user = _member(w, w["ncsc"], [RC.READER], entities=[moh])
    return dict(moh=moh, moh_user=moh_user)


def test_suspending_an_entity_removes_access_for_everyone_and_reactivation_restores_it(w, two_ministries):
    moh, moh_user, ncsc, admin = two_ministries["moh"], two_ministries["moh_user"], w["ncsc"], w["ncsc_admin"]
    assert _assets(admin, ncsc) == {"MoF server", "MoH server"}
    assert _assets(moh_user, ncsc) == {"MoH server"}
    moh_asset = Asset.objects.get(name="MoH server")

    for status in ("suspended", "archived"):
        services.set_entity_status(w["admin"], moh, status)
        assert _assets(admin, ncsc) == {"MoF server"}  # tenant-wide administrator too (E2)
        assert _assets(moh_user, ncsc) == set()
        assert token_client(moh_user, ncsc).get(f"/api/assets/{moh_asset.pk}/").status_code == 404
        assert not can(admin, "view_asset", moh.folder)
        found = token_client(admin, ncsc).get("/api/assets/", {"search": "MoH"}).json()["results"]
        assert found == []  # search
        metrics = token_client(admin, ncsc).get("/api/get_metrics/", {"folder": str(moh.folder_id)})
        assert metrics.status_code == 404  # counters for the suspended entity
        # E3: the entity row stays reachable for its administrators
        assert token_client(admin, ncsc).get(f"/api/tenancy/entities/{moh.pk}/").status_code == 200
        services.set_entity_status(w["admin"], moh, "active")  # E4
        assert _assets(admin, ncsc) == {"MoF server", "MoH server"}
        assert _assets(moh_user, ncsc) == {"MoH server"}
        assert token_client(admin, ncsc).get("/api/get_metrics/", {"folder": str(moh.folder_id)}).status_code == 200


def test_status_rules_who_and_default_entity(w, two_ministries):
    moh, admin = two_ministries["moh"], w["ncsc_admin"]
    client = token_client(admin, w["ncsc"])
    url = f"/api/tenancy/entities/{moh.pk}/status/"
    assert client.post(url, {"status": "suspended"}, format="json").status_code == 200
    assert client.post(url, {"status": "active"}, format="json").status_code == 200
    assert client.post(url, {"status": "closed"}, format="json").status_code == 400
    assert client.post(url, {"status": "archived"}, format="json").status_code == 200
    assert client.post(url, {"status": "active"}, format="json").status_code == 403  # Q-P4-3
    with pytest.raises(PermissionDenied):
        services.set_entity_status(admin, moh, "suspended")
    services.set_entity_status(w["admin"], moh, "active")  # the platform administrator may
    reader = _member(w, w["ncsc"], [RC.READER], all_entities=True)
    # a Reader cannot see entity rows at all, so the refusal is a 404 (no existence leak)
    assert token_client(reader, w["ncsc"]).post(url, {"status": "suspended"}, format="json").status_code == 404
    moh.refresh_from_db()
    assert moh.status == "active"
    # E5 (Q-P4-4): the default entity has no special rule
    assert client.post(f"/api/tenancy/entities/{w['mof'].pk}/status/", {"status": "suspended"},
                       format="json").status_code == 200
    assert _assets(admin, w["ncsc"]) == {"MoH server"}


def test_entity_status_reaches_another_process_through_the_cache_version(w, two_ministries):
    moh, admin = two_ministries["moh"], w["ncsc_admin"]
    assert can(admin, "view_asset", moh.folder)  # this process holds a warm snapshot
    TenantEntity.objects.filter(pk=moh.pk).update(status="suspended")  # another process's write ...
    VersionStore.bump(TENANCY_CACHE_KEY)  # ... and its version bump
    CacheRegistry._last_fetched_at = None  # the 500 ms version memo window has passed
    assert get_tenancy_state().entity_folder_status[moh.folder_id] == "suspended"
    assert not can(admin, "view_asset", moh.folder)


def test_every_entity_write_bumps_the_cache(w, two_ministries):
    moh = two_ministries["moh"]
    assert get_tenancy_state().entity_folder_status[moh.folder_id] == "active"
    services.set_entity_status(w["admin"], moh, "suspended")
    assert get_tenancy_state().entity_folder_status[moh.folder_id] == "suspended"


# --------------------------------------------------------------------- P4-T5 authorized users

def test_assigning_an_authorized_user_to_an_entity(w, two_ministries):
    moh = two_ministries["moh"]
    mof_user = _member(w, w["ncsc"], [RC.READER], entities=[w["mof"]])
    assert _assets(mof_user, w["ncsc"]) == {"MoF server"}
    membership = mof_user.tenant_memberships.get()
    client = token_client(w["ncsc_admin"], w["ncsc"])
    response = client.patch(f"/api/tenancy/memberships/{membership.pk}/",
                            {"entities": [str(w["mof"].pk), str(moh.pk)]}, format="json")
    assert response.status_code == 200, response.content
    assert _assets(mof_user, w["ncsc"]) == {"MoF server", "MoH server"}
    covering = client.get("/api/tenancy/memberships/", {"entity": str(moh.pk)}).json()["results"]
    assert str(membership.pk) in {str(m["id"]) for m in covering}
    assert str(mof_user.tenant_memberships.get().pk) in {
        str(m["id"]) for m in client.get("/api/tenancy/memberships/", {"entity": str(w["mof"].pk)}).json()["results"]}
    assert client.get("/api/tenancy/memberships/", {"entity": "not-a-uuid"}).json()["results"] == []
    # a Banking Group membership cannot be scoped to an NCSC entity
    bank_membership = w["bank_admin"].tenant_memberships.get()
    refused = token_client(w["admin"]).patch(f"/api/tenancy/memberships/{bank_membership.pk}/",
                                             {"all_entities": False, "entities": [str(moh.pk)]}, format="json")
    assert refused.status_code == 400
