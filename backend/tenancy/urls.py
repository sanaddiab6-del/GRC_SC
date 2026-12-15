from django.urls import path
from rest_framework import routers

from .views import (
    AuditLogViewSet,
    CatalogueView,
    OrganizationalUnitViewSet,
    PositionAssignmentViewSet,
    PositionViewSet,
    TenantEntityViewSet,
    TenantMembershipViewSet,
    TenantViewSet,
    WorkspacesView,
)

router = routers.DefaultRouter()
router.register(r"tenants", TenantViewSet, basename="tenancy-tenants")
router.register(r"entities", TenantEntityViewSet, basename="tenancy-entities")
router.register(r"memberships", TenantMembershipViewSet, basename="tenancy-memberships")
router.register(r"units", OrganizationalUnitViewSet, basename="tenancy-units")
router.register(r"positions", PositionViewSet, basename="tenancy-positions")
router.register(r"position-assignments", PositionAssignmentViewSet, basename="tenancy-position-assignments")
# Phase 5 (design §7): read-only
router.register(r"audit-log", AuditLogViewSet, basename="tenancy-audit-log")

urlpatterns = [
    path("catalogue/", CatalogueView.as_view(), name="tenancy-catalogue"),
    # Phase 6 (design §3.1): read-only, the caller's own workspaces
    path("workspaces/", WorkspacesView.as_view(), name="tenancy-workspaces"),
] + router.urls
