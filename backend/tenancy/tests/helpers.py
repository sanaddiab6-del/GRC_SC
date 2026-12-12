"""Shared helpers for tenancy tests (test DB only)."""

from __future__ import annotations

import uuid

from iam.models import Folder, User


def make_user(prefix: str = "user") -> User:
    return User.objects.create_user(email=f"{prefix}-{uuid.uuid4().hex[:8]}@example.test")


def make_folder(name: str, parent: Folder | None = None) -> Folder:
    return Folder.objects.create(
        name=name,
        parent_folder=parent or Folder.get_root_folder(),
        content_type=Folder.ContentType.DOMAIN,
        create_iam_groups=False,
    )


def make_platform_admin() -> User:
    """A user in the built-in Administrator group (root folder, recursive): the platform admin."""
    from iam.models import UserGroup

    user = make_user("platform-admin")
    UserGroup.objects.get(name="BI-UG-ADM", folder=Folder.get_root_folder()).user_set.add(user)
    return user


def make_tenant(identifier: str, name: str, entity_names: list[str], modules: list[str] | None = None):
    """A tenant with entities built directly (no provisioning service): for tests of later steps."""
    from tenancy.models import Tenant, TenantEntity

    tenant = Tenant.objects.create(
        identifier=identifier, name=name, folder=make_folder(name), modules=modules or []
    )
    entities = [
        TenantEntity.objects.create(tenant=tenant, name=n, folder=make_folder(n, tenant.folder))
        for n in entity_names
    ]
    tenant.default_entity = entities[0]
    tenant.save()
    return tenant, entities


def role(codename) -> "Role":
    from iam.models import Role

    return Role.objects.get(name=str(codename))


AUTO = object()


def can(user, codename: str, folder: Folder, tenant=AUTO) -> bool:
    """Engine check as the user would see it while working in `folder`'s tenant (Phase 3 rule B3:
    a tenant folder is in scope only when its tenant is selected). Pass `tenant` to choose the
    selected tenant explicitly (None = no tenant selected)."""
    from django.contrib.auth.models import Permission

    from iam.models import RoleAssignment
    from tenancy.boundary import selected_tenant, tenant_of

    selected = tenant_of(folder.pk) if tenant is AUTO else getattr(tenant, "pk", tenant)
    with selected_tenant(selected):
        return RoleAssignment.is_access_allowed(user, Permission.objects.get(codename=codename), folder)


def token_client(user=None, tenant=None):
    """An APIClient that authenticates like the real frontend (Knox token in the header), so the
    tenant middleware sees the user. `tenant` sets the X-Tenant-Id header."""
    from knox.models import AuthToken
    from rest_framework.test import APIClient

    client = APIClient()
    if user is not None:
        _, token = AuthToken.objects.create(user=user)
        client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
    if tenant is not None:
        client.defaults["HTTP_X_TENANT_ID"] = str(getattr(tenant, "pk", tenant))
    return client
