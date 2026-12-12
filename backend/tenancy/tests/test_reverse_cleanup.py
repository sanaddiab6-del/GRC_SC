"""Migration 0003 reverse (design §6.1): it refuses while tenant/entity folders hold other
records, and otherwise removes only tenancy's own rows, generated RoleAssignments and folders.
Run here against the live model registry. T13 runs the real migrations on a restored dump."""

from __future__ import annotations

import importlib

import pytest
from django.apps import apps as django_apps
from django.db import connection

from core.models import Asset
from core.utils import RoleCodename as RC
from iam.models import Folder, RoleAssignment
from tenancy import services
from tenancy.models import Tenant, TenantMembership

from .helpers import make_folder, make_platform_admin, make_user, role

pytestmark = pytest.mark.django_db

cleanup = importlib.import_module("tenancy.migrations.0003_reverse_cleanup")


class _Editor:  # the reverse step only uses schema_editor.connection
    connection = connection


def _provision(admin):
    tenant = services.provision_tenant(
        admin, name="NCSC", identifier="ncsc", initial_admin=make_user(),
        default_entity_name="Ministry of Finance", modules=["compliance"],
    )
    services.create_membership(
        admin, tenant=tenant, user=make_user(), roles=[role(RC.READER)], entities=[tenant.default_entity]
    )
    return tenant


def test_refuses_while_a_record_lives_in_a_tenant_folder_and_changes_nothing():
    admin = make_platform_admin()
    tenant = _provision(admin)
    Asset.objects.create(name="Server", folder=tenant.default_entity.folder)
    ra_count = RoleAssignment.objects.count()
    with pytest.raises(RuntimeError, match="core_asset.folder_id: 1"):
        cleanup.reverse(django_apps, _Editor())
    assert Tenant.objects.count() == 1 and RoleAssignment.objects.count() == ra_count


def test_removes_only_tenancy_rows_generated_assignments_and_tenant_folders():
    admin = make_platform_admin()
    legacy = make_folder("Legacy domain")
    legacy_ra = RoleAssignment.objects.create(user=make_user(), role=role(RC.READER), folder=legacy)
    legacy_ra.perimeter_folders.add(legacy)
    tenant = _provision(admin)
    folder_ids = [tenant.folder_id, tenant.default_entity.folder_id]
    before = RoleAssignment.objects.count()

    cleanup.reverse(django_apps, _Editor())

    assert Tenant.objects.count() == 0 and TenantMembership.objects.count() == 0
    assert RoleAssignment.objects.count() == before - 2  # the two generated rows only
    assert RoleAssignment.objects.filter(pk=legacy_ra.pk).exists()
    assert not Folder.objects.filter(id__in=folder_ids).exists()
    assert Folder.objects.filter(pk=legacy.pk).exists()
