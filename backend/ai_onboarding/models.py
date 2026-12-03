"""Independent SICO engagement ledger; does NOT alter legacy CISO Assistant tables.

IDs to GRC records are intentional UUID references, not database foreign keys:
this new migration has no dependency on the historical core/iam migration graph.
References must ALWAYS be resolved with exact folder + RBAC checks at use time.
"""
from __future__ import annotations

import uuid
from django.db import models


class Engagement(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        IN_PROGRESS = 'in_progress', 'In progress'
        NEEDS_REVIEW = 'needs_review', 'Needs human review'
        ON_HOLD = 'on_hold', 'On hold'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    folder_id = models.UUIDField(db_index=True)
    created_by_id = models.CharField(max_length=128, db_index=True)
    title = models.CharField(max_length=200)
    objective = models.TextField(max_length=4000)
    framework_id = models.UUIDField(null=True, blank=True)
    compliance_assessment_id = models.UUIDField(null=True, blank=True)
    risk_assessment_id = models.UUIDField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    plan = models.JSONField(default=dict)  # advisory workflow; never a compliance verdict
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']


class EngagementExecution(models.Model):
    class Status(models.TextChoices):
        PREPARED = 'prepared', 'Dry-run prepared'
        COMMITTED = 'committed', 'Approved operation committed'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    engagement = models.ForeignKey(Engagement, on_delete=models.PROTECT, related_name='executions')
    stage = models.CharField(max_length=80)
    batch_key = models.CharField(max_length=80, default='default')
    status = models.CharField(max_length=20, choices=Status.choices)
    prepared_digest = models.CharField(max_length=64, blank=True)
    prepared_result = models.JSONField(default=dict)
    committed_digest = models.CharField(max_length=64, blank=True)
    committed_result = models.JSONField(default=dict)
    approved_by_id = models.CharField(max_length=128, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['engagement', 'stage', 'batch_key'],
                name='sico_eng_exec_unique_stage_batch',
            ),
        ]
        ordering = ['created_at']


class PreAssessmentAutoNotApplicable(models.Model):
    """Marks a requirement assessment that a SICO pre-assessment set to Not applicable because
    the case objective did not cover it (company decision, 2026-12-02).

    Only a marker: the result lives in the CISO Assistant row. The row is "auto N/A" while the
    marker exists AND the row is still Not applicable AND still in review; once a human changes
    the status or the result, it counts normally. Audits without markers (manual, non-SICO) are
    never affected. Progress and the report's spider chart do not count auto N/A rows.
    """

    requirement_assessment_id = models.UUIDField(primary_key=True)
    compliance_assessment_id = models.UUIDField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    @classmethod
    def pending_q(cls, prefix: str = '') -> models.Q:
        """Rows still auto N/A; prefix is the lookup path to the requirement assessment
        (e.g. 'requirement_assessments__' from a ComplianceAssessment)."""
        return models.Q(**{
            f'{prefix}id__in': cls.objects.values('requirement_assessment_id'),
            f'{prefix}result': 'not_applicable',
            f'{prefix}status': 'in_review',
        })

    @classmethod
    def pending_ids(cls, compliance_assessment_id) -> set[str]:
        from core.models import RequirementAssessment

        return {str(pk) for pk in RequirementAssessment.objects.filter(
            cls.pending_q(), compliance_assessment_id=compliance_assessment_id,
        ).values_list('id', flat=True)}
