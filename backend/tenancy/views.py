"""Tenancy API (design §4.5). Backend only; the administration UI is Phase 5.

Reads reuse BaseModelViewSet: the queryset is scoped by the existing RBAC engine through each
row's folder, and object permissions use RBACPermissions (deny by default). Writes never use the
generic ModelViewSet create/update paths. They go through tenancy.services, which check the
actor's permission again, run in one transaction and keep RoleAssignments in step.
"""

from __future__ import annotations

from uuid import UUID

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from rest_framework import status as http
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed, ValidationError
from rest_framework.response import Response

from core.views import BaseModelViewSet

from . import services
from .models import (
    OrganizationalUnit,
    Position,
    PositionAssignment,
    Tenant,
    TenantEntity,
    TenantMembership,
)
from .serializers import (
    AssignmentCreateInputSerializer,
    EntityCreateInputSerializer,
    EntityRenameInputSerializer,
    MembershipCreateInputSerializer,
    MembershipUpdateInputSerializer,
    OrganizationalUnitReadSerializer,
    PositionAssignmentReadSerializer,
    PositionCreateInputSerializer,
    PositionReadSerializer,
    PositionUpdateInputSerializer,
    ProvisionInputSerializer,
    StatusInputSerializer,
    TenantEntityReadSerializer,
    TenantMembershipReadSerializer,
    TenantReadSerializer,
    TenantUpdateInputSerializer,
    UnitCreateInputSerializer,
    UnitUpdateInputSerializer,
)


def _call(fn, *args, **kwargs):
    """Run a service; its Django validation errors become HTTP 400 (PermissionDenied → 403)."""
    try:
        return fn(*args, **kwargs)
    except DjangoValidationError as exc:
        raise ValidationError(getattr(exc, "message_dict", None) or {"detail": exc.messages})


def _parse(serializer_class, request, **kwargs):
    serializer = serializer_class(data=request.data, **kwargs)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


class _TenancyViewSet(BaseModelViewSet):
    read_serializer = None
    search_fields = ["name"]

    def get_serializer_class(self, **kwargs):
        return self.read_serializer


class _ServiceWritesOnly:
    """Phase 4 design §7: every write goes through a service. The generic `batch-action` of
    BaseModelViewSet writes rows directly, so the views opened or added in Phase 4 do not offer it
    (a plain method in place of the action: the router builds no route for it)."""

    def batch_action(self, request):  # pragma: no cover - never routed
        raise MethodNotAllowed("POST")


class TenantViewSet(_TenancyViewSet):
    model = Tenant
    read_serializer = TenantReadSerializer
    search_fields = ["name", "identifier"]
    http_method_names = ["get", "post", "patch", "head", "options"]
    permission_overrides = {"status": "change_tenant", "provision": "add_tenant"}

    def create(self, request, *args, **kwargs):
        raise MethodNotAllowed("POST", detail="Use provision/ to create a tenant.")

    @action(detail=False, methods=["post"])
    def provision(self, request):
        data = _parse(ProvisionInputSerializer, request)
        tenant = _call(services.provision_tenant, request.user, **data)
        return Response(TenantReadSerializer(tenant).data, status=http.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        tenant = self.get_object()
        data = _parse(TenantUpdateInputSerializer, request)
        tenant = _call(services.update_tenant, request.user, tenant, **data)
        return Response(TenantReadSerializer(tenant).data)

    def update(self, request, *args, **kwargs):
        if not kwargs.get("partial"):
            raise MethodNotAllowed("PUT")
        return self.partial_update(request, *args, **kwargs)

    @action(detail=True, methods=["post"])
    def status(self, request, pk=None):
        tenant = self.get_object()
        data = _parse(StatusInputSerializer, request)
        tenant = _call(services.set_tenant_status, request.user, tenant, data["status"])
        return Response(TenantReadSerializer(tenant).data)


class TenantEntityViewSet(_ServiceWritesOnly, _TenancyViewSet):
    """Entity management (Phase 4 design §3, §8): create, rename, status. No delete (Q-P4-15) and
    no tenant change (§4)."""

    model = TenantEntity
    read_serializer = TenantEntityReadSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]
    permission_overrides = {"status": "change_tenantentity"}

    def create(self, request, *args, **kwargs):
        data = _parse(EntityCreateInputSerializer, request)
        entity = _call(services.create_entity, request.user, **data)
        return Response(TenantEntityReadSerializer(entity).data, status=http.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        entity = self.get_object()
        data = _parse(EntityRenameInputSerializer, request)
        entity = _call(services.rename_entity, request.user, entity, **data)
        return Response(TenantEntityReadSerializer(entity).data)

    def update(self, request, *args, **kwargs):
        if not kwargs.get("partial"):
            raise MethodNotAllowed("PUT")
        return self.partial_update(request, *args, **kwargs)

    @action(detail=True, methods=["post"])
    def status(self, request, pk=None):
        entity = self.get_object()
        data = _parse(StatusInputSerializer, request)
        entity = _call(services.set_entity_status, request.user, entity, data["status"])
        return Response(TenantEntityReadSerializer(entity).data)


class TenantMembershipViewSet(_TenancyViewSet):
    model = TenantMembership
    read_serializer = TenantMembershipReadSerializer
    search_fields = []
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    permission_overrides = {"status": "change_tenantmembership"}

    def get_queryset(self):
        """Phase 4 design §8: `?entity=` keeps the members whose scope covers that entity (assigning
        authorized users, §4). The base queryset is the engine-scoped one."""
        queryset = super().get_queryset()
        entity_id = self.request.query_params.get("entity")
        if not entity_id:
            return queryset
        try:
            entity = TenantEntity.objects.filter(pk=UUID(str(entity_id))).first()
        except ValueError:
            entity = None
        if entity is None:
            return queryset.none()
        return queryset.filter(
            Q(all_entities=True, tenant_id=entity.tenant_id) | Q(entity_scopes__entity_id=entity.pk)
        ).distinct()

    def create(self, request, *args, **kwargs):
        data = _parse(MembershipCreateInputSerializer, request)
        membership = _call(services.create_membership, request.user, **data)
        return Response(
            TenantMembershipReadSerializer(membership).data, status=http.HTTP_201_CREATED
        )

    def partial_update(self, request, *args, **kwargs):
        membership = self.get_object()
        data = _parse(MembershipUpdateInputSerializer, request)
        membership = _call(services.update_membership, request.user, membership, **data)
        return Response(TenantMembershipReadSerializer(membership).data)

    def update(self, request, *args, **kwargs):
        if not kwargs.get("partial"):
            raise MethodNotAllowed("PUT")
        return self.partial_update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        membership = self.get_object()
        _call(services.delete_membership, request.user, membership)
        return Response(status=http.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"])
    def status(self, request, pk=None):
        membership = self.get_object()
        data = _parse(StatusInputSerializer, request)
        membership = _call(services.set_membership_status, request.user, membership, data["status"])
        return Response(TenantMembershipReadSerializer(membership).data)


class OrganizationalUnitViewSet(_ServiceWritesOnly, _TenancyViewSet):
    """Organizational units and sub-units of an entity (Phase 4 design §4, §8). The engine scopes
    reads through the unit's folder, which is its entity's folder."""

    model = OrganizationalUnit
    read_serializer = OrganizationalUnitReadSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    filterset_fields = ["entity", "parent"]

    def create(self, request, *args, **kwargs):
        data = _parse(UnitCreateInputSerializer, request)
        unit = _call(services.create_unit, request.user, **data)
        return Response(OrganizationalUnitReadSerializer(unit).data, status=http.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        unit = self.get_object()
        data = _parse(UnitUpdateInputSerializer, request)
        unit = _call(services.update_unit, request.user, unit, **data)
        return Response(OrganizationalUnitReadSerializer(unit).data)

    def update(self, request, *args, **kwargs):
        if not kwargs.get("partial"):
            raise MethodNotAllowed("PUT")
        return self.partial_update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        unit = self.get_object()
        _call(services.delete_unit, request.user, unit)
        return Response(status=http.HTTP_204_NO_CONTENT)


class PositionViewSet(_ServiceWritesOnly, _TenancyViewSet):
    """Positions of an entity (Phase 4 design §5.1, §8). A position grants nothing (§5.3)."""

    model = Position
    read_serializer = PositionReadSerializer
    search_fields = ["name", "description"]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    filterset_fields = ["entity"]

    def create(self, request, *args, **kwargs):
        data = _parse(PositionCreateInputSerializer, request)
        position = _call(services.create_position, request.user, **data)
        return Response(PositionReadSerializer(position).data, status=http.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        position = self.get_object()
        data = _parse(PositionUpdateInputSerializer, request)
        position = _call(services.update_position, request.user, position, **data)
        return Response(PositionReadSerializer(position).data)

    def update(self, request, *args, **kwargs):
        if not kwargs.get("partial"):
            raise MethodNotAllowed("PUT")
        return self.partial_update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        position = self.get_object()
        _call(services.delete_position, request.user, position)
        return Response(status=http.HTTP_204_NO_CONTENT)


class PositionAssignmentViewSet(_ServiceWritesOnly, _TenancyViewSet):
    """Who holds which position in which unit (Phase 4 design §5.2, §8). Create and delete only."""

    model = PositionAssignment
    read_serializer = PositionAssignmentReadSerializer
    search_fields = []
    http_method_names = ["get", "post", "delete", "head", "options"]
    filterset_fields = ["entity", "unit", "position", "membership"]

    def create(self, request, *args, **kwargs):
        data = _parse(AssignmentCreateInputSerializer, request)
        assignment = _call(services.create_assignment, request.user, **data)
        return Response(PositionAssignmentReadSerializer(assignment).data, status=http.HTTP_201_CREATED)

    def destroy(self, request, *args, **kwargs):
        assignment = self.get_object()
        _call(services.delete_assignment, request.user, assignment)
        return Response(status=http.HTTP_204_NO_CONTENT)
