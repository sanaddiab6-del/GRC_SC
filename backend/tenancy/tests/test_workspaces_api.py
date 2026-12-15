"""Multi-tenancy Phase 6, step 2 (design docs/multi_tenant_phase6_design.md §3.1, §3.3):
P6-T1 the caller's workspaces, P6-T3 the current user inside a workspace, P6-T7 switching and
revocation (P3-T13 extended with entities)."""

from __future__ import annotations

import pytest

from core.models import Asset, Evidence
from core.utils import RoleCodename as RC
from iam.models import RoleAssignment, UserGroup
from iam.snapshot_cache import CacheRegistry, VersionStore
from notifications.models import Notification, NotificationEvent
from tenancy import services
from tenancy.boundary import TENANCY_CACHE_KEY
from tenancy.middleware import CODE_TENANT
from tenancy.models import TenantMembership

from .helpers import make_folder, make_platform_admin, make_user, role, token_client

pytestmark = pytest.mark.django_db

MODULES = ["compliance", "asset_management", "evidence_management", "dashboards_reports"]
MARK = "zqrec"

# the answer of GET /api/iam/current-user/ before Phase 6 (iam/views.py CurrentUserView)
OLD_KEYS = {
    "id", "actor_id", "all_actor_ids", "email", "first_name", "last_name", "is_active", "date_joined",
    "user_groups", "roles", "permissions", "is_third_party", "is_auditee", "is_admin", "is_local",
    "accessible_domains", "domain_permissions", "root_folder_id", "preferences", "has_mfa_enabled",
    "is_superuser",
}


@pytest.fixture
def w():
    admin = make_platform_admin()
    ncsc_admin, bank_admin = make_user("ncsc-admin"), make_user("bank-admin")
    ncsc = services.provision_tenant(admin, name="NCSC", identifier="ncsc", initial_admin=ncsc_admin,
                                     default_entity_name="Ministry of Finance", modules=MODULES)
    bank = services.provision_tenant(admin, name="Banking Group", identifier="banking-group",
                                     initial_admin=bank_admin, default_entity_name="Bank A", modules=MODULES)
    mof, bank_a = ncsc.default_entity, bank.default_entity
    moh = services.create_entity(admin, tenant=ncsc, name="Ministry of Health")
    bank_b = services.create_entity(admin, tenant=bank, name="Bank B")
    for entity, tag in ((mof, "MoF"), (moh, "MoH"), (bank_a, "BankA"), (bank_b, "BankB")):
        Asset.objects.create(name=f"{tag} {MARK} asset", folder=entity.folder)

    def member(tenant, roles, entities=(), all_entities=False):
        user = make_user("member")
        services.create_membership(admin, tenant=tenant, user=user, roles=[role(r) for r in roles],
                                   entities=list(entities), all_entities=all_entities, modules=MODULES)
        return user

    mof_user = member(ncsc, [RC.READER], entities=[mof])
    both = member(ncsc, [RC.READER], all_entities=True)
    services.create_membership(admin, tenant=bank, user=both, roles=[role(RC.READER)], entities=[bank_a],
                               modules=MODULES)
    mixed = member(ncsc, [RC.TENANT_ADMINISTRATOR], all_entities=True)
    services.create_membership(admin, tenant=bank, user=mixed, roles=[role(RC.READER)], all_entities=True,
                               modules=MODULES)
    legacy = make_folder("Legacy domain")
    legacy_user = make_user("legacy")
    group = UserGroup.objects.create(name="legacy-dm", folder=legacy)
    ra = RoleAssignment.objects.create(user_group=group, role=role(RC.DOMAIN_MANAGER), folder=legacy,
                                       is_recursive=True)
    ra.perimeter_folders.add(legacy)
    group.user_set.add(legacy_user)
    return dict(admin=admin, ncsc=ncsc, bank=bank, mof=mof, moh=moh, bank_a=bank_a, bank_b=bank_b,
                ncsc_admin=ncsc_admin, mof_user=mof_user, both=both, mixed=mixed, legacy=legacy,
                legacy_user=legacy_user)


def client(user, tenant=None, entity=None):
    c = token_client(user, tenant)
    if entity is not None:
        c.defaults["HTTP_X_ENTITY_ID"] = str(entity.pk)
    return c


def workspaces(user):
    response = client(user).get("/api/tenancy/workspaces/")
    assert response.status_code == 200, response.content
    return response.json()


def summary(rows):
    return [(r["name"], [e["name"] for e in r["entities"]]) for r in rows]


def membership(user, tenant):
    return TenantMembership.objects.get(user=user, tenant=tenant)


# ------------------------------------------------------------------------ P6-T1 the workspaces

def test_each_user_gets_exactly_their_active_workspaces_and_authorized_entities(w):
    assert summary(workspaces(w["mof_user"])) == [("NCSC", ["Ministry of Finance"])]
    assert summary(workspaces(w["both"])) == [("Banking Group", ["Bank A"]),
                                              ("NCSC", ["Ministry of Finance", "Ministry of Health"])]
    assert summary(workspaces(w["ncsc_admin"])) == [("NCSC", ["Ministry of Finance", "Ministry of Health"])]
    assert summary(workspaces(w["mixed"])) == [("Banking Group", ["Bank A", "Bank B"]),
                                               ("NCSC", ["Ministry of Finance", "Ministry of Health"])]
    assert workspaces(w["admin"]) == []  # platform administrator without membership (§7.6)
    assert workspaces(w["legacy_user"]) == []


def test_fields_are_only_the_tenant_and_its_entities(w):
    rows = workspaces(w["both"])
    ncsc = next(r for r in rows if r["name"] == "NCSC")
    assert set(ncsc) == {"id", "identifier", "name", "entities"}
    assert ncsc["id"] == str(w["ncsc"].pk) and ncsc["identifier"] == "ncsc"
    assert all(set(e) == {"id", "name"} for e in ncsc["entities"])
    assert {e["id"] for e in ncsc["entities"]} == {str(w["mof"].pk), str(w["moh"].pk)}


@pytest.mark.parametrize("case", ["suspended_membership", "suspended_tenant", "archived_tenant"])
def test_unavailable_workspaces_are_not_listed(w, case):
    if case == "suspended_membership":
        services.set_membership_status(w["admin"], membership(w["both"], w["ncsc"]), "suspended")
    else:
        services.set_tenant_status(w["admin"], w["ncsc"], case.split("_")[0])
    assert summary(workspaces(w["both"])) == [("Banking Group", ["Bank A"])]  # other membership kept (§5)


@pytest.mark.parametrize("status", ["suspended", "archived"])
def test_inactive_entities_are_not_listed(w, status):
    services.set_entity_status(w["admin"], w["moh"], status)
    assert summary(workspaces(w["ncsc_admin"])) == [("NCSC", ["Ministry of Finance"])]


def test_read_only_and_never_exempt_from_the_header(w):
    c = client(w["both"])
    for method in ("post", "put", "patch", "delete"):
        assert getattr(c, method)("/api/tenancy/workspaces/", {}, format="json").status_code == 405
    response = client(w["mof_user"], w["bank"]).get("/api/tenancy/workspaces/")
    assert response.status_code == 403 and response.json()["code"] == CODE_TENANT
    assert client(None).get("/api/tenancy/workspaces/").status_code in (401, 403)


def test_with_a_workspace_selected_only_that_workspace_is_returned(w):
    """Decision 2026-12-15 (design §13): no answer shows another workspace while one is selected."""
    def selected(tenant, entity=None):
        response = client(w["both"], tenant, entity).get("/api/tenancy/workspaces/")
        assert response.status_code == 200, response.content
        return summary(response.json())

    assert selected(w["ncsc"]) == [("NCSC", ["Ministry of Finance", "Ministry of Health"])]
    assert selected(w["bank"]) == [("Banking Group", ["Bank A"])]
    assert selected(w["ncsc"], w["mof"]) == [("NCSC", ["Ministry of Finance", "Ministry of Health"])]
    assert len(workspaces(w["both"])) == 2  # without a workspace: all of them


# ------------------------------------------------------------------------ P6-T3 the current user

def me(user, tenant=None, entity=None):
    response = client(user, tenant, entity).get("/api/iam/current-user/")
    assert response.status_code == 200, response.content
    return response.json()


def test_without_workspace_the_answer_is_unchanged_for_users_without_membership(w):
    from iam.models import Folder

    for user in (w["legacy_user"], w["admin"]):
        body = me(user)
        assert set(body) == OLD_KEYS  # no new field for them (design §5)
        assert body["permissions"] == {
            k: v for k, v in RoleAssignment.get_permissions(user).items()}  # the old computation
        expected = RoleAssignment.get_accessible_folder_ids(
            Folder.get_root_folder(), user, Folder.ContentType.DOMAIN)
        assert sorted(body["accessible_domains"]) == sorted(str(f) for f in expected)


def test_member_without_workspace_gets_the_count_and_no_selection(w):
    body = me(w["both"])
    assert set(body) == OLD_KEYS | {"workspaces_available", "workspace"}
    assert body["workspaces_available"] == 2 and body["workspace"] is None
    assert body["permissions"] == RoleAssignment.get_permissions(w["both"])  # unchanged without workspace


def test_workspace_and_entity_are_identified(w):
    body = me(w["both"], w["ncsc"])
    assert body["workspace"] == {"tenant": {"id": str(w["ncsc"].pk), "name": "NCSC"}, "entity": None}
    body = me(w["both"], w["ncsc"], w["moh"])
    assert body["workspace"] == {"tenant": {"id": str(w["ncsc"].pk), "name": "NCSC"},
                                 "entity": {"id": str(w["moh"].pk), "name": "Ministry of Health"}}
    assert body["workspaces_available"] == 2


def test_domains_and_permissions_describe_the_selected_workspace_only(w):
    ncsc_folders = {str(w["ncsc"].folder_id), str(w["mof"].folder_id), str(w["moh"].folder_id)}
    bank_folders = {str(w["bank"].folder_id), str(w["bank_a"].folder_id), str(w["bank_b"].folder_id)}
    in_ncsc, in_bank = me(w["mixed"], w["ncsc"]), me(w["mixed"], w["bank"])
    assert set(in_ncsc["accessible_domains"]) <= ncsc_folders and set(in_ncsc["accessible_domains"])
    assert set(in_bank["accessible_domains"]) <= bank_folders and set(in_bank["accessible_domains"])
    assert set(in_ncsc["domain_permissions"]).isdisjoint(bank_folders)
    assert set(in_bank["domain_permissions"]).isdisjoint(ncsc_folders)
    # §8 "refresh all relevant permissions": Tenant Administrator in NCSC, Reader in Banking Group
    assert "add_asset" in in_ncsc["permissions"] and "add_tenantentity" in in_ncsc["permissions"]
    assert "add_asset" not in in_bank["permissions"] and "view_asset" in in_bank["permissions"]
    union = set().union(*in_bank["domain_permissions"].values())
    assert set(in_bank["permissions"]) == union
    # each permission keeps the old shape {codename: {"str": name}}
    assert all(set(v) == {"str"} for v in in_bank["permissions"].values())


def test_entity_narrows_the_domains(w):
    body = me(w["ncsc_admin"], w["ncsc"], w["mof"])
    assert set(body["accessible_domains"]) == {str(w["mof"].folder_id)}


# ------------------------------------------------------------------------ P6-T7 switching

def names(user, tenant=None, entity=None):
    c = client(user, tenant, entity)
    listed = {a["name"] for a in c.get("/api/assets/").json()["results"]}
    # the application's search is the list filter `?search=` (the table search box)
    found = {r["name"] for r in c.get("/api/assets/", {"search": MARK}).json()["results"]}
    return listed, found


def test_switching_tenants_and_entities_changes_every_view(w):
    both = w["both"]
    ncsc_names = {f"MoF {MARK} asset", f"MoH {MARK} asset"}
    assert names(both, w["ncsc"]) == (ncsc_names, ncsc_names)
    assert names(both, w["bank"]) == ({f"BankA {MARK} asset"}, {f"BankA {MARK} asset"})  # switched
    assert names(both, w["ncsc"]) == (ncsc_names, ncsc_names)  # and back
    assert names(both, w["ncsc"], w["mof"]) == ({f"MoF {MARK} asset"}, {f"MoF {MARK} asset"})
    assert names(both, w["ncsc"], w["moh"]) == ({f"MoH {MARK} asset"}, {f"MoH {MARK} asset"})
    assert names(both) == (set(), set())  # no workspace: no tenant record (B3)
    # counts follow the selection
    count = lambda *sel: client(both, *sel).get("/api/assets/").json()["count"]  # noqa: E731
    assert (count(w["ncsc"]), count(w["bank"]), count(w["ncsc"], w["mof"])) == (2, 1, 1)


def test_in_app_notifications_follow_tenant_and_entity(w):
    from notifications.tasks import fan_out_notifications

    def fan_out(folder, name):
        evidence = Evidence.objects.create(name=name, folder=folder)
        event = NotificationEvent.objects.filter(object_id=evidence.id).latest("created_at")
        fan_out_notifications.call_local(str(event.id))

    fan_out(w["mof"].folder, "MoF evidence")
    fan_out(w["moh"].folder, "MoH evidence")
    fan_out(w["bank_a"].folder, "BankA evidence")
    assert Notification.objects.filter(user=w["both"]).count() == 3

    def listed(*selection):
        body = client(w["both"], *selection).get("/api/notifications/").json()
        return {n["event"]["object_name"] for n in body["results"]}

    assert listed(w["ncsc"]) == {"MoF evidence", "MoH evidence"}
    assert listed(w["bank"]) == {"BankA evidence"}
    assert listed(w["ncsc"], w["mof"]) == {"MoF evidence"}


def test_suspension_refuses_the_next_call_in_another_process(w):
    both = w["both"]
    assert names(both, w["ncsc"])[0]  # this process holds a warm snapshot
    TenantMembership.objects.filter(user=both, tenant=w["ncsc"]).update(status="suspended")  # other process
    VersionStore.bump(TENANCY_CACHE_KEY)
    CacheRegistry._last_fetched_at = None  # the 500 ms version memo window has passed
    response = client(both, w["ncsc"]).get("/api/assets/")
    assert response.status_code == 403 and response.json()["code"] == CODE_TENANT
    assert names(both, w["bank"])[0] == {f"BankA {MARK} asset"}  # the other membership still works
    assert summary(workspaces(both)) == [("Banking Group", ["Bank A"])]
