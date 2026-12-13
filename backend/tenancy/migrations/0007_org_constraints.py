"""Multi-tenancy Phase 4, design §6 and §11: database rules DB-6, DB-7, DB-8, and the Phase 3 DB-3
triggers for the three organization tables (0005 ran before those tables existed). Triggers
only: no row is changed. Reverse drops exactly these objects."""

from django.db import migrations


def forward(apps, schema_editor):
    from tenancy import dbconstraints

    dbconstraints.install_phase4(schema_editor.connection)
    dbconstraints.install_db3(schema_editor.connection, tables=dbconstraints.ORG_TABLES)


def backward(apps, schema_editor):
    from tenancy import dbconstraints

    dbconstraints.drop_db3(schema_editor.connection, tables=dbconstraints.ORG_TABLES)
    dbconstraints.drop_phase4(schema_editor.connection)


class Migration(migrations.Migration):
    dependencies = [("tenancy", "0006_org_hierarchy")]

    operations = [migrations.RunPython(forward, backward)]
