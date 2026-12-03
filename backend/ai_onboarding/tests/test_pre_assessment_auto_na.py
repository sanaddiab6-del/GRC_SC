"""SICO pre-assessment "auto N/A" (2026-12-03): untouched requirements are saved as Not applicable
(company decision) with a marker. While a row is still auto N/A (marker + Not applicable + in
review) it is not counted as assessed by the audit progress and it is left out of the executive
report's spider chart. After a human review it counts normally. Manual and non-SICO audits: no
change. Real test database, no model call."""
from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from ai_onboarding.tests import test_pre_assessment_commit as base

# Same framework as the commit tests: assessable T-1-1, T-1-2, T-2-3, T-9-9 under section T-1 / top level.
# A SICO run writes T-1-1 Non-compliant, T-1-2 and T-2-3 Not assessed (to be confirmed / potential gap)
# and T-9-9 auto N/A.


def pick(spider, prefix):
    (value,) = [v for k, v in spider.items() if k.startswith(prefix)]
    return value


class _SpiderCaptured(Exception):
    pass


class AutoNotApplicableTests(TestCase):
    setUpTestData = classmethod(base.PreAssessmentCommitTests.setUpTestData.__func__)
    setUp = base.PreAssessmentCommitTests.setUp
    commit = base.PreAssessmentCommitTests.commit
    ra = base.PreAssessmentCommitTests.ra

    def sico_audit(self):
        from core.models import ComplianceAssessment

        reply = self.commit()
        self.assertEqual(reply.status_code, 201, reply.data)
        return ComplianceAssessment.objects.get(id=reply.data["audit"]["id"])

    def manual_audit(self):
        """A person's audit with the very same results, Not applicable included, and no marker."""
        from core.models import ComplianceAssessment, Perimeter
        from iam.models import Folder

        root = Folder.get_root_folder()
        domain = Folder.objects.create(name="Manual org", parent_folder=root, content_type=Folder.ContentType.DOMAIN)
        perimeter = Perimeter.objects.create(name="Manual scope", folder=domain)
        audit = ComplianceAssessment.objects.create(name="Manual org", version="1.0", framework=self.framework,
                                                    folder=domain, perimeter=perimeter, status="in_progress")
        audit.create_requirement_assessments()
        for ref, result in (("T-1-1", "non_compliant"), ("T-1-2", "not_assessed"), ("T-2-3", "not_assessed"),
                            ("T-9-9", "not_applicable")):
            row = self.ra(audit.id, ref)
            row.result, row.status = result, "in_review"
            row.save()
        return audit

    def list_progress(self, audit):
        from core.views import ComplianceAssessmentViewSet

        request = APIRequestFactory().get("/compliance-assessments/")
        force_authenticate(request, user=self.admin)
        data = ComplianceAssessmentViewSet.as_view({"get": "list"})(request).data
        rows = data["results"] if isinstance(data, dict) else data
        return next(r["progress"] for r in rows if r["id"] == str(audit.id))

    def spider(self, audit):
        from core import generators
        from core.helpers import get_sorted_requirement_nodes
        from core.models import RequirementAssessment, RequirementNode

        tree = get_sorted_requirement_nodes(
            RequirementNode.objects.filter(framework=self.framework).all(),
            RequirementAssessment.objects.filter(compliance_assessment=audit).all(),
            self.framework.max_score,
        )
        captured = {}

        def capture(data, **kw):
            captured.update({row["category"]: row["value"] for row in data})
            raise _SpiderCaptured

        with patch.object(generators, "plot_spider_chart", capture), self.assertRaises(_SpiderCaptured):
            generators.gen_audit_context(audit.id, None, tree, "en")
        return captured

    def set(self, audit, ref, **fields):
        row = self.ra(audit.id, ref)
        for name, value in fields.items():
            setattr(row, name, value)
        row.save()

    # ------------------------------------------------------------------ SICO audit

    def test_the_commit_marks_only_untouched_rows(self):
        from ai_onboarding.models import PreAssessmentAutoNotApplicable

        audit = self.sico_audit()
        self.assertEqual(PreAssessmentAutoNotApplicable.pending_ids(audit.id), {str(self.ra(audit.id, "T-9-9").id)})

    def test_auto_na_is_not_assessed_in_progress(self):
        audit = self.sico_audit()
        self.assertEqual(audit.progress, 25)  # only T-1-1 of 4 (auto N/A T-9-9 not counted)
        self.assertEqual(self.list_progress(audit), 25)

    def test_auto_na_is_left_out_of_the_spider_chart(self):
        audit = self.sico_audit()
        spider = self.spider(audit)
        # T-1 section: T-1-1 NC, T-1-2 not assessed -> 0% OK. Top-level T-9-9 alone (auto N/A): no total -> 0.
        self.assertEqual(pick(spider, "T-1 "), 0)
        self.assertEqual(pick(spider, "T-9-9"), 0)

    def test_after_human_review_it_counts_normally(self):
        audit = self.sico_audit()
        self.set(audit, "T-9-9", status="done")  # the reviewer confirmed Not applicable
        self.assertEqual(audit.progress, 50)
        self.assertEqual(self.list_progress(audit), 50)
        self.assertEqual(pick(self.spider(audit), "T-9-9"), 100)

    def test_a_changed_result_counts_normally_even_in_review(self):
        audit = self.sico_audit()
        self.set(audit, "T-9-9", result="compliant")
        self.assertEqual(audit.progress, 50)
        self.assertEqual(self.list_progress(audit), 50)

    # ------------------------------------------------------------------ manual / non-SICO: no change

    def test_manual_audit_not_applicable_in_review_counts_as_before(self):
        audit = self.manual_audit()
        self.assertEqual(audit.progress, 50)  # T-1-1 and T-9-9 assessed, as the platform always counted
        self.assertEqual(self.list_progress(audit), 50)
        spider = self.spider(audit)
        self.assertEqual(pick(spider, "T-9-9"), 100)  # N/A counted OK as before
        self.assertEqual(pick(spider, "T-1 "), 0)

    def test_a_sico_marker_never_affects_another_audit(self):
        sico = self.sico_audit()
        manual = self.manual_audit()
        self.assertEqual(sico.progress, 25)
        self.assertEqual(manual.progress, 50)
        self.assertEqual(self.list_progress(manual), 50)
