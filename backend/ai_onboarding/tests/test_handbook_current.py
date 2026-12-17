"""S4 (handbook steps 8-11): understanding the current situation on the server-side case. Nothing is written to
platform records, no finding is created, S4 requests stay out of the step 7 DRL, and results computed from
files are stored under the key of what they were computed from (R2). Test DB only; the model is a fake."""
import io
import shutil
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIRequestFactory, force_authenticate

from ai_onboarding import handbook_current as hcur
from ai_onboarding import handbook_plan as hp
from ai_onboarding.fixtures.dummy_nawras import dataset as ds
from ai_onboarding.handbook_case_views import HandbookCaseView
from ai_onboarding.models import EngagementExecution
from ai_onboarding.tests.handbook_fixtures import approve_scope, grant_mandate
from ai_onboarding.tests.test_discovery import load_iso27001
from ai_onboarding.tests.test_native_capability_check import _Context, grc_state
from ai_onboarding.tests.test_risk_rating import iso_matrix

MEDIA = tempfile.mkdtemp(prefix="handbook-current-media-")


class FakeProvider:
    def __init__(self, output):
        self.output, self.calls = output, []

    def generate_structured(self, **kw):
        self.calls.append(kw)
        return self.output


def selection(output):
    return SimpleNamespace(provider=FakeProvider(output),
                           config=SimpleNamespace(model="fake", timeout_seconds=60, max_output_tokens=2000))


@override_settings(MEDIA_ROOT=MEDIA)
class HandbookCurrentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from iam.models import Folder, User

        cls.c = _Context.build()
        iso_matrix()
        call_command("seed_dummy_nawras", stdout=io.StringIO())
        cls.domain = Folder.objects.get(name=ds.DOMAIN)
        cls.sponsor = User.objects.get(email=ds.SPONSOR[3])
        cls.framework = load_iso27001()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    # -- helpers --------------------------------------------------------------------------------

    def call(self, user=None, **data):
        request = APIRequestFactory().post("/", data, format="json")
        force_authenticate(request, user=user or self.c.admin)
        return HandbookCaseView.as_view()(request)

    def scoped(self):
        case, _flow = grant_mandate(self.c.admin, self.domain, self.framework, self.sponsor)
        approve_scope(self.c.admin, case, self.sponsor)
        return case

    def with_raci(self):
        case = self.scoped()
        draft = self.call(action="raci_draft", case_id=str(case.pk)).data["result"]
        res = self.call(action="confirm_raci", case_id=str(case.pk),
                        data={"stakeholders": draft["stakeholders"], "activities": draft["activities"]})
        self.assertEqual(res.status_code, 200, res.data)
        return case

    def evidence(self, file_name):
        from core.models import Evidence

        name = next(f[1] for f in ds.FILES if f[0] == file_name)
        return Evidence.objects.get(name=name, folder=self.domain)

    def lead(self, case):
        case.refresh_from_db()
        return hp._lead_key(case.plan["handbook"])

    # -- step 8 ---------------------------------------------------------------------------------

    def test_steps_8_to_11_need_the_approved_scope_and_the_raci(self):
        case, _flow = grant_mandate(self.c.admin, self.domain, self.framework, self.sponsor)
        res = self.call(action="governance_draft", case_id=str(case.pk), data={})
        self.assertEqual((res.status_code, res.data["code"]), (409, "scope_required"))
        approve_scope(self.c.admin, case, self.sponsor)
        res = self.call(action="governance_draft", case_id=str(case.pk), data={})
        self.assertEqual((res.status_code, res.data["code"]), (409, "raci_required"))

    def test_with_no_supplied_governance_document_step8_is_requests_only_and_calls_no_model(self):
        case = self.with_raci()
        before = grc_state()
        with patch("ai_onboarding.pre_assessment_views.provider_selection", side_effect=AssertionError("no model")):
            res = self.call(action="governance_draft", case_id=str(case.pk), data={"evidence_ids": []})
        self.assertEqual(res.status_code, 200, res.data)
        draft = res.data["draft"]
        self.assertEqual([a["item"] for a in draft["areas"]], [a[1] for a in hcur.GOVERNANCE_AREAS])
        self.assertEqual({a["state"] for a in draft["areas"]}, {"requested"})
        lead = self.lead(case)
        for n, area in enumerate(draft["areas"], start=1):
            self.assertEqual(area["request"]["key"], f"G{n}")
            self.assertEqual((area["request"]["step"], area["request"]["owner"]), (8, lead))
            self.assertTrue(area["request"]["owner_note"].startswith(hp.OWNER_TBD))
        self.assertIsNone(draft["result_key"])
        res = self.call(action="confirm_governance", case_id=str(case.pk),
                        data={"observations": [], "unknowns": ["Whether a security committee exists."],
                              "preliminary_gaps": []})
        self.assertEqual(res.status_code, 200, res.data)
        saved = res.data["result"]
        self.assertEqual((saved["version"], saved["findings"], len(saved["requests"])), (1, [], 6))
        self.assertEqual(saved["unknowns"], ["Whether a security committee exists."])
        self.assertEqual(len(res.data["case"]["s4_requests"]), 6)
        self.assertEqual(EngagementExecution.objects.filter(engagement=case, stage=hcur.GOV_STAGE).count(), 1)
        self.assertEqual(grc_state(), before)  # nothing written to platform records
        case.refresh_from_db()
        self.assertNotIn("project_plan", case.plan["handbook"])  # S4 requests are not DRL items

    def unit_with(self, evidence, words):
        units, _files = hcur._read_units([evidence])
        unit = next(u for u in units if words in u["text"])
        return unit, units

    def test_the_ai_summarizes_only_the_supplied_document_and_every_quote_is_checked(self):
        case = self.with_raci()
        policy = self.evidence("information_security_policy.pdf")
        unit, _units = self.unit_with(policy, "owns this policy")
        output = {"statements": [
            {"area": "roles", "text": "The policy names the Head of IT as its owner.", "unit": unit["id"],
             "quote": "owns this policy"},
            {"area": "committee", "text": "The policy sets up a security committee.", "unit": unit["id"],
             "quote": "a security committee meets monthly"},
            {"area": "roles", "text": "Roles are effective across the company.", "unit": unit["id"],
             "quote": "owns this policy"},
            {"area": "strategy", "text": "The policy describes a strategy for the company.", "unit": "U9999",
             "quote": "strategy"}]}
        sel = selection(output)
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=sel):
            res = self.call(action="governance_draft", case_id=str(case.pk), data={"evidence_ids": [str(policy.pk)]})
        self.assertEqual(res.status_code, 200, res.data)
        draft = res.data["draft"]
        self.assertEqual(len(sel.provider.calls), 1)
        payload_files = {u["file"] for u in sel.provider.calls[0]["user_payload"]["units"]}
        self.assertEqual(payload_files, {unit["file_name"]})  # only the chosen document goes to the model
        roles = next(a for a in draft["areas"] if a["key"] == "roles")
        self.assertEqual(roles["state"], "summarized")
        self.assertIsNone(roles["request"])
        self.assertEqual([s["text"] for s in roles["statements"]], ["The policy names the Head of IT as its owner."])
        self.assertEqual(roles["statements"][0]["source"]["locator"], unit["locator"])
        self.assertEqual(sorted(r["reason"] for r in draft["removed"]),
                         ["claims_operation_or_compliance", "quote_not_in_source", "unit_not_supplied"])
        self.assertEqual(next(a for a in draft["areas"] if a["key"] == "committee")["state"], "requested")
        self.assertTrue(draft["result_key"].startswith("hb08:"))
        case.refresh_from_db()
        stored = case.plan["handbook"]["results"][draft["result_key"]]
        self.assertEqual(stored["step"], "hb08")
        self.assertEqual(stored["inputs"]["files"][0][1], draft["files"][0]["sha256"])
        # R2: the same file gives the same key; the stored result is reused, the model is not called again.
        again = selection({"statements": []})
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=again):
            res = self.call(action="governance_draft", case_id=str(case.pk), data={"evidence_ids": [str(policy.pk)]})
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(again.provider.calls, [])
        self.assertTrue(res.data["draft"]["reused"])
        self.assertEqual(res.data["draft"]["result_key"], draft["result_key"])
        # The person drops a statement when confirming.
        res = self.call(action="confirm_governance", case_id=str(case.pk),
                        data={"drop": ["roles:0"], "observations": ["The policy names an owner."]})
        self.assertEqual(res.status_code, 200, res.data)
        roles = next(a for a in res.data["result"]["areas"] if a["key"] == "roles")
        self.assertEqual(roles["statements"], [])

    def test_a_document_of_another_organization_cannot_be_chosen(self):
        case = self.with_raci()
        res = self.call(action="governance_draft", case_id=str(case.pk),
                        data={"evidence_ids": ["00000000-0000-0000-0000-000000000000"]})
        self.assertEqual((res.status_code, res.data["code"]), (400, "evidence_ids"))
