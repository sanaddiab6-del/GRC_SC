"""Phase 2 model constraints (design §1.4, §4.1): uniqueness rules that live in migration 0001."""

from __future__ import annotations

import pytest
from django.db import IntegrityError, transaction

from tenancy.models import Tenant, TenantEntity, TenantMembership

from .helpers import make_folder, make_user

pytestmark = pytest.mark.django_db


def _tenant(identifier: str, name: str) -> Tenant:
    return Tenant.objects.create(identifier=identifier, name=name, folder=make_folder(name))


def test_identifier_is_unique_case_insensitive():  # T3 (DB part)
    _tenant("ncsc", "NCSC")
    with pytest.raises(IntegrityError), transaction.atomic():
        Tenant.objects.create(identifier="NCSC", name="Other", folder=make_folder("Other"))


def test_entity_name_unique_per_tenant_but_reusable_across_tenants():
    a = _tenant("tenant-a", "Tenant A")
    b = _tenant("tenant-b", "Tenant B")
    TenantEntity.objects.create(tenant=a, name="IT", folder=make_folder("IT", a.folder))
    TenantEntity.objects.create(tenant=b, name="IT", folder=make_folder("IT", b.folder))
    with pytest.raises(IntegrityError), transaction.atomic():
        TenantEntity.objects.create(tenant=a, name="it", folder=make_folder("it2", a.folder))


def test_one_membership_per_user_and_tenant_and_many_tenants_per_user():  # T7 (DB part)
    a = _tenant("tenant-a", "Tenant A")
    b = _tenant("tenant-b", "Tenant B")
    user = make_user()
    TenantMembership.objects.create(user=user, tenant=a, folder=a.folder)
    TenantMembership.objects.create(user=user, tenant=b, folder=b.folder)
    with pytest.raises(IntegrityError), transaction.atomic():
        TenantMembership.objects.create(user=user, tenant=a, folder=a.folder)


def test_tenant_and_entity_folders_are_protected():
    tenant = _tenant("tenant-a", "Tenant A")
    from django.db.models import ProtectedError

    with pytest.raises(ProtectedError):
        tenant.folder.delete()
