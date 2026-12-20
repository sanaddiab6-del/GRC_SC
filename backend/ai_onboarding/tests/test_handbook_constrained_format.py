"""The full JSON schema goes to Ollama's `format` only when the caller opts in (constrain_output), and only the
handbook steps 13-15 opt in. Every other caller of the shared provider keeps exactly its earlier `format`."""
import json
import pathlib
import re
import unittest
from unittest.mock import patch

from ai_onboarding.llm_provider import LocalAiProvider, _ollama_output_format

HANDBOOK_RISK = {"sico_handbook_threats_v1", "sico_handbook_weakness_hypotheses_v1", "sico_handbook_scenarios_v1"}
# The schema names that were already constrained before the opt-in existed (unchanged).
ALREADY_CONSTRAINED = {"sico_capability_selection_v1", "sico_capability_batch_v1", "sico_ai_workflow_plan_v1",
                       "sico_ai_agent_decision_v1", "sico_library_anchored_framework_review_v1",
                       "sico_quality_draft_one_v2", "sico_discover_plan_v1", "sico_discover_impact_v1"}
APP = pathlib.Path(__file__).resolve().parent.parent
SCHEMA = {"type": "object", "required": ["x"], "properties": {"x": {"type": "string", "maxLength": 5}}}


def schema_names_in_code() -> set[str]:
    names = set()
    for path in APP.glob("*.py"):
        names |= set(re.findall(r"['\"]((?:sico_|[a-z_]+_suggestion)[a-z0-9_]*)['\"]", path.read_text("utf-8")))
    return names


class _Response:
    def __init__(self, body):
        self.body = body

    def read(self):
        return json.dumps(self.body).encode()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def sent_format(**extra):
    provider = LocalAiProvider(base_url="http://127.0.0.1:11434", base_url_safe=True, base_url_warning=None)
    bodies = []

    def urlopen(request, timeout):
        bodies.append(json.loads(request.data.decode()))
        return _Response({"response": '{"x": "ok"}', "done": True})

    with patch("urllib.request.urlopen", urlopen):
        provider.generate_structured(capability="org_understanding", model="m", system_prompt="s",
                                     user_payload={"a": 1}, json_schema=SCHEMA, timeout_seconds=5,
                                     max_output_tokens=50, temperature=0.0, **extra)
    return bodies[0]["format"]


class ConstrainedFormatTests(unittest.TestCase):

    def test_every_other_schema_name_keeps_its_format_when_the_caller_does_not_opt_in(self):
        names = schema_names_in_code()
        self.assertTrue(HANDBOOK_RISK <= names and len(names) > 20, names)
        for name in sorted(names):
            expected = SCHEMA if name in ALREADY_CONSTRAINED else "json"
            with self.subTest(name=name):
                self.assertEqual(_ollama_output_format(name, SCHEMA), expected)

    def test_the_provider_sends_the_schema_only_with_the_opt_in(self):
        self.assertEqual(sent_format(schema_name="sico_ai_pre_assessment_v1"), "json")
        self.assertEqual(sent_format(schema_name="sico_handbook_scenarios_v1"), "json")
        self.assertEqual(sent_format(schema_name="sico_discover_plan_v1"), SCHEMA)
        self.assertEqual(sent_format(schema_name="sico_handbook_scenarios_v1", constrain_output=True), SCHEMA)

    def test_only_the_handbook_steps_13_to_15_opt_in(self):
        users = sorted(p.name for p in APP.glob("*.py") if "constrain_output=True" in p.read_text("utf-8"))
        self.assertEqual(users, ["handbook_risk.py"])
        text = (APP / "handbook_risk.py").read_text("utf-8")
        self.assertEqual(set(re.findall(r'schema_name="([a-z0-9_]+)"', text)), HANDBOOK_RISK)


if __name__ == "__main__":
    unittest.main(verbosity=2)
