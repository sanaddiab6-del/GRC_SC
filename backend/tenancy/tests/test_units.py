"""Multi-tenancy Phase 4, step 3: organizational units (design docs/multi_tenant_phase4_design.md §4,
§7, §8; P4-T6 units and sub-units, P4-T7 a unit is not a scope)."""

from __future__ import annotations

import pytest
from django.db import IntegrityError, connection, transaction

from core.utils import RoleCodename as RC
from iam.models import Folder, RoleAssignment
from tenancy import services
from tenancy.boundary import selected_tenant
from tenancy.models import OrganizationalUnit, Position, PositionAssignment

from .helpers import make_platform_admin, make_user, role, token_client

pytestmark = pytest.mark.django_db

MODULES = ["compliance", "asset_management"]
UNITS = "/api/tenancy/units/"


@pytest.fixture
def w():
    admin = make_platform_admin()
    ncsc_admin, bank_admin = make_user("ncsc-admin"), make_user("bank-admin")
    ncsc = services.provision_tenant(admin, name="NCSC", identifier="ncsc", initial_admin=ncsc_admin,
                                     default_entity_name="Ministry of Finance", modules=MODULES)
    bank = services.provision_tenant(admin, name="Banking Group", identifier="banking-group",
                                     initial_admin=bank_admin, default_entity_name="Bank A", modules=MODULES)
    moh = services.create_entity(admin, tenant=ncsc, name="Ministry of Health")
    return dict(admin=admin, ncsc=ncsc, bank=bank, mof=ncsc.default_entity, moh=moh,
                ncsc_admin=ncsc_admin, bank_admin=bank_admin)


def _member(w, roles, entities=(), all_entities=False, tenant=None):
    user = make_user("member")
    services.create_membership(w["admin"], tenant=tenant or w["ncsc"], user=user,
                               roles=[role(r) for r in roles], entities=list(entities),
                               all_entities=all_entities, modules=MODULES)
    return user


def _unit(actor, *, entity, name, parent=None):
    with selected_tenant(entity.tenant_id):  # B3: services run with the tenant selected, as requests do
        return services.create_unit(actor, entity=entity, name=name, parent=parent)


def _post(user, tenant, **body):
    body = {k: (str(v.pk) if hasattr(v, "pk") else v) for k, v in body.items()}
    return token_client(user, tenant).post(UNITS, body, format="json")


def _names(user, tenant, **params):
    response = token_client(user, tenant).get(UNITS, params)
    assert response.status_code == 200, response.content
    return {u["name"] for u in response.json()["results"]}


def _raw(sql, params):
    with pytest.raises(IntegrityError), transaction.atomic(), connection.cursor() as cursor:
        cursor.execute(sql, params)


# ------------------------------------------------------------------- P4-T6 units, sub-units

def test_units_on_several_levels_and_filters(w):
    admin, ncsc = w["ncsc_admin"], w["ncsc"]
    response = _post(admin, ncsc, entity=w["mof"], name="Cybersecurity")
    assert response.status_code == 201, response.content
    cyber = OrganizationalUnit.objects.get(pk=response.json()["id"])
    soc = OrganizationalUnit.objects.get(pk=_post(admin, ncsc, entity=w["mof"], name="Security Operations",
                                                  parent=cyber).json()["id"])
    tier = _post(admin, ncsc, entity=w["mof"], name="Monitoring", parent=soc)
    assert tier.status_code == 201
    assert OrganizationalUnit.objects.get(pk=tier.json()["id"]).parent.parent == cyber  # three levels
    assert cyber.tenant == ncsc and cyber.entity == w["mof"] and cyber.folder == w["mof"].folder
    _post(admin, ncsc, entity=w["moh"], name="IT")
    assert _names(admin, ncsc) == {"Cybersecurity", "Security Operations", "Monitoring", "IT"}
    assert _names(admin, ncsc, entity=str(w["moh"].pk)) == {"IT"}
    assert _names(admin, ncsc, parent=str(cyber.pk)) == {"Security Operations"}


def test_parent_must_be_in_the_same_entity(w):
    admin, ncsc = w["ncsc_admin"], w["ncsc"]
    mof_it = _unit(admin, entity=w["mof"], name="IT")
    moh_it = _unit(admin, entity=w["moh"], name="IT")
    assert _post(admin, ncsc, entity=w["moh"], name="Desk", parent=mof_it).status_code == 400
    client = token_client(admin, ncsc)
    moved = client.patch(f"{UNITS}{moh_it.pk}/", {"parent": str(mof_it.pk)}, format="json")
    assert moved.status_code == 400
    assert client.patch(f"{UNITS}{moh_it.pk}/", {"entity": str(w["mof"].pk)}, format="json").status_code == 400
    moh_it.refresh_from_db()
    assert moh_it.entity == w["moh"] and moh_it.parent is None
    # the database refuses it as well (composite FK (parent, entity))
    _raw("UPDATE tenancy_organizationalunit SET parent_id = %s WHERE id = %s", [mof_it.pk, moh_it.pk])


def test_cycles_are_refused_and_moves_within_an_entity_work(w):
    admin, ncsc = w["ncsc_admin"], w["ncsc"]
    a = _unit(admin, entity=w["mof"], name="A")
    b = _unit(admin, entity=w["mof"], name="B", parent=a)
    c = _unit(admin, entity=w["mof"], name="C", parent=b)
    other = _unit(admin, entity=w["mof"], name="Other")
    client = token_client(admin, ncsc)
    assert client.patch(f"{UNITS}{a.pk}/", {"parent": str(c.pk)}, format="json").status_code == 400
    assert client.patch(f"{UNITS}{a.pk}/", {"parent": str(a.pk)}, format="json").status_code == 400
    response = client.patch(f"{UNITS}{c.pk}/", {"parent": str(other.pk), "name": "C2"}, format="json")
    assert response.status_code == 200, response.content
    c.refresh_from_db()
    assert c.parent == other and c.name == "C2"
    assert client.patch(f"{UNITS}{c.pk}/", {"parent": None}, format="json").status_code == 200
    c.refresh_from_db()
    assert c.parent is None
    assert client.put(f"{UNITS}{c.pk}/", {"name": "X"}, format="json").status_code == 405


def test_delete_only_without_sub_units_or_assignments(w):
    admin, ncsc = w["ncsc_admin"], w["ncsc"]
    parent = _unit(admin, entity=w["mof"], name="IT")
    child = _unit(admin, entity=w["mof"], name="Helpdesk", parent=parent)
    client = token_client(admin, ncsc)
    assert client.delete(f"{UNITS}{parent.pk}/").status_code == 400
    membership = admin.tenant_memberships.get()
    position = Position.objects.create(tenant=ncsc, entity=w["mof"], folder=w["mof"].folder, name="IT Manager")
    PositionAssignment.objects.create(tenant=ncsc, entity=w["mof"], folder=w["mof"].folder,
                                      membership=membership, position=position, unit=child)
    assert client.delete(f"{UNITS}{child.pk}/").status_code == 400
    PositionAssignment.objects.all().delete()
    assert client.delete(f"{UNITS}{child.pk}/").status_code == 204
    assert client.delete(f"{UNITS}{parent.pk}/").status_code == 204
    assert not OrganizationalUnit.objects.exists()


def test_who_manages_and_sees_units(w):
    ncsc, mof, moh = w["ncsc"], w["mof"], w["moh"]
    mof_unit = _unit(w["ncsc_admin"], entity=mof, name="Finance")
    moh_unit = _unit(w["ncsc_admin"], entity=moh, name="Medical Operations")
    mof_ead = _member(w, [RC.ENTITY_ADMINISTRATOR], entities=[mof])
    assert _post(mof_ead, ncsc, entity=mof, name="Treasury").status_code == 201
    assert _post(mof_ead, ncsc, entity=moh, name="Pharmacy").status_code == 403
    assert _names(mof_ead, ncsc) == {"Finance", "Treasury"}
    assert token_client(mof_ead, ncsc).get(f"{UNITS}{moh_unit.pk}/").status_code == 404
    assert token_client(mof_ead, ncsc).delete(f"{UNITS}{moh_unit.pk}/").status_code == 404
    reader = _member(w, [RC.READER, RC.ANALYST], all_entities=True)  # other roles get none (Q-P4-9)
    assert _post(reader, ncsc, entity=mof, name="Audit").status_code == 403
    assert _names(reader, ncsc) == set()
    # another tenant and the platform administrator see none of it
    assert _names(w["bank_admin"], w["bank"]) == set()
    assert token_client(w["bank_admin"], w["bank"]).get(f"{UNITS}{mof_unit.pk}/").status_code == 404
    patch = token_client(w["bank_admin"], w["bank"]).patch(f"{UNITS}{mof_unit.pk}/", {"name": "x"},
                                                            format="json")
    assert patch.status_code == 404
    assert _post(w["bank_admin"], w["bank"], entity=mof, name="Mine").status_code == 403
    assert _names(w["admin"], None) == set()
    # E2: the units of a suspended entity are out of reach
    services.set_entity_status(w["admin"], moh, "suspended")
    assert _names(w["ncsc_admin"], ncsc) == {"Finance", "Treasury"}
    assert _post(w["ncsc_admin"], ncsc, entity=moh, name="Pharmacy").status_code == 403


# --------------------------------------------------------------- P4-T7 a unit is not a scope

def test_units_create_no_folder_and_no_role_assignment(w):
    folders, assignments = Folder.objects.count(), RoleAssignment.objects.count()
    top = _unit(w["ncsc_admin"], entity=w["mof"], name="IT")
    _unit(w["ncsc_admin"], entity=w["mof"], name="Infrastructure", parent=top)
    assert (Folder.objects.count(), RoleAssignment.objects.count()) == (folders, assignments)
    assert not Folder.objects.filter(pk=top.pk).exists()


def test_a_unit_id_is_never_accepted_as_a_scope(w):
    unit = _unit(w["ncsc_admin"], entity=w["mof"], name="IT")
    ncsc_client = token_client(w["ncsc_admin"], w["ncsc"])
    # as a record's folder
    asset = ncsc_client.post("/api/assets/", {"name": "Server", "folder": str(unit.pk)}, format="json")
    assert asset.status_code == 400
    # as a membership's entity scope
    member = _member(w, [RC.READER], entities=[w["mof"]])
    membership = member.tenant_memberships.get()
    scoped = ncsc_client.patch(f"/api/tenancy/memberships/{membership.pk}/",
                               {"entities": [str(unit.pk)]}, format="json")
    assert scoped.status_code == 400
    # as a RoleAssignment perimeter
    perimeter = token_client(w["admin"]).post("/api/role-assignments/", {
        "user": str(make_user("legacy").pk), "role": str(role(RC.READER).pk),
        "folder": str(Folder.get_root_folder().pk), "perimeter_folders": [str(unit.pk)]}, format="json")
    assert perimeter.status_code == 400
    assert not RoleAssignment.objects.filter(perimeter_folders__id=unit.pk).exists()
