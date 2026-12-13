from rest_framework import routers

from .views import (
    OrganizationalUnitViewSet,
    TenantEntityViewSet,
    TenantMembershipViewSet,
    TenantViewSet,
)

router = routers.DefaultRouter()
router.register(r"tenants", TenantViewSet, basename="tenancy-tenants")
router.register(r"entities", TenantEntityViewSet, basename="tenancy-entities")
router.register(r"memberships", TenantMembershipViewSet, basename="tenancy-memberships")
router.register(r"units", OrganizationalUnitViewSet, basename="tenancy-units")

urlpatterns = router.urls
