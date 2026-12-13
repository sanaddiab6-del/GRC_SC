"""Tenancy API through real URLs (design §4.5). T4 API level: deny by default, backend checks,
scoped reads (spec §6)."""

from __future__ import annotations

import pytest
from django.urls import NoReverseMatch, resolve, reverse
from rest_framework.test import APIClient

from core.utils import RoleCodename as RC
from tenancy import views
from tenancy.models import Tenant, TenantMembership

from .helpers import make_platform_admin, make_user, role

pytestmark = pytest.mark.django_db


def _client(user=None) -> APIClient:
    client = APIClient()
    if user is not None:
        client.force_authenticate(user)
    return client


def _provision(client, identifier, name, entity, admin_user):
    return client.post(
        reverse("tenancy-tenants-provision"),
        {
            "identifier": identifier,
            "name": name,
            "initial_admin": str(admin_user.pk),
            "default_entity_name": entity,
            "modules": ["compliance"],
        },
        format="json",
    )


@pytest.fixture
def world():
    admin = make_platform_admin()
    ncsc_admin, bank_admin = make_user("ncsc-admin"), make_user("bank-admin")
    client = _client(admin)
    assert _provision(client, "ncsc", "NCSC", "Ministry of Finance", ncsc_admin).status_code == 201
    assert _provision(client, "banking-group", "Banking Group", "Bank A", bank_admin).status_code == 201
    return dict(
        admin=admin,
        ncsc=Tenant.objects.get(identifier="ncsc"),
        bank=Tenant.objects.get(identifier="banking-group"),
        ncsc_admin=ncsc_admin,
        bank_admin=bank_admin,
    )


def test_urls_resolve_to_the_tenancy_views():
    assert reverse("tenancy-tenants-provision") == "/api/tenancy/tenants/provision/"
    assert resolve("/api/tenancy/tenants/provision/").func.cls is views.TenantViewSet
    assert resolve("/api/tenancy/entities/").func.cls is views.TenantEntityViewSet
    assert resolve("/api/tenancy/memberships/").func.cls is views.TenantMembershipViewSet


def test_provisioning_is_denied_to_everyone_but_platform_administrators(world):  # T4
    w = world
    count = Tenant.objects.count()
    assert _provision(_client(), "x1", "X1", "E", w["ncsc_admin"]).status_code in (401, 403)
    for actor in (w["ncsc_admin"], make_user()):
        assert _provision(_client(actor), "x1", "X1", "E", w["ncsc_admin"]).status_code == 403
    assert Tenant.objects.count() == count


def test_invalid_provisioning_is_a_400_and_writes_nothing(world):
    w = world
    count = Tenant.objects.count()
    response = _provision(_client(w["admin"]), "ncsc", "Again", "E", w["ncsc_admin"])
    assert response.status_code == 400 and "identifier" in response.json()
    assert _client(w["admin"]).post(reverse("tenancy-tenants-list"), {}, format="json").status_code == 405
    assert Tenant.objects.count() == count


def test_reads_are_scoped_to_the_callers_tenants(world):
    w = world
    client = _client(w["ncsc_admin"])
    tenants = client.get(reverse("tenancy-tenants-list")).json()["results"]
    assert [t["identifier"] for t in tenants] == ["ncsc"]
    entities = client.get(reverse("tenancy-entities-list")).json()["results"]
    assert [e["name"] for e in entities] == ["Ministry of Finance"]
    other = reverse("tenancy-tenants-detail", args=[w["bank"].pk])
    assert client.get(other).status_code == 404
    platform = _client(w["admin"]).get(reverse("tenancy-tenants-list")).json()["results"]
    assert {t["identifier"] for t in platform} == {"ncsc", "banking-group"}  # Q-P2-1, until Phase 3


def test_membership_endpoints(world):
    w = world
    client = _client(w["ncsc_admin"])
    member = make_user()
    body = {
        "tenant": str(w["ncsc"].pk),
        "user": str(member.pk),
        "roles": [str(role(RC.READER).pk)],
        "all_entities": True,
    }
    created = client.post(reverse("tenancy-memberships-list"), body, format="json")
    assert created.status_code == 201, created.json()
    membership_id = created.json()["id"]
    # the NCSC administrator cannot add members to the Banking Group
    other = dict(body, tenant=str(w["bank"].pk))
    assert client.post(reverse("tenancy-memberships-list"), other, format="json").status_code == 403
    # a role that is not allowed in a membership is a 400
    bad = dict(body, user=str(make_user().pk), roles=[str(role(RC.ADMINISTRATOR).pk)])
    assert client.post(reverse("tenancy-memberships-list"), bad, format="json").status_code == 400
    # the user and tenant of a membership cannot be changed
    detail = reverse("tenancy-memberships-detail", args=[membership_id])
    assert client.patch(detail, {"user": str(make_user().pk)}, format="json").status_code == 400
    # suspend, then delete
    status_url = reverse("tenancy-memberships-status", args=[membership_id])
    assert client.post(status_url, {"status": "suspended"}, format="json").json()["status"] == "suspended"
    assert client.delete(detail).status_code == 204
    assert not TenantMembership.objects.filter(pk=membership_id).exists()
    # the Banking Group administrator never sees NCSC memberships
    seen = _client(w["bank_admin"]).get(reverse("tenancy-memberships-list")).json()["results"]
    assert {m["tenant"] for m in seen} == {str(w["bank"].pk)}


def test_tenant_patch_and_status_are_platform_only(world):
    w = world
    detail = reverse("tenancy-tenants-detail", args=[w["ncsc"].pk])
    status_url = reverse("tenancy-tenants-status", args=[w["ncsc"].pk])
    tenant_admin = _client(w["ncsc_admin"])
    assert tenant_admin.patch(detail, {"name": "Mine"}, format="json").status_code == 403
    assert tenant_admin.post(status_url, {"status": "suspended"}, format="json").status_code == 403
    admin = _client(w["admin"])
    assert admin.patch(detail, {"identifier": "changed"}, format="json").status_code == 400
    assert admin.patch(detail, {"name": "NCSC Renamed"}, format="json").json()["name"] == "NCSC Renamed"
    assert admin.post(status_url, {"status": "archived"}, format="json").json()["status"] == "archived"
    assert admin.post(status_url, {"status": "nonsense"}, format="json").status_code == 400
    assert Tenant.objects.get(pk=w["ncsc"].pk).identifier == "ncsc"


ROUTE_NAMES = ("tenancy-tenants", "tenancy-entities", "tenancy-memberships", "tenancy-units", "tenancy-positions",
               "tenancy-position-assignments")


def test_no_generic_batch_writes_on_any_tenancy_view(world):
    """Phase 4 design §7 (Phase 4 review correction): every write goes through a service, so the
    generic batch-action of BaseModelViewSet is routed on no tenancy view, Phase 2 views included."""
    for name in ROUTE_NAMES:
        with pytest.raises(NoReverseMatch):
            reverse(f"{name}-batch-action")
    client = _client(world["admin"])
    membership = TenantMembership.objects.get(user=world["ncsc_admin"])
    deleted = client.post("/api/tenancy/memberships/batch-action/",
                          {"action": "delete", "ids": [str(membership.pk)]}, format="json")
    assert deleted.status_code in (404, 405)
    assert TenantMembership.objects.filter(pk=membership.pk).exists()
    renamed = client.post("/api/tenancy/tenants/batch-action/",
                          {"action": "change_field", "ids": [str(world["ncsc"].pk)], "field": "name",
                           "value": "Renamed"}, format="json")
    assert renamed.status_code in (404, 405)
    world["ncsc"].refresh_from_db()
    assert world["ncsc"].name == "NCSC"
