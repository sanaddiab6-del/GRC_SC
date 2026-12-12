"""Multi-tenancy Phase 3, F1/F7 (design §8, Q-P3-14): the fail-open branches are closed."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from rest_framework.exceptions import PermissionDenied

from core.models import Asset, Perimeter
from core.permissions import RBACPermissions
from core.serializers import AssetWriteSerializer
from iam.models import Folder, RoleAssignment
from metrology.models import BuiltinMetricSample
from tenancy.boundary import selected_tenant

from .helpers import make_folder, make_platform_admin, make_user

pytestmark = pytest.mark.django_db


def _request(user, method="PATCH"):
    return SimpleNamespace(user=user, method=method)


def test_f1_object_without_folder_is_denied(monkeypatch):
    admin = make_platform_admin()
    asset = Asset.objects.create(name="Server", folder=make_folder("Legacy"))
    serializer = AssetWriteSerializer(context={"request": _request(admin)})
    serializer._check_object_perm(asset, "change")  # resolvable folder: allowed
    monkeypatch.setattr(Folder, "get_folder", staticmethod(lambda obj: None))
    with pytest.raises(PermissionDenied):
        serializer._check_object_perm(asset, "change")


def test_f1_has_object_permission_denies_without_folder(monkeypatch):
    admin = make_platform_admin()
    asset = Asset.objects.create(name="Server", folder=make_folder("Legacy"))
    view = SimpleNamespace(action="partial_update")
    perm = RBACPermissions()
    assert perm.has_object_permission(_request(admin), view, asset) is True
    monkeypatch.setattr(Folder, "get_folder", staticmethod(lambda obj: None))
    assert perm.has_object_permission(_request(admin), view, asset) is False


def test_f1_platform_catalogue_is_checked_on_the_root():
    admin = make_platform_admin()
    permission = Permission.objects.get(codename="view_asset")
    assert Folder.get_folder(permission) is None
    view = SimpleNamespace(action="retrieve")
    assert RBACPermissions().has_object_permission(_request(admin, "GET"), view, permission) is True


def test_f7_unsupported_m2m_target_is_denied(monkeypatch):
    admin = make_platform_admin()
    folder = make_folder("Legacy")
    perimeter = Perimeter.objects.create(name="P", folder=folder)
    serializer = AssetWriteSerializer(context={"request": _request(admin)})
    serializer._check_m2m_visibility({"perimeters": [perimeter]})  # supported: allowed

    def unsupported(*args, **kwargs):
        raise NotImplementedError("type not supported")

    monkeypatch.setattr(RoleAssignment, "get_accessible_object_ids", staticmethod(unsupported))
    with pytest.raises(PermissionDenied):
        serializer._check_m2m_visibility({"perimeters": [perimeter]})


def test_f7_catalogue_m2m_target_is_allowed(monkeypatch):
    from webhooks.models import WebhookEventType

    admin = make_platform_admin()
    event = WebhookEventType.objects.first() or WebhookEventType.objects.create(name="asset.created")
    serializer = AssetWriteSerializer(context={"request": _request(admin)})

    def unsupported(*args, **kwargs):
        raise NotImplementedError("type not supported")

    monkeypatch.setattr(RoleAssignment, "get_accessible_object_ids", staticmethod(unsupported))
    serializer._check_m2m_visibility({"event_types": [event]})


def test_builtin_metric_sample_follows_its_object():
    from datetime import date

    from iam.models import Role

    folder = make_folder("Legacy")
    other = make_folder("Other")
    viewer = make_user("metrics")
    metrics_role = Role.objects.create(name="metrics-viewer")
    metrics_role.permissions.add(*Permission.objects.filter(
        codename__in=["view_folder", "view_builtinmetricsample", "change_builtinmetricsample", "delete_builtinmetricsample"]))
    assignment = RoleAssignment.objects.create(user=viewer, role=metrics_role, folder=Folder.get_root_folder(),
                                               is_recursive=True)
    assignment.perimeter_folders.add(folder)
    asset = Asset.objects.create(name="Server", folder=folder)
    hidden = BuiltinMetricSample.objects.create(
        content_type=ContentType.objects.get_for_model(Asset),
        object_id=Asset.objects.create(name="Elsewhere", folder=other).id, date=date.today(), metrics={},
    )
    sample = BuiltinMetricSample.objects.create(
        content_type=ContentType.objects.get_for_model(Asset),
        object_id=asset.id, date=date.today(), metrics={},
    )
    folder_sample = BuiltinMetricSample.objects.create(
        content_type=ContentType.objects.get_for_model(Folder),
        object_id=folder.id, date=date.today(), metrics={},
    )
    assert Folder.get_folder(sample) == folder
    assert Folder.get_folder(folder_sample) == folder
    with selected_tenant(None):
        ids = RoleAssignment.get_accessible_object_ids(Folder.get_root_folder(), viewer, BuiltinMetricSample)[0]
    assert set(ids) == {sample.id, folder_sample.id}
    assert hidden.id not in set(ids)
