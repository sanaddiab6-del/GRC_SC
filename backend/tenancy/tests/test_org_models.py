"""Multi-tenancy Phase 4, step 1: organizational hierarchy tables and their composite foreign keys
(design docs/multi_tenant_phase4_design.md §4-§6; P4-T7 model part). Rows are written directly
here, past the services, to prove the database refuses cross-entity and cross-tenant rows."""

from __future__ import annotations

import pytest
from django.db import IntegrityError, transaction

from iam.models import Folder, RoleAssignment
from tenancy.models import OrganizationalUnit, Position, PositionAssignment, TenantMembership

from .helpers import make_tenant, make_user

pytestmark = pytest.mark.django_db


@pytest.fixture
def world():
    ncsc, (mof, moh) = make_tenant("ncsc", "NCSC", ["Ministry of Finance", "Ministry of Health"])
    bank, (bank_a,) = make_tenant("banking-group", "Banking Group", ["Bank A"])
    member = TenantMembership.objects.create(user=make_user("mof"), tenant=ncsc, folder=ncsc.folder,
                                             all_entities=True)
    bank_member = TenantMembership.objects.create(user=make_user("bank"), tenant=bank, folder=bank.folder,
                                                  all_entities=True)
    return dict(ncsc=ncsc, mof=mof, moh=moh, bank=bank, bank_a=bank_a, member=member, bank_member=bank_member)


def unit(entity, name, parent=None, **over):
    values = dict(tenant=entity.tenant, entity=entity, folder=entity.folder, parent=parent, name=name)
    values.update(over)
    return OrganizationalUnit.objects.create(**values)


def position(entity, name, **over):
    values = dict(tenant=entity.tenant, entity=entity, folder=entity.folder, name=name)
    values.update(over)
    return Position.objects.create(**values)


def refused(fn):
    with pytest.raises(IntegrityError), transaction.atomic():
        fn()


def test_units_nest_on_several_levels_and_are_not_folders_or_assignments(world):
    folders, assignments = Folder.objects.count(), RoleAssignment.objects.count()
    top = unit(world["mof"], "Cybersecurity")
    mid = unit(world["mof"], "Security Operations", parent=top)
    leaf = unit(world["mof"], "Incident Response", parent=mid)
    assert leaf.parent.parent == top
    assert (Folder.objects.count(), RoleAssignment.objects.count()) == (folders, assignments)
    unit(world["mof"], "Cybersecurity")  # Q-P4-8: no uniqueness rule for unit names


def test_unit_parent_entity_tenant_and_folder_must_match(world):
    mof_it = unit(world["mof"], "IT")
    refused(lambda: unit(world["moh"], "IT", parent=mof_it))  # parent in another entity
    refused(lambda: unit(world["mof"], "X", tenant=world["bank"]))  # entity of another tenant
    refused(lambda: unit(world["mof"], "X", folder=world["moh"].folder))  # not the entity's folder
    refused(lambda: unit(world["mof"], "X", folder=world["ncsc"].folder))


def test_position_entity_tenant_and_folder_must_match(world):
    position(world["mof"], "Chief Information Security Officer")
    position(world["mof"], "chief information security officer")  # no name uniqueness rule (Phase 4 review)
    position(world["moh"], "Chief Information Security Officer")  # another entity: allowed
    refused(lambda: position(world["mof"], "Risk Manager", tenant=world["bank"]))
    refused(lambda: position(world["mof"], "Risk Manager", folder=world["moh"].folder))


def test_assignment_stays_inside_one_entity_and_one_tenant(world):
    mof, moh = world["mof"], world["moh"]
    ciso, mof_it = position(mof, "CISO"), unit(mof, "IT")
    moh_it, moh_ciso = unit(moh, "IT"), position(moh, "CISO")

    def assign(**over):
        values = dict(tenant=world["ncsc"], entity=mof, folder=mof.folder, membership=world["member"],
                      position=ciso, unit=mof_it)
        values.update(over)
        return PositionAssignment.objects.create(**values)

    assign()
    refused(lambda: assign())  # the same assignment twice
    refused(lambda: assign(unit=moh_it))  # unit of another entity
    refused(lambda: assign(position=moh_ciso))  # position of another entity
    refused(lambda: assign(membership=world["bank_member"]))  # member of another tenant
    refused(lambda: assign(folder=world["ncsc"].folder))
    refused(lambda: assign(tenant=world["bank"]))
