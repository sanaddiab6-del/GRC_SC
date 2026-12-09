"""Composite foreign keys that keep tenancy relationships inside one tenant (spec §4, §7).

Django has no composite foreign keys, so they are added with RunSQL. Each one references a
UNIQUE (id, <tenant column>) constraint created in 0001:

- tenant.default_entity must be an entity of the same tenant;
- membership.folder must be the tenant's own folder;
- an entity scope row must join a membership and an entity of the same tenant.

The test suite (run with --nomigrations) applies FORWARD_SQL from this module in
tenancy/tests/conftest.py, so the tested constraints are exactly these.
"""

from django.db import migrations

FORWARD_SQL = [
    """ALTER TABLE tenancy_tenant
       ADD CONSTRAINT tenancy_tenant_default_entity_same_tenant
       FOREIGN KEY (default_entity_id, id) REFERENCES tenancy_tenantentity (id, tenant_id)""",
    """ALTER TABLE tenancy_tenantmembership
       ADD CONSTRAINT tenancy_membership_folder_is_tenant_folder
       FOREIGN KEY (tenant_id, folder_id) REFERENCES tenancy_tenant (id, folder_id)""",
    """ALTER TABLE tenancy_membershipentityscope
       ADD CONSTRAINT tenancy_scope_membership_same_tenant
       FOREIGN KEY (membership_id, tenant_id) REFERENCES tenancy_tenantmembership (id, tenant_id)""",
    """ALTER TABLE tenancy_membershipentityscope
       ADD CONSTRAINT tenancy_scope_entity_same_tenant
       FOREIGN KEY (entity_id, tenant_id) REFERENCES tenancy_tenantentity (id, tenant_id)""",
]

REVERSE_SQL = [
    "ALTER TABLE tenancy_membershipentityscope DROP CONSTRAINT tenancy_scope_entity_same_tenant",
    "ALTER TABLE tenancy_membershipentityscope DROP CONSTRAINT tenancy_scope_membership_same_tenant",
    "ALTER TABLE tenancy_tenantmembership DROP CONSTRAINT tenancy_membership_folder_is_tenant_folder",
    "ALTER TABLE tenancy_tenant DROP CONSTRAINT tenancy_tenant_default_entity_same_tenant",
]


class Migration(migrations.Migration):
    dependencies = [
        ("tenancy", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(sql=FORWARD_SQL, reverse_sql=REVERSE_SQL),
    ]
