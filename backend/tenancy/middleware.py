"""Selected tenant and entity for each request (Phase 3 design §2.1, spec §6 factor 3; Phase 6
design §3.2-§3.4, spec §8).

The client may send `X-Tenant-Id: <tenant uuid>` as a request. The server validates it on every
call: the authenticated user must hold an active membership in that tenant, and the tenant must be
active. Otherwise the request is refused with 403, never silently widened or narrowed. Without the
header no tenant is selected and the RBAC engine exposes no tenant folder.

Phase 6 (Q-P6-1): the client may also send `X-Entity-Id: <entity uuid>` to select one entity of
the selected tenant. It is validated on every call too: a tenant must be selected, and the entity
must belong to it, be active (E2) and lie in the caller's membership scope; otherwise 403. A valid
entity narrows the request to the entity's folder subtree through the existing focus narrowing of
the engine (`focus_folder_id_var`), which only ever intersects results.

Refusals carry a stable `code` (Phase 6 §3.4) next to the unchanged `detail` message.
"""

from __future__ import annotations

from typing import Optional
from uuid import UUID

import structlog
from django.http import JsonResponse
from rest_framework.exceptions import APIException
from rest_framework.request import Request
from rest_framework.settings import api_settings

from core.context import focus_folder_id_var, selected_tenant_var
from core.focus_middleware import FOCUS_MODE_EXEMPT_PATHS, _is_truthy

logger = structlog.getLogger(__name__)

HEADER = "X-Tenant-Id"
ENTITY_HEADER = "X-Entity-Id"

CODE_TENANT = "tenant_not_selectable"
CODE_ENTITY = "entity_not_selectable"
CODE_MODULE = "module_not_enabled"

# Phase 6 design §3.3: the tenant middleware has its own exempt list, the focus list minus
# the current-user endpoint, so that the current user is answered for the selected workspace.
# The focus middleware's own list is unchanged.
TENANT_EXEMPT_PATHS = tuple(p for p in FOCUS_MODE_EXEMPT_PATHS if p != "/api/iam/current-user/")


def _is_path_exempt(request) -> bool:
    """Same rule as `core.focus_middleware._is_path_exempt`, over TENANT_EXEMPT_PATHS."""
    if request.path == "/api/folders/":
        return _is_truthy(request.GET.get("no_focus"))
    return any(request.path.startswith(p) for p in TENANT_EXEMPT_PATHS)


def _authenticated_user(request):
    user = getattr(request, "user", None)
    if user is not None and getattr(user, "is_authenticated", False):
        return user
    drf_request = Request(
        request, authenticators=[cls() for cls in api_settings.DEFAULT_AUTHENTICATION_CLASSES]
    )
    try:
        user = drf_request.user
    except APIException:
        return None
    return user if getattr(user, "is_authenticated", False) else None


def tenant_selectable(user, tenant_id) -> bool:
    """Factor 2 + 3: an active membership of `user` in the active tenant `tenant_id`."""
    from tenancy.boundary import get_tenancy_state

    state = get_tenancy_state()
    return (
        state.tenant_status.get(tenant_id) == "active"
        and state.membership_status.get((user.pk, tenant_id)) == "active"
    )


def selectable_entities(user, tenant_id):
    """Phase 6 §3.1/§3.2: the active entities of `tenant_id` inside `user`'s active membership
    scope (every active entity when the membership covers all entities). Empty when the tenant
    is not selectable for the user. Read from the database, so it is always current."""
    from tenancy.models import TenantEntity, TenantMembership

    if not tenant_selectable(user, tenant_id):
        return TenantEntity.objects.none()
    membership = (
        TenantMembership.objects.filter(user=user, tenant_id=tenant_id, status="active")
        .only("id", "all_entities")
        .first()
    )
    if membership is None:
        return TenantEntity.objects.none()
    entities = TenantEntity.objects.filter(tenant_id=tenant_id, status="active")
    if not membership.all_entities:
        entities = entities.filter(id__in=membership.entity_scopes.values("entity_id"))
    return entities


def selectable_tenant_ids(user) -> list:
    """Phase 6 §3.1/§3.3: the tenants `user` may select (active membership, active tenant)."""
    from tenancy.models import TenantMembership

    ids = TenantMembership.objects.filter(
        user=user, status="active", tenant__status="active"
    ).values_list("tenant_id", flat=True)
    return [t for t in ids if tenant_selectable(user, t)]


def entity_folder(user, tenant_id, entity_id) -> Optional[UUID]:
    """The folder of `entity_id` if the user may select it in `tenant_id`, else None."""
    row = selectable_entities(user, tenant_id).filter(pk=entity_id).values_list("folder_id", flat=True)
    return row.first()


def _refuse(message: str, code: str) -> JsonResponse:
    return JsonResponse({"detail": message, "code": code}, status=403)


def _uuid(raw: str) -> Optional[UUID]:
    try:
        return UUID(raw.strip())
    except (ValueError, AttributeError):
        return None


class TenantContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        tenant_id = None
        entity_selected = None
        focus_entity = None
        user = None
        raw = request.headers.get(HEADER)
        raw_entity = request.headers.get(ENTITY_HEADER)
        if (raw or raw_entity) and not _is_path_exempt(request):
            user = _authenticated_user(request)
            if user is not None:  # unauthenticated requests are refused by the views
                if raw:
                    requested = _uuid(raw)
                    if requested is None:
                        return _refuse("Invalid tenant identifier.", CODE_TENANT)
                    if not tenant_selectable(user, requested):
                        logger.warning("tenant selection refused", path=request.path)
                        return _refuse("You do not have access to this tenant.", CODE_TENANT)
                    tenant_id = requested
                if raw_entity:
                    entity_id = _uuid(raw_entity)
                    folder_id = (
                        entity_folder(user, tenant_id, entity_id)
                        if tenant_id is not None and entity_id is not None
                        else None
                    )
                    if folder_id is None:
                        logger.warning("entity selection refused", path=request.path)
                        return _refuse("You do not have access to this entity.", CODE_ENTITY)
                    focus_entity = folder_id
                    entity_selected = entity_id
            elif raw:
                # unchanged: a malformed tenant header is refused even before authentication
                if _uuid(raw) is None:
                    return _refuse("Invalid tenant identifier.", CODE_TENANT)
        request.selected_tenant_id = tenant_id
        request.selected_entity_id = entity_selected  # Phase 6: validated above, or None
        token = selected_tenant_var.set(tenant_id)
        focus_token = focus_folder_id_var.set(focus_entity) if focus_entity is not None else None
        try:
            if tenant_id is not None:
                from tenancy.boundary import module_allowed_for_request

                if not module_allowed_for_request(user, request.path):  # B4, design §5.2
                    return _refuse("This module is not enabled for you in this tenant.", CODE_MODULE)
            return self.get_response(request)
        finally:
            if focus_token is not None:
                focus_folder_id_var.reset(focus_token)
            selected_tenant_var.reset(token)
