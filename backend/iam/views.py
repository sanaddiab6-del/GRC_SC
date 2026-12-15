from base64 import urlsafe_b64decode
from datetime import timedelta

import structlog
from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model, login, logout
from django.db import models
from django.db.models import Q, Exists, OuterRef
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.translation import gettext_lazy as _
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.debug import sensitive_variables
from knox import crypto
from knox.auth import TokenAuthentication, get_token_model, knox_settings
from knox.models import AuthToken
from knox.views import DateTimeField
from knox.views import LoginView as KnoxLoginView
from rest_framework import permissions, serializers, status, views
from rest_framework.authtoken.serializers import AuthTokenSerializer
from rest_framework.response import Response
from rest_framework.status import (
    HTTP_200_OK,
    HTTP_202_ACCEPTED,
    HTTP_401_UNAUTHORIZED,
    HTTP_500_INTERNAL_SERVER_ERROR,
)

from ciso_assistant.settings import EMAIL_HOST, EMAIL_HOST_RESCUE

from global_settings.models import GlobalSettings
from core.models import Actor
from .models import Folder, PersonalAccessToken, RegistrationRequest, Role, RoleAssignment, UserGroup
from .serializers import (
    ChangePasswordSerializer,
    LoginSerializer,
    PersonalAccessTokenReadSerializer,
    RegistrationRequestCreateSerializer,
    RegistrationRequestReadSerializer,
    RegistrationRequestReviewSerializer,
    ResetPasswordConfirmSerializer,
    SetPasswordSerializer,
)

logger = structlog.get_logger(__name__)

User = get_user_model()


class LoginView(KnoxLoginView):
    permission_classes = (permissions.AllowAny,)
    serializer_class = LoginSerializer

    def post(self, request, format=None):
        serializer = AuthTokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        login(request, user)
        return super(LoginView, self).post(request, format=None)


class LogoutView(views.APIView):
    permission_classes = [permissions.IsAuthenticated]

    @method_decorator(ensure_csrf_cookie)
    @sensitive_variables("auth_header", "access_token")
    def post(self, request) -> Response:
        try:
            logger.info("logout request", user=request.user)
            try:
                auth_header = request.META.get("HTTP_AUTHORIZATION")
                if auth_header and " " in auth_header:
                    access_token = auth_header.split(" ")[1]
                    digest = crypto.hash_token(access_token)
                    auth_token = AuthToken.objects.get(digest=digest)
                    auth_token.delete()
                else:
                    logger.warning(
                        "No valid authorization header found during logout",
                        user=request.user,
                    )
            except Exception as e:
                logger.error(
                    "Error deleting token during logout",
                    user=request.user,
                    error=str(e),
                )
            logout(request)
            logger.info("logout successful", user=request.user)
        except Exception as e:
            logger.error("logout failed", user=request.user, error=e)
        return Response({"message": "Logged out successfully."}, status=HTTP_200_OK)


class PersonalAccessTokenViewSet(views.APIView):
    def get_queryset(self):
        return PersonalAccessToken.objects.filter(auth_token__user=self.request.user)

    def get_context(self):
        return {"request": self.request, "format": self.format_kwarg, "view": self}

    def get_token_prefix(self):
        return knox_settings.TOKEN_PREFIX

    def get_token_limit_per_user(self):
        return 5

    def get_expiry_datetime_format(self):
        return knox_settings.EXPIRY_DATETIME_FORMAT

    def format_expiry_datetime(self, expiry):
        datetime_format = self.get_expiry_datetime_format()
        return DateTimeField(format=datetime_format).to_representation(expiry)

    def create_token(self, expiry):
        token_prefix = self.get_token_prefix()
        return get_token_model().objects.create(
            user=self.request.user, expiry=expiry, prefix=token_prefix
        )

    def get_post_response_data(self, request, token, name, instance):
        data = {
            "name": name,
            "expiry": self.format_expiry_datetime(instance.expiry),
            "token": token,
        }
        return data

    def get_post_response(self, request, token, name, instance):
        data = self.get_post_response_data(request, token, name, instance)
        return Response(data)

    def post(self, request, format=None):
        token_limit_per_user = self.get_token_limit_per_user()
        name = request.data.get("name")
        try:
            expiry_days = int(request.data.get("expiry", 30))
            if expiry_days <= 0:
                raise ValueError
        except (TypeError, ValueError):
            return Response(
                {"error": "Expiry must be a positive integer (days)."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if token_limit_per_user is not None:
            now = timezone.now()
            token = request.user.auth_token_set.filter(expiry__gt=now).filter(
                personalaccesstoken__isnull=False
            )
            if token.count() >= token_limit_per_user:
                return Response(
                    {"error": "errorMaxPatAmountExceeded"},
                    status=status.HTTP_403_FORBIDDEN,
                )
        instance, token = self.create_token(timedelta(days=int(expiry_days)))
        pat = PersonalAccessToken.objects.create(auth_token=instance, name=name)
        return self.get_post_response(request, token, pat.name, pat.auth_token)

    def get(self, request, *args, **kwargs):
        """
        Get all personal access tokens for the user.
        """
        queryset = self.get_queryset()
        serializer = PersonalAccessTokenReadSerializer(
            queryset, many=True, context=self.get_context()
        )
        return Response(serializer.data)


class AuthTokenDetailView(views.APIView):
    def delete(self, request, *args, **kwargs):
        try:
            token = AuthToken.objects.get(digest=kwargs["pk"])
            if token.user != request.user:
                return Response(
                    {"error": "You do not have permission to delete this token."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            token.delete()
            return Response(status=status.HTTP_204_NO_CONTENT)
        except AuthToken.DoesNotExist:
            logger.info(
                "Attempt to delete non-existent token",
                digest=kwargs["pk"],
                user=request.user.id,
            )
            return Response(
                {"error": "Token not found or already deleted."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as e:
            logger.error(
                "Error deleting token",
                error=str(e),
                digest=kwargs["pk"],
                user=request.user.id,
            )
            return Response(
                {"error": "Failed to delete token due to an internal error."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class CurrentUserView(views.APIView):
    # Is this condition really necessary if we have permission_classes = [permissions.IsAuthenticated] ?
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request) -> Response:
        if not request.user.is_authenticated:
            return Response(
                {"error": "You are not logged in. Please ensure you are logged in."},
                status=HTTP_401_UNAUTHORIZED,
            )

        # getting only what we need
        user_groups_data = list(request.user.user_groups.values("name", "builtin"))
        user_groups = [(ug["name"], ug["builtin"]) for ug in user_groups_data]

        accessible_domains = RoleAssignment.get_accessible_folder_ids(
            Folder.get_root_folder(), request.user, Folder.ContentType.DOMAIN
        )

        domain_permissions = RoleAssignment.get_permissions_per_folder(
            principal=request.user, recursive=True
        )
        domain_permissions = {
            k: list(v) for k, v in domain_permissions.items()
        }  # this what matters

        res_data = {
            "id": request.user.id,
            "actor_id": request.user.actor.id,
            "all_actor_ids": [str(a.id) for a in Actor.get_all_for_user(request.user)],
            "email": request.user.email,
            "first_name": request.user.first_name,
            "last_name": request.user.last_name,
            "is_active": request.user.is_active,
            "date_joined": request.user.date_joined,
            "user_groups": user_groups,
            "roles": request.user.get_roles(),
            "permissions": request.user.permissions,
            "is_third_party": request.user.is_third_party,
            "is_auditee": request.user.is_auditee,
            "is_admin": request.user.is_admin(),
            "is_local": request.user.is_local,
            "accessible_domains": [str(f) for f in accessible_domains],
            "domain_permissions": domain_permissions,
            "root_folder_id": Folder.get_root_folder().id,
            "preferences": request.user.preferences,
            "has_mfa_enabled": request.user.has_mfa_enabled(),
            "is_superuser": request.user.is_superuser,
        }
        _add_workspace(request, res_data)
        return Response(res_data, status=HTTP_200_OK)


def _add_workspace(request, res_data) -> None:
    """Multi-tenancy Phase 6 (docs/multi_tenant_phase6_design.md §3.3, Q-P6-11).

    With a tenant selected (validated by the tenant middleware), `permissions` describes that
    workspace only: the codenames of `domain_permissions`, which the engine already scopes to the
    selected tenant (and entity). The answer also identifies the selection (`workspace`) and how
    many workspaces the user may select (`workspaces_available`). Users with no workspace and no
    selection get exactly the answer they got before Phase 6 (no new field)."""
    from django.contrib.auth.models import Permission

    from tenancy.middleware import selectable_tenant_ids
    from tenancy.models import Tenant, TenantEntity

    tenant_id = getattr(request, "selected_tenant_id", None)
    available = len(selectable_tenant_ids(request.user))
    if tenant_id is None and available == 0:
        return
    workspace = None
    if tenant_id is not None:
        tenant = Tenant.objects.filter(pk=tenant_id).values("id", "name").first()
        entity = None
        entity_id = getattr(request, "selected_entity_id", None)
        if entity_id is not None:
            row = TenantEntity.objects.filter(pk=entity_id).values("id", "name").first()
            entity = {"id": str(row["id"]), "name": row["name"]} if row else None
        workspace = {"tenant": {"id": str(tenant["id"]), "name": tenant["name"]}, "entity": entity}
        codenames = set().union(*res_data["domain_permissions"].values()) if res_data[
            "domain_permissions"] else set()
        res_data["permissions"] = {
            codename: {"str": name}
            for codename, name in Permission.objects.filter(codename__in=codenames).values_list(
                "codename", "name"
            )
            if codename
        }
    res_data["workspaces_available"] = available
    res_data["workspace"] = workspace


class SessionTokenView(views.APIView):
    """
    API Endpoint for getting the session token from an access token
    This is needed for allauth's authentication flows.
    """

    @sensitive_variables("auth_header", "access_token")
    def post(self, request):
        auth_header = request.META.get("HTTP_AUTHORIZATION")
        if not auth_header or " " not in auth_header:
            return Response(
                {"error": "No valid access token provided."}, status=HTTP_401_UNAUTHORIZED
            )
        access_token = auth_header.split(" ")[1]
        if not access_token:
            return Response(
                {"error": "No access token provided"}, status=HTTP_401_UNAUTHORIZED
            )
        # Get user from token
        auth = TokenAuthentication()
        user, _ = auth.authenticate_credentials(access_token.encode())
        if not user:
            return Response(
                {"error": "Invalid access token"}, status=HTTP_401_UNAUTHORIZED
            )
        # Log the user in and get the session token
        # This token is used for allauth's authentication flows
        login(request, user)
        session_token = request.session.session_key
        return Response({"token": session_token})


class PasswordResetView(views.APIView):
    permission_classes = [permissions.AllowAny]

    @method_decorator(ensure_csrf_cookie)
    def post(self, request):
        email = request.data["email"]  # type: ignore
        associated_user = User.objects.filter(email__iexact=email).first()
        if EMAIL_HOST or EMAIL_HOST_RESCUE:
            if associated_user is not None and associated_user.is_local:
                try:
                    logger.info(
                        "Attempting to send password reset email", recipient=email
                    )
                    associated_user.mailing(
                        email_template_name="registration/password_reset_email.html",
                        subject=_("CISO Assistant: Password Reset"),
                    )
                    logger.info(
                        "Password reset email request processed", recipient=email
                    )
                except Exception as e:
                    logger.error(
                        "Failed to send password reset email",
                        recipient=email,
                        error=str(e),
                    )
            else:
                # Provide detailed logging about why password reset was not sent
                if associated_user is None:
                    logger.info(
                        "Password reset requested for non-existent user",
                        email=email,
                    )
                elif not associated_user.is_active:
                    logger.info(
                        "Password reset requested for inactive user",
                        email=email,
                        user_id=associated_user.id,
                    )
                else:
                    # User exists and is active but is_local is False
                    # Check why is_local is False

                    try:
                        sso_settings = GlobalSettings.objects.get(
                            name=GlobalSettings.Names.SSO
                        ).value
                    except GlobalSettings.DoesNotExist:
                        sso_settings = {}

                    sso_enabled = sso_settings.get("is_enabled", False)
                    sso_forced = sso_settings.get("force_sso", False)

                    logger.info(
                        "Password reset requested for non-local user",
                        email=email,
                        user_id=associated_user.id,
                        keep_local_login=associated_user.keep_local_login,
                        sso_enabled=sso_enabled,
                        sso_forced=sso_forced,
                    )
            return Response(status=HTTP_202_ACCEPTED)
        logger.warning("Password reset requested but email server not configured")
        return Response(
            data={
                "error": "Email server not configured, please contact your administrator"
            },
            status=HTTP_500_INTERNAL_SERVER_ERROR,
        )


class ResetPasswordConfirmView(views.APIView):
    """
    API Endpoint for reset password confirm
    """

    default_token_generator = PasswordResetTokenGenerator()
    permission_classes = [permissions.AllowAny]
    serialier_class = ResetPasswordConfirmSerializer
    token_generator = default_token_generator

    def get_user(self, uidb64):
        try:
            # urlsafe_base64_decode() decodes to bytestring
            uid = urlsafe_b64decode(uidb64).decode()
            user = User.objects.get(pk=uid)
        except (
            TypeError,
            ValueError,
            OverflowError,
            User.DoesNotExist,
        ):
            user = None
        return user

    @method_decorator(ensure_csrf_cookie)
    def post(self, request, *args, **kwargs):
        serializer = ResetPasswordConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        uidb64 = serializer.validated_data.get("uidb64")
        token = serializer.validated_data.get("token")
        new_password = serializer.validated_data.get("new_password")
        user = self.get_user(uidb64)
        if (
            user is not None and user.is_local
        ):  # Only local user can reset their password.
            if self.token_generator.check_token(user, token):
                user.set_password(new_password)
                user.save()
                return Response(status=status.HTTP_200_OK)
        return Response(
            data={"error": "The link is invalid or has expired."},
            status=status.HTTP_400_BAD_REQUEST,
        )


class ChangePasswordView(views.APIView):
    """
    An endpoint for changing password.
    """

    permission_classes = (permissions.IsAuthenticated,)

    serializer_class = ChangePasswordSerializer

    def post(self, request, *args, **kwargs):
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = self.request.user
        old_password = serializer.validated_data.get("old_password")
        new_password = serializer.validated_data.get("new_password")
        if not user.check_password(old_password):
            raise serializers.ValidationError(
                "Your old password was entered incorrectly. Please enter it again."
            )
        user.set_password(new_password)
        user.save()
        return Response(status=status.HTTP_200_OK)


class SetPasswordView(views.APIView):
    """
    An endpoint for setting a password as an administrator.
    """

    permission_classes = (permissions.IsAuthenticated,)

    serializer_class = SetPasswordSerializer

    def post(self, request, *args, **kwargs):
        serializer = SetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if RoleAssignment.has_role(
            self.request.user, Role.objects.get(name="BI-RL-ADM")
        ):
            new_password = serializer.validated_data.get("new_password")
            user = serializer.validated_data.get("user")
            user.set_password(new_password)
            user.save()
            try:
                email_address = EmailAddress.objects.get(user=user, primary=True)
                email_address.verified = True
                email_address.save()
            except Exception as e:
                logger.error(
                    "Error setting email address as verified",
                    user=user,
                    error=e,
                )
            return Response(status=status.HTTP_200_OK)
        return Response(status=status.HTTP_401_UNAUTHORIZED)


class RevokeOtherSessionsView(views.APIView):
    """
    An endpoint for revoking all other user sessions (except the current one).
    """

    permission_classes = (permissions.IsAuthenticated,)

    @sensitive_variables("auth_header", "access_token")
    def post(self, request, *args, **kwargs):
        auth_header = request.META.get("HTTP_AUTHORIZATION")
        if not auth_header or " " not in auth_header:
            return Response(
                {"error": "Invalid authorization header"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        access_token = auth_header.split(" ")[1]
        digest = crypto.hash_token(access_token)
        user_id = str(request.user.id)

        deleted_count, _ = (
            AuthToken.objects.filter(user_id=user_id)
            .exclude(
                Q(digest=digest)
                | Q(
                    Exists(
                        PersonalAccessToken.objects.filter(auth_token=OuterRef("pk"))
                    )
                )
            )
            .delete()
        )

        return Response(
            {"revoked_sessions": deleted_count},
            status=status.HTTP_200_OK,
        )


# ── Registration request views ───────────────────────────────────────────


class RegistrationRequestCreateView(views.APIView):
    """
    Public endpoint: submit a self-service registration request.
    No authentication required (AllowAny).
    """

    authentication_classes = []
    permission_classes = (permissions.AllowAny,)
    throttle_scope = "registration"

    def post(self, request):
        serializer = RegistrationRequestCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        logger.info("registration_request_created", email=serializer.validated_data["email"])
        return Response(
            {
                "message": "Registration request submitted successfully. "
                "An administrator will review your request."
            },
            status=status.HTTP_201_CREATED,
        )


class RegistrationRequestListView(views.APIView):
    """
    Admin-only endpoint: list registration requests with optional filtering.
    """

    permission_classes = (permissions.IsAuthenticated,)

    def get(self, request):
        if not _is_admin(request.user):
            return Response(status=status.HTTP_403_FORBIDDEN)

        status_filter = request.query_params.get("status")
        qs = RegistrationRequest.objects.all().order_by("-created_at")
        if status_filter:
            qs = qs.filter(status=status_filter)

        serializer = RegistrationRequestReadSerializer(qs, many=True)
        return Response(serializer.data, status=HTTP_200_OK)


class RegistrationRequestDetailView(views.APIView):
    """
    Admin-only endpoint: retrieve a single registration request.
    """

    permission_classes = (permissions.IsAuthenticated,)

    def get(self, request, pk):
        if not _is_admin(request.user):
            return Response(status=status.HTTP_403_FORBIDDEN)

        try:
            reg = RegistrationRequest.objects.get(pk=pk)
        except RegistrationRequest.DoesNotExist:
            return Response(status=status.HTTP_404_NOT_FOUND)

        serializer = RegistrationRequestReadSerializer(reg)
        return Response(serializer.data, status=HTTP_200_OK)


class RegistrationRequestReviewView(views.APIView):
    """
    Admin-only endpoint: approve or reject a registration request.
    """

    permission_classes = (permissions.IsAuthenticated,)

    def post(self, request, pk):
        if not _is_admin(request.user):
            return Response(status=status.HTTP_403_FORBIDDEN)

        try:
            reg = RegistrationRequest.objects.get(pk=pk)
        except RegistrationRequest.DoesNotExist:
            return Response(status=status.HTTP_404_NOT_FOUND)

        serializer = RegistrationRequestReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        action = serializer.validated_data["action"]
        review_notes = serializer.validated_data.get("review_notes", "")

        if action == "approve":
            # Resolve user groups from UUIDs
            group_ids = serializer.validated_data.get("user_groups", [])
            user_groups = None
            if group_ids:
                user_groups = UserGroup.objects.filter(id__in=group_ids)
                if user_groups.count() != len(group_ids):
                    return Response(
                        {"error": "One or more specified user groups do not exist."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            folder = None
            folder_id = serializer.validated_data.get("folder")
            if folder_id:
                try:
                    folder = Folder.objects.get(pk=folder_id)
                except Folder.DoesNotExist:
                    return Response(
                        {"error": "Specified folder does not exist."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            try:
                user = reg.approve(
                    reviewer=request.user,
                    user_groups=user_groups,
                    folder=folder,
                    review_notes=review_notes,
                )
            except ValueError as e:
                return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
            except Exception:
                logger.exception("registration_approval_failed", email=reg.email)
                return Response(
                    {"error": "An error occurred while approving the request."},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                )

            return Response(
                {"message": f"User {user.email} approved and created.", "user_id": str(user.id)},
                status=HTTP_200_OK,
            )

        elif action == "reject":
            try:
                reg.reject(reviewer=request.user, review_notes=review_notes)
            except ValueError as e:
                return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
            return Response(
                {"message": f"Registration request for {reg.email} rejected."},
                status=HTTP_200_OK,
            )

        return Response({"error": "Invalid action."}, status=status.HTTP_400_BAD_REQUEST)


class RegistrationRequestCountView(views.APIView):
    """
    Admin-only endpoint: return count of pending requests (for badge display).
    """

    permission_classes = (permissions.IsAuthenticated,)

    def get(self, request):
        if not _is_admin(request.user):
            return Response(status=status.HTTP_403_FORBIDDEN)

        count = RegistrationRequest.objects.filter(
            status=RegistrationRequest.Status.PENDING
        ).count()
        return Response({"pending_count": count}, status=HTTP_200_OK)


def _is_admin(user) -> bool:
    """Check if user has system administrator role."""
    try:
        admin_role = Role.objects.get(name="BI-RL-ADM")
        return RoleAssignment.has_role(user, admin_role)
    except Role.DoesNotExist:
        return user.is_superuser
