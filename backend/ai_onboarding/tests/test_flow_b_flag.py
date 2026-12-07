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
