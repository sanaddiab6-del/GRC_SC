"""Multi-tenancy Phase 3 step 9 (design §6 imports/exports, F3 with Q-P3-2 option B, F10;
P3-T10, P3-T7 serdes part)."""

from __future__ import annotations

import io
import json
import zipfile

import pytest

from core.models import AppliedControl, Asset
from core.utils import RoleCodename as RC
from data_wizard.views import AmbiguousFolderError, FolderLookup, get_accessible_folders_map
from tenancy import services
from tenancy.boundary import selected_tenant

from .helpers import make_folder, make_platform_admin, make_user, role, token_client

pytestmark = pytest.mark.django_db
ALL = ["compliance", "asset_management", "control_management", "policy_management",
       "evidence_management", "findings_remediation", "risk_management"]


@pytest.fixture
def world():
    admin = make_platform_admin()
    ncsc_admin, bank_admin = make_user("ncsc-admin"), make_user("bank-admin")
    ncsc = services.provision_tenant(admin, name="NCSC", identifier="ncsc", initial_admin=ncsc_admin,
                                     default_entity_name="Ministry of Finance", modules=ALL)
    bank = services.provision_tenant(admin, name="Banking Group", identifier="banking-group",
                                     initial_admin=bank_admin, default_entity_name="Ministry of Finance",
                                     modules=ALL)
    no_assets = make_user("no-assets")
    services.create_membership(admin, tenant=ncsc, user=no_assets, roles=[role(RC.TENANT_ADMINISTRATOR)],
                               all_entities=True,
                               modules=[m for m in ALL if m not in ("asset_management", "policy_management")])
    mof = ncsc.default_entity.folder
    Asset.objects.create(name="MoF server", folder=mof)
    AppliedControl.objects.create(name="MoF policy", category="policy", folder=mof)
    AppliedControl.objects.create(name="MoF firewall", category="technical", folder=mof)
    return dict(admin=admin, ncsc=ncsc, bank=bank, ncsc_admin=ncsc_admin, bank_admin=bank_admin,
                no_assets=no_assets, mof=mof, bank_mof=bank.default_entity.folder)


SERDES = [("get", "/api/serdes/dump-db/"), ("post", "/api/serdes/load-backup/"),
          ("post", "/api/serdes/full-restore/"), ("get", "/api/serdes/attachment-metadata/"),
          ("post", "/api/serdes/batch-download-attachments/"), ("post", "/api/serdes/batch-upload-attachments/")]


def test_whole_database_endpoints_disabled_while_tenants_exist(world):  # F3, Q-P3-2 option B
    client = token_client(world["admin"])
    for method, url in SERDES:
        response = getattr(client, method)(url)
        assert response.status_code == 403, url
        assert response.json() == {"error": "wholeDatabaseOperationsDisabledWhileTenantsExist"}, url
    assert token_client(world["ncsc_admin"]).get("/api/serdes/dump-db/").json() == {}


def test_whole_database_export_unchanged_without_tenants():
    admin = make_platform_admin()
    assert token_client(admin).get("/api/serdes/dump-db/").status_code == 200


def _exported_names(response) -> set:
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        data = json.loads(archive.read("data.json"))
    return {obj["fields"].get("name") for obj in data["objects"]}


def test_domain_export_inside_the_selected_tenant_only(world):
    w = world
    response = token_client(w["ncsc_admin"], w["ncsc"]).get(f"/api/folders/{w['mof'].id}/export/")
    assert response.status_code == 200
    assert {"MoF server", "MoF policy", "MoF firewall"} <= _exported_names(response)
    url = f"/api/folders/{w['mof'].id}/export/"
    assert token_client(w["bank_admin"], w["bank"]).get(url).status_code == 404  # another tenant's folder
    assert token_client(w["ncsc_admin"], None).get(url).status_code == 404  # no tenant selected
    assert token_client(w["ncsc_admin"], w["bank"]).get(url).status_code == 403  # no membership there
    assert token_client(w["admin"]).get(f"/api/folders/{w['mof'].id}/export/").status_code == 404


def test_domain_export_leaves_out_disabled_modules(world):
    w = world
    response = token_client(w["no_assets"], w["ncsc"]).get(f"/api/folders/{w['mof'].id}/export/")
    assert response.status_code == 200
    names = _exported_names(response)
    assert "MoF firewall" in names
    assert "MoF server" not in names and "MoF policy" not in names


def test_domain_import_refused_while_a_tenant_is_selected(world):
    client = token_client(world["ncsc_admin"], world["ncsc"])
    for url in ("/api/folders/import/", "/api/folders/import-dummy/"):
        response = client.post(url)
        assert response.status_code == 403
        assert response.json() == {"error": "domainImportNotAllowedInTenant"}


def test_folder_lookup_by_id_and_unique_name():  # F10
    a, c = make_folder("Finance"), make_folder("Health")
    b = make_folder("Finance", make_folder("Other parent"))
    lookup = FolderLookup([a, b, c])
    assert lookup.get("health") == c.id
    assert lookup.get(str(a.id)) == a.id and lookup.get(str(b.id).upper()) == b.id
    assert lookup.get("unknown", "fallback") == "fallback"
    with pytest.raises(AmbiguousFolderError):
        lookup.get("finance")
    with pytest.raises(AmbiguousFolderError):
        lookup.get(str(make_folder("Elsewhere").id))  # an id out of scope is refused


def test_data_wizard_names_resolve_only_in_scope(world):  # F10, P3-T10
    w = world
    both = make_user("both")
    services.create_membership(w["admin"], tenant=w["ncsc"], user=both, roles=[role(RC.READER)],
                               all_entities=True, modules=ALL)
    services.create_membership(w["admin"], tenant=w["bank"], user=both, roles=[role(RC.READER)],
                               all_entities=True, modules=ALL)
    # "Ministry of Finance" exists in both tenants: each selection resolves its own, never the other
    with selected_tenant(w["ncsc"].pk):
        assert get_accessible_folders_map(both).get("ministry of finance") == w["mof"].id
    with selected_tenant(w["bank"].pk):
        assert get_accessible_folders_map(both).get("ministry of finance") == w["bank_mof"].id
    make_folder("Ministry of Finance", w["mof"])  # a second folder with that name inside NCSC
    with selected_tenant(w["ncsc"].pk), pytest.raises(AmbiguousFolderError):
        get_accessible_folders_map(both).get("ministry of finance")
