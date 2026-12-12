"""Phase 3 design §3: the tenancy snapshot cache the RBAC engine reads on every check."""

from __future__ import annotations

import pytest

from core.utils import RoleCodename as RC
from iam.cache_builders import get_assignments_state
from iam.models import Folder, RoleAssignment
from tenancy import services
from tenancy.boundary import get_tenancy_state, tenant_of
from tenancy.models import TenantMembership

from .helpers import make_folder, make_platform_admin, make_user, role

pytestmark = pytest.mark.django_db


def _provision(admin, identifier="ncsc", name="NCSC", entity="Ministry of Finance"):
    return services.provision_tenant(
        admin, name=name, identifier=identifier, initial_admin=make_user(),
        default_entity_name=entity, modules=["compliance", "asset_management"],
    )


def test_state_holds_tenants_memberships_and_generated_assignments():
    admin = make_platform_admin()
    tenant = _provision(admin)
    membership = TenantMembership.objects.get(tenant=tenant)
    state = get_tenancy_state()
    assert state.has_tenants
    assert state.tenant_folder_tenant[tenant.folder_id] == tenant.pk
    assert state.tenant_status[tenant.pk] == "active"
    assert state.tenant_modules[tenant.pk] == {"compliance", "asset_management"}
    assert state.membership_status[(membership.user_id, tenant.pk)] == "active"
    assert state.membership_modules[(membership.user_id, tenant.pk)] == {"compliance", "asset_management"}
    ra = RoleAssignment.objects.get(tenant_membership_link__membership=membership)
    assert state.assignment_tenant[ra.pk] == tenant.pk
    assert state.tenant_members[tenant.pk] == {membership.user_id}


def test_assignment_cache_entries_carry_the_assignment_id():
    admin = make_platform_admin()
    tenant = _provision(admin)
    ra = RoleAssignment.objects.get(tenant_membership_link__membership__tenant=tenant)
    lites = get_assignments_state().by_user[ra.user_id]
    assert [a.id for a in lites] == [ra.pk]


def test_every_tenancy_write_reaches_the_cache():
    admin = make_platform_admin()
    tenant = _provision(admin)
    member = make_user()
    membership = services.create_membership(
        admin, tenant=tenant, user=member, roles=[role(RC.READER)], all_entities=True
    )
    assert get_tenancy_state().membership_status[(member.pk, tenant.pk)] == "active"
    services.set_membership_status(admin, membership, "suspended")
    state = get_tenancy_state()
    assert state.membership_status[(member.pk, tenant.pk)] == "suspended"
    member_ras = set(RoleAssignment.objects.filter(user=member).values_list("pk", flat=True))
    assert member_ras.isdisjoint(state.assignment_tenant)  # generated rows removed and gone from the cache
    services.set_tenant_status(admin, tenant, "archived")
    assert get_tenancy_state().tenant_status[tenant.pk] == "archived"
    services.update_tenant(admin, tenant, modules=["compliance", "asset_management", "audits"])
    assert "audits" in get_tenancy_state().tenant_modules[tenant.pk]


def test_tenant_of_walks_up_to_the_tenant_folder():
    admin = make_platform_admin()
    tenant = _provision(admin)
    other = _provision(admin, identifier="banking-group", name="Banking Group", entity="Bank A")
    sub = make_folder("Sub-folder", tenant.default_entity.folder)
    legacy = make_folder("Legacy domain")
    assert tenant_of(tenant.folder_id) == tenant.pk
    assert tenant_of(tenant.default_entity.folder_id) == tenant.pk
    assert tenant_of(sub.pk) == tenant.pk
    assert tenant_of(other.default_entity.folder_id) == other.pk
    assert tenant_of(legacy.pk) is None
    assert tenant_of(Folder.get_root_folder_id()) is None
