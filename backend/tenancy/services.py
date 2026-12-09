"""Tenancy services (design docs/multi_tenant_phase2_design.md §3, §4, §9).

Every write goes through these functions. Each one:
- checks the actor's permission in the backend first (deny by default, spec §6);
- runs in a single transaction;
- records the actor in the audit history (spec §2).

Memberships are the source of truth for access inside a tenant. `sync_membership` keeps the
generated iam.RoleAssignment rows in step with them, through the existing RBAC engine.
"""

from __future__ import annotations

from typing import Iterable

from auditlog.context import set_actor
from django.contrib.auth.models import Permission
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from core.utils import RoleCodename
from iam.models import Folder, Role, RoleAssignment, User
from iam.snapshot_cache import CacheRegistry

from .models import (
    MembershipEntityScope,
    MembershipRoleAssignment,
    Tenant,
    TenantEntity,
    TenantMembership,
)
from .modules import validate_modules

# Design §9.2 / Q-P2-8: Administrator, Domain manager and Third-party respondent are not allowed.
MEMBERSHIP_ROLE_NAMES = (
    RoleCodename.TENANT_ADMINISTRATOR.value,
    RoleCodename.ENTITY_ADMINISTRATOR.value,
    RoleCodename.ANALYST.value,
    RoleCodename.APPROVER.value,
    RoleCodename.READER.value,
    RoleCodename.AUDITEE.value,
)


# ---------------------------------------------------------------- helpers


def require_permission(actor, codename: str, folder: Folder) -> None:
    """Raise PermissionDenied unless `actor` holds `codename` on `folder` (deny by default)."""
    if not getattr(actor, "is_authenticated", False):
        raise PermissionDenied("Authentication required.")
    perm = Permission.objects.filter(codename=codename).first()
    if perm is None or not RoleAssignment.is_access_allowed(actor, perm, folder):
        raise PermissionDenied(f"Missing permission {codename} on this scope.")


def clear_local_rbac_caches() -> None:
    """Drop this process's RBAC snapshots. Used after a rollback: a snapshot built from rows of
    the rolled-back transaction must never be served (design §3.2)."""
    for key in CacheRegistry.keys():
        CacheRegistry.get_cache(key).clear_local()


def _actor_or_none(actor):
    return actor if getattr(actor, "is_authenticated", False) else None


def _validate_roles(roles: Iterable[Role]) -> list[Role]:
    roles = list(roles)
    if not roles:
        raise ValidationError({"roles": "Give at least one role."})
    refused = sorted(r.name for r in roles if r.name not in MEMBERSHIP_ROLE_NAMES)
    if refused:
        raise ValidationError({"roles": f"Role(s) not allowed in a membership: {', '.join(refused)}."})
    return roles


def _validate_scope(tenant: Tenant, all_entities: bool, entities: Iterable[TenantEntity]) -> list[TenantEntity]:
    entities = list(entities)
    if all_entities and entities:
        raise ValidationError({"entities": "Leave entities empty when the scope is all entities."})
    if not all_entities and not entities:
        raise ValidationError({"entities": "Choose at least one entity, or the whole tenant."})
    if any(e.tenant_id != tenant.pk for e in entities):
        raise ValidationError({"entities": "An entity of another tenant cannot be in the scope."})
    return entities


# ---------------------------------------------------------------- membership -> RoleAssignments


def _expected_perimeter_ids(membership: TenantMembership) -> set:
    if membership.all_entities:
        return {membership.tenant.folder_id}
    return set(membership.entities.values_list("folder_id", flat=True))


def _grants_access(membership: TenantMembership) -> bool:
    return (
        membership.status == TenantMembership.Status.ACTIVE
        and membership.tenant.status == Tenant.Status.ACTIVE
    )


@transaction.atomic
def sync_membership(membership: TenantMembership) -> None:
    """Make the generated RoleAssignments match the membership exactly (design §4.2).

    Active membership in an active tenant: one recursive RoleAssignment per role on the
    membership's perimeter, in the tenant folder. Otherwise: none. Rows that drifted (edited or
    duplicated outside this service) are replaced. Deletes are per object so that the existing
    RBAC cache invalidation runs.
    """
    membership = TenantMembership.objects.select_related("tenant").get(pk=membership.pk)
    tenant = membership.tenant
    wanted_roles = (
        set(membership.roles.values_list("id", flat=True)) if _grants_access(membership) else set()
    )
    perimeter = _expected_perimeter_ids(membership)

    kept_roles: set = set()
    for link in membership.role_assignment_links.select_related("role_assignment"):
        ra = link.role_assignment
        in_step = (
            ra.role_id in wanted_roles
            and ra.role_id not in kept_roles
            and ra.user_id == membership.user_id
            and ra.user_group_id is None
            and ra.folder_id == tenant.folder_id
            and ra.is_recursive
            and set(ra.perimeter_folders.values_list("id", flat=True)) == perimeter
        )
        if in_step:
            kept_roles.add(ra.role_id)
        else:
            ra.delete()  # the link row goes with it (CASCADE)

    for role_id in wanted_roles - kept_roles:
        ra = RoleAssignment.objects.create(
            user_id=membership.user_id,
            role_id=role_id,
            folder_id=tenant.folder_id,
            is_recursive=True,
            builtin=False,
        )
        ra.perimeter_folders.set(perimeter)
        MembershipRoleAssignment.objects.create(membership=membership, role_assignment=ra)


def _remove_generated_assignments(membership: TenantMembership) -> None:
    for link in membership.role_assignment_links.select_related("role_assignment"):
        link.role_assignment.delete()


# ---------------------------------------------------------------- memberships (spec §5)


def _write_membership(
    membership: TenantMembership,
    *,
    roles,
    all_entities: bool,
    entities,
    modules,
) -> TenantMembership:
    tenant = membership.tenant
    roles = _validate_roles(roles)
    entities = _validate_scope(tenant, all_entities, entities)
    modules = validate_modules(modules, allowed=tenant.modules)
    membership.all_entities = all_entities
    membership.modules = modules
    membership.save()
    membership.roles.set(roles)
    MembershipEntityScope.objects.filter(membership=membership).exclude(
        entity__in=entities
    ).delete()
    for entity in entities:
        MembershipEntityScope.objects.get_or_create(
            membership=membership, entity=entity, tenant=tenant
        )
    sync_membership(membership)
    return membership


def create_membership(
    actor,
    *,
    tenant: Tenant,
    user: User,
    roles,
    all_entities: bool = False,
    entities=(),
    modules=(),
) -> TenantMembership:
    require_permission(actor, "add_tenantmembership", tenant.folder)
    try:
        with set_actor(_actor_or_none(actor)), transaction.atomic():
            if TenantMembership.objects.filter(tenant=tenant, user=user).exists():
                raise ValidationError({"user": "This user already has a membership in this tenant."})
            membership = TenantMembership(tenant=tenant, user=user, folder_id=tenant.folder_id)
            return _write_membership(
                membership,
                roles=roles,
                all_entities=all_entities,
                entities=entities,
                modules=list(modules),
            )
    except Exception:
        clear_local_rbac_caches()
        raise


def update_membership(
    actor, membership: TenantMembership, *, roles=None, all_entities=None, entities=None, modules=None
) -> TenantMembership:
    require_permission(actor, "change_tenantmembership", membership.tenant.folder)
    try:
        with set_actor(_actor_or_none(actor)), transaction.atomic():
            new_all = membership.all_entities if all_entities is None else all_entities
            if entities is None:
                entities = [] if new_all else list(membership.entities.all())
            return _write_membership(
                membership,
                roles=membership.roles.all() if roles is None else roles,
                all_entities=new_all,
                entities=entities,
                modules=membership.modules if modules is None else list(modules),
            )
    except Exception:
        clear_local_rbac_caches()
        raise


def set_membership_status(actor, membership: TenantMembership, status: str) -> TenantMembership:
    """Suspending revokes access to this tenant only; other memberships are untouched (§5)."""
    require_permission(actor, "change_tenantmembership", membership.tenant.folder)
    if status not in TenantMembership.Status.values:
        raise ValidationError({"status": "Use active or suspended."})
    try:
        with set_actor(_actor_or_none(actor)), transaction.atomic():
            membership.status = status
            membership.save(update_fields=["status", "updated_at"])
            sync_membership(membership)
            return membership
    except Exception:
        clear_local_rbac_caches()
        raise


def delete_membership(actor, membership: TenantMembership) -> None:
    require_permission(actor, "delete_tenantmembership", membership.tenant.folder)
    try:
        with set_actor(_actor_or_none(actor)), transaction.atomic():
            _remove_generated_assignments(membership)
            membership.delete()
    except Exception:
        clear_local_rbac_caches()
        raise
