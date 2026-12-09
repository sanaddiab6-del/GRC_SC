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
