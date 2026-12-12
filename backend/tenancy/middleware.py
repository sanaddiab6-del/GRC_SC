"""Selected tenant for each request (Phase 3 design §2.1, spec §6 factor 3).

The client may send `X-Tenant-Id: <tenant uuid>` as a request. The server validates it on every
call: the authenticated user must hold an active membership in that tenant, and the tenant must be
active. Otherwise the request is refused with 403, never silently widened or narrowed. Without the
header no tenant is selected and the RBAC engine exposes no tenant folder.
"""

from __future__ import annotations

from uuid import UUID

import structlog
from django.http import JsonResponse
from rest_framework.exceptions import APIException
from rest_framework.request import Request
from rest_framework.settings import api_settings

from core.context import selected_tenant_var
from core.focus_middleware import _is_path_exempt

logger = structlog.getLogger(__name__)

HEADER = "X-Tenant-Id"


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


def _refuse(message: str) -> JsonResponse:
    return JsonResponse({"detail": message}, status=403)


class TenantContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        tenant_id = None
        raw = request.headers.get(HEADER)
        if raw and not _is_path_exempt(request):
            try:
                requested = UUID(raw.strip())
            except (ValueError, AttributeError):
                return _refuse("Invalid tenant identifier.")
            user = _authenticated_user(request)
            if user is not None:  # unauthenticated requests are refused by the views
                if not tenant_selectable(user, requested):
                    logger.warning("tenant selection refused", path=request.path)
                    return _refuse("You do not have access to this tenant.")
                tenant_id = requested
        request.selected_tenant_id = tenant_id
        token = selected_tenant_var.set(tenant_id)
        try:
            if tenant_id is not None:
                from tenancy.boundary import module_allowed_for_request

                if not module_allowed_for_request(user, request.path):  # B4, design §5.2
                    return _refuse("This module is not enabled for you in this tenant.")
            return self.get_response(request)
        finally:
            selected_tenant_var.reset(token)
