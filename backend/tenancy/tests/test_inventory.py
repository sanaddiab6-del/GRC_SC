"""Multi-tenancy Phase 3, F1/F7 inventory (design §8, Q-P3-14).

Every model that has an API serializer resolves to a folder, and the engine can compute
its accessible ids; every many-to-many target of those models is supported by the engine.
The only exceptions are the named folderless platform catalogues."""

import importlib

import pytest
from django.apps import apps

from iam.models import Folder, RoleAssignment
from tenancy.boundary import PLATFORM_CATALOGUE_LABELS, is_platform_catalogue

pytestmark = pytest.mark.django_db

# Folder.get_folder paths, by field (a path is followed only through foreign keys).
FOLDER_PATHS = [
    ["folder"],
    ["parent_folder"],
    ["perimeter", "folder"],
    ["user", "folder"],
    ["team", "folder"],
    ["entity", "folder"],
    ["provider_entity", "folder"],
    ["solution", "provider_entity", "folder"],
    ["processing", "folder"],
    ["journey", "folder"],
]
GENERIC_FOLDER_MODELS = {"metrology.builtinmetricsample"}


def _path_resolves(model) -> bool:
    if model is Folder or model._meta.label_lower in GENERIC_FOLDER_MODELS:
        return True
    for path in FOLDER_PATHS:
        current = model
        for name in path:
            try:
                field = current._meta.get_field(name)
            except Exception:
                current = None
                break
            if not field.is_relation or field.many_to_many:
                current = None
                break
            current = field.related_model
        if current is Folder:
            return True
    return False


def _serialized_models() -> set:
    from core.serializers import BaseModelSerializer

    for app in apps.get_app_configs():
        try:
            importlib.import_module(app.name + ".serializers")
        except ImportError:
            pass
    models, stack = set(), [BaseModelSerializer]
    while stack:
        cls = stack.pop()
        for sub in cls.__subclasses__():
            model = getattr(getattr(sub, "Meta", None), "model", None)
            if model is not None and not model._meta.abstract:
                models.add(model)
            stack.append(sub)
    return models


def _engine_supported(model, user) -> bool:
    try:
        RoleAssignment.get_accessible_object_ids(Folder.get_root_folder(), user, model)
    except NotImplementedError:
        return False
    return True


def test_catalogue_allowlist_is_exactly_the_named_models():
    assert PLATFORM_CATALOGUE_LABELS == {
        "auth.permission", "webhooks.webhookeventtype", "contenttypes.contenttype"}


def test_every_serialized_model_resolves_to_a_folder():
    missing = sorted(
        m._meta.label_lower
        for m in _serialized_models()
        if not _path_resolves(m) and not is_platform_catalogue(m)
    )
    assert missing == []


def test_engine_supports_every_serialized_model_and_m2m_target():
    from django.contrib.auth.models import Permission

    from iam.models import Role, User

    # A role holding every permission, on the root, so each model's engine branch runs.
    user = User.objects.create_user(email="inventory@tests.com")
    everything = Role.objects.create(name="inventory-everything")
    everything.permissions.add(*Permission.objects.all())
    root = Folder.get_root_folder()
    assignment = RoleAssignment.objects.create(user=user, role=everything, folder=root, is_recursive=True)
    assignment.perimeter_folders.add(root)
    models = _serialized_models()
    targets = {
        f.related_model
        for m in models
        for f in m._meta.get_fields()
        if f.many_to_many and not f.auto_created and f.related_model is not None
    }
    unsupported = sorted(
        m._meta.label_lower
        for m in models | targets
        if not is_platform_catalogue(m) and not _engine_supported(m, user)
    )
    assert unsupported == []
