"""Composite foreign keys from migration 0002 (design §1.4, §4.1): relationships cannot cross
tenants even when the application code is bypassed (spec §4, §7)."""

from __future__ import annotations

import pytest
from django.db import IntegrityError, transaction

from tenancy.models import MembershipEntityScope, Tenant, TenantEntity, TenantMembership

from .helpers import make_folder, make_user

pytestmark = pytest.mark.django_db


def _tenant_with_entity(identifier: str, name: str, entity_name: str):
    tenant = Tenant.objects.create(identifier=identifier, name=name, folder=make_folder(name))
    entity = TenantEntity.objects.create(
        tenant=tenant, name=entity_name, folder=make_folder(entity_name, tenant.folder)
    )
    tenant.default_entity = entity
    tenant.save()
    return tenant, entity


def test_default_entity_of_another_tenant_is_refused_by_the_database():  # T5 (DB part)
    ncsc, _ = _tenant_with_entity("ncsc", "NCSC", "Ministry of Finance")
    _, bank_a = _tenant_with_entity("banking-group", "Banking Group", "Bank A")
    ncsc.default_entity = bank_a
    with pytest.raises(IntegrityError), transaction.atomic():
        ncsc.save()


def test_membership_folder_must_be_the_tenant_folder():
    ncsc, mof = _tenant_with_entity("ncsc", "NCSC", "Ministry of Finance")
    with pytest.raises(IntegrityError), transaction.atomic():
        TenantMembership.objects.create(user=make_user(), tenant=ncsc, folder=mof.folder)


def test_entity_scope_on_another_tenants_entity_is_refused_by_the_database():  # T10 (DB part)
    ncsc, _ = _tenant_with_entity("ncsc", "NCSC", "Ministry of Finance")
    bank_group, bank_a = _tenant_with_entity("banking-group", "Banking Group", "Bank A")
    membership = TenantMembership.objects.create(user=make_user(), tenant=ncsc, folder=ncsc.folder)
    # claiming the scope row belongs to NCSC: the entity is not an NCSC entity
    with pytest.raises(IntegrityError), transaction.atomic():
        MembershipEntityScope.objects.create(membership=membership, entity=bank_a, tenant=ncsc)
    # claiming it belongs to the Banking Group: the membership is not a Banking Group membership
    with pytest.raises(IntegrityError), transaction.atomic():
        MembershipEntityScope.objects.create(
            membership=membership, entity=bank_a, tenant=bank_group
        )


def test_entity_scope_inside_the_same_tenant_is_accepted():
    ncsc, mof = _tenant_with_entity("ncsc", "NCSC", "Ministry of Finance")
    membership = TenantMembership.objects.create(user=make_user(), tenant=ncsc, folder=ncsc.folder)
    MembershipEntityScope.objects.create(membership=membership, entity=mof, tenant=ncsc)
    assert list(membership.entities.all()) == [mof]
