"""The suite runs with --nomigrations (approved test method), which builds tables from the models
only. The composite foreign keys of migrations 0002 and 0006 are RunSQL, so they are applied here
from the same SQL strings the migrations use. The migrations themselves are exercised on a
restored dump (Phase 2 T13, Phase 3 P3-T18, Phase 4 P4-T12)."""

from __future__ import annotations

import importlib

import pytest
from django.db import connection

# (migration module, a constraint it creates: present => already applied)
COMPOSITE_FK_MIGRATIONS = (
    ("tenancy.migrations.0002_composite_constraints", "tenancy_tenant_default_entity_same_tenant"),
    ("tenancy.migrations.0006_org_hierarchy", "tenancy_unit_entity_same_tenant"),
)


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup, django_db_blocker):
    with django_db_blocker.unblock():
        with connection.cursor() as cursor:
            for module, marker in COMPOSITE_FK_MIGRATIONS:
                migration = importlib.import_module(module)
                cursor.execute("SELECT count(*) FROM pg_constraint WHERE conname = %s", [marker])
                if cursor.fetchone()[0] == 0:  # not present when tables come from the models
                    for statement in migration.FORWARD_SQL:
                        cursor.execute(statement)
