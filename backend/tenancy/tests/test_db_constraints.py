"""Multi-tenancy Phase 3, design §7 DB-1 … DB-4 (P3-T5 database part). The test database is built
without migrations, so each test installs the same SQL the migrations run; PostgreSQL rolls the
DDL back with the test transaction."""

from __future__ import annotations

import pytest
from django.db import IntegrityError, connection, transaction

from core.models import Asset, Perimeter, RiskAssessment, RiskMatrix
from iam.models import Folder
from tenancy import dbconstraints, services
from tenancy.models import TenantEntity
from test_fixtures import RISK_MATRIX_JSON_DEFINITION

from .helpers import make_folder, make_platform_admin, make_user

pytestmark = pytest.mark.django_db


@pytest.fixture
def installed():
    dbconstraints.install_functions(connection)
    dbconstraints.install_db1_db2(connection)
    return dbconstraints.install_db3(connection)


@pytest.fixture
def world(installed):
    admin = make_platform_admin()
    ncsc = services.provision_tenant(admin, name="NCSC", identifier="ncsc", initial_admin=make_user("n"),
                                     default_entity_name="Ministry of Finance", modules=["asset_management"])
    bank = services.provision_tenant(admin, name="Banking Group", identifier="banking-group",
                                     initial_admin=make_user("b"), default_entity_name="Bank A",
                                     modules=["asset_management"])
    moh = TenantEntity.objects.create(tenant=ncsc, name="Ministry of Health",
                                      folder=make_folder("Ministry of Health", ncsc.folder))
    return dict(ncsc=ncsc, bank=bank, moh=moh, mof=ncsc.default_entity.folder, bank_a=bank.default_entity.folder,
                legacy=make_folder("Legacy"), other_legacy=make_folder("Other legacy"))


def _refused(fn):
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            fn()


def test_db3_plan_covers_direct_folder_models(installed):
    assert installed > 100  # one move trigger per direct-folder table, plus FK and M2M link triggers
    names = {name for name, *_ in dbconstraints.db3_plan(connection)}
    assert len(names) == installed  # unique, deterministic names


def test_db1_entity_folder_parent(world):
    w = world
    _refused(lambda: TenantEntity.objects.filter(pk=w["moh"].pk).update(folder=w["legacy"]))
    _refused(lambda: Folder.objects.filter(pk=w["moh"].folder.pk).update(parent_folder=w["mof"]))


def test_db2_folders_do_not_move_across_tenants(world):
    w = world
    _refused(lambda: Folder.objects.filter(pk=w["legacy"].pk).update(parent_folder=w["ncsc"].folder))
    _refused(lambda: Folder.objects.filter(pk=w["ncsc"].folder.pk).update(parent_folder=w["legacy"]))
    sub = make_folder("Sub", w["mof"])
    _refused(lambda: Folder.objects.filter(pk=sub.pk).update(parent_folder=w["bank_a"]))
    Folder.objects.filter(pk=sub.pk).update(parent_folder=w["moh"].folder)  # within NCSC
    Folder.objects.filter(pk=w["legacy"].pk).update(parent_folder=w["other_legacy"])  # legacy unchanged


def test_db3_records_do_not_move_across_tenants(world):
    w = world
    asset = Asset.objects.create(name="Server", folder=w["mof"])
    _refused(lambda: Asset.objects.filter(pk=asset.pk).update(folder=w["bank_a"]))
    _refused(lambda: Asset.objects.filter(pk=asset.pk).update(folder=w["legacy"]))
    Asset.objects.filter(pk=asset.pk).update(folder=w["moh"].folder)


def test_db3_links_stay_inside_one_tenant(world):
    w = world
    root_matrix = RiskMatrix.objects.create(name="Shared", folder=Folder.get_root_folder(),
                                            json_definition=RISK_MATRIX_JSON_DEFINITION)
    mof_perimeter = Perimeter.objects.create(name="MoF", folder=w["mof"])
    bank_perimeter = Perimeter.objects.create(name="Bank", folder=w["bank_a"])
    # a link to a shared catalogue record in the root is allowed
    assessment = RiskAssessment.objects.create(name="RA", folder=w["mof"], perimeter=mof_perimeter,
                                               risk_matrix=root_matrix)
    _refused(lambda: RiskAssessment.objects.filter(pk=assessment.pk).update(perimeter=bank_perimeter))
    legacy_matrix = RiskMatrix.objects.create(name="Legacy matrix", folder=w["legacy"],
                                              json_definition=RISK_MATRIX_JSON_DEFINITION)
    _refused(lambda: RiskAssessment.objects.filter(pk=assessment.pk).update(risk_matrix=legacy_matrix))
    # many-to-many, by raw SQL as well as through the ORM
    mof_asset = Asset.objects.create(name="MoF", folder=w["mof"])
    moh_asset = Asset.objects.create(name="MoH", folder=w["moh"].folder)
    bank_asset = Asset.objects.create(name="Bank", folder=w["bank_a"])
    mof_asset.parent_assets.add(moh_asset)
    _refused(lambda: mof_asset.parent_assets.add(bank_asset))
    through = Asset.parent_assets.through._meta
    source = through.get_field(Asset._meta.get_field("parent_assets").m2m_field_name()).column
    target = through.get_field(Asset._meta.get_field("parent_assets").m2m_reverse_field_name()).column

    def raw_insert():
        with connection.cursor() as cursor:
            cursor.execute(f'INSERT INTO "{through.db_table}" ("{source}", "{target}") VALUES (%s, %s)',
                           [mof_asset.pk, bank_asset.pk])

    _refused(raw_insert)


def test_no_existing_violation_is_found(world):
    with connection.cursor() as cursor:
        counts = {}
        for label, sql in dbconstraints.violations_sql(connection):
            cursor.execute(sql)
            counts[label] = cursor.fetchone()[0]
    assert counts and set(counts.values()) == {0}


def test_without_tenants_nothing_changes(installed):
    a, b = make_folder("A"), make_folder("B")
    asset = Asset.objects.create(name="x", folder=a)
    Asset.objects.filter(pk=asset.pk).update(folder=b)
    Folder.objects.filter(pk=a.pk).update(parent_folder=b)


def test_db4_ai_foreign_keys():
    from ai_onboarding.models import Engagement, PreAssessmentAutoNotApplicable
    from importlib import import_module

    from core.models import ComplianceAssessment, Framework, RequirementAssessment, RequirementNode

    db4 = import_module("ai_onboarding.migrations.0003_db4_foreign_keys")
    with connection.cursor() as cursor:
        for sql in db4.FORWARD:
            cursor.execute(sql)
    folder = make_folder("Domain")
    requester = make_user("r")
    with pytest.raises(IntegrityError), transaction.atomic():  # a reference must resolve
        Engagement.objects.create(folder_id=make_user("x").pk, created_by_id=str(requester.pk), title="t",
                                  objective="o")
    Engagement.objects.create(folder_id=folder.pk, created_by_id=str(requester.pk), title="t", objective="o")
    _refused(lambda: Folder.objects.filter(pk=folder.pk).delete())  # PROTECT (Q-P3-18)

    framework = Framework.objects.create(name="F", folder=Folder.get_root_folder())
    node = RequirementNode.objects.create(framework=framework, folder=Folder.get_root_folder(), assessable=True,
                                          urn="urn:test:req:1")
    perimeter = Perimeter.objects.create(name="P", folder=folder)
    audit = ComplianceAssessment.objects.create(name="CA", folder=folder, perimeter=perimeter, framework=framework)
    row = RequirementAssessment.objects.create(compliance_assessment=audit, requirement=node, folder=folder)
    PreAssessmentAutoNotApplicable.objects.create(requirement_assessment_id=row.pk,
                                                  compliance_assessment_id=audit.pk)
    audit.delete()  # CASCADE: deleting an audit works as today
    assert not PreAssessmentAutoNotApplicable.objects.exists()
