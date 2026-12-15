"""Multi-tenancy Phase 5, step 1: the two read endpoints of the administration interface (design
docs/multi_tenant_phase5_design.md §7; P5-T1 platform audit history, P5-T2 tenant audit history,
P5-T3 catalogue) and the audit registration of the entity scope rows (Q-P5-10)."""

from __future__ import annotations

import pytest
from auditlog.models import LogEntry
from django.contrib.contenttypes.models import ContentType

from core.models import AppliedControl
from core.utils import RoleCodename as RC
from iam.models import Role
from tenancy import services
from tenancy.boundary import selected_tenant
from tenancy.models import MembershipEntityScope
from tenancy.modules import MODULES as REGISTRY
from tenancy.views import PLATFORM_AUDIT_MODELS

from .helpers import make_platform_admin, make_user, role, token_client

pytestmark = pytest.mark.django_db

MODULES = ["compliance", "control_management", "policy_management", "dashboards_reports"]
AUDIT = "/api/tenancy/audit-log/"
CATALOGUE = "/api/tenancy/catalogue/"
PLATFORM_TYPES = {f"{a}.{m}" for a, m in PLATFORM_AUDIT_MODELS}


@pytest.fixture
def w():
    """NCSC (Ministry of Finance, Ministry of Health) and Banking Group (Bank A), each with
    organization rows, a GRC record and members, all written through the services."""
    admin = make_platform_admin()
    ncsc_admin, bank_admin = make_user("ncsc-admin"), make_user("bank-admin")
    ncsc = services.provision_tenant(admin, name="NCSC", identifier="ncsc", initial_admin=ncsc_admin,
                                     default_entity_name="Ministry of Finance", modules=MODULES)
    bank = services.provision_tenant(admin, name="Banking Group", identifier="banking-group",
                                     initial_admin=bank_admin, default_entity_name="Bank A", modules=MODULES)
    moh = services.create_entity(ncsc_admin, tenant=ncsc, name="Ministry of Health")
    records = {}
    for key, tenant, user in (("ncsc", ncsc, ncsc_admin), ("bank", bank, bank_admin)):
        entity = tenant.default_entity
        with selected_tenant(tenant.pk):
            unit = services.create_unit(user, entity=entity, name=f"{key}-secret unit")
            position = services.create_position(user, entity=entity, name=f"{key}-secret position")
            assignment = services.create_assignment(user, membership=user.tenant_memberships.get(),
                                                    position=position, unit=unit)
            control = AppliedControl.objects.create(name=f"{key}-secret control", folder=entity.folder)
        records[key] = {"unit": unit, "position": position, "assignment": assignment, "control": control}
    scoped_tad = make_user("scoped-tad")  # Tenant Administrator of Ministry of Finance only
    services.create_membership(admin, tenant=ncsc, user=scoped_tad, roles=[role(RC.TENANT_ADMINISTRATOR)],
                               entities=[ncsc.default_entity], modules=MODULES)
    reader = make_user("reader")  # tenant-wide, without the audit permission
    services.create_membership(admin, tenant=ncsc, user=reader, roles=[role(RC.READER)],
                               all_entities=True, modules=MODULES)
    return dict(admin=admin, ncsc=ncsc, bank=bank, moh=moh, ncsc_admin=ncsc_admin, bank_admin=bank_admin,
                scoped_tad=scoped_tad, reader=reader, records=records)


def _entries(client, **params):
    response = client.get(AUDIT, {"limit": 10000, **params})
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["count"] == len(body["results"])
    return body["results"]


def _pks(entries):
    return {e["object_pk"] for e in entries}


def _record_pks(records):
    return {str(o.pk) for o in records.values()}


# ------------------------------------------------------------------------------- Q-P5-10

def test_entity_scope_changes_are_in_the_audit_history_with_the_tenant(w):
    ct = ContentType.objects.get_for_model(MembershipEntityScope)
    membership = w["scoped_tad"].tenant_memberships.get()
    added = MembershipEntityScope.objects.get(membership=membership)
    entry = LogEntry.objects.get(content_type=ct, object_pk=str(added.pk), action=LogEntry.Action.CREATE)
    assert entry.actor == w["admin"] and entry.additional_data["tenant_id"] == str(w["ncsc"].pk)

    services.update_membership(w["admin"], membership, entities=[w["moh"]])
    removed = LogEntry.objects.get(content_type=ct, object_pk=str(added.pk), action=LogEntry.Action.DELETE)
    assert removed.actor == w["admin"] and removed.additional_data["tenant_id"] == str(w["ncsc"].pk)
    new = MembershipEntityScope.objects.get(membership=membership)
    assert LogEntry.objects.filter(content_type=ct, object_pk=str(new.pk), action=LogEntry.Action.CREATE,
                                   additional_data__tenant_id=str(w["ncsc"].pk)).exists()


# ------------------------------------------------------------------------- P5-T1 platform

def test_p5_t1_platform_administrator_sees_administration_entries_only(w):
    client = token_client(w["admin"])
    entries = _entries(client)
    types = {e["object_type"] for e in entries}
    assert types == PLATFORM_TYPES, types  # tenants, entities, memberships, scope rows, user accounts
    for key in ("ncsc", "bank"):
        assert not _pks(entries) & _record_pks(w["records"][key])
    assert not any("secret" in (e["object_repr"] or "") or "secret" in str(e["changes"]) for e in entries)
    # every filter: still no entry of a GRC record or an organization row of any tenant
    for params in (
        {"object_type": "core.appliedcontrol"}, {"object_type": "tenancy.organizationalunit"},
        {"object_type": "tenancy.position"}, {"object_type": "tenancy.positionassignment"},
        {"tenant": str(w["ncsc"].pk)}, {"tenant": str(w["bank"].pk)},
        {"actor": str(w["ncsc_admin"].pk)}, {"actor": str(w["bank_admin"].pk)},
        {"timestamp_after": "2000-01-01", "timestamp_before": "2999-12-31"},
    ):
        found = _entries(client, **params)
        assert {e["object_type"] for e in found} <= PLATFORM_TYPES, params
        assert not _pks(found) & (_record_pks(w["records"]["ncsc"]) | _record_pks(w["records"]["bank"]))
    assert _entries(client, object_type="core.appliedcontrol") == []
    # the filters work: one tenant's entries, one actor's entries
    ncsc_only = _entries(client, tenant=str(w["ncsc"].pk))
    assert ncsc_only and {e["tenant"] for e in ncsc_only} == {str(w["ncsc"].pk)}
    by_ncsc_admin = _entries(client, actor=str(w["ncsc_admin"].pk))
    assert by_ncsc_admin and {e["actor"]["id"] for e in by_ncsc_admin} == {str(w["ncsc_admin"].pk)}
    assert {e["object_type"] for e in by_ncsc_admin} == {"tenancy.tenantentity"}  # Ministry of Health


def test_p5_t1_password_hashes_are_never_returned(w):
    user = w["reader"]
    user.set_password("A-long-test-password-1")
    user.save()
    stored = LogEntry.objects.filter(content_type=ContentType.objects.get_for_model(type(user)),
                                     object_pk=str(user.pk), changes__has_key="password").first()
    assert stored is not None  # the stored entry keeps the change (not modified)
    found = _entries(token_client(w["admin"]), object_type="iam.user")
    mine = [e for e in found if e["object_pk"] == str(user.pk) and "password" in (e["changes"] or {})]
    assert mine and all(set(e["changes"]["password"]) == {"***"} for e in mine)
    assert user.password not in str(found)


def test_p5_t1_platform_administrator_gets_no_tenant_entries_through_the_header(w):
    # no membership in the tenant: the middleware refuses the header (403), as for every route
    assert token_client(w["admin"], w["ncsc"]).get(AUDIT).status_code == 403


def test_p5_t1_bad_filters_are_refused(w):
    client = token_client(w["admin"])
    for params in ({"actor": "x"}, {"tenant": "x"}, {"object_type": "appliedcontrol"},
                   {"timestamp_after": "yesterday"}):
        assert client.get(AUDIT, params).status_code == 400, params
    assert _entries(client, timestamp_after="2999-01-01") == []


# --------------------------------------------------------------------------- P5-T2 tenant

def test_p5_t2_tenant_administrator_sees_own_tenant_entries_only(w):
    client = token_client(w["ncsc_admin"], w["ncsc"])
    entries = _entries(client)
    assert entries and {e["tenant"] for e in entries} == {str(w["ncsc"].pk)}
    assert _record_pks(w["records"]["ncsc"]) <= _pks(entries)  # organization rows and GRC records
    assert not _pks(entries) & (_record_pks(w["records"]["bank"]) | {str(w["bank"].pk)})
    assert not any("bank-secret" in (e["object_repr"] or "") for e in entries)
    # filters never widen the result to the other tenant
    assert _entries(client, tenant=str(w["bank"].pk)) == []
    assert _entries(client, actor=str(w["bank_admin"].pk)) == []
    assert _entries(client, object_type="tenancy.organizationalunit")
    assert {e["object_pk"] for e in _entries(client, object_type="tenancy.organizationalunit")} == {
        str(w["records"]["ncsc"]["unit"].pk)}
    # the other side, symmetrically
    bank_entries = _entries(token_client(w["bank_admin"], w["bank"]))
    assert bank_entries and {e["tenant"] for e in bank_entries} == {str(w["bank"].pk)}
    assert not _pks(bank_entries) & _record_pks(w["records"]["ncsc"])


def test_p5_t2_refused_without_permission_header_or_membership(w):
    # no tenant header: the platform branch, which needs the permission on the root
    assert token_client(w["ncsc_admin"]).get(AUDIT).status_code == 403
    # entity-scoped Tenant Administrator (Q-P5-6) and a tenant-wide Reader: no permission
    assert token_client(w["scoped_tad"], w["ncsc"]).get(AUDIT).status_code == 403
    assert token_client(w["reader"], w["ncsc"]).get(AUDIT).status_code == 403
    # a tenant without membership: the middleware refuses the header
    assert token_client(w["bank_admin"], w["ncsc"]).get(AUDIT).status_code == 403
    assert token_client().get(AUDIT).status_code == 401


def test_p5_t2_suspended_membership_loses_the_tenant_history(w):
    membership = w["ncsc_admin"].tenant_memberships.get()
    services.set_membership_status(w["admin"], membership, "suspended")
    assert token_client(w["ncsc_admin"], w["ncsc"]).get(AUDIT).status_code == 403


# ------------------------------------------------------------------------- P5-T3 catalogue

def test_p5_t3_catalogue_returns_the_registry_and_the_membership_roles(w):
    response = token_client(w["admin"]).get(CATALOGUE)
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["modules"] == [{"key": k, "label": v["label"]} for k, v in REGISTRY.items()]
    assert [r["name"] for r in body["roles"]] == list(services.MEMBERSHIP_ROLE_NAMES)
    for item in body["roles"]:
        db_role = Role.objects.get(name=item["name"])
        assert item["id"] == str(db_role.id)  # the membership API takes roles by id
        assert item["display_name"] == str(db_role)
        expected = {}
        for perm in db_role.permissions.select_related("content_type"):
            expected.setdefault(f"{perm.content_type.app_label}.{perm.content_type.model}", []).append(
                perm.codename)
        assert item["permissions"] == {k: sorted(v) for k, v in expected.items()}
    names = {r["name"] for r in body["roles"]}
    assert RC.ADMINISTRATOR.value not in names and RC.DOMAIN_MANAGER.value not in names


def test_p5_t3_catalogue_visibility(w):
    # a tenant-wide Tenant Administrator may manage memberships: visible, with or without header
    assert token_client(w["ncsc_admin"]).get(CATALOGUE).status_code == 200
    assert token_client(w["ncsc_admin"], w["ncsc"]).get(CATALOGUE).status_code == 200
    # members who may not create or change memberships or tenants: refused
    assert token_client(w["reader"]).get(CATALOGUE).status_code == 403
    assert token_client(make_user("nobody")).get(CATALOGUE).status_code == 403
    assert token_client().get(CATALOGUE).status_code == 401


def test_p5_t3_both_endpoints_are_read_only(w):
    client = token_client(w["admin"])
    for path in (CATALOGUE, AUDIT):
        for method in ("post", "put", "patch", "delete"):
            assert getattr(client, method)(path, {}, format="json").status_code == 405, (method, path)
    entry = LogEntry.objects.first()
    assert client.get(f"{AUDIT}{entry.pk}/").status_code == 404  # list only, no detail route
    assert client.delete(f"{AUDIT}{entry.pk}/").status_code == 404


# ------------------------------------------------ tenants of the caller's memberships (§13)

TENANTS = "/api/tenancy/tenants/"
MEMBER_VIEW = {"id", "identifier", "name", "status", "modules"}


def _entity_admin(w):
    """An Entity Administrator of Ministry of Finance (NCSC) and of Bank A (Banking Group): the
    role's permissions are on the entity folders, not on the tenant folders."""
    user = make_user("entity-admin")
    for tenant in (w["ncsc"], w["bank"]):
        services.create_membership(w["admin"], tenant=tenant, user=user,
                                   roles=[role(RC.ENTITY_ADMINISTRATOR)],
                                   entities=[tenant.default_entity], modules=MODULES)
    return user


def test_member_reads_the_tenants_of_own_active_memberships(w):
    user = _entity_admin(w)
    client = token_client(user)
    rows = client.get(TENANTS).json()["results"]
    assert {r["identifier"] for r in rows} == {"ncsc", "banking-group"}
    assert all(set(r) == MEMBER_VIEW for r in rows)  # no folder, default entity or timestamps
    detail = client.get(f"{TENANTS}{w['ncsc'].pk}/")
    assert detail.status_code == 200 and set(detail.json()) == MEMBER_VIEW
    # another member of NCSC only does not get Banking Group, by list or by id
    other = token_client(w["reader"])
    assert [r["identifier"] for r in other.get(TENANTS).json()["results"]] == ["ncsc"]
    assert other.get(f"{TENANTS}{w['bank'].pk}/").status_code == 404


def test_member_view_is_read_only(w):
    user = _entity_admin(w)
    client = token_client(user)
    ncsc = w["ncsc"]
    assert client.patch(f"{TENANTS}{ncsc.pk}/", {"name": "x"}, format="json").status_code in (403, 404)
    assert client.post(f"{TENANTS}{ncsc.pk}/status/", {"status": "suspended"},
                       format="json").status_code in (403, 404)
    ncsc.refresh_from_db()
    assert (ncsc.name, ncsc.status) == ("NCSC", "active")


def test_suspended_membership_or_tenant_removes_the_tenant_only(w):
    user = _entity_admin(w)
    services.set_membership_status(w["admin"], user.tenant_memberships.get(tenant=w["ncsc"]), "suspended")
    client = token_client(user)
    assert [r["identifier"] for r in client.get(TENANTS).json()["results"]] == ["banking-group"]
    assert client.get(f"{TENANTS}{w['ncsc'].pk}/").status_code == 404
    services.set_tenant_status(w["admin"], w["bank"], "suspended")
    assert client.get(TENANTS).json()["results"] == []


def test_administrators_keep_the_full_tenant_rows(w):
    full = {"folder", "default_entity", "created_at", "updated_at"} | MEMBER_VIEW
    rows = token_client(w["ncsc_admin"]).get(TENANTS).json()["results"]
    assert [r["identifier"] for r in rows] == ["ncsc"] and set(rows[0]) == full
    rows = token_client(w["admin"]).get(TENANTS).json()["results"]
    assert {r["identifier"] for r in rows} == {"ncsc", "banking-group"}
    assert all(set(r) == full for r in rows)
