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
        # Phase 5 (Q-P5-10): a membership's entity scope rows, so the administrative audit history
        # shows who added or removed an entity from a member's scope (spec §2, §5, §9)
        from .models import MembershipEntityScope

        auditlog.register(MembershipEntityScope)
        # Phase 4: organizational hierarchy (design §3.1: every write in the audit history)
        from .models import OrganizationalUnit, Position, PositionAssignment

        for model in (OrganizationalUnit, Position, PositionAssignment):
            auditlog.register(model, exclude_fields=["created_at", "updated_at"])

        # Tenant boundary cache (Phase 3 design §3): registered at import, bumped on every write of
        # the rows it is built from, whoever writes them.
        from django.db.models.signals import post_delete, post_save

        from .boundary import invalidate_tenancy_cache
        from .models import MembershipRoleAssignment

        def _bump(sender, **kwargs):
            invalidate_tenancy_cache()

        # TenantEntity (Phase 4): entity status feeds rule E2
        for model in (Tenant, TenantEntity, TenantMembership, MembershipRoleAssignment):
            label = model._meta.label_lower
            post_save.connect(_bump, sender=model, weak=False, dispatch_uid=f"{label}.save.tenancy_cache")
            post_delete.connect(_bump, sender=model, weak=False, dispatch_uid=f"{label}.delete.tenancy_cache")

        # Tenant id on audit entries (Phase 3 Q-P3-7): tenancy writes and records in tenant folders.
        from auditlog.signals import post_log

        from .delivery import on_audit_log_written

        post_log.connect(on_audit_log_written, weak=False, dispatch_uid="tenancy.audit_tenant_id")
        from auditlog.models import LogEntry

        from .delivery import on_log_entry_saved

        post_save.connect(
            on_log_entry_saved, sender=LogEntry, weak=False, dispatch_uid="tenancy.audit_tenant_id.m2m"
        )
