"""Multi-tenancy Phase 3, design §7 DB-1 and DB-2 (and the SQL functions DB-3 uses).

DB-1: an entity folder's parent is its tenant's folder. DB-2: a folder never moves across
tenants; tenant folders do not move. Triggers only: no row is changed. Reverse drops them.
"""

from django.db import migrations


def forward(apps, schema_editor):
    from tenancy import dbconstraints

    dbconstraints.install_functions(schema_editor.connection)
    dbconstraints.install_db1_db2(schema_editor.connection)


def backward(apps, schema_editor):
    from tenancy import dbconstraints

    dbconstraints.drop_db1_db2(schema_editor.connection)
    dbconstraints.drop_functions(schema_editor.connection)


class Migration(migrations.Migration):
    dependencies = [
        ("tenancy", "0003_reverse_cleanup"),
        ("iam", "0024_soa_models"),
    ]

    operations = [migrations.RunPython(forward, backward)]
