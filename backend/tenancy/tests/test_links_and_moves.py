"""Multi-tenancy Phase 3 step 7 (design §6 objects, F4, F8; P3-T4, P3-T5, P3-T17 F8 part):
links stay inside one tenant, records and folders do not move across tenants, folders, groups
and role assignments are not created inside a tenant outside the tenancy services, generated
role assignments are read-only, legacy domain creation is atomic."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from rest_framework.exceptions import PermissionDenied

from core.models import AppliedControl, Asset
from core.serializers import AssetWriteSerializer, RoleAssignmentWriteSerializer
from core.utils import RoleCodename as RC
from iam.models import Folder, RoleAssignment, UserGroup
from tenancy import services
from tenancy.boundary import link_allowed
from tenancy.models import MembershipRoleAssignment, TenantEntity

from .helpers import make_folder, make_platform_admin, make_user, role, token_client

pytestmark = pytest.mark.django_db
MODULES = ["compliance", "asset_management", "control_management", "policy_management"]


@pytest.fixture
def world():
    admin = make_platform_admin()
    ncsc_admin, bank_admin = make_user("ncsc-admin"), make_user("bank-admin")
    ncsc = services.provision_tenant(admin, name="NCSC", identifier="ncsc", initial_admin=ncsc_admin,
                                     default_entity_name="Ministry of Finance", modules=MODULES)
    bank = services.provision_tenant(admin, name="Banking Group", identifier="banking-group",
                                     initial_admin=bank_admin, default_entity_name="Bank A", modules=MODULES)
    moh = TenantEntity.objects.create(tenant=ncsc, name="Ministry of Health",
                                      folder=make_folder("Ministry of Health", ncsc.folder))
    legacy = make_folder("Legacy domain")
    mof_folder, bank_folder = ncsc.default_entity.folder, bank.default_entity.folder
    return dict(
        admin=admin, ncsc=ncsc, bank=bank, ncsc_admin=ncsc_admin, bank_admin=bank_admin, moh=moh,
        legacy=legacy, mof_folder=mof_folder, bank_folder=bank_folder,
        mof_asset=Asset.objects.create(name="MoF server", folder=mof_folder),
        moh_asset=Asset.objects.create(name="MoH server", folder=moh.folder),
        bank_asset=Asset.objects.create(name="Bank server", folder=bank_folder),
        legacy_asset=Asset.objects.create(name="Legacy server", folder=legacy),
        bank_control=AppliedControl.objects.create(name="Bank firewall", folder=bank_folder),
        mof_control=AppliedControl.objects.create(name="MoF firewall", folder=mof_folder),
    )


def test_link_rule(world):
    w, root = world, Folder.get_root_folder()
    assert link_allowed(w["mof_folder"].id, w["moh"].folder.id)  # same tenant
    assert link_allowed(w["mof_folder"].id, root.id)  # shared catalogue in the root
    assert not link_allowed(w["mof_folder"].id, w["bank_folder"].id)  # other tenant
    assert not link_allowed(w["mof_folder"].id, w["legacy"].id)  # legacy domain
    assert not link_allowed(w["legacy"].id, w["mof_folder"].id)
    assert link_allowed(w["legacy"].id, make_folder("Other legacy").id)  # legacy unchanged


def test_m2m_link_to_other_tenant_refused_by_api(world):
    w = world
    client = token_client(w["ncsc_admin"], w["ncsc"])
    ok = client.post("/api/assets/", {"name": "New", "folder": str(w["mof_folder"].id), "type": "PR",
                                      "parent_assets": [str(w["moh_asset"].id)]}, format="json")
    assert ok.status_code == 201, ok.content
    refused = client.post("/api/assets/", {"name": "Bad", "folder": str(w["mof_folder"].id), "type": "PR",
                                           "parent_assets": [str(w["bank_asset"].id)]}, format="json")
    assert refused.status_code == 403
    assert not Asset.objects.filter(name="Bad").exists()


def test_fk_link_to_other_tenant_refused_by_api(world):
    w = world
    client = token_client(w["ncsc_admin"], w["ncsc"])
    refused = client.post("/api/comments/", {"text": "x", "applied_control": str(w["bank_control"].id)},
                          format="json")
    assert refused.status_code in (400, 403)
    assert not w["bank_control"].comments.exists()


def test_fk_link_checked_only_when_new_or_changed(world, monkeypatch):
    """Q-P3-16 (b): a new FK target is checked (visible + same tenant); an unchanged one is not."""
    w = world
    serializer = AssetWriteSerializer(context={"request": SimpleNamespace(user=w["ncsc_admin"])})
    with pytest.raises(PermissionDenied):
        serializer._check_fk_links({"folder": w["mof_folder"], "owner_control": w["bank_control"]})
    instance = SimpleNamespace(owner_control_id=w["bank_control"].id, folder_id=w["mof_folder"].id)
    serializer.instance = instance
    serializer._check_fk_links({"owner_control": w["bank_control"]})  # unchanged: not re-checked


def test_record_cannot_move_to_another_tenant(world, monkeypatch):
    w = world
    monkeypatch.setattr(RoleAssignment, "is_access_allowed", staticmethod(lambda **kw: True))
    serializer = AssetWriteSerializer(instance=w["mof_asset"],
                                      context={"request": SimpleNamespace(user=w["ncsc_admin"])})
    assert serializer.validate_folder(w["moh"].folder) == w["moh"].folder  # within NCSC
    for target in (w["bank_folder"], w["legacy"]):
        with pytest.raises(PermissionDenied):
            serializer.validate_folder(target)


def test_folder_creation_inside_a_tenant_refused(world):
    w = world
    admin_client = token_client(w["admin"])
    refused = admin_client.post("/api/folders/", {"name": "Sneaky", "parent_folder": str(w["ncsc"].folder.id)},
                                format="json")
    assert refused.status_code == 403
    tenant_client = token_client(w["ncsc_admin"], w["ncsc"])
    refused = tenant_client.post("/api/folders/", {"name": "Sneaky", "parent_folder": str(w["mof_folder"].id)},
                                 format="json")
    assert refused.status_code == 403
    assert not Folder.objects.filter(name="Sneaky").exists()
    created = admin_client.post("/api/folders/", {"name": "New legacy", "create_iam_groups": True}, format="json")
    assert created.status_code == 201, created.content  # legacy domains unchanged
    assert UserGroup.objects.filter(folder__name="New legacy").exists()


def test_folder_moves_across_tenants_refused(world, monkeypatch):
    from core.serializers import FolderWriteSerializer

    w = world
    monkeypatch.setattr(RoleAssignment, "is_access_allowed", staticmethod(lambda **kw: True))
    ctx = {"request": SimpleNamespace(user=w["admin"])}
    with pytest.raises(PermissionDenied):  # legacy domain into a tenant (DB-2)
        FolderWriteSerializer(instance=w["legacy"], context=ctx).validate_parent_folder(w["ncsc"].folder)
    with pytest.raises(PermissionDenied):  # entity folder keeps its tenant parent (DB-1)
        FolderWriteSerializer(instance=w["moh"].folder, context=ctx).validate_parent_folder(w["mof_folder"])
    with pytest.raises(PermissionDenied):  # tenant folder stays a tenant folder
        FolderWriteSerializer(instance=w["ncsc"].folder, context=ctx).validate_parent_folder(w["legacy"])
    other = make_folder("Other legacy")
    assert FolderWriteSerializer(instance=w["legacy"], context=ctx).validate_parent_folder(other) == other


def test_groups_and_assignments_inside_a_tenant_refused(world):
    w = world
    client = token_client(w["admin"])
    response = client.post("/api/user-groups/", {"name": "g", "folder": str(w["mof_folder"].id)}, format="json")
    assert response.status_code == 403
    reader = role(RC.READER)
    response = client.post("/api/role-assignments/", {
        "role": str(reader.id), "folder": str(Folder.get_root_folder().id), "user": str(w["admin"].id),
        "perimeter_folders": [str(w["mof_folder"].id)], "is_recursive": True}, format="json")
    assert response.status_code == 403
    assert not RoleAssignment.objects.filter(perimeter_folders=w["mof_folder"], user=w["admin"]).exists()


def test_generated_assignments_are_read_only(world):
    w = world
    link = MembershipRoleAssignment.objects.filter(membership__tenant=w["ncsc"]).first()
    generated = link.role_assignment
    recursive = generated.is_recursive
    serializer = RoleAssignmentWriteSerializer(instance=generated,
                                               context={"request": SimpleNamespace(user=w["admin"])})
    with pytest.raises(PermissionDenied):
        serializer.update(generated, {"is_recursive": not recursive})
    with pytest.raises(PermissionDenied):
        serializer.delete(generated)
    for user, tenant in ((w["admin"], None), (w["ncsc_admin"], w["ncsc"])):
        client = token_client(user, tenant)
        assert client.delete(f"/api/role-assignments/{generated.id}/").status_code in (403, 404)
        assert client.patch(f"/api/role-assignments/{generated.id}/", {"is_recursive": not recursive},
                            format="json").status_code in (403, 404)
    generated.refresh_from_db()
    assert generated.is_recursive is recursive


def test_f8_legacy_domain_creation_is_atomic(world, monkeypatch):
    w = world

    def boom(folder):
        raise RuntimeError("group creation failed")

    monkeypatch.setattr(Folder, "create_default_ug_and_ra", staticmethod(boom))
    client = token_client(w["admin"])
    client.raise_request_exception = False
    response = client.post("/api/folders/", {"name": "Half made", "create_iam_groups": True}, format="json")
    assert response.status_code >= 500
    assert not Folder.objects.filter(name="Half made").exists()
