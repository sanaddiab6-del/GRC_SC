"""Phase 3 design §3: rules B1-B3, B5, B7 and F11 inside the RBAC engine (unit level; the API
sweeps are in test_isolation_api.py)."""

from __future__ import annotations

import pytest
from django.contrib.auth.models import Permission

from core.models import Asset, Threat
from core.utils import RoleCodename as RC
from iam.models import Folder, RoleAssignment, UserGroup
from tenancy import services
from tenancy.boundary import invalidate_tenancy_cache, selected_tenant
from tenancy.models import Tenant, TenantEntity, TenantMembership

from .helpers import can, make_folder, make_platform_admin, make_user, role

pytestmark = pytest.mark.django_db


@pytest.fixture
def world():
    admin = make_platform_admin()
    ncsc_admin, bank_admin = make_user("ncsc-admin"), make_user("bank-admin")
    ncsc = services.provision_tenant(
        admin, name="NCSC", identifier="ncsc", initial_admin=ncsc_admin,
        default_entity_name="Ministry of Finance", modules=["compliance", "asset_management"],
    )
    bank = services.provision_tenant(
        admin, name="Banking Group", identifier="banking-group", initial_admin=bank_admin,
        default_entity_name="Bank A", modules=["compliance", "asset_management"],
    )
    mof = ncsc.default_entity
    moh = TenantEntity.objects.create(tenant=ncsc, name="Ministry of Health", folder=make_folder("Ministry of Health", ncsc.folder))
    mof_user = make_user("mof")
    services.create_membership(admin, tenant=ncsc, user=mof_user, roles=[role(RC.ANALYST)], entities=[mof], modules=["asset_management"])
    both = make_user("both")
    services.create_membership(admin, tenant=ncsc, user=both, roles=[role(RC.READER)], all_entities=True, modules=["asset_management"])
    services.create_membership(admin, tenant=bank, user=both, roles=[role(RC.READER)], entities=[bank.default_entity], modules=["asset_management"])
    legacy = make_folder("Legacy domain")
    legacy_user = make_user("legacy")
    group = UserGroup.objects.create(name="legacy-dm", folder=legacy)
    ra = RoleAssignment.objects.create(user_group=group, role=role(RC.DOMAIN_MANAGER), folder=legacy, is_recursive=True)
    ra.perimeter_folders.add(legacy)
    group.user_set.add(legacy_user)
    assets = {
        name: Asset.objects.create(name=f"{name} server", folder=folder)
        for name, folder in (("mof", mof.folder), ("moh", moh.folder), ("bank", bank.default_entity.folder), ("legacy", legacy))
    }
    return dict(admin=admin, ncsc=ncsc, bank=bank, mof=mof, moh=moh, ncsc_admin=ncsc_admin, bank_admin=bank_admin,
                mof_user=mof_user, both=both, legacy=legacy, legacy_user=legacy_user, assets=assets)


def _assets(user, tenant=None):
    with selected_tenant(getattr(tenant, "pk", tenant)):
        ids = RoleAssignment.get_accessible_object_ids(Folder.get_root_folder(), user, Asset)[0]
    return {a.name.split()[0] for a in Asset.objects.filter(id__in=ids)}


def test_b1_platform_administrator_reaches_no_tenant_folder(world):  # F2
    w = world
    assert _assets(w["admin"]) == {"legacy"}
    assert _assets(w["admin"], w["ncsc"]) == set()  # even if a selection were forced
    for folder in (w["ncsc"].folder, w["mof"].folder, w["moh"].folder):
        assert not can(w["admin"], "view_asset", folder)
        assert not can(w["admin"], "view_folder", folder)
    assert can(w["admin"], "view_asset", w["legacy"])  # legacy domains unchanged (D4)


def test_b1_hand_made_assignment_or_group_in_a_tenant_folder_grants_nothing(world):
    w = world
    intruder = make_user("intruder")
    ra = RoleAssignment.objects.create(user=intruder, role=role(RC.DOMAIN_MANAGER), folder=w["ncsc"].folder, is_recursive=True)
    ra.perimeter_folders.add(w["ncsc"].folder)
    group = UserGroup.objects.create(name="in-tenant", folder=w["ncsc"].folder)
    gra = RoleAssignment.objects.create(user_group=group, role=role(RC.READER), folder=w["ncsc"].folder, is_recursive=True)
    gra.perimeter_folders.add(w["ncsc"].folder)
    group.user_set.add(intruder)
    assert _assets(intruder, w["ncsc"]) == set()
    assert not can(intruder, "view_asset", w["mof"].folder)


def test_b3_members_see_their_tenant_only_when_it_is_selected(world):
    w = world
    assert _assets(w["ncsc_admin"]) == set()  # nothing selected
    assert _assets(w["ncsc_admin"], w["ncsc"]) == {"mof", "moh"}
    assert _assets(w["ncsc_admin"], w["bank"]) == set()
    assert not can(w["ncsc_admin"], "view_asset", w["mof"].folder, tenant=None)
    assert can(w["ncsc_admin"], "change_asset", w["moh"].folder)


def test_b3_two_tenant_user_sees_one_tenant_at_a_time(world):
    w = world
    assert _assets(w["both"], w["ncsc"]) == {"mof", "moh"}
    assert _assets(w["both"], w["bank"]) == {"bank"}
    assert _assets(w["both"]) == set()


def test_b3_selected_tenant_hides_legacy_domains(world):
    w = world
    assert _assets(w["legacy_user"]) == {"legacy"}
    assert _assets(w["legacy_user"], w["ncsc"]) == set()
    assert not can(w["legacy_user"], "view_asset", w["legacy"], tenant=w["ncsc"])


def test_entity_scope_and_cross_tenant(world):  # §13 MoF vs MoH; Banking vs NCSC
    w = world
    assert _assets(w["mof_user"], w["ncsc"]) == {"mof"}
    assert not can(w["mof_user"], "view_asset", w["moh"].folder)
    assert not can(w["bank_admin"], "view_asset", w["mof"].folder)
    assert not can(w["ncsc_admin"], "view_asset", w["bank"].default_entity.folder)


def test_b2_inactive_membership_counts_for_nothing_even_if_rows_remain(world):
    w = world
    # simulate a generated row that is still present while the membership is already suspended
    TenantMembership.objects.filter(user=w["mof_user"]).update(status="suspended")
    invalidate_tenancy_cache()
    assert RoleAssignment.objects.filter(user=w["mof_user"]).exists()
    assert _assets(w["mof_user"], w["ncsc"]) == set()
    Tenant.objects.filter(pk=w["ncsc"].pk).update(status="suspended")
    TenantMembership.objects.filter(user=w["mof_user"]).update(status="active")
    invalidate_tenancy_cache()
    assert _assets(w["mof_user"], w["ncsc"]) == set()


def test_b5_shared_catalogue_in_the_root_stays_visible(world):
    w = world  # mof_user has no risk_management module: shared threats stay visible (Q-P3-5)
    threat = Threat.objects.create(name="Phishing", folder=Folder.get_root_folder())
    with selected_tenant(w["ncsc"].pk):
        ids = RoleAssignment.get_accessible_object_ids(Folder.get_root_folder(), w["mof_user"], Threat)[0]
    assert threat.id in ids


def test_folder_ids_and_ui_permissions_follow_the_boundary(world):
    w = world
    tenant_folders = {str(f) for f in (w["ncsc"].folder_id, w["mof"].folder_id, w["moh"].folder_id, w["bank"].folder_id)}
    admin_folders = RoleAssignment.get_accessible_folder_ids(Folder.get_root_folder(), w["admin"], Folder.ContentType.DOMAIN)
    assert tenant_folders.isdisjoint({str(f) for f in admin_folders})
    assert tenant_folders.isdisjoint(RoleAssignment.get_permissions_per_folder(w["admin"], recursive=True))
    with selected_tenant(w["ncsc"].pk):
        mine = RoleAssignment.get_permissions_per_folder(w["mof_user"], recursive=True)
    assert set(mine) == {str(w["mof"].folder_id)}


def test_f11_filtering_labels_only_inside_the_callers_scope(world):
    w = world
    perm = Permission.objects.get(codename="add_filteringlabel")
    with selected_tenant(w["ncsc"].pk):
        assert RoleAssignment.is_access_allowed(w["mof_user"], perm, w["moh"].folder)  # same tenant: as before
        assert not RoleAssignment.is_access_allowed(w["mof_user"], perm, w["bank"].default_entity.folder)
        assert not RoleAssignment.is_access_allowed(w["mof_user"], perm, w["legacy"])
    with selected_tenant(None):
        assert RoleAssignment.is_access_allowed(w["legacy_user"], perm, w["legacy"])
        assert not RoleAssignment.is_access_allowed(w["legacy_user"], perm, w["mof"].folder)


def test_b7_tenancy_administration_models_stay_reachable(world):
    w = world
    from tenancy.models import Tenant as T

    ids = RoleAssignment.get_accessible_object_ids(Folder.get_root_folder(), w["admin"], T)[0]
    assert set(ids) == {w["ncsc"].pk, w["bank"].pk}
    ids = RoleAssignment.get_accessible_object_ids(Folder.get_root_folder(), w["ncsc_admin"], T)[0]
    assert set(ids) == {w["ncsc"].pk}


def _users(caller, tenant=None, model=None):
    from core.models import Actor
    from iam.models import User

    model = model or User
    with selected_tenant(getattr(tenant, "pk", tenant)):
        ids = RoleAssignment.get_accessible_object_ids(Folder.get_root_folder(), caller, model)[0]
    if model is Actor:
        return set(Actor.objects.filter(id__in=ids, user__isnull=False).values_list("user_id", flat=True))
    return set(ids)


def test_b6_user_directory(world):  # F5
    w = world
    ncsc_members = {w["ncsc_admin"].pk, w["mof_user"].pk, w["both"].pk}
    tenant_only = ncsc_members | {w["bank_admin"].pk}
    # a tenant selected: that tenant's members (and the caller) only
    assert _users(w["ncsc_admin"], w["ncsc"]) == ncsc_members
    assert _users(w["bank_admin"], w["bank"]) == {w["bank_admin"].pk, w["both"].pk}
    # no tenant selected: a legacy user no longer sees users who belong only to tenants
    legacy_view = _users(w["legacy_user"])
    assert legacy_view.isdisjoint(tenant_only) and w["admin"].pk in legacy_view
    # the platform administrator keeps the whole directory (initial administrator, X1)
    assert tenant_only <= _users(w["admin"])
    # actors follow the same rule
    from core.models import Actor

    assert _users(w["ncsc_admin"], w["ncsc"], Actor) <= ncsc_members
    assert _users(w["legacy_user"], None, Actor).isdisjoint(tenant_only)
