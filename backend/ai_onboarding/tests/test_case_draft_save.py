"""Case page "Review & save to SICO": endpoint glue over the adapter and the engagement path.

Real PostgreSQL test database; the commit flags are enabled only through override_settings.
Fixture: the sanitized Nawras case drafts (32 accepted of 44).
"""
import copy
import uuid

from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIRequestFactory, force_authenticate

from ai_onboarding import case_draft_commit_adapter as adapter
from ai_onboarding import risk_rating
from ai_onboarding.case_draft_save_views import CaseDraftSaveReviewView, CaseDraftSaveScopeView
from ai_onboarding.tests.test_case_draft_commit import STAGES, nawras_drafts
from ai_onboarding.tests.test_native_capability_check import _Context, grc_state
from ai_onboarding.tests.test_risk_rating import DB_ASSET, OBJECTIVE, iso_matrix, library_matrix, raw_rating

ON = dict(SICO_ENGAGEMENT_COMMITS_ENABLED=True, SICO_ENGAGEMENT_COMMIT_STAGE_ALLOWLIST=STAGES)
OFF = dict(SICO_ENGAGEMENT_COMMITS_ENABLED=False, SICO_ENGAGEMENT_COMMIT_STAGE_ALLOWLIST=())


class CaseDraftSaveBase(TestCase):
    """Test DB context and helpers (no tests of its own)."""

    @classmethod
    def setUpTestData(cls):
        from core.models import RiskAssessment

        cls.c = _Context.build()
        cls.iso_assessment = RiskAssessment.objects.create(name="ISO 27005 assessment", folder=cls.c.folder,
                                                           perimeter=cls.c.perimeter, risk_matrix=iso_matrix(),
                                                           version="1.0", status="planned")

    def setUp(self):
        self.drafts = nawras_drafts()

    def body(self, action, drafts=None, risk_assessment=None, **extra):
        return {"action": action, "folder_id": str(self.c.folder.id),
                "risk_assessment_id": str((risk_assessment or self.c.risk_assessment).id),
                "compliance_assessment_id": str(self.c.assessment.id), "framework_id": str(self.c.framework.id),
                "organization_name": "Nawras Pay", "objective": OBJECTIVE,
                "drafts": drafts if drafts is not None else self.drafts, **extra}

    def post(self, data, user=None, view=CaseDraftSaveReviewView):
        request = APIRequestFactory().post("/", data, format="json")
        force_authenticate(request, user=user or self.c.admin)
        return view.as_view()(request)

    def stage(self, response, name):
        return next(s for s in response.data["stages"] if s["stage"] == name)

    def save_all(self, drafts=None, risk_assessment=None):
        saved = []
        while True:
            preview = self.post(self.body("preview", drafts, risk_assessment))
            self.assertEqual(preview.status_code, 200, preview.data)
            if preview.data["preview"] is None:
                return preview, saved
            p = preview.data["preview"]
            self.assertTrue(p["can_save"], p)
            done = self.post(self.body("save", drafts, risk_assessment, stage=p["stage"],
                                       prepared_digest=p["prepared_digest"], confirm_reviewed=True))
            self.assertEqual(done.status_code, 200, done.data)
            saved.append(p["stage"])


class CaseDraftSaveTests(CaseDraftSaveBase):
    # -- plan ---------------------------------------------------------------------------------

    def test_urls_are_registered(self):
        self.assertTrue(reverse("sico-case-drafts-save-review").endswith("/workforce/case-drafts/save/review/"))
        self.assertTrue(reverse("sico-case-drafts-save-scope").endswith("/workforce/case-drafts/save/scope/"))

    def test_plan_lists_what_each_stage_saves_or_skips_and_writes_nothing(self):
        from ai_onboarding.models import Engagement

        before = grc_state()
        response = self.post(self.body("plan"))
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual([s["stage"] for s in response.data["stages"]], list(STAGES))
        self.assertEqual(len(self.stage(response, "assets")["will_save"]), 6)
        risks = self.stage(response, "risk_scenarios")
        self.assertEqual(sorted(i["draft_reference"] for i in risks["will_save"]),
                         ["draft-05-01", "draft-05-03", "draft-06-01", "draft-06-03"])
        skipped = {i["draft_reference"]: i for i in risks["skipped"]}
        self.assertEqual(skipped["draft-05-02"]["reason_text"], "Rejected by a gate (unstated_weakness_as_fact)")
        self.assertTrue(skipped["draft-06-02"]["reason"].startswith("not_accepted"))
        controls = {i["draft_reference"]: i for i in self.stage(response, "applied_controls")["skipped"]}
        self.assertTrue(all(i["reason_text"] for i in controls.values()))
        self.assertIn("draft-08-01", [i["draft_reference"] for i in response.data["out_of_scope"]])
        self.assertEqual(response.data["next_stage"], "assets")
        self.assertIsNone(response.data["engagement_id"])
        self.assertEqual(grc_state(), before)
        self.assertEqual(Engagement.objects.count(), 0)

    def test_plan_without_risk_assessment_skips_the_risks(self):
        body = self.body("plan")
        body["risk_assessment_id"] = None
        risks = self.stage(self.post(body), "risk_scenarios")
        self.assertEqual(risks["state"], "nothing_to_save")
        self.assertEqual({i["reason"] for i in risks["skipped"]} >= {"no_risk_assessment_selected"}, True)

    def test_risks_show_proposed_and_not_rated_fields(self):
        drafts = copy.deepcopy(self.drafts)
        risk = next(d for d in drafts if d["draft_reference"] == "draft-06-01")
        risk["proposed_rating"] = risk_rating.validate_proposed_rating(
            raw_rating(), objective=OBJECTIVE, matrix=library_matrix(), asset=DB_ASSET)
        items = {i["draft_reference"]: i for i in
                 self.stage(self.post(self.body("plan", drafts, self.iso_assessment)), "risk_scenarios")["will_save"]}
        rated = items["draft-06-01"]["rating"]
        self.assertEqual((rated["likelihood"], rated["impact"], rated["inherent_level"]),
                         ("4 - very likely", "4 - critical", "4 - high"))
        self.assertEqual((rated["target_likelihood"], rated["treatment"], rated["current"]),
                         ("2 - rather unlikely", "mitigate", "not_rated"))
        unrated = items["draft-06-03"]["rating"]
        self.assertEqual((unrated["likelihood"], unrated["impact"], unrated["current"]), ("not_rated",) * 3)
        self.assertIn("No proposed rating", unrated["note"])
        # On a matrix other than 5x5 ISO-27005 the same proposal is saved not rated.
        other = {i["draft_reference"]: i for i in
                 self.stage(self.post(self.body("plan", drafts)), "risk_scenarios")["will_save"]}
        self.assertEqual(other["draft-06-01"]["rating"]["likelihood"], "not_rated")
        self.assertIn("does not use 5x5 ISO-27005", other["draft-06-01"]["rating"]["note"])

    # -- preview -> approve & save ------------------------------------------------------------

    @override_settings(**ON)
    def test_preview_then_save_every_stage_creates_the_records_with_links(self):
        from core.models import AppliedControl, Asset, Evidence, Finding, RiskScenario

        before = {m.__name__: m.objects.count() for m in (Asset, AppliedControl, Evidence, Finding, RiskScenario)}
        final, saved = self.save_all()
        self.assertEqual(saved, list(STAGES))
        after = {m.__name__: m.objects.count() for m in (Asset, AppliedControl, Evidence, Finding, RiskScenario)}
        self.assertEqual({k: after[k] - before[k] for k in after},
                         {"Asset": 6, "AppliedControl": 7, "Evidence": 2, "Finding": 5, "RiskScenario": 2})
        self.assertEqual({s["state"] for s in final.data["stages"]}, {"saved"})
        links = {i["draft_reference"]: i["native"] for s in final.data["stages"] for i in s["will_save"]
                 if "native" in i}
        self.assertEqual(links["draft-04-01"]["url"], f"/assets/{links['draft-04-01']['id']}")
        self.assertTrue(links["draft-06-01"]["url"].startswith("/risk-scenarios/"))
        self.assertTrue(links["draft-07-01"]["url"].startswith("/applied-controls/"))
        self.assertTrue(links["draft-09-01"]["url"].startswith("/evidences/"))
        self.assertTrue(links["draft-11-01"]["url"].startswith("/findings/"))
        self.assertTrue(Asset.objects.filter(pk=links["draft-04-01"]["id"]).exists())
        # Saving again creates nothing: every stage is saved.
        self.assertIsNone(self.post(self.body("preview")).data["preview"])

    @override_settings(**OFF)
    def test_flag_off_preview_works_and_save_is_refused(self):
        before = grc_state()
        preview = self.post(self.body("preview"))
        self.assertEqual(preview.status_code, 200, preview.data)
        p = preview.data["preview"]
        self.assertFalse(p["can_save"])
        self.assertIn("SICO_ENGAGEMENT_COMMITS_ENABLED", p["save_disabled_message"])
        self.assertFalse(preview.data["commits_enabled"])
        refused = self.post(self.body("save", stage=p["stage"], prepared_digest=p["prepared_digest"],
                                      confirm_reviewed=True))
        self.assertEqual(refused.status_code, 403)
        self.assertEqual(refused.data["code"], "commits_disabled")
        self.assertEqual(grc_state(), before)

    @override_settings(**ON)
    def test_content_changed_after_preview_is_refused(self):
        before = grc_state()
        p = self.post(self.body("preview")).data["preview"]
        changed = copy.deepcopy(self.drafts)
        next(d for d in changed if d["draft_reference"] == "draft-04-01")["content"] += " Edited after review."
        refused = self.post(self.body("save", changed, stage=p["stage"], prepared_digest=p["prepared_digest"],
                                      confirm_reviewed=True))
        self.assertEqual(refused.status_code, 409, refused.data)
        self.assertEqual(grc_state(), before)
        # A digest the user never previewed is refused as well.
        refused = self.post(self.body("save", stage=p["stage"], prepared_digest="0" * 64, confirm_reviewed=True))
        self.assertEqual(refused.status_code, 409)
        self.assertEqual(refused.data["code"], "digest_changed")
        self.assertEqual(grc_state(), before)

    @override_settings(**ON)
    def test_save_needs_explicit_review(self):
        p = self.post(self.body("preview")).data["preview"]
        refused = self.post(self.body("save", stage=p["stage"], prepared_digest=p["prepared_digest"]))
        self.assertEqual(refused.status_code, 400)

    @override_settings(**ON)
    def test_another_user_cannot_save_this_case(self):
        from iam.models import User

        p = self.post(self.body("preview")).data["preview"]
        other = User.objects.create_superuser(f"other-{uuid.uuid4().hex[:8]}@example.test", is_published=True)
        before = grc_state()
        refused = self.post(self.body("save", stage=p["stage"], prepared_digest=p["prepared_digest"],
                                      confirm_reviewed=True), user=other)
        self.assertEqual(refused.status_code, 404)
        self.assertEqual(grc_state(), before)
        # Nor see its progress: the other user's plan has no engagement and nothing saved.
        self.assertIsNone(self.post(self.body("plan"), user=other).data["engagement_id"])

    # -- scope --------------------------------------------------------------------------------

    @override_settings(**OFF)
    def test_scope_lists_readable_domains_and_assessments(self):
        response = self.post({"organization_name": self.c.folder.name, "framework_id": str(self.c.framework.id)},
                             view=CaseDraftSaveScopeView)
        self.assertEqual(response.status_code, 200, response.data)
        domain = next(d for d in response.data["domains"] if d["id"] == str(self.c.folder.id))
        risks = {r["id"]: r for r in domain["risk_assessments"]}
        self.assertTrue(risks[str(self.iso_assessment.id)]["rates_proposals"])
        self.assertFalse(risks[str(self.c.risk_assessment.id)]["rates_proposals"])
        self.assertIn(str(self.c.assessment.id), [a["id"] for a in domain["audits"]])
        self.assertEqual(response.data["suggested_domain_id"], str(self.c.folder.id))
        self.assertFalse(response.data["commits_enabled"])


@override_settings(**ON)
class CaseDraftSaveRoundTests(CaseDraftSaveBase):
    """Fix 2026-12-05: drafts accepted after a save (Resume) are not "Saved"; a new round saves
    only them, children included, with no duplicate of what is already saved."""

    def without(self, *refs):
        return [d for d in copy.deepcopy(self.drafts) if d["draft_reference"] not in refs]

    def counts(self):
        from core.models import AppliedControl, Asset, Evidence, Finding, RiskScenario, Threat, Vulnerability

        return {m.__name__: m.objects.count() for m in (Asset, AppliedControl, Evidence, Finding, RiskScenario,
                                                         Threat, Vulnerability)}

    def test_a_new_asset_after_a_save_is_not_saved_until_its_own_round(self):
        before = self.counts()
        first, _ = self.save_all(self.without("draft-04-04"))
        self.assertEqual(self.stage(first, "assets")["state"], "saved")
        # Resume accepted draft-04-04: the stage is pending again, only that draft is unsaved.
        plan = self.post(self.body("plan"))
        assets = self.stage(plan, "assets")
        self.assertEqual((assets["state"], assets["unsaved_count"], assets["saved_count"]), ("pending", 1, 5))
        items = {i["draft_reference"]: i for i in assets["will_save"]}
        self.assertFalse(items["draft-04-04"]["saved"])
        self.assertNotIn("native", items["draft-04-04"])
        self.assertTrue(all(items[r]["saved"] and "native" in items[r] for r in items if r != "draft-04-04"))
        self.assertEqual(plan.data["next_stage"], "assets")
        preview = self.post(self.body("preview")).data["preview"]
        self.assertEqual(preview["stage"], "assets")
        self.post(self.body("save", stage="assets", prepared_digest=preview["prepared_digest"], confirm_reviewed=True))
        final, _ = self.save_all()
        after = self.counts()
        self.assertEqual(after["Asset"] - before["Asset"], 6)  # 5 + the new one, no duplicate
        self.assertEqual({s["state"] for s in final.data["stages"]}, {"saved"})
        links = {i["draft_reference"]: i for s in final.data["stages"] for i in s["will_save"]}
        self.assertIn("native", links["draft-04-04"])

    def test_a_new_risk_and_its_children_are_saved_in_later_rounds_without_duplicates(self):
        before = self.counts()
        # draft-06-03 was not accepted yet: its threat, control and evidence wait for it.
        first, _ = self.save_all(self.without("draft-06-03"))
        once = self.counts()
        self.assertEqual(once["RiskScenario"] - before["RiskScenario"], 1)
        plan = self.post(self.body("plan"))
        risks = self.stage(plan, "risk_scenarios")
        self.assertEqual(risks["state"], "pending")
        self.assertEqual(sorted(i["draft_reference"] for i in risks["will_save"] if not i["saved"]),
                         ["draft-05-03", "draft-06-03"])
        self.assertEqual(self.stage(plan, "assets")["state"], "saved")
        self.assertEqual(self.stage(plan, "applied_controls")["state"], "pending")  # draft-07-03 cascades
        final, saved = self.save_all()
        self.assertNotIn("assets", saved)
        after = self.counts()
        # Same totals as saving the whole case at once: nothing saved twice.
        self.assertEqual({k: after[k] - before[k] for k in after},
                         {"Asset": 6, "AppliedControl": 7, "Evidence": 2, "Finding": 5, "RiskScenario": 2,
                          "Threat": 2, "Vulnerability": 2})
        self.assertEqual({s["state"] for s in final.data["stages"]}, {"saved"})

    def test_saving_a_saved_stage_again_writes_nothing(self):
        final, _ = self.save_all()
        once = grc_state()
        refused = self.post(self.body("save", stage="assets", prepared_digest="0" * 64, confirm_reviewed=True))
        self.assertEqual(refused.status_code, 200)
        self.assertFalse(refused.data["business_records_written"])
        self.assertEqual(grc_state(), once)


@override_settings(**ON)
class CaseDraftSaveTextTests(CaseDraftSaveBase):
    """Fix 2026-12-05: the rating warning only off 5x5 ISO-27005; no legacy Step 8A sentence."""

    def preview_risks(self, risk_assessment):
        while True:
            preview = self.post(self.body("preview", risk_assessment=risk_assessment)).data["preview"]
            if preview["stage"] == "risk_scenarios":
                return preview
            self.post(self.body("save", risk_assessment=risk_assessment, stage=preview["stage"],
                                prepared_digest=preview["prepared_digest"], confirm_reviewed=True))

    def test_ratings_warning_only_when_the_matrix_is_not_iso(self):
        iso = [w["code"] for w in self.preview_risks(self.iso_assessment)["warnings"]]
        self.assertNotIn("advisory_rating_not_persisted", iso)
        self.assertNotIn("ratings_not_saved_matrix", iso)

    def test_ratings_warning_shown_on_another_matrix(self):
        codes = [w["code"] for w in self.preview_risks(self.c.risk_assessment)["warnings"]]
        self.assertIn("ratings_not_saved_matrix", codes)
        self.assertNotIn("advisory_rating_not_persisted", codes)

    def test_new_saved_risks_have_no_legacy_step_8a_sentence(self):
        from core.models import RiskScenario
        from ai_onboarding.risk_scenario_commit_service import _build_description

        final, _ = self.save_all()
        risks = [i["native"]["id"] for s in final.data["stages"] for i in s["will_save"]
                 if i.get("native", {}).get("kind") == "Risk scenario"]
        self.assertEqual(len(risks), 2)
        for risk in RiskScenario.objects.filter(pk__in=risks):
            self.assertNotIn("Step 8A", risk.description)
            self.assertTrue(risk.description.endswith("No risk acceptance or closure was performed."))
        # Other callers of the writer keep their legacy closing sentence.
        self.assertIn("Recorded from the AI onboarding Step 8A", _build_description({"description": "x"}))
