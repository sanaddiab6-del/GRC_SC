"""Provisioning and tenant status (spec §2, §3, §13, §14; design §3, §9).

T1 provisioning creates everything        T2 failure after any step leaves nothing behind
T3 duplicate identifier / name refused    T4 only platform administrators may provision
T5 default entity                         T6 §13 synthetic structure
T9 tenant status: suspend / archive / reactivate, audit history
"""

from __future__ import annotations

import pytest
from auditlog.models import LogEntry
from django.core import mail
from django.core.exceptions import PermissionDenied, ValidationError

from core.utils import RoleCodename as RC
from iam.cache_builders import FOLDER_CACHE_KEY, get_folder_state
from iam.models import Folder, RoleAssignment, User, UserGroup
from iam.snapshot_cache import VersionStore
from tenancy import services
from tenancy.models import (
    MembershipEntityScope,
    MembershipRoleAssignment,
    Tenant,
    TenantEntity,
    TenantMembership,
)

from .helpers import can, make_folder, make_platform_admin, make_user, role

pytestmark = pytest.mark.django_db


def _provision(actor, **overrides):
    values = dict(
        name="NCSC",
        identifier="ncsc",
        initial_admin=overrides.pop("initial_admin", None) or make_user("ncsc-admin"),
        default_entity_name="Ministry of Finance",
        modules=["compliance", "risk_management"],
    )
    values.update(overrides)
    return services.provision_tenant(actor, **values)


def _counts():
    return {
        "tenant": Tenant.objects.count(),
        "entity": TenantEntity.objects.count(),
        "membership": TenantMembership.objects.count(),
        "scope": MembershipEntityScope.objects.count(),
        "link": MembershipRoleAssignment.objects.count(),
        "folder": Folder.objects.count(),
        "user": User.objects.count(),
        "role_assignment": RoleAssignment.objects.count(),
        "perimeter": RoleAssignment.perimeter_folders.through.objects.count(),
        "user_group": UserGroup.objects.count(),
    }


def test_provisioning_creates_tenant_default_entity_and_initial_admin():  # T1
    admin = make_platform_admin()
    initial_admin = make_user("ncsc-admin")
    tenant = _provision(admin, initial_admin=initial_admin)

    assert (tenant.identifier, tenant.name, tenant.status) == ("ncsc", "NCSC", "active")
    assert tenant.modules == ["compliance", "risk_management"]
    assert tenant.folder.parent_folder == Folder.get_root_folder()
    assert tenant.folder.content_type == Folder.ContentType.DOMAIN
    assert tenant.folder.name == "NCSC" and not tenant.folder.create_iam_groups
    membership = TenantMembership.objects.get(tenant=tenant)
    assert membership.user == initial_admin and membership.all_entities
    assert [r.name for r in membership.roles.all()] == [RC.TENANT_ADMINISTRATOR.value]
    assert membership.modules == tenant.modules
    (ra,) = RoleAssignment.objects.filter(tenant_membership_link__membership=membership)
    assert ra.user == initial_admin and ra.is_recursive and ra.folder == tenant.folder
    assert list(ra.perimeter_folders.all()) == [tenant.folder]
    assert can(initial_admin, "change_folder", tenant.default_entity.folder)
    assert not UserGroup.objects.filter(folder__in=[tenant.folder, tenant.default_entity.folder]).exists()
    assert LogEntry.objects.get_for_object(tenant).filter(action=LogEntry.Action.CREATE, actor=admin).exists()
    assert mail.outbox == []  # X1: provisioning sends no mail


def test_default_entity():  # T5
    tenant = _provision(make_platform_admin())
    entity = tenant.default_entity
    assert entity.tenant == tenant and entity.name == "Ministry of Finance"
    assert entity.folder.parent_folder == tenant.folder
    assert list(tenant.entities.all()) == [entity]


@pytest.mark.parametrize("failing_step", services.PROVISIONING_STEPS)
def test_failure_after_any_step_leaves_nothing_behind(monkeypatch, failing_step):  # T2
    admin = make_platform_admin()
    initial_admin = make_user("ncsc-admin")
    get_folder_state()  # warm the cache
    before = _counts()
    original = getattr(services, failing_step)

    def step_then_fail(p):
        original(p)
        get_folder_state()  # a snapshot is built from the uncommitted rows ...
        raise RuntimeError(f"injected failure after {failing_step}")

    monkeypatch.setattr(services, failing_step, step_then_fail)
    with pytest.raises(RuntimeError):
        _provision(admin, initial_admin=initial_admin)

    assert _counts() == before
    assert not Folder.objects.filter(name="NCSC").exists()
    assert mail.outbox == []
    # ... and another process committing a folder change reaches the same version number:
    VersionStore.bump(FOLDER_CACHE_KEY)
    assert "NCSC" not in {f.name for f in get_folder_state().folders.values()}


def test_duplicate_identifier_or_name_is_refused_and_nothing_is_written():  # T3
    admin = make_platform_admin()
    _provision(admin)
    make_folder("Legacy Org")  # an existing domain
    before = _counts()
    for overrides in (
        dict(identifier="NCSC", name="Other"),  # identifier, case-insensitive
        dict(identifier="other", name="ncsc"),  # tenant name, case-insensitive
        dict(identifier="other", name="Legacy Org"),  # name of an existing domain
        dict(identifier="Bad_Id", name="Other"),  # identifier format
    ):
        with pytest.raises(ValidationError):
            _provision(admin, **overrides)
    assert _counts() == {**before, "user": _counts()["user"]}  # only the test's own users were added


def test_required_inputs():  # X1, X2, Q-P2-3
    admin = make_platform_admin()
    with pytest.raises(ValidationError):
        _provision(admin, default_entity_name="  ")
    with pytest.raises(ValidationError):
        services.provision_tenant(
            admin, name="X", identifier="xxx", initial_admin=User(email="new@example.test"),
            default_entity_name="E", modules=[],
        )
    with pytest.raises(ValidationError):
        _provision(admin, status="archived")
    with pytest.raises(ValidationError):
        _provision(admin, modules=["privacy"])


def test_only_platform_administrators_may_provision():  # T4 (service level)
    legacy = make_folder("Legacy domain")
    domain_manager = make_user()
    group = UserGroup.objects.create(name="dm", folder=legacy)
    ra = RoleAssignment.objects.create(user_group=group, role=role(RC.DOMAIN_MANAGER), folder=legacy, is_recursive=True)
    ra.perimeter_folders.add(legacy)
    group.user_set.add(domain_manager)
    reader = make_user()
    reader_ra = RoleAssignment.objects.create(user=reader, role=role(RC.READER), folder=Folder.get_root_folder(), is_recursive=True)
    reader_ra.perimeter_folders.add(Folder.get_root_folder())  # a Reader of the whole platform
    tenant_admin = make_user()
    _provision(make_platform_admin(), initial_admin=tenant_admin)
    before = _counts()
    for actor in (domain_manager, reader, tenant_admin, make_user(), None):
        with pytest.raises(PermissionDenied):
            _provision(actor, identifier="other", name="Other")
    assert _counts()["tenant"] == before["tenant"]


def test_section_13_synthetic_structure():  # T6
    admin = make_platform_admin()
    ncsc = _provision(admin, name="NCSC", identifier="ncsc", default_entity_name="Ministry of Finance")
    bank = _provision(admin, name="Banking Group", identifier="banking-group", default_entity_name="Bank A")
    # extra entities: entity management is Phase 4/5, so they are created directly here
    TenantEntity.objects.create(tenant=ncsc, name="Ministry of Health", folder=make_folder("Ministry of Health", ncsc.folder))
    TenantEntity.objects.create(tenant=bank, name="Bank B", folder=make_folder("Bank B", bank.folder))
    assert sorted(ncsc.entities.values_list("name", flat=True)) == ["Ministry of Finance", "Ministry of Health"]
    assert sorted(bank.entities.values_list("name", flat=True)) == ["Bank A", "Bank B"]
    ncsc_admin = TenantMembership.objects.get(tenant=ncsc).user
    bank_admin = TenantMembership.objects.get(tenant=bank).user
    for entity in ncsc.entities.all():  # authorized NCSC administrator oversees both ministries
        assert can(ncsc_admin, "change_folder", entity.folder)
        assert not can(bank_admin, "view_folder", entity.folder)
    for entity in bank.entities.all():
        assert can(bank_admin, "change_folder", entity.folder)
        assert not can(ncsc_admin, "view_folder", entity.folder)


def test_tenant_status_changes():  # T9
    admin = make_platform_admin()
    tenant = _provision(admin)
    member = make_user()
    services.create_membership(admin, tenant=tenant, user=member, roles=[role(RC.READER)], all_entities=True)
    tenant_admin = TenantMembership.objects.exclude(user=member).get(tenant=tenant).user
    entity_folder = tenant.default_entity.folder

    def generated():
        return RoleAssignment.objects.filter(tenant_membership_link__membership__tenant=tenant).count()

    assert generated() == 2
    with pytest.raises(PermissionDenied):  # a tenant administrator cannot change the tenant status
        services.set_tenant_status(tenant_admin, tenant, "suspended")

    services.set_tenant_status(admin, tenant, "suspended")
    assert generated() == 0 and not can(member, "view_folder", entity_folder)
    services.set_tenant_status(admin, tenant, "active")
    assert generated() == 2 and can(member, "view_folder", entity_folder)
    services.set_tenant_status(admin, tenant, "archived")
    assert generated() == 0 and not can(tenant_admin, "view_folder", entity_folder)
    with pytest.raises(PermissionDenied):  # Q-P2-4: only a platform administrator reactivates
        services.set_tenant_status(tenant_admin, tenant, "active")
    services.set_tenant_status(admin, tenant, "active")
    assert generated() == 2
    assert TenantMembership.objects.filter(tenant=tenant).count() == 2  # memberships kept throughout

    changes = [
        e.changes_dict["status"]
        for e in LogEntry.objects.get_for_object(tenant)
        .filter(action=LogEntry.Action.UPDATE)
        .order_by("timestamp", "id")
        if "status" in e.changes_dict and e.actor_id == admin.pk
    ]
    assert changes == [
        ["active", "suspended"], ["suspended", "active"], ["active", "archived"], ["archived", "active"],
    ]


def test_update_tenant_name_and_modules():
    admin = make_platform_admin()
    tenant = _provision(admin)
    services.update_tenant(admin, tenant, name="NCSC Renamed", modules=["compliance", "risk_management", "audits"])
    tenant.refresh_from_db()
    assert tenant.name == tenant.folder.name == "NCSC Renamed"
    with pytest.raises(ValidationError):  # the initial admin's membership still uses risk_management
        services.update_tenant(admin, tenant, modules=["compliance"])
    tenant_admin = TenantMembership.objects.get(tenant=tenant).user
    with pytest.raises(PermissionDenied):
        services.update_tenant(tenant_admin, tenant, name="Mine")
