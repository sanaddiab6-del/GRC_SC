"""Multi-tenancy Phase 4, step 4: positions and assignments (design docs/multi_tenant_phase4_design.md
§5, §7, §8; P4-T8 positions and assignments, P4-T9 a position grants nothing)."""

from __future__ import annotations

import re
import uuid
from pathlib import Path

import pytest
from django.apps import apps
from django.contrib.auth.models import Permission
from django.db import IntegrityError, connection, transaction

from ai_onboarding.handbook_case import approver_choices
from core.utils import RoleCodename as RC
from iam.models import Folder, RoleAssignment, UserGroup
from tenancy import services
from tenancy.boundary import selected_tenant
from tenancy.models import OrganizationalUnit, Position, PositionAssignment

from .helpers import make_platform_admin, make_user, role, token_client

pytestmark = pytest.mark.django_db

MODULES = ["compliance", "asset_management", "risk_management"]
SIX = ["Chief Information Security Officer", "Risk Manager", "Compliance Officer", "IT Manager",
       "Internal Auditor", "Control Owner"]  # the §2 examples (Q-P4-12: test data only)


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
    with selected_tenant(ncsc.pk):
        mof_cyber = services.create_unit(ncsc_admin, entity=mof, name="Cybersecurity")
        moh_it = services.create_unit(ncsc_admin, entity=moh, name="IT")
        mof_ciso = services.create_position(ncsc_admin, entity=mof, name=SIX[0])
        moh_ciso = services.create_position(ncsc_admin, entity=moh, name=SIX[0])
    mof_user = make_user("mof-user")
    services.create_membership(admin, tenant=ncsc, user=mof_user, roles=[role(RC.READER)],
                               entities=[mof], modules=MODULES)
    return dict(admin=admin, ncsc=ncsc, bank=bank, mof=mof, moh=moh, ncsc_admin=ncsc_admin,
                bank_admin=bank_admin, mof_cyber=mof_cyber, moh_it=moh_it, mof_ciso=mof_ciso,
                moh_ciso=moh_ciso, mof_user=mof_user, mof_membership=mof_user.tenant_memberships.get())


def _ids(**objs):
    return {k: str(v.pk) for k, v in objs.items()}


def _assign(user, tenant, **objs):
    return token_client(user, tenant).post("/api/tenancy/position-assignments/", _ids(**objs), format="json")


def _list(user, tenant, route, **params):
    response = token_client(user, tenant).get(f"/api/tenancy/{route}/", params)
    assert response.status_code == 200, response.content
    return {r["id"] for r in response.json()["results"]}


def _raw(sql, params):
    with pytest.raises(IntegrityError), transaction.atomic(), connection.cursor() as cursor:
        cursor.execute(sql, params)


# ---------------------------------------------------------- P4-T8 positions and assignments

def test_positions_are_defined_per_entity(w):
    client = token_client(w["ncsc_admin"], w["ncsc"])
    created = client.post("/api/tenancy/positions/", {"entity": str(w["mof"].pk), "name": "Risk Manager",
                                                      "description": "Owns the risk register"}, format="json")
    assert created.status_code == 201, created.content
    pid = created.json()["id"]
    dup = client.post("/api/tenancy/positions/", {"entity": str(w["mof"].pk), "name": "risk manager"}, format="json")
    assert dup.status_code == 201  # no name uniqueness rule (Phase 4 review; as Q-P4-8)
    other = client.post("/api/tenancy/positions/", {"entity": str(w["moh"].pk), "name": "Risk Manager"}, format="json")
    assert other.status_code == 201  # the same title in another entity
    assert client.patch(f"/api/tenancy/positions/{pid}/", {"name": "Chief Risk Officer"}, format="json").status_code == 200
    moved = client.patch(f"/api/tenancy/positions/{pid}/", {"entity": str(w["moh"].pk)}, format="json")
    assert moved.status_code == 400
    assert Position.objects.get(pk=pid).entity == w["mof"]
    assert _list(w["ncsc_admin"], w["ncsc"], "positions", entity=str(w["moh"].pk)) == {
        str(w["moh_ciso"].pk), other.json()["id"]}
    assert client.delete(f"/api/tenancy/positions/{pid}/").status_code == 204


def test_assignments_within_authorized_units_only(w):
    ncsc, admin = w["ncsc"], w["ncsc_admin"]
    ok = _assign(admin, ncsc, membership=w["mof_membership"], position=w["mof_ciso"], unit=w["mof_cyber"])
    assert ok.status_code == 201, ok.content  # CISO of MoF Cybersecurity
    assignment = PositionAssignment.objects.get(pk=ok.json()["id"])
    assert (assignment.tenant, assignment.entity) == (ncsc, w["mof"])
    # CISO of MoH IT: MoH is outside the member's scope
    assert _assign(admin, ncsc, membership=w["mof_membership"], position=w["moh_ciso"],
                   unit=w["moh_it"]).status_code == 400
    # a position of another entity than the unit
    assert _assign(admin, ncsc, membership=w["mof_membership"], position=w["moh_ciso"],
                   unit=w["mof_cyber"]).status_code == 400
    # the same assignment twice
    assert _assign(admin, ncsc, membership=w["mof_membership"], position=w["mof_ciso"],
                   unit=w["mof_cyber"]).status_code == 400
    # a Banking Group membership on an NCSC position (API and composite FK)
    bank_membership = w["bank_admin"].tenant_memberships.get()
    assert _assign(admin, ncsc, membership=bank_membership, position=w["mof_ciso"],
                   unit=w["mof_cyber"]).status_code == 400
    assert _assign(w["bank_admin"], w["bank"], membership=bank_membership, position=w["mof_ciso"],
                   unit=w["mof_cyber"]).status_code == 403
    _raw("""INSERT INTO tenancy_positionassignment (id, tenant_id, entity_id, folder_id, membership_id,
            position_id, unit_id, created_at, updated_at) VALUES (%s, %s, %s, %s, %s, %s, %s, now(), now())""",
         [uuid.uuid4(), ncsc.pk, w["mof"].pk, w["mof"].folder_id, bank_membership.pk, w["mof_ciso"].pk,
          w["mof_cyber"].pk])
    assert PositionAssignment.objects.count() == 1


def test_scope_and_membership_changes_wait_for_the_assignments(w):  # Q-P4-10
    ncsc, admin, membership = w["ncsc"], w["ncsc_admin"], w["mof_membership"]
    client = token_client(admin, ncsc)
    aid = _assign(admin, ncsc, membership=membership, position=w["mof_ciso"], unit=w["mof_cyber"]).json()["id"]
    url = f"/api/tenancy/memberships/{membership.pk}/"
    assert client.patch(url, {"entities": [str(w["moh"].pk)]}, format="json").status_code == 400
    assert client.delete(url).status_code == 400
    assert set(membership.entities.all()) == {w["mof"]}
    # widening the scope keeps the assignment; a position held cannot be deleted
    assert client.patch(url, {"entities": [str(w["mof"].pk), str(w["moh"].pk)]}, format="json").status_code == 200
    assert client.delete(f"/api/tenancy/positions/{w['mof_ciso'].pk}/").status_code == 400
    # a suspended member keeps the assignment (Q-P4-10)
    services.set_membership_status(w["admin"], membership, "suspended")
    assert PositionAssignment.objects.filter(pk=aid).exists()
    services.set_membership_status(w["admin"], membership, "active")
    assert client.delete(f"/api/tenancy/position-assignments/{aid}/").status_code == 204
    assert client.patch(url, {"entities": [str(w["moh"].pk)]}, format="json").status_code == 200
    assert client.delete(url).status_code == 204


def test_who_manages_and_sees_positions_and_assignments(w):
    ncsc = w["ncsc"]
    aid = _assign(w["ncsc_admin"], ncsc, membership=w["mof_membership"], position=w["mof_ciso"],
                  unit=w["mof_cyber"]).json()["id"]
    mof_ead = make_user("mof-ead")
    services.create_membership(w["admin"], tenant=ncsc, user=mof_ead, roles=[role(RC.ENTITY_ADMINISTRATOR)],
                               entities=[w["mof"]], modules=MODULES)
    assert _list(mof_ead, ncsc, "positions") == {str(w["mof_ciso"].pk)}
    assert _list(mof_ead, ncsc, "position-assignments") == {aid}
    moh_pos = token_client(mof_ead, ncsc).post("/api/tenancy/positions/",
                                               {"entity": str(w["moh"].pk), "name": "IT Manager"}, format="json")
    assert moh_pos.status_code == 403
    # the member itself (Reader) sees no position or assignment, and cannot assign
    assert _list(w["mof_user"], ncsc, "positions") == set()
    assert _list(w["mof_user"], ncsc, "position-assignments") == set()
    assert _assign(w["mof_user"], ncsc, membership=w["mof_membership"], position=w["mof_ciso"],
                   unit=w["mof_cyber"]).status_code == 403
    # filters
    admin = w["ncsc_admin"]
    for key in ("entity", "unit", "position", "membership"):
        value = {"entity": w["mof"], "unit": w["mof_cyber"], "position": w["mof_ciso"],
                 "membership": w["mof_membership"]}[key]
        assert _list(admin, ncsc, "position-assignments", **{key: str(value.pk)}) == {aid}
    assert _list(admin, ncsc, "position-assignments", unit=str(w["moh_it"].pk)) == set()
    # another tenant and the platform administrator see none of it
    for user, tenant in ((w["bank_admin"], w["bank"]), (w["admin"], None)):
        assert _list(user, tenant, "positions") == set()
        assert _list(user, tenant, "position-assignments") == set()
        assert token_client(user, tenant).delete(f"/api/tenancy/position-assignments/{aid}/").status_code == 404
    assert PositionAssignment.objects.filter(pk=aid).exists()


# ---------------------------------------------------------------- P4-T9 a position grants nothing

def _snapshot(member, tenant, approver_viewer):
    folders = list(Folder.objects.all())
    permissions = list(Permission.objects.all())
    with selected_tenant(tenant.pk):
        allowed = {(p.codename, f.pk) for p in permissions for f in folders
                   if RoleAssignment.is_access_allowed(member, p, f)}
        root = Folder.get_root_folder()
        reachable = {}
        for model in apps.get_models():
            if not any(f.name == "folder" for f in model._meta.get_fields()):
                continue
            try:
                ids = RoleAssignment.get_accessible_object_ids(root, member, model)
                reachable[model._meta.label] = tuple(sorted(map(str, i)) for i in ids)
            except Exception as exc:  # the same result before and after is what matters
                reachable[model._meta.label] = type(exc).__name__
    approvers = token_client(approver_viewer, tenant).get("/api/users/", {"is_approver": "true"})
    return dict(
        allowed=allowed,
        reachable=reachable,
        role_assignments=set(RoleAssignment.objects.filter(user=member).values_list("pk", flat=True)),
        groups=set(UserGroup.objects.filter(user=member).values_list("pk", flat=True)),
        approver_api=(approvers.status_code, sorted(u["id"] for u in approvers.json().get("results", []))),
        approver_choices=[c["id"] for c in approver_choices(approver_viewer)],
        member_permissions=sorted(member.permissions) if hasattr(member, "permissions") else None,
    )


def test_holding_every_position_changes_nothing(w):
    ncsc, admin, member = w["ncsc"], w["ncsc_admin"], w["mof_user"]
    with selected_tenant(ncsc.pk):
        positions = [w["mof_ciso"]] + [services.create_position(admin, entity=w["mof"], name=n) for n in SIX[1:]]
    before = _snapshot(member, ncsc, admin)
    assert before["allowed"]  # the member does hold some permissions (Reader on MoF)
    with selected_tenant(ncsc.pk):
        for position in positions:
            services.create_assignment(admin, membership=w["mof_membership"], position=position,
                                       unit=w["mof_cyber"])
    assert PositionAssignment.objects.filter(membership=w["mof_membership"]).count() == 6
    after = _snapshot(member, ncsc, admin)
    assert after == before


ALLOWED_READERS = {"tenancy/models.py", "tenancy/services.py", "tenancy/serializers.py", "tenancy/views.py",
                   "tenancy/urls.py", "tenancy/apps.py"}
NAMES = re.compile(r"\b(OrganizationalUnit|PositionAssignment|organizationalunit|positionassignment)\b")
POSITION_IMPORT = re.compile(r"from\s+tenancy(\.models)?\s+import\s+\(?[^)]*?\bPosition\b|tenancy\.models\.Position\b"
                             r"|tenancy\.position\b", re.S)
RELATIVE_POSITION_IMPORT = re.compile(r"from\s+\.(models)?\s+import\s+\(?[^)]*?\bPosition\b", re.S)


def test_nothing_outside_the_organization_code_reads_positions():  # N2
    backend = Path(__file__).resolve().parents[2]
    offenders = []
    for path in backend.rglob("*.py"):
        rel = path.relative_to(backend).as_posix()
        if "/tests/" in f"/{rel}" or "/migrations/" in rel or rel in ALLOWED_READERS:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if NAMES.search(text) or POSITION_IMPORT.search(text) or (
            rel.startswith("tenancy/") and RELATIVE_POSITION_IMPORT.search(text)
        ):
            offenders.append(rel)
    assert offenders == []
    assert OrganizationalUnit and Position and PositionAssignment  # the models exist
