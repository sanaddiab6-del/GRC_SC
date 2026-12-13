"""Multi-tenancy foundation (spec v1.0 §2, §3, §5; design docs/multi_tenant_phase2_design.md).

Platform -> Tenant -> Entity. Each Tenant and each TenantEntity is bound one-to-one to an
existing iam.Folder ("anchor"): business records keep their folder FK, which is the securely
enforced ownership relationship of §7. Access inside a tenant comes only from TenantMembership,
which generates the existing iam.RoleAssignment rows (linked in MembershipRoleAssignment).

Database constraints that span two columns of another table (composite foreign keys) are added
in migration 0002 with RunSQL, because Django has no composite foreign keys.
"""

from __future__ import annotations

import uuid

from django.core.validators import RegexValidator
from django.db import models
from django.db.models.functions import Lower

IDENTIFIER_VALIDATOR = RegexValidator(
    regex=r"^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$",
    message="Use 3-63 characters: lowercase letters, digits and hyphens, not at either end.",
)


class Tenant(models.Model):
    """An independent customer or organization using the platform (§2 tenant level)."""

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"
        ARCHIVED = "archived", "Archived"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    identifier = models.CharField(max_length=63, validators=[IDENTIFIER_VALIDATOR])
    name = models.CharField(max_length=200)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    folder = models.OneToOneField(
        "iam.Folder", on_delete=models.PROTECT, related_name="tenant"
    )
    default_entity = models.ForeignKey(
        "tenancy.TenantEntity",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    modules = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                Lower("identifier"), name="tenancy_tenant_identifier_ci_unique"
            ),
            # target of the composite FK membership(tenant_id, folder_id) -> tenant(id, folder_id)
            models.UniqueConstraint(
                fields=["id", "folder"], name="tenancy_tenant_id_folder_unique"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.identifier})"


class TenantEntity(models.Model):
    """An organization, subsidiary, ministry or branch inside exactly one tenant (§2, §4)."""

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"
        ARCHIVED = "archived", "Archived"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT, related_name="entities")
    name = models.CharField(max_length=200)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    folder = models.OneToOneField(
        "iam.Folder", on_delete=models.PROTECT, related_name="tenant_entity"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]
        verbose_name = "Tenant entity"
        verbose_name_plural = "Tenant entities"
        constraints = [
            models.UniqueConstraint(
                fields=["id", "tenant"], name="tenancy_entity_id_tenant_unique"
            ),
            models.UniqueConstraint(
                Lower("name"), "tenant", name="tenancy_entity_name_ci_unique_per_tenant"
            ),
            # Phase 4: target of the composite FKs (entity_id, folder_id) of units, positions
            # and assignments, whose folder must be their entity's folder
            models.UniqueConstraint(
                fields=["id", "folder"], name="tenancy_entity_id_folder_unique"
            ),
        ]

    def __str__(self) -> str:
        return self.name


class TenantMembership(models.Model):
    """A user's membership in one tenant, separate from the user identity (§5)."""

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        "iam.User", on_delete=models.PROTECT, related_name="tenant_memberships"
    )
    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT, related_name="memberships")
    # Always the tenant's folder (composite FK in 0002); lets the existing RBAC engine scope
    # memberships by folder like every other folder-owned object.
    folder = models.ForeignKey("iam.Folder", on_delete=models.PROTECT, related_name="+")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    roles = models.ManyToManyField("iam.Role", related_name="+", blank=True)
    all_entities = models.BooleanField(default=False)
    entities = models.ManyToManyField(
        TenantEntity,
        through="tenancy.MembershipEntityScope",
        related_name="memberships",
        blank=True,
    )
    modules = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "tenant"], name="tenancy_membership_user_tenant_unique"
            ),
            models.UniqueConstraint(
                fields=["id", "tenant"], name="tenancy_membership_id_tenant_unique"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user_id} in {self.tenant_id}"


class MembershipEntityScope(models.Model):
    """Entity scope of a membership. The tenant column lets two composite FKs (0002) make a
    scope on another tenant's entity impossible at database level (§4, §7)."""

    membership = models.ForeignKey(
        TenantMembership, on_delete=models.CASCADE, related_name="entity_scopes"
    )
    entity = models.ForeignKey(TenantEntity, on_delete=models.PROTECT, related_name="+")
    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT, related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["membership", "entity"], name="tenancy_scope_membership_entity_unique"
            ),
        ]


class MembershipRoleAssignment(models.Model):
    """Links a RoleAssignment to the membership that generated it."""

    membership = models.ForeignKey(
        TenantMembership, on_delete=models.CASCADE, related_name="role_assignment_links"
    )
    role_assignment = models.OneToOneField(
        "iam.RoleAssignment", on_delete=models.CASCADE, related_name="tenant_membership_link"
    )


# ---------------------------------------------------------------- Phase 4: organizational hierarchy
# Design docs/multi_tenant_phase4_design.md §4-§6. Units, positions and assignments are
# organization data, not scopes: no folder is created for them and no RoleAssignment is generated
# from them. Their `folder` is always their entity's folder (composite FK in migration 0006), only
# so that the existing RBAC engine scopes who may see or edit them. Nothing in the engine,
# approvals or notifications reads them (§2: a position grants no permission or approval
# authority).


class OrganizationalUnit(models.Model):
    """A department or sub-unit inside one entity (§2). Never a separate entity or tenant."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT, related_name="+")
    entity = models.ForeignKey(TenantEntity, on_delete=models.PROTECT, related_name="units")
    folder = models.ForeignKey("iam.Folder", on_delete=models.PROTECT, related_name="+")
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="children"
    )
    name = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]
        verbose_name = "Organizational unit"
        constraints = [
            # target of the composite FKs (parent_id, entity_id) and (unit_id, entity_id)
            models.UniqueConstraint(fields=["id", "entity"], name="tenancy_unit_id_entity_unique"),
        ]

    def __str__(self) -> str:
        return self.name


class Position(models.Model):
    """An organizational position defined for one entity (§2; Q-P4-6). The description states
    the responsibility (Q-P4-5)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT, related_name="+")
    entity = models.ForeignKey(TenantEntity, on_delete=models.PROTECT, related_name="positions")
    folder = models.ForeignKey("iam.Folder", on_delete=models.PROTECT, related_name="+")
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(fields=["id", "entity"], name="tenancy_position_id_entity_unique"),
            models.UniqueConstraint(
                Lower("name"), "entity", name="tenancy_position_name_ci_unique_per_entity"
            ),
        ]

    def __str__(self) -> str:
        return self.name


class PositionAssignment(models.Model):
    """A member holding a position in a unit of their authorized entity scope (§2). Grants
    nothing."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT, related_name="+")
    entity = models.ForeignKey(TenantEntity, on_delete=models.PROTECT, related_name="+")
    folder = models.ForeignKey("iam.Folder", on_delete=models.PROTECT, related_name="+")
    membership = models.ForeignKey(
        TenantMembership, on_delete=models.PROTECT, related_name="position_assignments"
    )
    position = models.ForeignKey(Position, on_delete=models.PROTECT, related_name="assignments")
    unit = models.ForeignKey(OrganizationalUnit, on_delete=models.PROTECT, related_name="assignments")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["membership", "position", "unit"], name="tenancy_assignment_unique"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.membership_id} as {self.position_id} in {self.unit_id}"
