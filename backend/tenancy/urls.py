from rest_framework import routers

from .views import (
    OrganizationalUnitViewSet,
    PositionAssignmentViewSet,
    PositionViewSet,
    TenantEntityViewSet,
    TenantMembershipViewSet,
    TenantViewSet,
)

router = routers.DefaultRouter()
router.register(r"tenants", TenantViewSet, basename="tenancy-tenants")
router.register(r"entities", TenantEntityViewSet, basename="tenancy-entities")
router.register(r"memberships", TenantMembershipViewSet, basename="tenancy-memberships")
router.register(r"units", OrganizationalUnitViewSet, basename="tenancy-units")
router.register(r"positions", PositionViewSet, basename="tenancy-positions")
router.register(r"position-assignments", PositionAssignmentViewSet, basename="tenancy-position-assignments")

urlpatterns = router.urls
