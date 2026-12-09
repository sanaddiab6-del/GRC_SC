from django.apps import AppConfig


class TenancyConfig(AppConfig):
    """Multi-tenancy foundation (spec v1.0, Phase 2): tenants, entities and memberships."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "tenancy"
    verbose_name = "Tenancy"
