"""Phase 3 design §2.1 / P3-T1 (part): the selected tenant is a request from the client that the
server validates on every call against the user's active membership and the tenant's status."""

from __future__ import annotations

import uuid

import pytest
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory
from knox.models import AuthToken

from core.context import selected_tenant_var
from core.utils import RoleCodename as RC
from tenancy import services
from tenancy.middleware import TenantContextMiddleware
from tenancy.models import TenantMembership

from .helpers import make_platform_admin, make_user, role, token_client

pytestmark = pytest.mark.django_db


@pytest.fixture
def world():
    admin = make_platform_admin()
    ncsc = services.provision_tenant(
        admin, name="NCSC", identifier="ncsc", initial_admin=make_user(),
        default_entity_name="Ministry of Finance", modules=["compliance"],
    )
    bank = services.provision_tenant(
        admin, name="Banking Group", identifier="banking-group", initial_admin=make_user(),
        default_entity_name="Bank A", modules=["compliance"],
    )
    member = make_user("member")
    membership = services.create_membership(
        admin, tenant=ncsc, user=member, roles=[role(RC.READER)], all_entities=True
    )
    return dict(admin=admin, ncsc=ncsc, bank=bank, member=member, membership=membership)


def _run(path="/api/assets/", user=None, header=None, token=None):
    seen = {}

    def get_response(request):
        seen["tenant"] = selected_tenant_var.get()
        return "passed"

    extra = {}
    if header is not None:
        extra["HTTP_X_TENANT_ID"] = header
    if token is not None:
        extra["HTTP_AUTHORIZATION"] = f"Token {token}"
    request = RequestFactory().get(path, **extra)
    request.user = user or AnonymousUser()
    response = TenantContextMiddleware(get_response)(request)
    return response, seen.get("tenant")


def test_no_header_means_no_tenant(world):
    assert _run(user=world["member"]) == ("passed", None)


def test_valid_selection_is_set_for_the_request_only(world):
    response, tenant = _run(user=world["member"], header=str(world["ncsc"].pk))
    assert response == "passed" and tenant == world["ncsc"].pk
    assert selected_tenant_var.get() is None  # reset after the request


def test_token_authentication_is_resolved_in_the_middleware(world):
    _, token = AuthToken.objects.create(user=world["member"])
    response, tenant = _run(header=str(world["ncsc"].pk), token=token)
    assert response == "passed" and tenant == world["ncsc"].pk


@pytest.mark.parametrize(
    "case", ["garbage", "unknown", "other_tenant", "suspended_membership", "suspended_tenant", "archived_tenant"]
)
def test_invalid_or_unauthorized_selection_is_refused(world, case):
    header = str(world["ncsc"].pk)
    if case == "garbage":
        header = "not-a-uuid"
    elif case == "unknown":
        header = str(uuid.uuid4())
    elif case == "other_tenant":
        header = str(world["bank"].pk)
    elif case == "suspended_membership":
        services.set_membership_status(world["admin"], world["membership"], "suspended")
    else:
        services.set_tenant_status(world["admin"], world["ncsc"], case.split("_")[0])
    response, tenant = _run(user=world["member"], header=header)
    assert response.status_code == 403 and tenant is None


def test_platform_administrator_cannot_select_a_tenant_without_membership(world):
    response, _ = _run(user=world["admin"], header=str(world["ncsc"].pk))
    assert response.status_code == 403


def test_exempt_paths_ignore_the_header(world):
    assert _run("/api/csrf/", user=world["member"], header="not-a-uuid") == ("passed", None)


def test_unauthenticated_request_passes_without_a_tenant(world):
    assert _run(header=str(world["ncsc"].pk)) == ("passed", None)


def test_through_the_full_stack(world):
    assert token_client(world["member"], world["bank"]).get("/api/tenancy/tenants/").status_code == 403
    assert token_client(world["member"], world["ncsc"]).get("/api/tenancy/tenants/").status_code == 200
    assert token_client(None, world["ncsc"]).get("/api/tenancy/tenants/").status_code in (401, 403)
    assert TenantMembership.objects.filter(user=world["member"]).count() == 1
