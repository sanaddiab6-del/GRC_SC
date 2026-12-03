"""SICO pre-assessment marker table only; no legacy CISO Assistant table is modified."""
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('ai_onboarding', '0001_initial')]
    operations = [
        migrations.CreateModel(
            name='PreAssessmentAutoNotApplicable',
            fields=[
                ('requirement_assessment_id', models.UUIDField(primary_key=True, serialize=False)),
                ('compliance_assessment_id', models.UUIDField(db_index=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={'ordering': ['created_at']},
        ),
    ]
