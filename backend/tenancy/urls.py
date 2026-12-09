from rest_framework import routers

from .views import TenantEntityViewSet, TenantMembershipViewSet, TenantViewSet

router = routers.DefaultRouter()
router.register(r"tenants", TenantViewSet, basename="tenancy-tenants")
router.register(r"entities", TenantEntityViewSet, basename="tenancy-entities")
router.register(r"memberships", TenantMembershipViewSet, basename="tenancy-memberships")

urlpatterns = router.urls
