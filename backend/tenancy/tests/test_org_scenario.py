"""Multi-tenancy Phase 4, step 6: the §13 structure as test data (design docs/multi_tenant_phase4_design.md
§9) and the scenario P4-T10. Sub-unit names are synthetic (Q-P4-13); the six positions are the §2
examples, created here as test data only (Q-P4-12); §13 is followed for the Ministry of Finance
units (Q-P4-14)."""

from __future__ import annotations

import pytest

from core.models import (
    AppliedControl,
    Asset,
    ComplianceAssessment,
    Evidence,
    Framework,
    Perimeter,
    RiskAssessment,
    RiskMatrix,
    RiskScenario,
    TaskTemplate,
)
from core.utils import RoleCodename as RC
from iam.models import Folder
from tenancy import services
from tenancy.boundary import selected_tenant
from tenancy.modules import MODULE_KEYS
from test_fixtures import RISK_MATRIX_JSON_DEFINITION

from .helpers import make_platform_admin, make_user, role, token_client

pytestmark = pytest.mark.django_db

MODULES = sorted(MODULE_KEYS)
SIX = ["Chief Information Security Officer", "Risk Manager", "Compliance Officer", "IT Manager",
       "Internal Auditor", "Control Owner"]
STRUCTURE = {  # §13 (cover page for the banks, Q-P4-13); sub-units synthetic
    "NCSC": {
        "Ministry of Finance": {"IT": {}, "Cybersecurity": {"Security Operations": {}}, "Finance": {}},
        "Ministry of Health": {"IT": {}, "Cybersecurity": {}, "Medical Operations": {"Clinical Systems": {}}},
    },
    "Banking Group": {
        "Bank A": {"IT": {}, "Risk": {}, "Compliance": {}},
        "Bank B": {"IT": {}, "Internal Audit": {}},
    },
}
TAG = {"Ministry of Finance": "MoF", "Ministry of Health": "MoH", "Bank A": "Bank A", "Bank B": "Bank B"}
KINDS = ("asset", "control", "evidence", "task", "assessment", "risk")
RECORD_ROUTES = ("assets", "applied-controls", "evidences", "task-templates", "compliance-assessments",
                 "risk-scenarios")


def _records(entity, tag, matrix, framework):
    folder = entity.folder
    Asset.objects.create(name=f"{tag} asset", folder=folder)
    AppliedControl.objects.create(name=f"{tag} control", folder=folder)
    Evidence.objects.create(name=f"{tag} evidence", folder=folder)
    TaskTemplate.objects.create(name=f"{tag} task", folder=folder)
    perimeter = Perimeter.objects.create(name=f"{tag} perimeter", folder=folder)
    ComplianceAssessment.objects.create(name=f"{tag} assessment", folder=folder, perimeter=perimeter,
                                        framework=framework)
    assessment = RiskAssessment.objects.create(name=f"{tag} risk assessment", folder=folder, risk_matrix=matrix,
                                               perimeter=perimeter)
    RiskScenario.objects.create(name=f"{tag} risk", risk_assessment=assessment)


def _member(admin, tenant, user, roles, entities=(), all_entities=False):
    return services.create_membership(admin, tenant=tenant, user=user, roles=[role(r) for r in roles],
                                      entities=list(entities), all_entities=all_entities, modules=MODULES)


@pytest.fixture
def s13():
    admin = make_platform_admin()
    ncsc_admin, bank_admin = make_user("ncsc-tad"), make_user("bank-tad")
    ncsc = services.provision_tenant(admin, name="NCSC", identifier="ncsc", initial_admin=ncsc_admin,
                                     default_entity_name="Ministry of Finance", modules=MODULES)
    bank = services.provision_tenant(admin, name="Banking Group", identifier="banking-group",
                                     initial_admin=bank_admin, default_entity_name="Bank A", modules=MODULES)
    entities = {"Ministry of Finance": ncsc.default_entity, "Bank A": bank.default_entity,
                "Ministry of Health": services.create_entity(admin, tenant=ncsc, name="Ministry of Health"),
                "Bank B": services.create_entity(admin, tenant=bank, name="Bank B")}
    tenants = {"NCSC": (ncsc, ncsc_admin), "Banking Group": (bank, bank_admin)}
    root = Folder.get_root_folder()
    matrix = RiskMatrix.objects.create(name="Shared matrix", folder=root, json_definition=RISK_MATRIX_JSON_DEFINITION)
    framework = Framework.objects.create(name="Shared framework", folder=root)
    units, positions = {}, {}
    for tenant_name, structure in STRUCTURE.items():
        tenant, tad = tenants[tenant_name]
        with selected_tenant(tenant.pk):
            for entity_name, tree in structure.items():
                entity = entities[entity_name]

                def build(branch, parent):
                    for unit_name, sub in branch.items():
                        unit = services.create_unit(tad, entity=entity, name=unit_name, parent=parent)
                        units[(entity_name, unit_name)] = unit
                        build(sub, unit)

                build(tree, None)
                for title in SIX:
                    positions[(entity_name, title)] = services.create_position(tad, entity=entity, name=title)
                _records(entity, TAG[entity_name], matrix, framework)

    mof, moh = entities["Ministry of Finance"], entities["Ministry of Health"]
    users = dict(mof_user=make_user("mof-user"), moh_user=make_user("moh-user"), mof_ead=make_user("mof-ead"),
                 bank_user=make_user("bank-user"), both=make_user("both"))
    m = dict(
        mof_user=_member(admin, ncsc, users["mof_user"], [RC.READER], entities=[mof]),
        moh_user=_member(admin, ncsc, users["moh_user"], [RC.READER], entities=[moh]),
        mof_ead=_member(admin, ncsc, users["mof_ead"], [RC.ENTITY_ADMINISTRATOR], entities=[mof]),
        bank_user=_member(admin, bank, users["bank_user"], [RC.READER], all_entities=True),
        both_ncsc=_member(admin, ncsc, users["both"], [RC.ENTITY_ADMINISTRATOR], entities=[mof]),
        both_bank=_member(admin, bank, users["both"], [RC.ENTITY_ADMINISTRATOR], entities=[entities["Bank A"]]),
    )
    assignments = {}
    for key, tenant, membership, entity_name, title, unit_name in (
        ("mof_ciso", ncsc, m["mof_user"], "Ministry of Finance", SIX[0], "Cybersecurity"),
        ("moh_itm", ncsc, m["moh_user"], "Ministry of Health", "IT Manager", "IT"),
        ("bank_risk", bank, m["bank_user"], "Bank A", "Risk Manager", "Risk"),
        ("both_ncsc", ncsc, m["both_ncsc"], "Ministry of Finance", "Compliance Officer", "Finance"),
        ("both_bank", bank, m["both_bank"], "Bank A", "Compliance Officer", "Compliance"),
    ):
        tad = tenants["NCSC" if tenant == ncsc else "Banking Group"][1]
        with selected_tenant(tenant.pk):
            assignments[key] = services.create_assignment(
                tad, membership=membership, position=positions[(entity_name, title)],
                unit=units[(entity_name, unit_name)])
    return dict(admin=admin, ncsc=ncsc, bank=bank, ncsc_admin=ncsc_admin, bank_admin=bank_admin,
                entities=entities, units=units, positions=positions, assignments=assignments, **users)


def _ids(user, tenant, route, **params):
    response = token_client(user, tenant).get(f"/api/tenancy/{route}/", params)
    assert response.status_code == 200, response.content
    return {str(r["id"]) for r in response.json()["results"]}


def _of(objects, entity_names):
    return {str(o.pk) for (entity_name, _name), o in objects.items() if entity_name in entity_names}


def _assignments_of(s, entity_names):
    return {str(a.pk) for a in s["assignments"].values() if a.entity.name in entity_names}


def _records_seen(user, tenant):
    names = set()
    for route in RECORD_ROUTES:
        response = token_client(user, tenant).get(f"/api/{route}/")
        assert response.status_code == 200, (route, response.content)
        names |= {r["name"] for r in response.json()["results"]}
    return names


def _records_of(entity_names):
    return {f"{TAG[e]} {kind}" for e in entity_names for kind in KINDS}


def _structure(s, user, tenant, entity_names):
    assert _ids(user, tenant, "units") == _of(s["units"], entity_names)
    assert _ids(user, tenant, "positions") == _of(s["positions"], entity_names)
    assert _ids(user, tenant, "position-assignments") == _assignments_of(s, entity_names)


NCSC_ENTITIES = {"Ministry of Finance", "Ministry of Health"}
BANK_ENTITIES = {"Bank A", "Bank B"}


def test_p4_t10_structure_built_as_in_section_13(s13):
    s = s13
    assert len(s["units"]) == 13 and len(s["positions"]) == 24  # 4 + 4 + 3 + 2 units; 6 per entity
    soc = s["units"][("Ministry of Finance", "Security Operations")]
    clinical = s["units"][("Ministry of Health", "Clinical Systems")]
    assert soc.parent == s["units"][("Ministry of Finance", "Cybersecurity")]
    assert clinical.parent == s["units"][("Ministry of Health", "Medical Operations")]
    assert {e.name for e in s["ncsc"].entities.all()} == NCSC_ENTITIES
    assert {e.name for e in s["bank"].entities.all()} == BANK_ENTITIES


def test_p4_t10_tenant_administrator_sees_and_manages_both_ministries(s13):
    s, ncsc, admin = s13, s13["ncsc"], s13["ncsc_admin"]
    _structure(s, admin, ncsc, NCSC_ENTITIES)
    assert _records_seen(admin, ncsc) == _records_of(NCSC_ENTITIES)
    client = token_client(admin, ncsc)
    moh_it = s["units"][("Ministry of Health", "IT")]
    assert client.patch(f"/api/tenancy/units/{moh_it.pk}/", {"name": "Information Technology"},
                        format="json").status_code == 200
    created = client.post("/api/tenancy/units/", {"entity": str(s["entities"]["Ministry of Finance"].pk),
                                                  "name": "Treasury", "parent": str(s["units"][
                                                      ("Ministry of Finance", "Finance")].pk)}, format="json")
    assert created.status_code == 201


def test_p4_t10_ministry_users_see_only_their_ministry(s13):
    s, ncsc = s13, s13["ncsc"]
    _structure(s, s["mof_ead"], ncsc, {"Ministry of Finance"})
    assert _records_seen(s["mof_ead"], ncsc) == _records_of({"Ministry of Finance"})
    moh_unit = s["units"][("Ministry of Health", "IT")]
    assert token_client(s["mof_ead"], ncsc).get(f"/api/tenancy/units/{moh_unit.pk}/").status_code == 404
    for user, entity in ((s["mof_user"], "Ministry of Finance"), (s["moh_user"], "Ministry of Health")):
        assert _records_seen(user, ncsc) == _records_of({entity})
        _structure(s, user, ncsc, set())  # a Reader manages no structure (Q-P4-9)


def test_p4_t10_tenants_do_not_see_each_other(s13):
    s = s13
    for user, tenant, own, other in ((s["bank_admin"], s["bank"], BANK_ENTITIES, NCSC_ENTITIES),
                                     (s["ncsc_admin"], s["ncsc"], NCSC_ENTITIES, BANK_ENTITIES)):
        _structure(s, user, tenant, own)
        assert _records_seen(user, tenant) == _records_of(own)
        client = token_client(user, tenant)
        for (entity_name, _n), unit in s["units"].items():
            if entity_name in other:
                assert client.get(f"/api/tenancy/units/{unit.pk}/").status_code == 404
        for key, assignment in s["assignments"].items():
            if assignment.entity.name in other:
                assert client.get(f"/api/tenancy/position-assignments/{assignment.pk}/").status_code == 404
        for entity_name in other:
            entity = s["entities"][entity_name]
            assert _ids(user, tenant, "units", entity=str(entity.pk)) == set()
            assert _ids(user, tenant, "memberships", entity=str(entity.pk)) == set()
    assert _records_seen(s["bank_user"], s["bank"]) == _records_of(BANK_ENTITIES)


def test_p4_t10_two_tenant_user_sees_each_structure_with_its_tenant_only(s13):
    s, both = s13, s13["both"]
    _structure(s, both, s["ncsc"], {"Ministry of Finance"})
    assert _records_seen(both, s["ncsc"]) == _records_of({"Ministry of Finance"})
    _structure(s, both, s["bank"], {"Bank A"})
    assert _records_seen(both, s["bank"]) == _records_of({"Bank A"})
    _structure(s, both, None, set())  # no tenant selected (B3)


def test_p4_t10_platform_administrator_sees_no_structure(s13):
    s, admin = s13, s13["admin"]
    _structure(s, admin, None, set())
    client = token_client(admin)
    for unit in s["units"].values():
        assert client.get(f"/api/tenancy/units/{unit.pk}/").status_code == 404
    for position in s["positions"].values():
        assert client.delete(f"/api/tenancy/positions/{position.pk}/").status_code == 404
    assert len(_ids(admin, None, "entities")) >= 4  # B7: the entity directory stays reachable


def test_organization_routes_offer_no_generic_batch_writes(s13):  # design §7, found by the P4-T11 sweep
    s, client = s13, token_client(s13["ncsc_admin"], s13["ncsc"])
    unit = s["units"][("Ministry of Finance", "Finance")]
    position = s["positions"][("Ministry of Finance", "Control Owner")]
    assignment = s["assignments"]["mof_ciso"]
    entity = s["entities"]["Ministry of Health"]
    for route, obj in (("units", unit), ("positions", position), ("position-assignments", assignment),
                       ("entities", entity)):
        for action in ("delete", "change_field"):
            response = client.post(f"/api/tenancy/{route}/batch-action/",
                                   {"action": action, "ids": [str(obj.pk)], "field": "name", "value": "x"},
                                   format="json")
            assert response.status_code in (404, 405), (route, action, response.status_code)
        assert type(obj).objects.filter(pk=obj.pk).exists()
