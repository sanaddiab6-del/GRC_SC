"""Multi-tenancy Phase 4, design §6 DB-6, DB-7, DB-8 and DB-3 for the new tables (P4-T4 database
part, P4-T6/P4-T8 raw SQL). The test database is built without migrations, so each test installs
the same SQL the migrations run; PostgreSQL rolls the DDL back with the test transaction."""

from __future__ import annotations

import uuid

import pytest
from django.db import IntegrityError, connection, transaction

from core.utils import RoleCodename as RC
from tenancy import dbconstraints, services
from tenancy.boundary import selected_tenant
from tenancy.models import MembershipEntityScope, PositionAssignment, TenantEntity, TenantMembership

from .helpers import make_folder, make_platform_admin, make_user, role

pytestmark = pytest.mark.django_db

MODULES = ["compliance"]


@pytest.fixture
def installed():
    dbconstraints.install_functions(connection)
    dbconstraints.install_db1_db2(connection)
    count = dbconstraints.install_db3(connection)
    dbconstraints.install_phase4(connection)
    return count


@pytest.fixture
def w(installed):
    admin = make_platform_admin()
    ncsc_admin = make_user("ncsc-admin")
    ncsc = services.provision_tenant(admin, name="NCSC", identifier="ncsc", initial_admin=ncsc_admin,
                                     default_entity_name="Ministry of Finance", modules=MODULES)
    bank = services.provision_tenant(admin, name="Banking Group", identifier="banking-group",
                                     initial_admin=make_user("bank-admin"), default_entity_name="Bank A",
                                     modules=MODULES)
    mof, moh = ncsc.default_entity, services.create_entity(admin, tenant=ncsc, name="Ministry of Health")
    with selected_tenant(ncsc.pk):
        a = services.create_unit(ncsc_admin, entity=mof, name="A")
        b = services.create_unit(ncsc_admin, entity=mof, name="B", parent=a)
        c = services.create_unit(ncsc_admin, entity=mof, name="C", parent=b)
        moh_it = services.create_unit(ncsc_admin, entity=moh, name="IT")
        mof_ciso = services.create_position(ncsc_admin, entity=mof, name="CISO")
        moh_ciso = services.create_position(ncsc_admin, entity=moh, name="CISO")
    member = make_user("mof-user")
    membership = services.create_membership(admin, tenant=ncsc, user=member, roles=[role(RC.READER)],
                                            entities=[mof], modules=MODULES)
    with selected_tenant(ncsc.pk):
        assignment = services.create_assignment(ncsc_admin, membership=membership, position=mof_ciso, unit=c)
    return dict(admin=admin, ncsc_admin=ncsc_admin, ncsc=ncsc, bank=bank, mof=mof, moh=moh, a=a, b=b, c=c,
                moh_it=moh_it, mof_ciso=mof_ciso, moh_ciso=moh_ciso, membership=membership,
                assignment=assignment)


def _refused(rule, sql, params):
    with pytest.raises(IntegrityError) as exc, transaction.atomic(), connection.cursor() as cursor:
        cursor.execute(sql, params)
    assert f"tenancy {rule}" in str(exc.value), str(exc.value)


def test_db3_covers_the_new_tables(installed):
    tables = {table for _name, table, _sql in dbconstraints.db3_plan(connection)}
    assert set(dbconstraints.ORG_TABLES) <= tables


def test_db6_tenant_and_entity_never_change(w):
    bank_folder = make_folder("Moved entity", w["bank"].folder)  # DB-1 alone would accept it
    _refused("DB-6", "UPDATE tenancy_tenantentity SET tenant_id = %s, folder_id = %s WHERE id = %s",
             [w["bank"].pk, bank_folder.pk, w["moh"].pk])
    for table, row in (("tenancy_organizationalunit", w["moh_it"]), ("tenancy_position", w["moh_ciso"])):
        _refused("DB-6", f"UPDATE {table} SET entity_id = %s, folder_id = %s WHERE id = %s",
                 [w["mof"].pk, w["mof"].folder_id, row.pk])
        _refused("DB-6", f"UPDATE {table} SET tenant_id = %s WHERE id = %s", [w["bank"].pk, row.pk])
    _refused("DB-6", "UPDATE tenancy_positionassignment SET tenant_id = %s WHERE id = %s",
             [w["bank"].pk, w["assignment"].pk])
    TenantEntity.objects.filter(pk=w["moh"].pk).update(name="Health")  # other columns still change


def test_db7_no_unit_cycles(w):
    _refused("DB-7", "UPDATE tenancy_organizationalunit SET parent_id = %s WHERE id = %s", [w["c"].pk, w["a"].pk])
    _refused("DB-7", "UPDATE tenancy_organizationalunit SET parent_id = id WHERE id = %s", [w["b"].pk])
    with connection.cursor() as cursor:  # a move that keeps a tree is accepted
        cursor.execute("UPDATE tenancy_organizationalunit SET parent_id = %s WHERE id = %s", [w["a"].pk, w["c"].pk])


def test_db8_assignments_stay_inside_the_scope(w):
    m = w["membership"]
    _refused("DB-8", """INSERT INTO tenancy_positionassignment (id, tenant_id, entity_id, folder_id,
             membership_id, position_id, unit_id, created_at, updated_at)
             VALUES (%s, %s, %s, %s, %s, %s, %s, now(), now())""",
             [uuid.uuid4(), w["ncsc"].pk, w["moh"].pk, w["moh"].folder_id, m.pk, w["moh_ciso"].pk,
              w["moh_it"].pk])
    _refused("DB-8", "DELETE FROM tenancy_membershipentityscope WHERE membership_id = %s AND entity_id = %s",
             [m.pk, w["mof"].pk])
    # a tenant-wide member assigned in MoH cannot be narrowed to MoF alone
    wide = services.create_membership(w["admin"], tenant=w["ncsc"], user=make_user("wide"),
                                      roles=[role(RC.READER)], all_entities=True, modules=MODULES)
    with selected_tenant(w["ncsc"].pk):
        services.create_assignment(w["ncsc_admin"], membership=wide, position=w["moh_ciso"], unit=w["moh_it"])
    MembershipEntityScope.objects.create(membership=wide, entity=w["mof"], tenant=w["ncsc"])
    _refused("DB-8", "UPDATE tenancy_tenantmembership SET all_entities = false WHERE id = %s", [wide.pk])


def test_services_work_with_the_triggers_installed(w):
    m, admin = w["membership"], w["admin"]
    services.update_membership(admin, m, entities=[w["mof"], w["moh"]])  # widen
    services.update_membership(admin, m, all_entities=True)  # tenant-wide: scope rows go, assignment stays
    services.update_membership(admin, m, all_entities=False, entities=[w["mof"]])  # back to MoF only
    assert set(m.entities.all()) == {w["mof"]} and PositionAssignment.objects.filter(membership=m).exists()
    with selected_tenant(w["ncsc"].pk):
        services.update_unit(w["ncsc_admin"], w["c"], parent=w["a"])
        services.delete_assignment(w["ncsc_admin"], w["assignment"])
    services.update_membership(admin, m, entities=[w["moh"]])
    services.delete_membership(admin, m)
    assert not TenantMembership.objects.filter(pk=m.pk).exists()


def test_reverse_drops_the_phase4_objects(installed):
    dbconstraints.drop_phase4(connection)
    with connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM pg_trigger WHERE tgname LIKE 'tnc\\_db6\\_%%' OR "
                       "tgname LIKE 'tnc\\_db7\\_%%' OR tgname LIKE 'tnc\\_db8\\_%%'")
        assert cursor.fetchone()[0] == 0
        cursor.execute("SELECT count(*) FROM pg_proc WHERE proname IN ('tenancy_org_owner_fixed', "
                       "'tenancy_unit_cycle_check', 'tenancy_assignment_scope_check')")
        assert cursor.fetchone()[0] == 0
    dbconstraints.drop_db3(connection, tables=dbconstraints.ORG_TABLES)
    remaining = {t for _n, t, _s in dbconstraints.db3_plan(connection)}  # the plan itself is unchanged
    assert set(dbconstraints.ORG_TABLES) <= remaining
    with connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM pg_trigger WHERE tgname LIKE 'tnc\\_db3\\_%%' "
                       "AND tgrelid::regclass::text = ANY(%s)", [list(dbconstraints.ORG_TABLES)])
        assert cursor.fetchone()[0] == 0
        cursor.execute("SELECT count(*) FROM pg_trigger WHERE tgname LIKE 'tnc\\_db3\\_%%'")
        assert cursor.fetchone()[0] > 100  # the Phase 3 triggers on other tables stay


def test_reverse_of_0006_is_refused_while_organization_rows_exist(w):  # design §11
    import importlib

    migration = importlib.import_module("tenancy.migrations.0006_org_hierarchy")

    class Editor:
        pass

    editor = Editor()
    editor.connection = connection
    with pytest.raises(RuntimeError):
        migration.refuse_if_rows(None, editor)
    PositionAssignment.objects.all().delete()
    from tenancy.models import OrganizationalUnit, Position

    for unit in OrganizationalUnit.objects.order_by("-created_at"):  # sub-units were created last
        unit.delete()
    Position.objects.all().delete()
    migration.refuse_if_rows(None, editor)  # nothing left: the reverse may proceed
