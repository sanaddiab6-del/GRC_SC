"""SICO AI case plan endpoint with a fake model provider.

One model call per request, the full objective sent to the model, code decides the counts,
nothing written, and it works whether or not the Pre-Assessment is switched on.
"""
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from pathlib import Path

import yaml
from rest_framework.test import APIRequestFactory, force_authenticate

from ai_onboarding.pre_assessment_topics import build_candidates

from ai_onboarding import case_plan_views as views
from ai_onboarding import pre_assessment_views
from ai_onboarding.llm_errors import AiProviderExecutionError
from ai_onboarding.tests.test_case_plan_service import ZAYTOUNA, ZAYTOUNA_MODEL

USER = SimpleNamespace(pk="u1", is_active=True, is_authenticated=True)
FRAMEWORK = SimpleNamespace(id="22222222-2222-2222-2222-222222222222",
                            name="International standard ISO/IEC 27001:2022")
LIBRARIES = Path(__file__).resolve().parents[2] / "library" / "libraries"
ISO_CANDIDATES = build_candidates(yaml.safe_load(
    (LIBRARIES / "iso27001-2022.yaml").read_text(encoding="utf-8"))["objects"]["framework"]["requirement_nodes"])
CONFIG = SimpleNamespace(model="qwen3:4b-instruct", timeout_seconds=600, max_output_tokens=2000)


class FakeProvider:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def generate_structured(self, **kwargs):
        self.calls.append(kwargs)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def _post(data, user=USER):
    request = APIRequestFactory().post("/case-plan/assets/", data, format="json")
    force_authenticate(request, user=user)
    return views.CasePlanAssetsView.as_view()(request)


class CasePlanEndpointTests(unittest.TestCase):
    def setUp(self):
        for p in (patch.object(views, "readable_framework", lambda user, fid: FRAMEWORK),
                  patch.object(views, "load_authorized_candidates", lambda user, fw: ISO_CANDIDATES)):
            p.start()
            self.addCleanup(p.stop)

    def use_provider(self, provider):
        p = patch.object(views, "provider_selection", lambda: SimpleNamespace(provider=provider, config=CONFIG))
        p.start()
        self.addCleanup(p.stop)
        return provider

    def body(self, objective=ZAYTOUNA):
        return {"framework_id": FRAMEWORK.id, "organization_name": "Zaytouna Medical Labs", "objective": objective}

    def test_one_model_call_and_code_counts(self):
        provider = self.use_provider(FakeProvider({"assets": ZAYTOUNA_MODEL}))
        reply = _post(self.body())
        self.assertEqual(reply.status_code, 200, reply.data)
        self.assertEqual(len(provider.calls), 1)
        self.assertEqual(reply.data["business_records_written"], False)
        self.assertEqual(len(reply.data["assets"]), 6)
        self.assertEqual(reply.data["activity_counts"]["4"], 6)
        self.assertEqual(reply.data["activity_counts"]["11"], 4)
        self.assertEqual(reply.data["total_drafts"], 38)  # budget (a): chain 4, policies/tests/residual 1
        self.assertEqual(len(reply.data["stated_deficiencies"]), 4)
        self.assertEqual(reply.data["model"], "qwen3:4b-instruct")

    def test_reviews_and_finding_criteria_come_from_the_search_not_the_order(self):
        # Was: 4.1, 4.2, 4.3 in turn whatever the weakness (Masar, 2026-11-29).
        self.use_provider(FakeProvider({"assets": ZAYTOUNA_MODEL}))
        slots = _post(self.body()).data["slots"]
        reviews = {s["quote"]: s["requirement_reference"] for s in slots if s["activity"] == 10}
        self.assertEqual(reviews["We do not have a written information security policy."], "A.5.1")
        self.assertEqual(reviews["We have never done a risk assessment."], "6.1.2")
        self.assertFalse({"4.1", "4.2", "4.3"} & set(reviews.values()))
        for finding in (s for s in slots if s["activity"] == 11):
            if finding["quote"] in reviews:
                self.assertEqual(finding["requirement_reference"], reviews[finding["quote"]])

    def test_full_objective_reaches_the_model(self):
        long_objective = ZAYTOUNA + " " + ("We also run a small reception desk with a shared printer. " * 40)
        long_objective = long_objective[:4000].strip()
        provider = self.use_provider(FakeProvider({"assets": []}))
        reply = _post(self.body(long_objective))
        self.assertEqual(reply.status_code, 200, reply.data)
        sent = provider.calls[0]["user_payload"]["organization_text_UNTRUSTED"]
        self.assertGreater(len(sent), 450)
        self.assertEqual(sent, long_objective)

    def test_model_numbers_are_ignored(self):
        provider = self.use_provider(FakeProvider({"assets": ZAYTOUNA_MODEL[:2], "count": 40,
                                                   "activity_counts": {"4": 12}}))
        reply = _post(self.body())
        self.assertEqual(reply.data["activity_counts"]["4"], 2)
        self.assertEqual(len(provider.calls), 1)

    def test_provider_failure_is_a_clean_refusal(self):
        self.use_provider(FakeProvider(AiProviderExecutionError(
            error_code="ai_provider_request_failed", detail="timed out")))
        reply = _post(self.body())
        self.assertEqual(reply.status_code, 503)
        self.assertEqual(reply.data["failure_reason"], "provider_timeout")
        self.assertEqual(reply.data["business_records_written"], False)

    def test_unreadable_framework_is_refused_before_the_model(self):
        provider = self.use_provider(FakeProvider({"assets": ZAYTOUNA_MODEL}))
        with patch.object(views, "readable_framework", lambda user, fid: None):
            reply = _post(self.body())
        self.assertEqual(reply.status_code, 403)
        self.assertEqual(reply.data["failure_reason"], "framework_unavailable")
        self.assertEqual(provider.calls, [])

    def test_inactive_user_is_refused(self):
        provider = self.use_provider(FakeProvider({"assets": ZAYTOUNA_MODEL}))
        reply = _post(self.body(), user=SimpleNamespace(pk="u2", is_active=False, is_authenticated=True))
        self.assertEqual(reply.status_code, 403)
        self.assertEqual(provider.calls, [])

    def test_works_when_the_pre_assessment_is_switched_off(self):
        self.use_provider(FakeProvider({"assets": ZAYTOUNA_MODEL}))
        with patch.dict(os.environ, {pre_assessment_views.FEATURE_FLAG: "false"}):
            reply = _post(self.body())
        self.assertEqual(reply.status_code, 200, reply.data)

    def test_short_objective_is_rejected(self):
        self.use_provider(FakeProvider())
        reply = _post(self.body("too short"))
        self.assertEqual(reply.status_code, 400)


if __name__ == "__main__":
    unittest.main()
