from django.apps import AppConfig


class TenancyConfig(AppConfig):
    """Multi-tenancy foundation (spec v1.0, Phase 2): tenants, entities and memberships."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "tenancy"
    verbose_name = "Tenancy"

    def ready(self):
        # Administrative audit history (spec §2): every create/change/delete of these rows,
        # including each tenant and membership status change, is written by django-auditlog.
        from auditlog.registry import auditlog

        from .models import Tenant, TenantEntity, TenantMembership

        auditlog.register(Tenant, exclude_fields=["created_at", "updated_at"])
        auditlog.register(TenantEntity, exclude_fields=["created_at", "updated_at"])
        auditlog.register(
            TenantMembership, m2m_fields={"roles"}, exclude_fields=["created_at", "updated_at"]
        )
