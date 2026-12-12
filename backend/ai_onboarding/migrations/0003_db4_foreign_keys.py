"""Multi-tenancy Phase 3, design §7 DB-4 (F9): the SICO AI tables' references become real foreign
keys. Added NOT VALID, then validated (existing rows must all resolve; nothing is changed).

ON DELETE (Q-P3-18): Engagement folder, framework and assessment ids RESTRICT (PROTECT): an AI
case and its approval trail are never left dangling. PreAssessmentAutoNotApplicable ids CASCADE:
a marker means nothing without its row, so deleting an audit works as today.
"""

from django.db import migrations

CONSTRAINTS = [
    # (table, constraint, column, target table, on delete)
    ("ai_onboarding_engagement", "ai_eng_folder_fk", "folder_id", "iam_folder", "RESTRICT"),
    ("ai_onboarding_engagement", "ai_eng_framework_fk", "framework_id", "core_framework", "RESTRICT"),
    ("ai_onboarding_engagement", "ai_eng_compliance_assessment_fk", "compliance_assessment_id",
     "core_complianceassessment", "RESTRICT"),
    ("ai_onboarding_engagement", "ai_eng_risk_assessment_fk", "risk_assessment_id",
     "core_riskassessment", "RESTRICT"),
    ("ai_onboarding_preassessmentautonotapplicable", "ai_pre_na_requirement_assessment_fk",
     "requirement_assessment_id", "core_requirementassessment", "CASCADE"),
    ("ai_onboarding_preassessmentautonotapplicable", "ai_pre_na_compliance_assessment_fk",
     "compliance_assessment_id", "core_complianceassessment", "CASCADE"),
]

FORWARD = [
    f'ALTER TABLE "{t}" ADD CONSTRAINT "{c}" FOREIGN KEY ("{col}") REFERENCES "{target}" ("id") '
    f"ON DELETE {rule} NOT VALID;"
    for t, c, col, target, rule in CONSTRAINTS
] + [f'ALTER TABLE "{t}" VALIDATE CONSTRAINT "{c}";' for t, c, *_ in CONSTRAINTS]

BACKWARD = [f'ALTER TABLE "{t}" DROP CONSTRAINT IF EXISTS "{c}";' for t, c, *_ in CONSTRAINTS]


class Migration(migrations.Migration):
    dependencies = [
        ("ai_onboarding", "0002_preassessmentautonotapplicable"),
        ("core", "0152_fix_library_import_defaults"),
        ("iam", "0024_soa_models"),
    ]

    operations = [migrations.RunSQL(sql=FORWARD, reverse_sql=BACKWARD)]
