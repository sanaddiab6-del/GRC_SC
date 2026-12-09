"""The suite runs with --nomigrations (approved test method), which builds tables from the models
only. The composite foreign keys of migration 0002 are RunSQL, so they are applied here from the
same SQL strings the migration uses. Migration 0002 itself is exercised on a restored dump (T13)."""

from __future__ import annotations

import importlib

import pytest
from django.db import connection


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup, django_db_blocker):
    migration = importlib.import_module("tenancy.migrations.0002_composite_constraints")
    with django_db_blocker.unblock():
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT count(*) FROM pg_constraint WHERE conname = %s",
                ["tenancy_tenant_default_entity_same_tenant"],
            )
            if cursor.fetchone()[0] == 0:  # not present when tables come from the models
                for statement in migration.FORWARD_SQL:
                    cursor.execute(statement)
