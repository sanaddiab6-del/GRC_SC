"""Memberships separate from user identity (spec §5; design §4, §9.2).

T7  one user in two tenants: perimeters never cross tenants
T8  suspending one membership revokes that tenant only (Phase 2 part of the §14 test)
T10 entity scope (membership level; record-level isolation is Phase 3)
T12 drift of generated RoleAssignments is repaired by sync_membership
"""

from __future__ import annotations

import pytest
from django.core.exceptions import PermissionDenied, ValidationError

from core.utils import RoleCodename as RC
from iam.models import RoleAssignment, UserGroup
from tenancy import services
from tenancy.models import MembershipRoleAssignment, TenantMembership

from .helpers import can, make_folder, make_platform_admin, make_tenant, make_user, role

pytestmark = pytest.mark.django_db


@pytest.fixture
def world():
    admin = make_platform_admin()
    ncsc, (mof, moh) = make_tenant(
        "ncsc", "NCSC", ["Ministry of Finance", "Ministry of Health"], ["compliance", "audits"]
    )
    bank, (bank_a, bank_b) = make_tenant(
        "banking-group", "Banking Group", ["Bank A", "Bank B"], ["compliance"]
    )
    return dict(admin=admin, ncsc=ncsc, mof=mof, moh=moh, bank=bank, bank_a=bank_a, bank_b=bank_b)


def _generated(membership):
    return list(
        RoleAssignment.objects.filter(tenant_membership_link__membership=membership)
    )


def test_one_user_in_two_tenants_with_separate_roles_and_scopes(world):  # T7
    w = world
    user = make_user()
    m1 = services.create_membership(
        w["admin"], tenant=w["ncsc"], user=user, roles=[role(RC.TENANT_ADMINISTRATOR)],
        all_entities=True, modules=["compliance"],
    )
    m2 = services.create_membership(
        w["admin"], tenant=w["bank"], user=user, roles=[role(RC.READER)],
        entities=[w["bank_a"]],
    )
    ncsc_perimeters = {f.id for ra in _generated(m1) for f in ra.perimeter_folders.all()}
    bank_perimeters = {f.id for ra in _generated(m2) for f in ra.perimeter_folders.all()}
    assert ncsc_perimeters == {w["ncsc"].folder_id}
    assert bank_perimeters == {w["bank_a"].folder_id}
    # administrator in NCSC (change rights on both ministries) ...
    assert can(user, "change_folder", w["mof"].folder) and can(user, "change_folder", w["moh"].folder)
    assert can(user, "add_tenantmembership", w["ncsc"].folder)
    # ... but not in the Banking Group: reader on Bank A only, nothing on Bank B
    assert can(user, "view_folder", w["bank_a"].folder)
    assert not can(user, "change_folder", w["bank_a"].folder)
    assert not can(user, "view_folder", w["bank_b"].folder)
    assert not can(user, "add_tenantmembership", w["bank"].folder)


def test_suspension_revokes_one_tenant_only_and_reactivation_restores(world):  # T8
    w = world
    user = make_user()
    legacy = make_folder("Legacy domain")
    legacy_group = UserGroup.objects.create(name="legacy readers", folder=legacy)
    legacy_ra = RoleAssignment.objects.create(user_group=legacy_group, role=role(RC.READER), folder=legacy)
    legacy_ra.perimeter_folders.add(legacy)
    legacy_group.user_set.add(user)

    m_ncsc = services.create_membership(
        w["admin"], tenant=w["ncsc"], user=user, roles=[role(RC.ANALYST)], all_entities=True
    )
    m_bank = services.create_membership(
        w["admin"], tenant=w["bank"], user=user, roles=[role(RC.READER)], all_entities=True
    )
    bank_rows_before = {ra.pk for ra in _generated(m_bank)}

    services.set_membership_status(w["admin"], m_ncsc, TenantMembership.Status.SUSPENDED)
    assert _generated(m_ncsc) == []
    assert not can(user, "view_folder", w["mof"].folder)
    assert {ra.pk for ra in _generated(m_bank)} == bank_rows_before
    assert can(user, "view_folder", w["bank_a"].folder)
    assert can(user, "view_folder", legacy)
    assert RoleAssignment.objects.filter(pk=legacy_ra.pk).exists()

    services.set_membership_status(w["admin"], m_ncsc, TenantMembership.Status.ACTIVE)
    assert len(_generated(m_ncsc)) == 1
    assert can(user, "view_folder", w["mof"].folder)


def test_entity_scope_limits_the_perimeter_to_the_chosen_entities(world):  # T10
    w = world
    user = make_user()
    m = services.create_membership(
        w["admin"], tenant=w["ncsc"], user=user, roles=[role(RC.ENTITY_ADMINISTRATOR)],
        entities=[w["mof"]],
    )
    assert {f.id for ra in _generated(m) for f in ra.perimeter_folders.all()} == {w["mof"].folder_id}
    assert can(user, "change_folder", w["mof"].folder)
    assert not can(user, "view_folder", w["moh"].folder)
    assert not can(user, "view_folder", w["ncsc"].folder)
    # an entity of another tenant is refused by the service (and by the database, test_constraints)
    with pytest.raises(ValidationError):
        services.update_membership(w["admin"], m, entities=[w["bank_a"]])


def test_drift_is_repaired_by_sync(world):  # T12
    w = world
    user = make_user()
    m = services.create_membership(
        w["admin"], tenant=w["ncsc"], user=user, roles=[role(RC.ANALYST), role(RC.READER)],
        entities=[w["mof"]],
    )
    first, second = _generated(m)
    first.delete()  # removed outside the service
    second.perimeter_folders.add(w["moh"].folder)  # widened outside the service
    services.sync_membership(m)
    rows = _generated(m)
    assert sorted(ra.role.name for ra in rows) == sorted([RC.ANALYST.value, RC.READER.value])
    assert all({f.id for f in ra.perimeter_folders.all()} == {w["mof"].folder_id} for ra in rows)
    assert not can(user, "view_folder", w["moh"].folder)


def test_membership_rules(world):
    w = world
    user = make_user()
    with pytest.raises(ValidationError):  # Administrator stays platform-level
        services.create_membership(w["admin"], tenant=w["ncsc"], user=user, roles=[role(RC.ADMINISTRATOR)], all_entities=True)
    with pytest.raises(ValidationError):  # Domain manager is not reused under its own name
        services.create_membership(w["admin"], tenant=w["ncsc"], user=user, roles=[role(RC.DOMAIN_MANAGER)], all_entities=True)
    with pytest.raises(ValidationError):  # scope required
        services.create_membership(w["admin"], tenant=w["ncsc"], user=user, roles=[role(RC.READER)])
    with pytest.raises(ValidationError):  # module not available in this tenant
        services.create_membership(w["admin"], tenant=w["bank"], user=user, roles=[role(RC.READER)], all_entities=True, modules=["audits"])
    services.create_membership(w["admin"], tenant=w["ncsc"], user=user, roles=[role(RC.READER)], all_entities=True)
    with pytest.raises(ValidationError):  # one membership per user and tenant
        services.create_membership(w["admin"], tenant=w["ncsc"], user=user, roles=[role(RC.READER)], all_entities=True)
    assert not MembershipRoleAssignment.objects.filter(role_assignment__role__name=RC.ADMINISTRATOR.value).exists()


def test_who_may_manage_memberships(world):
    w = world
    tenant_admin, entity_admin, outsider = make_user(), make_user(), make_user()
    services.create_membership(w["admin"], tenant=w["ncsc"], user=tenant_admin, roles=[role(RC.TENANT_ADMINISTRATOR)], all_entities=True)
    services.create_membership(w["admin"], tenant=w["ncsc"], user=entity_admin, roles=[role(RC.ENTITY_ADMINISTRATOR)], entities=[w["mof"]])
    # a tenant administrator manages memberships of their own tenant ...
    services.create_membership(tenant_admin, tenant=w["ncsc"], user=make_user(), roles=[role(RC.READER)], entities=[w["moh"]])
    # ... but not of another tenant
    with pytest.raises(PermissionDenied):
        services.create_membership(tenant_admin, tenant=w["bank"], user=make_user(), roles=[role(RC.READER)], all_entities=True)
    # an entity administrator cannot manage memberships in Phase 2 (design §9.2)
    with pytest.raises(PermissionDenied):
        services.create_membership(entity_admin, tenant=w["ncsc"], user=make_user(), roles=[role(RC.READER)], entities=[w["mof"]])
    for actor in (outsider, None):
        with pytest.raises(PermissionDenied):
            services.create_membership(actor, tenant=w["ncsc"], user=make_user(), roles=[role(RC.READER)], all_entities=True)


def test_membership_changes_are_in_the_audit_history(world):
    from auditlog.models import LogEntry

    w = world
    m = services.create_membership(w["admin"], tenant=w["ncsc"], user=make_user(), roles=[role(RC.READER)], all_entities=True)
    services.set_membership_status(w["admin"], m, TenantMembership.Status.SUSPENDED)
    entries = LogEntry.objects.get_for_object(m)
    assert entries.filter(action=LogEntry.Action.CREATE, actor=w["admin"]).exists()
    assert any(
        e.changes_dict.get("status") == ["active", "suspended"] and e.actor_id == w["admin"].pk
        for e in entries.filter(action=LogEntry.Action.UPDATE)
    )
