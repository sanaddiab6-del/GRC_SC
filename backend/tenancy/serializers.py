"""Tenancy API serializers. Read serializers describe rows. Input serializers only parse the
request: every rule is enforced by tenancy.services."""

from __future__ import annotations

from rest_framework import serializers

from iam.models import Role, User

from .models import (
    OrganizationalUnit,
    Position,
    PositionAssignment,
    Tenant,
    TenantEntity,
    TenantMembership,
)


class TenantReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tenant
        fields = [
            "id",
            "identifier",
            "name",
            "status",
            "folder",
            "default_entity",
            "modules",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    MEMBER_VIEW_FIELDS = ("id", "identifier", "name", "status", "modules")

    def to_representation(self, instance):
        data = super().to_representation(instance)
        permitted = self.context.get("tenant_permitted_ids")
        if permitted is not None and instance.id not in permitted:
            # read through the caller's own membership only (TenantViewSet, Phase 5 §13)
            data = {k: v for k, v in data.items() if k in self.MEMBER_VIEW_FIELDS}
        return data


class TenantEntityReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = TenantEntity
        fields = ["id", "tenant", "name", "status", "folder", "created_at", "updated_at"]
        read_only_fields = fields


class TenantMembershipReadSerializer(serializers.ModelSerializer):
    roles = serializers.SlugRelatedField(slug_field="name", many=True, read_only=True)
    entities = serializers.PrimaryKeyRelatedField(many=True, read_only=True)

    class Meta:
        model = TenantMembership
        fields = [
            "id",
            "user",
            "tenant",
            "status",
            "roles",
            "all_entities",
            "entities",
            "modules",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class ProvisionInputSerializer(serializers.Serializer):
    name = serializers.CharField()
    identifier = serializers.CharField()
    status = serializers.CharField(default=Tenant.Status.ACTIVE)
    initial_admin = serializers.PrimaryKeyRelatedField(queryset=User.objects.all())
    default_entity_name = serializers.CharField()
    modules = serializers.ListField(child=serializers.CharField(), allow_empty=True)


class TenantUpdateInputSerializer(serializers.Serializer):
    name = serializers.CharField(required=False)
    modules = serializers.ListField(child=serializers.CharField(), required=False, allow_empty=True)

    def validate(self, attrs):
        unknown = set(self.initial_data) - {"name", "modules"}
        if unknown:  # the identifier, status and folder are not changed here
            raise serializers.ValidationError(
                {f: "This field cannot be changed here." for f in sorted(unknown)}
            )
        return attrs


class StatusInputSerializer(serializers.Serializer):
    status = serializers.CharField()


class MembershipCreateInputSerializer(serializers.Serializer):
    tenant = serializers.PrimaryKeyRelatedField(queryset=Tenant.objects.all())
    user = serializers.PrimaryKeyRelatedField(queryset=User.objects.all())
    roles = serializers.PrimaryKeyRelatedField(queryset=Role.objects.all(), many=True)
    all_entities = serializers.BooleanField(default=False)
    entities = serializers.PrimaryKeyRelatedField(
        queryset=TenantEntity.objects.all(), many=True, required=False, default=list
    )
    modules = serializers.ListField(child=serializers.CharField(), required=False, default=list)


class MembershipUpdateInputSerializer(serializers.Serializer):
    roles = serializers.PrimaryKeyRelatedField(queryset=Role.objects.all(), many=True, required=False)
    all_entities = serializers.BooleanField(required=False)
    entities = serializers.PrimaryKeyRelatedField(
        queryset=TenantEntity.objects.all(), many=True, required=False
    )
    modules = serializers.ListField(child=serializers.CharField(), required=False)

    def validate(self, attrs):
        unknown = set(self.initial_data) - {"roles", "all_entities", "entities", "modules"}
        if unknown:  # user and tenant of a membership never change
            raise serializers.ValidationError(
                {f: "This field cannot be changed here." for f in sorted(unknown)}
            )
        return attrs


# ---------------------------------------------------------------- Phase 4: entity management


class EntityCreateInputSerializer(serializers.Serializer):
    tenant = serializers.PrimaryKeyRelatedField(queryset=Tenant.objects.all())
    name = serializers.CharField()


class EntityRenameInputSerializer(serializers.Serializer):
    name = serializers.CharField()

    def validate(self, attrs):
        unknown = set(self.initial_data) - {"name"}
        if unknown:  # the tenant of an entity never changes (§4); status has its own action
            raise serializers.ValidationError(
                {f: "This field cannot be changed here." for f in sorted(unknown)}
            )
        return attrs


class OrganizationalUnitReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrganizationalUnit
        fields = ["id", "tenant", "entity", "parent", "name", "created_at", "updated_at"]
        read_only_fields = fields


class UnitCreateInputSerializer(serializers.Serializer):
    entity = serializers.PrimaryKeyRelatedField(queryset=TenantEntity.objects.all())
    name = serializers.CharField()
    parent = serializers.PrimaryKeyRelatedField(
        queryset=OrganizationalUnit.objects.all(), required=False, allow_null=True
    )


class UnitUpdateInputSerializer(serializers.Serializer):
    name = serializers.CharField(required=False)
    parent = serializers.PrimaryKeyRelatedField(
        queryset=OrganizationalUnit.objects.all(), required=False, allow_null=True
    )

    def validate(self, attrs):
        unknown = set(self.initial_data) - {"name", "parent"}
        if unknown:  # a unit never changes entity or tenant (design §4)
            raise serializers.ValidationError(
                {f: "This field cannot be changed here." for f in sorted(unknown)}
            )
        return attrs


class PositionReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Position
        fields = ["id", "tenant", "entity", "name", "description", "created_at", "updated_at"]
        read_only_fields = fields


class PositionCreateInputSerializer(serializers.Serializer):
    entity = serializers.PrimaryKeyRelatedField(queryset=TenantEntity.objects.all())
    name = serializers.CharField()
    description = serializers.CharField(required=False, allow_blank=True, default="")


class PositionUpdateInputSerializer(serializers.Serializer):
    name = serializers.CharField(required=False)
    description = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        unknown = set(self.initial_data) - {"name", "description"}
        if unknown:  # a position never changes entity or tenant (design §5.1)
            raise serializers.ValidationError(
                {f: "This field cannot be changed here." for f in sorted(unknown)}
            )
        return attrs


class PositionAssignmentReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = PositionAssignment
        fields = ["id", "tenant", "entity", "membership", "position", "unit", "created_at", "updated_at"]
        read_only_fields = fields


class AssignmentCreateInputSerializer(serializers.Serializer):
    membership = serializers.PrimaryKeyRelatedField(queryset=TenantMembership.objects.all())
    position = serializers.PrimaryKeyRelatedField(queryset=Position.objects.all())
    unit = serializers.PrimaryKeyRelatedField(queryset=OrganizationalUnit.objects.all())


class AuditEntryReadSerializer(serializers.Serializer):
    """Phase 5 design §3.6, §7.1: one administrative audit entry (read-only)."""

    id = serializers.IntegerField(read_only=True)
    timestamp = serializers.DateTimeField(read_only=True)
    actor = serializers.SerializerMethodField()
    action = serializers.SerializerMethodField()
    object_type = serializers.SerializerMethodField()
    object_pk = serializers.CharField(read_only=True)
    object_repr = serializers.CharField(read_only=True)
    changes = serializers.SerializerMethodField()
    tenant = serializers.SerializerMethodField()

    # Decision of 2026-12-14 (design §13): a user account's password hash is never returned; the
    # entry still shows that the password changed. Stored entries are not modified.
    MASKED = {("iam", "user"): ("password",)}

    def get_changes(self, entry):
        changes = entry.changes
        ct = entry.content_type
        masked = self.MASKED.get((ct.app_label, ct.model), ()) if ct is not None else ()
        if not isinstance(changes, dict) or not masked:
            return changes
        out = dict(changes)
        for field in masked:
            if field in out:
                value = out[field]
                out[field] = ["***" for _ in value] if isinstance(value, list) else "***"
        return out

    def get_actor(self, entry):
        if entry.actor_id is None:
            return None
        return {"id": str(entry.actor_id), "email": getattr(entry.actor, "email", None)}

    def get_action(self, entry):
        return entry.get_action_display()

    def get_object_type(self, entry):
        ct = entry.content_type
        return f"{ct.app_label}.{ct.model}" if ct is not None else None

    def get_tenant(self, entry):
        return (entry.additional_data or {}).get("tenant_id")
