"""Multi-tenancy Phase 3, findings of the URL sweep (Q-P3-19): F15 provider choice lists, F17
composer data over any risk assessment id, and inspect_requirement on a node the caller cannot
view. F16 (stakeholder chart data) is covered by the sweep (test_isolation_api.py)."""

from __future__ import annotations

import pytest

from core.models import Framework, Perimeter, ReferenceControl, RequirementNode, RiskAssessment, RiskMatrix, Threat
from metrology.models import MetricDefinition
from test_fixtures import RISK_MATRIX_JSON_DEFINITION

from .helpers import make_folder, token_client
from .test_findings_f12_f14 import _domain_user

pytestmark = pytest.mark.django_db


@pytest.fixture
def legacy():
    a, b = make_folder("Domain A"), make_folder("Domain B")
    return dict(a=a, b=b, user_a=_domain_user(a))


@pytest.mark.parametrize("url,model,extra", [
    ("/api/threats/provider/", Threat, {}),
    ("/api/reference-controls/provider/", ReferenceControl, {}),
    ("/api/frameworks/provider/", Framework, {}),
    ("/api/risk-matrices/provider/", RiskMatrix, {"json_definition": RISK_MATRIX_JSON_DEFINITION}),
    ("/api/metrology/metric-definitions/provider/", MetricDefinition, {}),
])
def test_f15_provider_choices_only_from_viewable_records(legacy, url, model, extra):
    model.objects.create(name="mine", provider="Provider A", folder=legacy["a"], **extra)
    model.objects.create(name="other", provider="Provider B", folder=legacy["b"], **extra)
    answer = token_client(legacy["user_a"]).get(url).json()
    assert "Provider A" in answer and "Provider B" not in answer


def test_f17_composer_data_only_for_viewable_risk_assessments(legacy):
    def assessment(folder):
        matrix = RiskMatrix.objects.create(name=f"M {folder.name}", folder=folder,
                                           json_definition=RISK_MATRIX_JSON_DEFINITION)
        return RiskAssessment.objects.create(name=f"RA {folder.name}", folder=folder, risk_matrix=matrix,
                                             perimeter=Perimeter.objects.create(name=f"P {folder.name}", folder=folder))

    mine, other = assessment(legacy["a"]), assessment(legacy["b"])
    client = token_client(legacy["user_a"])
    assert client.get("/api/composer_data/", {"risk_assessment": str(mine.id)}).status_code == 200
    for ids in (str(other.id), f"{mine.id},{other.id}"):
        response = client.get("/api/composer_data/", {"risk_assessment": ids})
        assert response.status_code == 404 and f"RA {legacy['b'].name}" not in response.content.decode()


def test_inspect_requirement_not_found_for_a_node_the_caller_cannot_view(legacy):
    def node(folder):
        framework = Framework.objects.create(name=f"F {folder.name}", folder=folder)
        return RequirementNode.objects.create(name=f"N {folder.name}", framework=framework, folder=folder,
                                              assessable=True)

    mine, other = node(legacy["a"]), node(legacy["b"])
    client = token_client(legacy["user_a"])
    assert client.get(f"/api/requirement-nodes/{mine.id}/inspect_requirement/").status_code == 200
    assert client.get(f"/api/requirement-nodes/{other.id}/inspect_requirement/").status_code == 404
