"""S5 (handbook steps 12-15): risk methodology and risk identification on the server-side case. Nothing is
written to platform risk records (Threat, Vulnerability, RiskScenario, RiskAssessment); the only platform record
is the methodology's native ValidationFlow (step 12, decision Q1). Test DB only; the model is a fake."""
import io
import shutil
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIRequestFactory, force_authenticate

from ai_onboarding import handbook_risk as hr
from ai_onboarding.fixtures.dummy_nawras import dataset as ds
from ai_onboarding.handbook_case_views import HandbookCaseView
from ai_onboarding.models import EngagementExecution
from ai_onboarding.tests.handbook_fixtures import approve_scope, grant_mandate
from ai_onboarding.tests.test_discovery import load_iso27001
from ai_onboarding.tests.test_native_capability_check import _Context, grc_state
from ai_onboarding.tests.test_risk_rating import iso_matrix

MEDIA = tempfile.mkdtemp(prefix="handbook-risk-media-")


class FakeProvider:
    def __init__(self, outputs):
        self.outputs, self.calls = list(outputs), []

    def generate_structured(self, **kw):
        self.calls.append(kw)
        return self.outputs.pop(0) if len(self.outputs) > 1 else self.outputs[0]


def selection(*outputs):
    return SimpleNamespace(provider=FakeProvider(outputs),
                           config=SimpleNamespace(model="fake", timeout_seconds=60, max_output_tokens=2000))


def risk_records():
    from core.models import RiskAssessment, RiskScenario, Threat, Vulnerability

    return {m.__name__: sorted(map(str, m.objects.values_list("pk", flat=True)))
            for m in (RiskAssessment, RiskScenario, Threat, Vulnerability)}


@override_settings(MEDIA_ROOT=MEDIA)
class HandbookRiskBase(TestCase):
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

    def call(self, user=None, **data):
        request = APIRequestFactory().post("/", data, format="json")
        force_authenticate(request, user=user or self.c.admin)
        return HandbookCaseView.as_view()(request)

    def ok(self, user=None, **data):
        res = self.call(user, **data)
        self.assertEqual(res.status_code, 200, res.data)
        return res.data

    def with_raci(self):
        case, _flow = grant_mandate(self.c.admin, self.domain, self.framework, self.sponsor)
        approve_scope(self.c.admin, case, self.sponsor)
        draft = self.ok(action="raci_draft", case_id=str(case.pk))["result"]
        self.ok(action="confirm_raci", case_id=str(case.pk),
                data={"stakeholders": draft["stakeholders"], "activities": draft["activities"]})
        return case

    def methodology_fields(self, case):
        draft = self.ok(action="methodology_draft", case_id=str(case.pk))["result"]
        fields = dict(draft["fields"])
        fields["review_frequency"] = "Every year and after a major change"
        fields["levels"] = [{"level": row["level"], "appetite": f"Appetite written by the lead for {row['level']}",
                             "authority": "Executive sponsor"} for row in fields["levels"]]
        return draft, fields


class HandbookMethodologyTests(HandbookRiskBase):
    def test_step_12_needs_the_approved_scope_and_the_raci(self):
        case, _flow = grant_mandate(self.c.admin, self.domain, self.framework, self.sponsor)
        approve_scope(self.c.admin, case, self.sponsor)
        res = self.call(action="methodology_draft", case_id=str(case.pk))
        self.assertEqual((res.status_code, res.data["code"]), (409, "raci_required"))

    def test_the_proposal_shows_the_loaded_matrix_and_leaves_appetite_and_authority_empty(self):
        case = self.with_raci()
        before = grc_state()
        with patch("ai_onboarding.pre_assessment_views.provider_selection", side_effect=AssertionError("no model")):
            draft = self.ok(action="methodology_draft", case_id=str(case.pk))["result"]
        m = draft["matrix"]
        self.assertEqual(m["urn"], "urn:intuitem:risk:matrix:5x5-iso27005")
        self.assertEqual((len(m["likelihood"]), len(m["impact"]), len(m["levels"])), (5, 5, 5))
        self.assertEqual([lv["label"] for lv in m["levels"]][0], "1 - very low")
        self.assertEqual({(r["appetite"], r["authority"]) for r in draft["fields"]["levels"]}, {("", "")})
        self.assertEqual(draft["fields"]["review_frequency"], "")
        self.assertEqual((draft["fields"]["period_from"], draft["fields"]["period_to"]), ("2025-12-01", "2026-11-30"))
        self.assertEqual(draft["fields"]["treatment_options"], ["mitigate", "transfer", "avoid", "accept"])
        self.assertEqual([r["name"] for r in draft["registers"]], ["Risk register 2026 (DUMMY)"])
        self.assertEqual(draft["registers"][0]["matrix_urn"], m["urn"])
        self.assertTrue(draft["reuse_note"].startswith("1 existing register"))
        self.assertEqual(draft["sponsor"]["user_id"], str(self.sponsor.pk))
        self.assertEqual(grc_state(), before)

    def test_the_lead_must_write_every_level_and_the_sponsor_of_the_raci_approves(self):
        case = self.with_raci()
        records = risk_records()
        _draft, fields = self.methodology_fields(case)
        thin = {**fields, "levels": [{**fields["levels"][0], "appetite": ""}, *fields["levels"][1:]]}
        res = self.call(action="submit_methodology", case_id=str(case.pk), data={"fields": thin})
        self.assertEqual((res.status_code, res.data["code"]), (400, "text"))
        res = self.call(action="submit_methodology", case_id=str(case.pk),
                        data={"fields": {**fields, "period_to": "2026-12-31"}})
        self.assertEqual((res.status_code, res.data["code"]), (400, "period"))
        res = self.call(action="submit_methodology", case_id=str(case.pk),
                        data={"fields": {**fields, "treatment_options": ["ignore"]}})
        self.assertEqual((res.status_code, res.data["code"]), (400, "treatment_options"))
        view = self.ok(action="submit_methodology", case_id=str(case.pk), data={"fields": fields})["case"]
        self.assertEqual((view["methodology"]["status"], view["methodology_in_force"]), ("submitted", False))
        self.assertEqual(view["methodology"]["approver_id"], str(self.sponsor.pk))
        text = view["methodology"]["request_notes"]
        for line in ("Risk matrix: ", "Assessment period: 2025-12-01 to 2026-11-30", "Review frequency: Every year",
                     "- 4 - high: appetite: Appetite written by the lead for 4 - high; acceptance authority: "
                     "Executive sponsor", hr.OBLIGATIONS_LINE):
            self.assertIn(line, text)
        res = self.call(action="submit_methodology", case_id=str(case.pk), data={"fields": fields})
        self.assertEqual((res.status_code, res.data["code"]), (409, "methodology_open"))
        # The requester cannot accept; the RACI sponsor can.
        flow_id = view["methodology"]["flow_id"]
        res = self.call(action="decide", flow_id=flow_id, decision="accept")
        self.assertEqual(res.status_code, 403)
        approvals = self.ok(self.sponsor, action="get")["approvals"]
        self.assertIn(("methodology", flow_id), [(a["kind"], a["flow_id"]) for a in approvals])
        decided = self.ok(self.sponsor, action="decide", flow_id=flow_id, decision="accept")
        self.assertEqual((decided["mandate"]["kind"], decided["mandate"]["status"]), ("methodology", "accepted"))
        view = self.ok(action="get", case_id=str(case.pk))["case"]
        self.assertTrue(view["methodology_in_force"], view["methodology_reason"])
        execution = EngagementExecution.objects.get(engagement=case, stage=hr.METHOD_STAGE)
        self.assertEqual((execution.status, execution.approved_by_id), ("committed", str(self.sponsor.pk)))
        self.assertEqual(risk_records(), records)  # no platform risk record written

    def test_a_new_raci_or_a_revocation_takes_the_methodology_out_of_force(self):
        case = self.with_raci()
        _draft, fields = self.methodology_fields(case)
        flow_id = self.ok(action="submit_methodology", case_id=str(case.pk),
                          data={"fields": fields})["case"]["methodology"]["flow_id"]
        self.ok(self.sponsor, action="decide", flow_id=flow_id, decision="accept")
        case.refresh_from_db()
        raci = case.plan["handbook"]["raci"]
        activities = [*raci["activities"], {**raci["activities"][0], "activity": "Risk methodology review"}]
        self.ok(action="confirm_raci", case_id=str(case.pk),
                data={"stakeholders": raci["stakeholders"], "activities": activities})
        view = self.ok(action="get", case_id=str(case.pk))["case"]
        self.assertFalse(view["methodology_in_force"])
        self.assertIn("The RACI changed", view["methodology_reason"])
        res = self.call(self.sponsor, action="decide", flow_id=flow_id, decision="revoke", notes="Out of date.")
        self.assertEqual(res.status_code, 200, res.data)
        # A new request after a revocation keeps the old one as history.
        view = self.ok(action="submit_methodology", case_id=str(case.pk), data={"fields": fields})["case"]
        self.assertEqual((view["methodology"]["status"], view["previous_methodologies"]), ("submitted", 1))
