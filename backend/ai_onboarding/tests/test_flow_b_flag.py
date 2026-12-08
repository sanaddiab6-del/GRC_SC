"""Rule R6: Flow B (the objective-only "Build a GRC case" section) is behind SICO_FLOW_B_ENABLED. Off, every
workforce/assistant/ and case-drafts route answers 403 before its view runs. Test DB only."""
import uuid

from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient


class FlowBFlagTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from iam.models import User, UserGroup

        cls.admin = User.objects.create_superuser(f"flowb-{uuid.uuid4().hex[:8]}@example.test", is_published=True)
        group = UserGroup.objects.filter(name="BI-UG-ADM").first()
        if group is not None:
            group.user_set.add(cls.admin)

    def test_flow_b_endpoints_are_refused_unless_the_flag_is_on(self):
        client = APIClient()
        client.force_authenticate(user=self.admin)
        names = ("sico-ai-quality-draft-one", "sico-ai-pre-assessment-extract", "sico-ai-case-plan-assets",
                 "sico-case-drafts-save-scope", "sico-ai-framework-choices", "sico-ai-coordinator-plan")
        from django.urls import NoReverseMatch

        urls = []
        for name in names:
            try:
                urls.append(reverse(name))
            except NoReverseMatch:
                pass
        self.assertGreaterEqual(len(urls), 5)
        with override_settings(SICO_FLOW_B_ENABLED=False):
            for url in urls:
                response = client.post(url, {}, format="json")
                self.assertEqual(response.status_code, 403, url)
                self.assertTrue(response.json().get("flow_b_disabled"), url)
        with override_settings(SICO_FLOW_B_ENABLED=True):
            for url in urls:
                response = client.post(url, {}, format="json")
                self.assertFalse(response.status_code == 403 and "flow_b_disabled" in response.content.decode(), url)
        # The handbook endpoints are not behind the flag.
        with override_settings(SICO_FLOW_B_ENABLED=False):
            self.assertEqual(client.post(reverse("sico-handbook-case"), {"action": "get"}, format="json").status_code,
                             200)

    def test_the_old_pages_endpoints_are_refused_unless_their_flag_is_on(self):
        client = APIClient()
        client.force_authenticate(user=self.admin)
        names = ("ai-case-intake", "ai-case-setup", "ai-risk-full-context", "sico-ai-workforce-discover",
                 "sico-ai-workforce-new-case-plan", "sico-engagements", "sico-engagement-resume")
        urls = [reverse(name) for name in names]
        self.assertTrue(urls[0].endswith("/onboarding/case-intake/"))
        with override_settings(SICO_LEGACY_PAGES_ENABLED=False):
            for url in urls:
                response = client.post(url, {}, format="json")
                self.assertEqual(response.status_code, 403, url)
                self.assertTrue(response.json().get("legacy_disabled"), url)
            # The handbook flow is not behind this flag.
            for name in ("sico-handbook-case", "sico-scope-sources", "sico-understand", "sico-discover"):
                body = client.post(reverse(name), {"action": "get"}, format="json").content.decode()
                self.assertNotIn("legacy_disabled", body, name)
        with override_settings(SICO_LEGACY_PAGES_ENABLED=True):
            for url in urls:
                response = client.post(url, {}, format="json")
                self.assertNotIn("legacy_disabled", response.content.decode(), url)

    def test_the_native_pages_ai_panels_still_work_with_the_old_pages_flag_off(self):
        """The AI assist panels on the platform's own pages (list pages, risk scenario, audit page) act on a record
        the user already sees with their own permissions: normal platform use, not an assessment. With the flag off
        their endpoints still reach their view (here: its own input validation), never the 403 of the old pages."""
        client = APIClient()
        client.force_authenticate(user=self.admin)
        panels = ("asset", "applied-control", "evidence-finding", "remediation-action", "framework-control-mapping",
                  "risk-scenario", "control-effectiveness", "audit-readiness", "audit-report", "final-review")
        names = [f"ai-{panel}-{kind}" for panel in panels for kind in ("suggestion", "commit")]
        with override_settings(SICO_LEGACY_PAGES_ENABLED=False):
            for name in names:
                response = client.post(reverse(name), {}, format="json")
                self.assertNotIn("legacy_disabled", response.content.decode(), name)
                # The view itself answered: its own input validation (400) or its own advisory draft (200).
                self.assertIn(response.status_code, (200, 400), name)
            # One panel answered in full with the flag off: an advisory draft from the view, not a refusal.
            response = client.post(reverse("ai-audit-readiness-suggestion"), {}, format="json")
            self.assertEqual(response.status_code, 200)
            self.assertIn("provider_mode", response.json())
            # The relationship preview has no caller on the old pages: not behind the flag either.
            response = client.post(reverse("ai-risk-relationship-preview"), {}, format="json")
            self.assertNotIn("legacy_disabled", response.content.decode())
