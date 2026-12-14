"""Dedicated built-in roles (design §9.2, spec §6 example roles) and platform permissions (§3.3)."""

from __future__ import annotations

import pytest

from core.startup import DOMAIN_MANAGER_PERMISSIONS_LIST
from core.utils import RoleCodename
from iam.models import Folder, Role

from .helpers import make_folder

pytestmark = pytest.mark.django_db

MEMBERSHIP_PERMS = {
    "add_tenantmembership",
    "view_tenantmembership",
    "change_tenantmembership",
    "delete_tenantmembership",
}
# Phase 4 design §7 (Q-P4-9): organizational structure for Entity and Tenant Administrators
ORG_PERMS = {f"{a}_{m}" for a in ("add", "view", "change", "delete")
             for m in ("organizationalunit", "position", "positionassignment")}


def _codenames(role_name: str) -> set[str]:
    return set(Role.objects.get(name=role_name).permissions.values_list("codename", flat=True))


def test_tenant_and_entity_administrator_roles_exist_with_display_names():
    tad = Role.objects.get(name=RoleCodename.TENANT_ADMINISTRATOR.value)
    ead = Role.objects.get(name=RoleCodename.ENTITY_ADMINISTRATOR.value)
    assert tad.builtin and ead.builtin
    assert str(tad) == "Tenant Administrator"
    assert str(ead) == "Entity Administrator"
    assert tad.tier == ead.tier == 2


def test_role_permissions_are_based_on_domain_manager():
    dma = _codenames(RoleCodename.DOMAIN_MANAGER.value)
    tad = _codenames(RoleCodename.TENANT_ADMINISTRATOR.value)
    ead = _codenames(RoleCodename.ENTITY_ADMINISTRATOR.value)
    assert dma == _codenames(RoleCodename.DOMAIN_MANAGER.value) and dma  # unchanged, not empty
    assert dma <= tad and dma <= ead
    # Phase 4 design §7 (Q-P4-2): entity creation and changes go to the Tenant Administrator
    # Phase 5 design §7.1 (Q-P5-6): the tenant audit history for the Tenant Administrator
    assert tad - dma == MEMBERSHIP_PERMS | ORG_PERMS | {
        "view_tenant", "view_tenantentity", "add_tenantentity", "change_tenantentity", "view_logentry"}
    assert ead - dma == ORG_PERMS | {"view_tenant", "view_tenantentity"}
    assert set(DOMAIN_MANAGER_PERMISSIONS_LIST) >= dma


def test_only_the_platform_administrator_can_provision_tenants():
    assert "add_tenant" in _codenames(RoleCodename.ADMINISTRATOR.value)
    for role in Role.objects.exclude(name=RoleCodename.ADMINISTRATOR.value):
        assert "add_tenant" not in _codenames(role.name), role.name
    assert not {"add_tenant", "view_tenant"} & _codenames(RoleCodename.DOMAIN_MANAGER.value)


def test_new_roles_do_not_create_default_groups_in_new_domains():
    folder = make_folder("Legacy-style domain")
    folder.create_iam_groups = True
    folder.save()
    Folder.create_default_ug_and_ra(folder)
    names = set(folder.usergroup_folder.values_list("name", flat=True))
    assert names and not any(n in names for n in ("BI-RL-TAD", "BI-RL-EAD"))
