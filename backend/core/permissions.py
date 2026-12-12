from rest_framework import permissions
from rest_framework.request import Request
from django.contrib.auth import get_user_model
from .utils import RoleCodename

from iam.models import RoleAssignment, Folder, Permission, Role

User = get_user_model()


class RBACPermissions(permissions.DjangoObjectPermissions):
    """this is the DRF custom permission model enforcing our RBAC logic"""

    perms_map = {
        "GET": ["%(app_label)s.view_%(model_name)s"],
        "OPTIONS": [],
        "HEAD": ["%(app_label)s.view_%(model_name)s"],
        "POST": ["%(app_label)s.add_%(model_name)s"],
        "PUT": ["%(app_label)s.change_%(model_name)s"],
        "PATCH": ["%(app_label)s.change_%(model_name)s"],
        "DELETE": ["%(app_label)s.delete_%(model_name)s"],
    }

    def has_permission(self, request: Request, view) -> bool:
        """we don't need this check, as we have queryset for list and serializers for create
        see https://www.django-rest-framework.org/api-guide/permissions/"""
        return True

    def has_object_permission(self, request: Request, view, obj):
        if not request.method:
            return False

        perms = self.get_required_permissions(request.method, type(obj))
        if not perms:
            return False
        _codename = perms[0].split(".")[1]

        # Check for view action permission overrides
        current_action = getattr(view, "action", None)

        if current_action:
            permission_overrides = getattr(view, "permission_overrides", {})
            _codename = permission_overrides.get(current_action, _codename)

        perm = Permission.objects.get(codename=_codename)

        # any user is allowed to view itself
        if obj == request.user and perm.codename == "view_user":
            return True

        # for view, use is_object_readable to implement is_published correctly
        if request.method in ["GET", "OPTIONS", "HEAD"] and getattr(
            obj, "is_published", False
        ):
            return RoleAssignment.is_object_readable(request.user, type(obj), obj.id)

        folder = Folder.get_folder(obj)
        if folder is None:
            # F1 (multi-tenancy Phase 3): no folder => deny, except a platform
            # catalogue (Q-P3-14), which is checked on the root folder.
            from tenancy.boundary import is_platform_catalogue

            if not is_platform_catalogue(type(obj)):
                return False
            folder = Folder.get_root_folder()
        return RoleAssignment.is_access_allowed(
            user=request.user,
            perm=perm,
            folder=folder,
        )


class IsAdministrator(permissions.BasePermission):
    def has_permission(self, request, view):
        return RoleAssignment.has_role(
            user=request.user, role=Role.objects.get(name=RoleCodename.ADMINISTRATOR)
        )
