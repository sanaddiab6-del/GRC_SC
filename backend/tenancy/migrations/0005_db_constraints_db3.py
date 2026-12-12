"""Multi-tenancy Phase 3, design §7 DB-3: records and links stay inside one tenant.

Generated from the model metadata (tenancy.dbconstraints.db3_plan): for each model with a direct
`folder` column, one trigger refusing a folder change to another tenant, one per foreign key to
another such model, one per auto-created many-to-many table joining two such models. Models
whose folder is derived are covered by the application check (design §6) and tests. Triggers
only: no row is changed. Reverse drops every `tnc_db3_` trigger.

It runs after the latest migration of every app, so that every table it names exists.
"""

from django.db import migrations


def forward(apps, schema_editor):
    from tenancy import dbconstraints

    dbconstraints.install_db3(schema_editor.connection)


def backward(apps, schema_editor):
    from tenancy import dbconstraints

    dbconstraints.drop_db3(schema_editor.connection)


class Migration(migrations.Migration):
    dependencies = [
        ("tenancy", "0004_db_constraints_db1_db2"),
        ("ai_onboarding", "0002_preassessmentautonotapplicable"),
        ("cal", "0001_initial"),
        ("core", "0152_fix_library_import_defaults"),
        ("crq", "0003_remove_quantitativeriskscenario_new_owner_and_more"),
        ("ebios_rm", "0024_remove_operatingmode_elementary_actions_and_more"),
        ("global_settings", "0003_alter_globalsettings_name"),
        ("iam", "0024_soa_models"),
        ("integrations", "0001_initial"),
        ("metrology", "0004_custommetricsample_evidence_revision_and_more"),
        ("notifications", "0001_initial"),
        ("pmbok", "0003_remove_accreditation_new_author_and_more"),
        ("privacy", "0017_data_split_legal_basis_choices"),
        ("resilience", "0006_alter_businessimpactanalysis_perimeter"),
        ("tprm", "0014_alter_solution_dora_alternative_providers_identified"),
        ("webhooks", "0003_remove_webhookendpoint_new_owner_and_more"),
    ]

    operations = [migrations.RunPython(forward, backward)]
