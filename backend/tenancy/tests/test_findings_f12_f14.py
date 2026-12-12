"""Multi-tenancy Phase 3, findings beyond §8 (Q-P3-15): F12 perimeter names, F13 cached
object- or user-dependent answers, F14 builtin metric samples of any object."""

from __future__ import annotations

from datetime import date

import pytest
from django.contrib.contenttypes.models import ContentType

from core.models import Perimeter, RiskMatrix
from core.utils import RoleCodename as RC
from iam.models import RoleAssignment, UserGroup
from metrology.models import BuiltinMetricSample
from tenancy import services
from tenancy.models import TenantEntity
from test_fixtures import RISK_MATRIX_JSON_DEFINITION

from .helpers import make_folder, make_platform_admin, make_user, role, token_client

pytestmark = pytest.mark.django_db


def _domain_user(folder, codename=RC.DOMAIN_MANAGER):
    user = make_user("legacy")
    group = UserGroup.objects.create(name=f"g-{user.pk}", folder=folder)
    ra = RoleAssignment.objects.create(user_group=group, role=role(codename), folder=folder, is_recursive=True)
    ra.perimeter_folders.add(folder)
    group.user_set.add(user)
    return user


@pytest.fixture
def legacy():
    a, b = make_folder("Domain A"), make_folder("Domain B")
    return dict(a=a, b=b, user_a=_domain_user(a), user_b=_domain_user(b))


def test_f12_perimeter_names_only_for_viewable_perimeters(legacy):
    mine = Perimeter.objects.create(name="Mine", folder=legacy["a"])
    other = Perimeter.objects.create(name="Other", folder=legacy["b"])
    response = token_client(legacy["user_a"]).get(
        "/api/perimeters/names/", {"id[]": [str(mine.id), str(other.id)]})
    assert response.json() == {str(mine.id): "Mine"}


def test_f13_object_answers_are_not_served_from_cache(legacy):
    from core.models import RiskAssessment, RiskScenario

    folder = legacy["a"]
    matrix = RiskMatrix.objects.create(name="Matrix A", folder=folder, json_definition=RISK_MATRIX_JSON_DEFINITION)
    assessment = RiskAssessment.objects.create(name="RA", folder=folder, risk_matrix=matrix,
                                               perimeter=Perimeter.objects.create(name="P", folder=folder))
    scenario = RiskScenario.objects.create(name="S", risk_assessment=assessment)
    url = f"/api/risk-scenarios/{scenario.id}/probability/"
    assert token_client(legacy["user_a"]).get(url).status_code == 200
    assert token_client(legacy["user_b"]).get(url).status_code == 404  # not the cached 200


def test_f13_counters_follow_the_user_and_the_selected_tenant():
    admin = make_platform_admin()
    both = make_user("both")
    ncsc = services.provision_tenant(admin, name="NCSC", identifier="ncsc", initial_admin=both,
                                     default_entity_name="Ministry of Finance", modules=["compliance", "dashboards_reports"])
    TenantEntity.objects.create(tenant=ncsc, name="Ministry of Health",
                                folder=make_folder("Ministry of Health", ncsc.folder))
    bank = services.provision_tenant(admin, name="Banking Group", identifier="banking-group",
                                     initial_admin=both, default_entity_name="Bank A",
                                     modules=["compliance", "dashboards_reports"])

    def domains(tenant):
        return token_client(both, tenant).get("/api/get_counters/").json()["results"]["domains"]

    ncsc_count, bank_count = domains(ncsc), domains(bank)
    assert ncsc_count != bank_count  # the second answer is computed, not the cached first
    assert domains(ncsc) == ncsc_count


def test_f14_metric_samples_only_for_viewable_objects(legacy):
    from core.models import Asset

    mine = Asset.objects.create(name="Mine", folder=legacy["a"])
    other = Asset.objects.create(name="Other", folder=legacy["b"])
    asset_type = ContentType.objects.get_for_model(Asset)
    for asset in (mine, other):
        BuiltinMetricSample.objects.create(content_type=asset_type, object_id=asset.id, date=date.today(), metrics={})
    client = token_client(legacy["user_a"])
    url = "/api/metrology/builtin-metric-samples/for_object/"
    assert client.get(url, {"content_type_id": asset_type.id, "object_id": str(mine.id)}).status_code == 200
    assert client.get(url, {"content_type_id": asset_type.id, "object_id": str(other.id)}).status_code == 404
    refresh = client.post("/api/metrology/builtin-metric-samples/refresh/",
                          {"content_type_id": asset_type.id, "object_id": str(other.id)}, format="json")
    assert refresh.status_code == 404
