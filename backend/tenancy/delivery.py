"""Multi-tenancy Phase 3 step 8 (design §6 notifications and webhooks, Q-P3-6, Q-P3-17):
who may receive what. One rule for every channel: a recipient receives a record only if the
RBAC engine lets them view it now, evaluated with the record's tenant as the selected one."""

from __future__ import annotations

from typing import Iterable, Optional

import structlog

logger = structlog.get_logger(__name__)


def _view_permission(model_name: str):
    from django.contrib.auth.models import Permission

    return Permission.objects.filter(codename=f"view_{model_name}").first()


def user_may_view(user, model_name: str, folder) -> bool:
    """The engine allows `view_<model_name>` on `folder` for `user`, with the folder's tenant
    selected (rules B1-B4 apply; a suspended membership or tenant gives False)."""
    from iam.models import RoleAssignment
    from tenancy.boundary import selected_tenant, tenant_of

    if user is None or folder is None or not getattr(user, "is_active", False):
        return False
    permission = _view_permission(model_name)
    if permission is None:
        return False
    with selected_tenant(tenant_of(folder.id)):
        return RoleAssignment.is_access_allowed(user, permission, folder)


def user_may_view_in_selection(user, model_name: str, folder) -> bool:
    """As user_may_view, but in the tenant the request selected (in-app list, §6 b)."""
    from iam.models import RoleAssignment

    if user is None or folder is None:
        return False
    permission = _view_permission(model_name)
    return permission is not None and RoleAssignment.is_access_allowed(user, permission, folder)


def record_may_reach(email: str, record) -> bool:
    """Q-P3-17 (a): a record in a tenant folder reaches only an address of an active user who
    may view it now; a record in a legacy domain is unchanged (it reaches the address)."""
    from iam.models import Folder, User
    from tenancy.boundary import get_tenancy_state, tenant_of

    state = get_tenancy_state()
    if not state.has_tenants:
        return True
    folder = Folder.get_folder(record)
    if folder is None:
        return False  # tenant unknown: fail closed
    if tenant_of(folder.id, state) is None:
        return True  # legacy domain: unchanged
    model_name = record._meta.model_name
    return any(
        user_may_view(user, model_name, folder)
        for user in User.objects.filter(email__iexact=email, is_active=True)
    )


def records_for_recipient(email: str, records: Iterable) -> list:
    return [record for record in records if record_may_reach(email, record)]


def event_recipients(event, candidate_user_ids: Iterable) -> set:
    """§6 (a), Q-P3-17 (b): the users among the candidates whom the engine allows
    `view_<object_type>` on the event's folder, that folder's tenant selected. No folder, no
    recipient."""
    from iam.models import User

    if event.folder is None:
        return set()
    return {
        user.pk
        for user in User.objects.filter(pk__in=list(candidate_user_ids), is_active=True)
        if user_may_view(user, event.object_type, event.folder)
    }


def notification_deliverable(notification) -> bool:
    """§6 (d), (e): re-checked when a delivery task runs (in-app, e-mail, Slack, Teams)."""
    event = notification.event
    return user_may_view(notification.user, event.object_type, event.folder)


def visible_notifications(queryset, user):
    """§6 (b): only notifications whose event folder the user can view now, in the selected
    tenant (legacy when none is selected)."""
    from django.db.models import Q

    pairs = set(
        queryset.exclude(event__folder__isnull=True)
        .values_list("event__object_type", "event__folder_id")
        .distinct()
    )
    if not pairs:
        return queryset.none()
    from iam.models import Folder

    folders = Folder.objects.in_bulk({folder_id for _, folder_id in pairs})
    allowed = Q(pk__in=[])
    for object_type, folder_id in pairs:
        if user_may_view_in_selection(user, object_type, folders.get(folder_id)):
            allowed |= Q(event__object_type=object_type, event__folder_id=folder_id)
    return queryset.filter(allowed)


def webhook_owner_may_view(endpoint, instance, folder) -> bool:
    """§6 integrations (F6): an event goes out only if the endpoint owner may view the record
    now, with the record's tenant selected, whether or not target folders are set."""
    # The API sets the owner to the creating user's own actor; a team or entity actor has no
    # single user who could view the record: fail closed.
    owner = getattr(endpoint.owner, "user", None)
    return user_may_view(owner, instance._meta.model_name, folder)


def tenant_id_for_audit(instance) -> Optional[str]:
    """Q-P3-7: the tenant of an audited write: tenancy rows carry it; other records take the
    tenant of their folder. None for legacy records and platform rows."""
    from iam.models import Folder
    from tenancy.boundary import get_tenancy_state, tenant_of
    from tenancy.models import (
        MembershipEntityScope,
        MembershipRoleAssignment,
        Tenant,
        TenantEntity,
        TenantMembership,
    )

    if isinstance(instance, Tenant):
        return str(instance.pk)
    if isinstance(instance, (TenantEntity, TenantMembership, MembershipEntityScope)):
        return str(instance.tenant_id)
    if isinstance(instance, MembershipRoleAssignment):
        return str(instance.membership.tenant_id)
    state = get_tenancy_state()
    if not state.has_tenants:
        return None
    try:
        folder = Folder.get_folder(instance)
    except Exception:  # a deleted parent: no folder to resolve
        return None
    tenant = tenant_of(folder.id, state) if folder is not None else None
    return str(tenant) if tenant is not None else None


def on_audit_log_written(sender, instance, log_entry=None, **kwargs) -> None:
    """auditlog post_log receiver (create, update, delete): the tenant id goes into the entry's
    additional_data."""
    if log_entry is not None:
        _store_tenant_id(log_entry, instance)


def on_log_entry_saved(sender, instance, created, **kwargs) -> None:
    """LogEntry post_save receiver: also covers entries auditlog writes without post_log
    (many-to-many changes); the object is read back from the entry."""
    if not created:
        return
    model = instance.content_type.model_class() if instance.content_type_id else None
    if model is None:
        return
    obj = model._default_manager.filter(pk=instance.object_pk).first()
    if obj is not None:
        _store_tenant_id(instance, obj)


def _store_tenant_id(log_entry, instance) -> None:
    try:
        tenant_id = tenant_id_for_audit(instance)
    except Exception:
        logger.exception("audit tenant id could not be resolved", model=type(instance).__name__)
        return
    if tenant_id is None:
        return
    # merge with what other hooks stored (core.custom_middleware writes user info by an update)
    entries = type(log_entry).objects.filter(pk=log_entry.pk)
    data = dict(entries.values_list("additional_data", flat=True).first() or {})
    data["tenant_id"] = tenant_id
    entries.update(additional_data=data)
    log_entry.additional_data = data
