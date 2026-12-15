"""Tenancy API (design §4.5). Backend only; the administration UI is Phase 5.

Reads reuse BaseModelViewSet: the queryset is scoped by the existing RBAC engine through each
row's folder, and object permissions use RBACPermissions (deny by default). Writes never use the
generic ModelViewSet create/update paths. They go through tenancy.services, which check the
actor's permission again, run in one transaction and keep RoleAssignments in step.
"""

from __future__ import annotations

from datetime import datetime, time
from uuid import UUID

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from rest_framework import mixins, viewsets
from rest_framework import status as http
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.context import selected_tenant_var
from core.views import BaseModelViewSet
from iam.models import Folder, Role

from . import services
from .modules import MODULES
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
    AuditEntryReadSerializer,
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

    def batch_action(self, request):  # pragma: no cover - never routed
        """Phase 4 design §7: every write goes through a service. The generic `batch-action` of
        BaseModelViewSet writes rows directly, so no tenancy view offers it (a plain method in
        place of the action: the router builds no route for it)."""
        raise MethodNotAllowed("POST")


class TenantViewSet(_TenancyViewSet):
    model = Tenant
    read_serializer = TenantReadSerializer
    search_fields = ["name", "identifier"]
    http_method_names = ["get", "post", "patch", "head", "options"]
    permission_overrides = {"status": "change_tenant", "provision": "add_tenant"}

    # Phase 5 (design §4, decision in §13): a member reads the tenants of their own memberships,
    # so that an Entity Administrator (whose permissions are on entity folders, not on the tenant
    # folder) can pick the tenant on the organization screens. Same rule as the tenant header
    # (middleware.tenant_selectable): an active membership in an active tenant. Read only, and
    # only id, identifier, name, status and modules (TenantReadSerializer, "member_view").
    def _member_tenant_ids(self) -> set:
        return set(
            TenantMembership.objects.filter(
                user=self.request.user, status="active", tenant__status="active"
            ).values_list("tenant_id", flat=True)
        )

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action not in ("list", "retrieve"):
            return queryset
        self._permitted_ids = set(queryset.values_list("id", flat=True))
        self._member_ids = self._member_tenant_ids()
        return Tenant.objects.filter(id__in=self._permitted_ids | self._member_ids)

    def check_object_permissions(self, request, obj):
        if (
            self.action == "retrieve"
            and obj.id not in self._permitted_ids
            and obj.id in self._member_ids
        ):
            return  # read through the caller's own active membership (see above)
        super().check_object_permissions(request, obj)

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if self.action in ("list", "retrieve") and hasattr(self, "_permitted_ids"):
            context["tenant_permitted_ids"] = self._permitted_ids
        return context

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


class TenantEntityViewSet(_TenancyViewSet):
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


class OrganizationalUnitViewSet(_TenancyViewSet):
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


class PositionViewSet(_TenancyViewSet):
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


class PositionAssignmentViewSet(_TenancyViewSet):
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


# ---------------------------------------------------------------- Phase 5 read endpoints (design §7)

# §7.1: the administrative content types the platform administrator sees in the audit history.
# Never the entries of other models, so the changes of confidential records are not shown (§2).
PLATFORM_AUDIT_MODELS = (
    ("tenancy", "tenant"),
    ("tenancy", "tenantentity"),
    ("tenancy", "tenantmembership"),
    ("tenancy", "membershipentityscope"),  # Q-P5-10
    ("iam", "user"),
)

# §7.2: who may read the catalogue: anyone who may create or change memberships or tenants.
CATALOGUE_CODENAMES = (
    "add_tenant",
    "change_tenant",
    "add_tenantmembership",
    "change_tenantmembership",
)


def _holds(user, codename: str, folder) -> bool:
    try:
        services.require_permission(user, codename, folder)
    except DjangoPermissionDenied:
        return False
    return True


class AuditLogViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """`GET /api/tenancy/audit-log/` (design §3.6, §7.1, Q-P5-6). Read-only, list only.

    - A tenant selected (X-Tenant-Id, validated by the middleware): that tenant's entries
      (`additional_data.tenant_id`, Q-P3-7), for holders of `view_logentry` on the tenant folder:
      tenant-wide Tenant Administrators (an entity-scoped membership has no assignment there).
    - No tenant selected: the administration entries of PLATFORM_AUDIT_MODELS, for holders of
      `view_logentry` on the root folder (platform administrator).
    - Anyone else: refused (deny by default). Entries of another tenant: never.

    Filters: `timestamp_after`, `timestamp_before` (ISO date or date-time), `actor` (user id),
    `object_type` (`app_label.model`), `tenant` (tenant id).
    """

    serializer_class = AuditEntryReadSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "head", "options"]

    def get_queryset(self):
        from auditlog.models import LogEntry

        user = self.request.user
        selected = selected_tenant_var.get()
        entries = LogEntry.objects.select_related("content_type", "actor")
        if selected is not None:
            tenant = Tenant.objects.select_related("folder").filter(pk=selected).first()
            if tenant is None or not _holds(user, "view_logentry", tenant.folder):
                raise PermissionDenied("Missing permission view_logentry on this tenant.")
            entries = entries.filter(additional_data__tenant_id=str(tenant.pk))
        else:
            if not _holds(user, "view_logentry", Folder.get_root_folder()):
                raise PermissionDenied("Missing permission view_logentry on the platform.")
            types = Q(pk__in=[])
            for app_label, model in PLATFORM_AUDIT_MODELS:
                types |= Q(content_type__app_label=app_label, content_type__model=model)
            entries = entries.filter(types)
        return self._filter(entries).order_by("-timestamp", "-id")

    def _filter(self, entries):
        params = self.request.query_params
        for name, lookup in (("timestamp_after", "gte"), ("timestamp_before", "lte")):
            value = params.get(name)
            if value:
                entries = entries.filter(**{f"timestamp__{lookup}": self._moment(name, value, lookup)})
        actor = params.get("actor")
        if actor:
            entries = entries.filter(actor_id=self._uuid("actor", actor))
        object_type = params.get("object_type")
        if object_type:
            app_label, _, model = object_type.partition(".")
            if not app_label or not model:
                raise ValidationError({"object_type": "Use app_label.model."})
            entries = entries.filter(content_type__app_label=app_label, content_type__model=model)
        tenant = params.get("tenant")
        if tenant:
            entries = entries.filter(additional_data__tenant_id=str(self._uuid("tenant", tenant)))
        return entries

    @staticmethod
    def _uuid(name, value):
        try:
            return UUID(str(value))
        except ValueError:
            raise ValidationError({name: "Not a valid id."})

    @staticmethod
    def _moment(name, value, lookup):
        moment = parse_datetime(value)
        if moment is None:
            day = parse_date(value)
            if day is None:
                raise ValidationError({name: "Use an ISO date or date-time."})
            moment = datetime.combine(day, time.max if lookup == "lte" else time.min)
        if timezone.is_naive(moment):
            moment = timezone.make_aware(moment)
        return moment


class CatalogueView(APIView):
    """`GET /api/tenancy/catalogue/` (design §3.4, §3.5, §7.2). Read-only: the module registry and
    the roles a membership may hold, with the permissions each grants grouped by model. Visible to
    anyone who may create or change memberships or tenants (root, or the folder of a tenant they
    are a member of); refused otherwise."""

    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "head", "options"]

    def get(self, request):
        user = request.user
        folders = [Folder.get_root_folder()] + [
            m.tenant.folder
            for m in TenantMembership.objects.filter(user=user).select_related("tenant__folder")
        ]
        if not any(_holds(user, c, f) for f in folders for c in CATALOGUE_CODENAMES):
            raise PermissionDenied("Missing permission to manage tenants or memberships.")
        roles = {
            r.name: r
            for r in Role.objects.filter(name__in=services.MEMBERSHIP_ROLE_NAMES).prefetch_related(
                "permissions__content_type"
            )
        }
        out_roles = []
        for name in services.MEMBERSHIP_ROLE_NAMES:
            role = roles.get(name)
            if role is None:
                continue
            grouped: dict[str, list[str]] = {}
            for perm in role.permissions.all():
                label = f"{perm.content_type.app_label}.{perm.content_type.model}"
                grouped.setdefault(label, []).append(perm.codename)
            out_roles.append(
                {
                    "id": str(role.id),  # the membership API takes roles by id (design §13)
                    "name": role.name,
                    "display_name": str(role),
                    "permissions": {k: sorted(v) for k, v in sorted(grouped.items())},
                }
            )
        modules = [{"key": key, "label": spec["label"]} for key, spec in MODULES.items()]
        return Response({"modules": modules, "roles": out_roles})


class WorkspacesView(APIView):
    """`GET /api/tenancy/workspaces/` (Phase 6 design §3.1, spec §8): the caller's own workspaces.

    One row per tenant where the caller holds an active membership and the tenant is active (the
    rule of the tenant header, `middleware.tenant_selectable`), with the active entities inside
    that membership's scope (every active entity when it covers all entities). Read-only, the
    caller's own data only: no roles, modules, folders or other users. A platform administrator
    without memberships gets an empty list.

    Decision 2026-12-15 (design §13): with a tenant selected (X-Tenant-Id, validated by the
    middleware) only that workspace is returned, so no answer shows another workspace while one is
    selected. The selection page and the switcher call it without a workspace."""

    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "head", "options"]

    def get(self, request):
        from .middleware import selectable_entities, tenant_selectable

        user = request.user
        rows = []
        memberships = (
            TenantMembership.objects.filter(user=user, status="active", tenant__status="active")
            .select_related("tenant")
            .order_by("tenant__name", "tenant__identifier")
        )
        selected = selected_tenant_var.get()
        if selected is not None:
            memberships = memberships.filter(tenant_id=selected)
        for membership in memberships:
            tenant = membership.tenant
            if not tenant_selectable(user, tenant.pk):
                continue
            entities = selectable_entities(user, tenant.pk).order_by("name").values("id", "name")
            rows.append(
                {
                    "id": str(tenant.pk),
                    "identifier": tenant.identifier,
                    "name": tenant.name,
                    "entities": [{"id": str(e["id"]), "name": e["name"]} for e in entities],
                }
            )
        return Response(rows)
