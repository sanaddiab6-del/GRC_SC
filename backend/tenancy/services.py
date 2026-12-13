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
    OrganizationalUnit,
    Position,
    PositionAssignment,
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
    if not membership._state.adding and not all_entities:  # Q-P4-10 (Phase 4 design §5.2)
        kept = {e.pk for e in entities}
        if membership.position_assignments.exclude(entity_id__in=kept).exists():
            raise ValidationError({"entities": "Remove this member's position assignments in the "
                                               "entities taken out of the scope first."})
    modules = validate_modules(modules, allowed=tenant.modules)
    membership.all_entities = all_entities
    membership.modules = modules
    adding = membership._state.adding
    if adding:
        membership.save()
    # New scope rows first, then the membership, then the removed rows: a tenant-wide membership
    # narrowed to entities that hold its position assignments stays valid at every step (DB-8)
    for entity in entities:
        MembershipEntityScope.objects.get_or_create(
            membership=membership, entity=entity, tenant=tenant
        )
    if not adding:
        membership.save()
    membership.roles.set(roles)
    MembershipEntityScope.objects.filter(membership=membership).exclude(
        entity__in=entities
    ).delete()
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
            if membership.position_assignments.exists():  # Q-P4-10 (Phase 4 design §5.2)
                raise ValidationError({"detail": "Remove this member's position assignments first."})
            _remove_generated_assignments(membership)
            membership.delete()
    except Exception:
        clear_local_rbac_caches()
        raise


# ---------------------------------------------------------------- provisioning (spec §3)


class _Provisioning:
    """Values carried through the provisioning steps."""

    def __init__(self, *, name, identifier, status, initial_admin, default_entity_name, modules):
        self.name = name
        self.identifier = identifier
        self.status = status
        self.initial_admin = initial_admin
        self.default_entity_name = default_entity_name
        self.modules = modules
        self.tenant_folder = None
        self.tenant = None
        self.entity_folder = None
        self.entity = None
        self.membership = None


def _validate_provisioning(p: _Provisioning) -> None:
    from .models import IDENTIFIER_VALIDATOR

    errors: dict = {}
    if not isinstance(p.identifier, str):
        errors["identifier"] = "Give a tenant identifier."
    else:
        try:
            IDENTIFIER_VALIDATOR(p.identifier)
        except ValidationError as exc:
            errors["identifier"] = exc.messages[0]
        else:
            if Tenant.objects.filter(identifier__iexact=p.identifier).exists():
                errors["identifier"] = "This identifier is already used."
    name = p.name.strip() if isinstance(p.name, str) else ""
    if not name or len(name) > 200:
        errors["name"] = "Give a tenant name (at most 200 characters)."
    elif Folder.objects.filter(
        parent_folder=Folder.get_root_folder(), name__iexact=name
    ).exists():
        # the tenant folder is a child of the root: the existing folder rule forbids the same name
        errors["name"] = "This name is already used by a tenant or a domain."
    p.name = name
    if p.status not in (Tenant.Status.ACTIVE, Tenant.Status.SUSPENDED):
        errors["status"] = "A new tenant is active or suspended."
    entity_name = p.default_entity_name.strip() if isinstance(p.default_entity_name, str) else ""
    if not entity_name or len(entity_name) > 200:  # X2: required, no fallback
        errors["default_entity_name"] = "Give the default entity's name (at most 200 characters)."
    p.default_entity_name = entity_name
    if not (  # X1: an existing (saved) user; an unsaved User already carries a UUID
        isinstance(p.initial_admin, User)
        and User.objects.filter(pk=p.initial_admin.pk).exists()
    ):
        errors["initial_admin"] = "Choose an existing user as the initial administrator."
    try:
        p.modules = validate_modules(p.modules)
    except ValidationError as exc:
        errors.update(exc.message_dict)
    if errors:
        raise ValidationError(errors)


def _step_tenant_folder(p: _Provisioning) -> None:
    p.tenant_folder = Folder.objects.create(
        name=p.name,
        parent_folder=Folder.get_root_folder(),
        content_type=Folder.ContentType.DOMAIN,
        create_iam_groups=False,  # Q-P2-6: no default groups; access comes from memberships
    )


def _step_tenant(p: _Provisioning) -> None:
    p.tenant = Tenant.objects.create(
        identifier=p.identifier,
        name=p.name,
        status=p.status,
        folder=p.tenant_folder,
        modules=p.modules,
    )


def _step_entity_folder(p: _Provisioning) -> None:
    p.entity_folder = Folder.objects.create(
        name=p.default_entity_name,
        parent_folder=p.tenant_folder,
        content_type=Folder.ContentType.DOMAIN,
        create_iam_groups=False,
    )


def _step_default_entity(p: _Provisioning) -> None:
    p.entity = TenantEntity.objects.create(
        tenant=p.tenant, name=p.default_entity_name, folder=p.entity_folder
    )
    p.tenant.default_entity = p.entity
    p.tenant.save(update_fields=["default_entity", "updated_at"])


def _step_admin_membership(p: _Provisioning) -> None:
    p.membership = TenantMembership.objects.create(
        tenant=p.tenant,
        user=p.initial_admin,
        folder=p.tenant_folder,
        all_entities=True,
        modules=list(p.modules),
    )
    p.membership.roles.set([Role.objects.get(name=RoleCodename.TENANT_ADMINISTRATOR.value)])


def _step_admin_assignments(p: _Provisioning) -> None:
    sync_membership(p.membership)


# Order matters; each name is looked up at call time (tests inject failures between steps).
PROVISIONING_STEPS = (
    "_step_tenant_folder",
    "_step_tenant",
    "_step_entity_folder",
    "_step_default_entity",
    "_step_admin_membership",
    "_step_admin_assignments",
)


def provision_tenant(
    actor,
    *,
    name: str,
    identifier: str,
    initial_admin: User,
    default_entity_name: str,
    modules,
    status: str = Tenant.Status.ACTIVE,
) -> Tenant:
    """Create a tenant, its default entity and its initial administrator in ONE transaction
    (spec §3, design §3.1). On any failure nothing is left behind and the local RBAC caches
    are dropped (design §3.2). Only a platform administrator (add_tenant on the root) may call it.
    """
    require_permission(actor, "add_tenant", Folder.get_root_folder())
    p = _Provisioning(
        name=name,
        identifier=identifier,
        status=status,
        initial_admin=initial_admin,
        default_entity_name=default_entity_name,
        modules=modules,
    )
    _validate_provisioning(p)
    try:
        with set_actor(_actor_or_none(actor)), transaction.atomic():
            for step in PROVISIONING_STEPS:
                globals()[step](p)
    except Exception:
        clear_local_rbac_caches()
        raise
    return p.tenant


# ---------------------------------------------------------------- tenant changes (spec §2)


def set_tenant_status(actor, tenant: Tenant, status: str) -> Tenant:
    """Activate, suspend or archive a tenant (platform administrators only: change_tenant on the
    root). Suspended and archived tenants give no access; reactivation restores the members'
    access (design §2.2, §9.1 Q-P2-4). Each change is in the audit history."""
    require_permission(actor, "change_tenant", Folder.get_root_folder())
    if status not in Tenant.Status.values:
        raise ValidationError({"status": "Use active, suspended or archived."})
    try:
        with set_actor(_actor_or_none(actor)), transaction.atomic():
            tenant = Tenant.objects.select_for_update().get(pk=tenant.pk)
            if tenant.status != status:
                tenant.status = status
                tenant.save(update_fields=["status", "updated_at"])
            for membership in tenant.memberships.all():
                sync_membership(membership)
            return tenant
    except Exception:
        clear_local_rbac_caches()
        raise


def update_tenant(actor, tenant: Tenant, *, name: str | None = None, modules=None) -> Tenant:
    """Rename a tenant or change its modules (platform administrators only). The identifier is
    immutable. Removing a module that a membership still uses is refused."""
    require_permission(actor, "change_tenant", Folder.get_root_folder())
    try:
        with set_actor(_actor_or_none(actor)), transaction.atomic():
            tenant = Tenant.objects.select_for_update().get(pk=tenant.pk)
            if modules is not None:
                modules = validate_modules(modules)
                for membership in tenant.memberships.all():
                    still_used = sorted(set(membership.modules) - set(modules))
                    if still_used:
                        raise ValidationError(
                            {"modules": f"Still used by a membership: {', '.join(still_used)}."}
                        )
                tenant.modules = modules
            if name is not None:
                name = name.strip()
                if not name or len(name) > 200:
                    raise ValidationError({"name": "Give a tenant name (at most 200 characters)."})
                folder = tenant.folder
                folder.name = name
                folder.save()  # the existing folder rule refuses a name used by a sibling
                tenant.name = name
            tenant.save()
            return tenant
    except Exception:
        clear_local_rbac_caches()
        raise


# ---------------------------------------------------------------- Phase 4: entity management (§4)
# Design docs/multi_tenant_phase4_design.md §3. Who: add_/change_tenantentity on the tenant folder,
# held by a tenant-wide Tenant Administrator, and by the platform administrator through rule B7
# (Q-P4-2). The tenant of an entity never changes (no input, no service; DB-1/DB-2/DB-6).


def _entity_name(tenant: Tenant, name, exclude=None) -> str:
    name = (name or "").strip()
    if not name or len(name) > 200:
        raise ValidationError({"name": "Give an entity name (at most 200 characters)."})
    others = TenantEntity.objects.filter(tenant=tenant, name__iexact=name)
    if exclude is not None:
        others = others.exclude(pk=exclude.pk)
    if others.exists():
        raise ValidationError({"name": "This tenant already has an entity with this name."})
    return name


def create_entity(actor, *, tenant: Tenant, name: str) -> TenantEntity:
    """Create an entity and its folder under the tenant folder, in ONE transaction (§4)."""
    require_permission(actor, "add_tenantentity", tenant.folder)
    name = _entity_name(tenant, name)
    try:
        with set_actor(_actor_or_none(actor)), transaction.atomic():
            folder = Folder.objects.create(
                name=name,
                parent_folder=tenant.folder,
                content_type=Folder.ContentType.DOMAIN,
                create_iam_groups=False,  # as provisioning: access comes from memberships
            )
            return TenantEntity.objects.create(tenant=tenant, name=name, folder=folder)
    except Exception:
        clear_local_rbac_caches()
        raise


def rename_entity(actor, entity: TenantEntity, *, name: str) -> TenantEntity:
    """Rename an entity and its folder together (§4)."""
    require_permission(actor, "change_tenantentity", entity.tenant.folder)
    name = _entity_name(entity.tenant, name, exclude=entity)
    try:
        with set_actor(_actor_or_none(actor)), transaction.atomic():
            entity = TenantEntity.objects.select_for_update().get(pk=entity.pk)
            folder = entity.folder
            folder.name = name
            folder.save()  # the existing folder rule refuses a name used by a sibling
            entity.name = name
            entity.save(update_fields=["name", "updated_at"])
            return entity
    except Exception:
        clear_local_rbac_caches()
        raise


def set_entity_status(actor, entity: TenantEntity, status: str) -> TenantEntity:
    """Activate, suspend or archive an entity (§4; design §3.3 E1-E5). A suspended or archived
    entity's records are out of reach for everyone (rule E2 in the engine, through the tenancy
    cache); nothing is deleted. Leaving `archived` is for the platform administrator only
    (Q-P4-3). The default entity has no special rule (Q-P4-4)."""
    require_permission(actor, "change_tenantentity", entity.tenant.folder)
    if status not in TenantEntity.Status.values:
        raise ValidationError({"status": "Use active, suspended or archived."})
    try:
        with set_actor(_actor_or_none(actor)), transaction.atomic():
            entity = TenantEntity.objects.select_for_update().get(pk=entity.pk)
            if entity.status == TenantEntity.Status.ARCHIVED and status != entity.status:
                require_permission(actor, "change_tenant", Folder.get_root_folder())
            if entity.status != status:
                entity.status = status
                entity.save(update_fields=["status", "updated_at"])
            return entity
    except Exception:
        clear_local_rbac_caches()
        raise


# ------------------------------------------------------- organizational units (Phase 4 §4)

_UNSET = object()


def _unit_name(name) -> str:
    name = (name or "").strip()
    if not name or len(name) > 200:
        raise ValidationError({"name": "Give a unit name (at most 200 characters)."})
    return name  # no uniqueness rule (Q-P4-8)


def _check_parent(entity: TenantEntity, parent, unit=None) -> None:
    """The parent is a unit of the same entity (§2), and never the unit itself or one of its
    sub-units (no cycles; trigger DB-7 repeats the check in the database)."""
    if parent is None:
        return
    if parent.entity_id != entity.pk:
        raise ValidationError({"parent": "The parent unit must belong to the same entity."})
    if unit is None:
        return
    seen, node_id = set(), parent.pk
    while node_id is not None and node_id not in seen:
        if node_id == unit.pk:
            raise ValidationError({"parent": "A unit cannot be placed under itself or one of its sub-units."})
        seen.add(node_id)
        node_id = OrganizationalUnit.objects.filter(pk=node_id).values_list("parent_id", flat=True).first()


def create_unit(actor, *, entity: TenantEntity, name: str, parent=None) -> OrganizationalUnit:
    """Create a unit or sub-unit of an entity (§2). No folder and no RoleAssignment is created:
    the unit's folder is its entity's folder, used only for engine scoping (design §4)."""
    require_permission(actor, "add_organizationalunit", entity.folder)
    name = _unit_name(name)
    _check_parent(entity, parent)
    with set_actor(_actor_or_none(actor)), transaction.atomic():
        return OrganizationalUnit.objects.create(
            tenant_id=entity.tenant_id,
            entity=entity,
            folder_id=entity.folder_id,
            parent=parent,
            name=name,
        )


def update_unit(actor, unit: OrganizationalUnit, *, name=_UNSET, parent=_UNSET) -> OrganizationalUnit:
    """Rename a unit, or move it within the same entity (Q-P4-7). The entity never changes."""
    require_permission(actor, "change_organizationalunit", unit.folder)
    with set_actor(_actor_or_none(actor)), transaction.atomic():
        unit = OrganizationalUnit.objects.select_for_update().get(pk=unit.pk)
        fields = []
        if name is not _UNSET:
            unit.name = _unit_name(name)
            fields.append("name")
        if parent is not _UNSET:
            _check_parent(unit.entity, parent, unit)
            unit.parent = parent
            fields.append("parent")
        if fields:
            unit.save(update_fields=fields + ["updated_at"])
        return unit


def delete_unit(actor, unit: OrganizationalUnit) -> None:
    """Delete a unit that has no sub-units and no assignments (Q-P4-7)."""
    require_permission(actor, "delete_organizationalunit", unit.folder)
    with set_actor(_actor_or_none(actor)), transaction.atomic():
        unit = OrganizationalUnit.objects.select_for_update().get(pk=unit.pk)
        if unit.children.exists():
            raise ValidationError({"detail": "Remove or move the sub-units of this unit first."})
        if unit.assignments.exists():
            raise ValidationError({"detail": "Remove the position assignments in this unit first."})
        unit.delete()


# ------------------------------------------------------- positions and assignments (Phase 4 §5)
# A position grants nothing (§2; design §5.3 N1-N3): no RoleAssignment, group, Team or Actor is
# created here, and nothing outside this organization code reads positions or assignments.


def _position_name(entity: TenantEntity, name, exclude=None) -> str:
    name = (name or "").strip()
    if not name or len(name) > 200:
        raise ValidationError({"name": "Give a position name (at most 200 characters)."})
    others = Position.objects.filter(entity=entity, name__iexact=name)
    if exclude is not None:
        others = others.exclude(pk=exclude.pk)
    if others.exists():
        raise ValidationError({"name": "This entity already has a position with this name."})
    return name


def create_position(actor, *, entity: TenantEntity, name: str, description: str = "") -> Position:
    """Define a position for an entity (design §5.1, Q-P4-6)."""
    require_permission(actor, "add_position", entity.folder)
    name = _position_name(entity, name)
    with set_actor(_actor_or_none(actor)), transaction.atomic():
        return Position.objects.create(
            tenant_id=entity.tenant_id,
            entity=entity,
            folder_id=entity.folder_id,
            name=name,
            description=description or "",
        )


def update_position(actor, position: Position, *, name=_UNSET, description=_UNSET) -> Position:
    require_permission(actor, "change_position", position.folder)
    with set_actor(_actor_or_none(actor)), transaction.atomic():
        position = Position.objects.select_for_update().get(pk=position.pk)
        fields = []
        if name is not _UNSET:
            position.name = _position_name(position.entity, name, exclude=position)
            fields.append("name")
        if description is not _UNSET:
            position.description = description or ""
            fields.append("description")
        if fields:
            position.save(update_fields=fields + ["updated_at"])
        return position


def delete_position(actor, position: Position) -> None:
    """Delete a position that nobody holds (design §5.1)."""
    require_permission(actor, "delete_position", position.folder)
    with set_actor(_actor_or_none(actor)), transaction.atomic():
        position = Position.objects.select_for_update().get(pk=position.pk)
        if position.assignments.exists():
            raise ValidationError({"detail": "Remove the assignments of this position first."})
        position.delete()


def _in_scope(membership: TenantMembership, entity_id) -> bool:
    return membership.all_entities or MembershipEntityScope.objects.filter(
        membership=membership, entity_id=entity_id
    ).exists()


def create_assignment(
    actor, *, membership: TenantMembership, position: Position, unit: OrganizationalUnit
) -> PositionAssignment:
    """Assign a member to a position within an authorized unit (§2): the unit's entity is in the
    member's entity scope (trigger DB-8 repeats the check in the database)."""
    require_permission(actor, "add_positionassignment", unit.folder)
    if position.entity_id != unit.entity_id:
        raise ValidationError({"position": "The position and the unit must belong to the same entity."})
    if membership.tenant_id != unit.tenant_id:
        raise ValidationError({"membership": "This user is not a member of the unit's tenant."})
    if not _in_scope(membership, unit.entity_id):
        raise ValidationError({"unit": "This unit is outside the member's authorized entities."})
    with set_actor(_actor_or_none(actor)), transaction.atomic():
        if PositionAssignment.objects.filter(membership=membership, position=position, unit=unit).exists():
            raise ValidationError({"detail": "This member already holds this position in this unit."})
        return PositionAssignment.objects.create(
            tenant_id=unit.tenant_id,
            entity_id=unit.entity_id,
            folder_id=unit.folder_id,
            membership=membership,
            position=position,
            unit=unit,
        )


def delete_assignment(actor, assignment: PositionAssignment) -> None:
    require_permission(actor, "delete_positionassignment", assignment.folder)
    with set_actor(_actor_or_none(actor)), transaction.atomic():
        assignment.delete()
