"""Risk engine (plan M06, steps 12, 17, 18): A6 proposed rating -> native risk scoring.

Gates are code (ai_onboarding.risk_rating); the commit uses the existing risk_scenarios writer
(additive proposed_rating) through the case-draft adapter and the engagement coordinator.
Real PostgreSQL test database; the commit flags are enabled only through override_settings.
The 5x5 ISO-27005 matrix is loaded into the TEST database from the platform's library file.
"""
import copy
import json
from unittest.mock import MagicMock

from django.test import TestCase, override_settings

from ai_onboarding import case_draft_commit_adapter as adapter
from ai_onboarding import quality_sico_drafts_v5 as quality
from ai_onboarding import risk_rating
from ai_onboarding.engagement_service import EngagementBlocked
from ai_onboarding.tests.test_case_draft_commit import STAGES, nawras_drafts
from ai_onboarding.tests.test_native_capability_check import _Context, _drf_request, grc_state

# The fictional Nawras Pay objective of the gold case plan (sanitized scenario).
OBJECTIVE = (
    "Nawras Pay is a payment company in Amman that processes card payments for online merchants. "
    "Our platform runs on AWS. We do not have a documented information security policy. "
    "The three backend developers share one administrator account on the production database. "
    "Application logs are collected, but nobody reviews them. "
    "A third-party call center in Egypt has remote access to customer records, and we have no signed "
    "security agreement with them. "
    "MFA is enabled on the AWS console for all administrators. "
    "We think some full card numbers may appear in the application logs, but we are not sure."
)
P = ["1 - unlikely", "2 - rather unlikely", "3 - likely", "4 - very likely", "5 - almost certain"]
I = ["1 - minor", "2 - significant", "3 - serious", "4 - critical", "5 - catastrophic"]


# The Nawras A4 draft of the production database, as the case page sends it (title, content and
# only its classification and business purpose).
ASSET_DRAFT = {
    "draft_reference": "draft-04-03", "record_type": "Asset",
    "title": "Asset: Production database — core data store",
    "content": "The production database stores card payment transactions.",
    "proposed_attributes": [
        {"field": "business_purpose",
         "proposed_value": "store and manage transactional card payment data for real-time processing"},
        {"field": "information_classification", "proposed_value": "confidential, high sensitivity"}],
    "planned_quote": "The three backend developers share one administrator account on the production database.",
}


DB_ASSET = risk_rating.asset_profile(ASSET_DRAFT)
CUSTOMER_ASSET = {"name": "Customer records", "information_classification": "confidential",
                  "business_purpose": "store and manage customer profiles and transaction history for service delivery"}
LOGS_ASSET = {"name": "Application logs",
              "information_classification": "Confidential — contains transactional and operational data",
              "business_purpose": "Support real-time monitoring and incident detection in payment processing"}


def raw_rating(**changes):
    raw = {
        "likelihood": P[3],
        "likelihood_objective_quote": "The three backend developers share one administrator account",
        "likelihood_reason": "Three people use one account, so misuse by any of them is hard to prevent.",
        "impact": I[3],
        "impact_objective_quote": "processes card payments for online merchants",
        "impact_reason": "Misuse of the production database could expose merchants' card payment data.",
        "proposed_treatment": "mitigate",
        "treatment_reason": "Replace the shared account with one named account per developer.",
        "target_likelihood": P[1],
        "target_impact": I[3],
    }
    raw.update(changes)
    return raw


class AssetContextTests(TestCase):
    def test_page_context_keeps_only_classification_and_purpose_of_an_asset(self):
        from ai_onboarding.sico_ai_case_quality_views import PreviousDraft

        row = dict(ASSET_DRAFT, proposed_attributes=ASSET_DRAFT["proposed_attributes"] + [
            {"field": "owner_role", "proposed_value": "DBA"}])
        serializer = PreviousDraft(data=row)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual([a["field"] for a in serializer.validated_data["proposed_attributes"]],
                         ["business_purpose", "information_classification"])
        self.assertEqual(risk_rating.asset_profile(serializer.validated_data)["name"], "Production database")
        self.assertIsNone(risk_rating.asset_profile({"title": ""}))
        self.assertEqual(serializer.validated_data["planned_quote"], ASSET_DRAFT["planned_quote"])

    def test_impact_sentence_is_the_assets_verbatim_objective_sentence(self):
        sentence = ASSET_DRAFT["planned_quote"]
        self.assertEqual(risk_rating.asset_sentence(ASSET_DRAFT, OBJECTIVE), sentence)
        # A sentence that is not in the objective is never sent; the A6 slot's quote is the fallback.
        forged = dict(ASSET_DRAFT, planned_quote="Developers often abuse the production database account.")
        self.assertEqual(risk_rating.asset_sentence(forged, OBJECTIVE), "")
        self.assertEqual(risk_rating.asset_sentence(forged, OBJECTIVE, fallback=sentence), sentence)
        self.assertEqual(risk_rating.asset_sentence(None, OBJECTIVE, fallback="not in the objective at all"), "")


def library_matrix():
    risk_rating._library_matrix.cache_clear()
    return risk_rating._library_matrix()


class RatingGateTests(TestCase):
    """The code gates (no model, no write)."""

    def setUp(self):
        self.m = library_matrix()

    def gate(self, asset=DB_ASSET, **changes):
        return risk_rating.validate_proposed_rating(raw_rating(**changes), objective=OBJECTIVE, matrix=self.m,
                                                    asset=asset)

    def test_selected_matrix_is_5x5_iso_27005(self):
        self.assertEqual(self.m["urn"], "urn:intuitem:risk:matrix:5x5-iso27005")
        self.assertEqual(risk_rating.labels(self.m, "probability"), P)
        self.assertEqual(risk_rating.labels(self.m, "impact"), I)

    def test_valid_labels_are_kept_with_quote_and_reason(self):
        out = self.gate()
        self.assertEqual((out["inherent"]["likelihood"]["index"], out["inherent"]["impact"]["index"]), (3, 3))
        self.assertEqual(out["treatment"]["strategy"], "mitigate")
        self.assertEqual((out["target"]["likelihood"]["index"], out["target"]["impact"]["index"]), (1, 3))
        self.assertEqual(out["current"], "not_rated")
        self.assertEqual(out["dropped"], {})

    def test_label_not_on_the_matrix_is_not_rated(self):
        for changes in ({"likelihood": "high"}, {"impact": "4 - Critical"}, {"likelihood": "4"}):
            out = self.gate(**changes)
            field = next(iter(changes))
            self.assertEqual(out["inherent"], "not_rated", changes)
            self.assertEqual(out[field], "not_rated", changes)
            self.assertEqual(out["dropped"][field], "label_not_in_matrix")
            self.assertEqual(out["target"], "not_rated")

    def test_rationale_must_quote_the_objective(self):
        out = self.gate(likelihood_objective_quote="developers frequently abuse the shared account")
        self.assertEqual(out["dropped"]["likelihood"], "quote_not_in_objective")
        self.assertEqual(self.gate(impact_objective_quote="card payments")["dropped"]["impact"],
                         "quote_not_in_objective")  # fewer than four words is not a quote

    def test_invented_incident_loss_or_history_is_not_rated(self):
        for reason in ("The account was compromised last year.", "A previous breach cost the company money.",
                       "Losses of $50,000 are expected.", "In 2022 an incident happened on the database.",
                       "The data has been leaked before."):
            out = self.gate(impact_reason=reason)
            self.assertEqual(out["dropped"].get("impact"), "invented_fact_in_reason", reason)
        # A consequence that COULD happen is a risk statement, not an invented fact.
        self.assertEqual(self.gate(impact_reason="Card data could be lost or stolen through this account.")["dropped"], {})
        self.assertEqual(self.gate(treatment_reason="We were fined after an incident.")["dropped"]["treatment"],
                         "invented_fact_in_reason")

    def test_no_basis_is_not_rated_and_never_forced(self):
        out = self.gate(likelihood="not_rated", impact="not_rated", proposed_treatment="not_rated")
        self.assertEqual((out["inherent"], out["treatment"], out["target"]), ("not_rated",) * 3)
        self.assertEqual((out["dropped"]["likelihood"], out["dropped"]["impact"]), ("no_basis_not_rated",) * 2)

    def test_target_never_above_inherent_and_accept_keeps_the_rating(self):
        self.assertEqual(self.gate(target_likelihood=P[4])["dropped"]["target"], "target_above_inherent")
        out = self.gate(proposed_treatment="accept")  # the model's lower target is ignored for accept
        self.assertEqual(out["treatment"]["strategy"], "accept")
        self.assertEqual((out["target"]["likelihood"]["label"], out["target"]["impact"]["label"]), (P[3], I[3]))
        self.assertEqual(out["target"]["set_by_code"], "accept_keeps_inherent")
        self.assertEqual(self.gate(likelihood="x", proposed_treatment="accept")["dropped"]["treatment"],
                         "accept_requires_inherent_rating")

    # -- rating quality gates (step 2) ------------------------------------------------------

    def test_likelihood_from_an_uncertain_sentence_is_not_rated(self):
        out = self.gate(likelihood_objective_quote="some full card numbers may appear in the application logs")
        self.assertEqual(out["likelihood"], "not_rated")
        self.assertEqual(out["dropped"]["likelihood"], "likelihood_quote_uncertain")
        self.assertEqual(out["inherent"], "not_rated")
        self.assertIsInstance(out["impact"], dict)  # the other field stays proposed for the reviewer
        # An uncertain sentence may still describe the impact (it names the card data).
        out = self.gate(impact_objective_quote="some full card numbers may appear in the application logs")
        self.assertIsInstance(out["inherent"], dict)

    def test_impact_quote_must_name_the_affected_asset_or_its_data(self):
        out = self.gate(impact_objective_quote="We do not have a documented information security policy")
        self.assertEqual(out["dropped"]["impact"], "impact_quote_names_no_asset_or_data")
        self.assertEqual(out["inherent"], "not_rated")
        self.assertEqual(self.gate(asset=None)["dropped"]["impact"], "affected_asset_unknown")

    def test_impact_quote_is_not_the_likelihood_sentence_unless_it_names_the_data(self):
        shared = "The three backend developers share one administrator account on the production database"
        out = self.gate(impact_objective_quote=shared)
        self.assertEqual(out["dropped"]["impact"], "impact_quote_is_the_likelihood_sentence")
        logs = "Application logs are collected, but nobody reviews them"
        out = self.gate(asset=LOGS_ASSET, likelihood_objective_quote=logs, impact_objective_quote=logs)
        self.assertEqual(out["dropped"]["impact"], "impact_quote_is_the_likelihood_sentence")
        # The call-center sentence names the data (customer records): it may ground both.
        call = "A third-party call center in Egypt has remote access to customer records"
        out = self.gate(asset=CUSTOMER_ASSET, likelihood_objective_quote=call, impact_objective_quote=call)
        self.assertIsInstance(out["inherent"], dict, out["dropped"])

    def test_mitigation_target_must_be_lower_than_inherent(self):
        for strategy in ("mitigate", "transfer", "avoid"):
            out = self.gate(proposed_treatment=strategy, target_likelihood=P[3], target_impact=I[3])
            self.assertEqual(out["target"], "not_rated", strategy)
            self.assertEqual(out["dropped"]["target"], "target_not_lower_than_inherent")
        self.assertIsInstance(self.gate(target_likelihood=P[3], target_impact=I[2])["target"], dict)

    def test_generator_gates_the_model_rating_and_never_rejects_the_draft_for_it(self):
        """A6 through generate_quality_draft with a fake provider: wire schema, prompt and gate."""
        risk = {"draft_reference": "draft-05-01", "record_type": "Threat",
                "title": "Threat hypothesis: Production database — shared admin account misuse"}
        output = {
            "title": "Risk scenario: Production database — shared admin account misuse",
            "content": ("The three backend developers share one administrator account on the production database. "
                        "Any of them could change or read payment records without individual accountability. "
                        "This risk scenario links the shared account weakness to the production database."),
            "attributes": {"asset_reference": "Production database", "threat_event": "Misuse of the shared account",
                           "business_impact": "Unauthorized change of payment records",
                           "treatment_option": "One named account per developer"},
            "evidence_request": "Provide the list of database accounts and who uses each one.",
            "verification_question": "Does each developer use an individual database account?",
            "related_draft_references": ["draft-05-01"],
        }
        for rating, expected in ((raw_rating(), 3), (raw_rating(likelihood="very high"), None)):
            provider = MagicMock()
            provider.generate_structured.return_value = copy.deepcopy({**output, "proposed_rating": rating})
            selection = MagicMock(provider=provider)
            selection.config.model, selection.config.timeout_seconds, selection.config.max_output_tokens = "q", 60, 1200
            result = quality.generate_quality_draft(
                selection, organization="Nawras Pay", framework="ISO/IEC 27001:2022", objective=OBJECTIVE,
                phase=5, draft_index=1, prior_drafts=[], case_context=[ASSET_DRAFT, risk],
                planned_subject="Production database",
                planned_quote="The three backend developers share one administrator account on the production database.",
                parent_reference="draft-05-01", in_case_plan=True)
            kwargs = provider.generate_structured.call_args.kwargs
            schema = kwargs["json_schema"]["properties"]["proposed_rating"]["properties"]
            self.assertEqual(schema["likelihood"]["enum"], [*P, "not_rated"])
            self.assertEqual(kwargs["user_payload"]["risk_rating_scale"]["matrix"], "5x5 ISO-27005")
            # Step 1 (rubric): each label carries its GRC meaning; the affected asset is in the context.
            scale = kwargs["user_payload"]["risk_rating_scale"]
            self.assertEqual(scale["impact_labels"][3]["meaning"], risk_rating.IMPACT_RUBRIC[3])
            self.assertEqual(scale["likelihood_labels"][3]["meaning"], risk_rating.LIKELIHOOD_RUBRIC[3])
            self.assertEqual(kwargs["user_payload"]["affected_asset_profile"], {
                "name": "Production database",
                "information_classification": "confidential, high sensitivity",
                "business_purpose": "store and manage transactional card payment data for real-time processing"})
            # Impact source (fix 2026-12-03): the asset's own objective sentence; quotes only from the objective.
            self.assertEqual(kwargs["user_payload"]["impact_preferred_objective_sentence"],
                             ASSET_DRAFT["planned_quote"])
            rules = " ".join(kwargs["user_payload"]["risk_rating_rules"])
            self.assertIn("copy it ONLY from case_objective_for_rating_quotes", rules)
            self.assertIn("quote this sentence for impact if it names the affected data", rules)
            self.assertIn("impact is not_rated: that is correct", rules)
            got = result["draft"]["proposed_rating"]
            if expected is None:
                self.assertEqual(got["inherent"], "not_rated")
            else:
                self.assertEqual(got["inherent"]["likelihood"]["index"], expected)
            self.assertNotIn("proposed_rating", [a["field"] for a in result["draft"]["proposed_attributes"]])


def iso_matrix():
    from core.models import RiskMatrix
    from iam.models import Folder

    m = library_matrix()
    return RiskMatrix.objects.create(name=m["name"], urn=m["urn"], folder=Folder.get_root_folder(),
                                     json_definition={k: m[k] for k in ("probability", "impact", "risk", "grid")},
                                     is_enabled=True, is_published=True)


@override_settings(SICO_ENGAGEMENT_COMMITS_ENABLED=True, SICO_ENGAGEMENT_COMMIT_STAGE_ALLOWLIST=STAGES)
class RatedCommitBase(TestCase):
    """Test DB context with the ISO 27005 matrix and helpers (no tests of its own)."""

    @classmethod
    def setUpTestData(cls):
        from core.models import RiskAssessment

        cls.c = _Context.build()
        cls.iso = iso_matrix()
        cls.iso_assessment = RiskAssessment.objects.create(name="ISO 27005 assessment", folder=cls.c.folder,
                                                           perimeter=cls.c.perimeter, risk_matrix=cls.iso,
                                                           version="1.0", status="planned")

    def setUp(self):
        self.request = _drf_request(self.c.admin)
        self.drafts = nawras_drafts()
        self.engagement = self.new_engagement(self.iso_assessment)

    def new_engagement(self, assessment):
        from ai_onboarding.engagement_service import create_engagement

        return create_engagement(self.c.admin, folder_id=self.c.folder.id, title="Nawras Pay case",
                                 objective=OBJECTIVE, framework_id=self.c.framework.id,
                                 compliance_assessment_id=self.c.assessment.id, risk_assessment_id=assessment.id)

    def rate(self, drafts, ref, asset=DB_ASSET, **changes):
        risk = next(d for d in drafts if d["draft_reference"] == ref)
        risk["proposed_rating"] = risk_rating.validate_proposed_rating(
            raw_rating(**changes), objective=OBJECTIVE, matrix=library_matrix(), asset=asset)
        return risk

    def rated_drafts(self, **changes):
        drafts = copy.deepcopy(self.drafts)
        self.rate(drafts, "draft-06-01", **changes)
        return drafts

    def approve(self, engagement, stage, digest):
        from rest_framework.test import APIRequestFactory, force_authenticate

        from ai_onboarding.engagement_approval_views import AiEngagementApprovalView

        request = APIRequestFactory().post("/approval/", {"stage": stage, "batch_key": adapter.BATCH_KEY,
                                                          "prepared_digest": digest, "confirm_reviewed": True},
                                           format="json")
        force_authenticate(request, user=self.c.admin)
        response = AiEngagementApprovalView.as_view()(request, engagement_id=engagement.id)
        self.assertEqual(response.status_code, 200, getattr(response, "data", None))

    def commit_through_risks(self, drafts, engagement=None):
        engagement = engagement or self.engagement
        for stage in ("assets", "applied_controls", "risk_scenarios"):
            prepared = adapter.prepare_stage(self.request, engagement.id, drafts, stage)
            self.approve(engagement, stage, prepared["prepared_digest"])
            result = adapter.commit_stage(self.request, engagement.id, drafts, stage)
        return result

    def risk(self, ref, engagement=None):
        from core.models import RiskScenario

        return RiskScenario.objects.get(pk=adapter.committed_records(engagement or self.engagement)[ref])


@override_settings(SICO_ENGAGEMENT_COMMITS_ENABLED=True, SICO_ENGAGEMENT_COMMIT_STAGE_ALLOWLIST=STAGES)
class RatedCommitTests(RatedCommitBase):
    def test_valid_labels_are_scored_by_the_native_risk_scoring(self):
        from core.models import risk_scoring

        self.commit_through_risks(self.rated_drafts())
        risk = self.risk("draft-06-01")
        self.assertEqual((risk.inherent_proba, risk.inherent_impact), (3, 3))
        self.assertEqual(risk.inherent_level, risk_scoring(3, 3, self.iso))
        self.assertEqual(risk.inherent_level, self.iso.json_definition["grid"][3][3])
        self.assertEqual((risk.residual_proba, risk.residual_impact), (1, 3))
        self.assertEqual(risk.residual_level, risk_scoring(1, 3, self.iso))
        self.assertIn("Proposed rating (5x5 ISO-27005; AI proposal", risk.description)
        self.assertIn("(residual, proposed)", risk.description)
        self.assertIn('Objective: "The three backend developers share one administrator account"', risk.description)
        other = self.risk("draft-06-03")  # no proposal on this draft: unrated as before
        self.assertEqual((other.inherent_level, other.residual_level, other.treatment), (-1, -1, "open"))
        print("\nRATED_RISK " + json.dumps({"inherent": [risk.inherent_proba, risk.inherent_impact, risk.inherent_level],
                                            "current": risk.current_level,
                                            "residual": [risk.residual_proba, risk.residual_impact, risk.residual_level],
                                            "treatment": risk.treatment}))

    def test_invalid_label_is_saved_not_rated(self):
        drafts = self.rated_drafts()
        # A label changed on the client after the gate: the adapter re-gates it on the matrix.
        rating = next(d for d in drafts if d["draft_reference"] == "draft-06-01")["proposed_rating"]
        rating["inherent"]["likelihood"]["label"] = "very high"
        self.commit_through_risks(drafts)
        risk = self.risk("draft-06-01")
        self.assertEqual((risk.inherent_proba, risk.inherent_impact, risk.inherent_level), (-1, -1, -1))
        self.assertEqual(risk.residual_level, -1)
        self.assertIn("Inherent rating: not rated", risk.description)

    def test_writer_drops_a_label_that_is_not_on_the_assessment_matrix(self):
        from ai_onboarding.risk_scenario_commit_service import AiRiskScenarioCommitService

        for stage in ("assets", "applied_controls"):  # the risk links need the committed assets
            prepared = adapter.prepare_stage(self.request, self.engagement.id, self.drafts, stage)
            self.approve(self.engagement, stage, prepared["prepared_digest"])
            adapter.commit_stage(self.request, self.engagement.id, self.drafts, stage)
        payload = copy.deepcopy(adapter.build_stage_payload(self.engagement, self.rated_drafts(), "risk_scenarios"))
        decision = next(d for d in payload["decisions"] if d["temporary_id"] == "draft-06-01")
        decision["payload"]["proposed_rating"]["inherent_impact"] = "4 - Critical"  # not the matrix label
        service = AiRiskScenarioCommitService(request=self.request, payload={**payload, "dry_run": True,
                                                                             "approved": False})
        response = service.execute()
        codes = [w["code"] for w in response["warnings"]]
        self.assertIn("proposed_rating_label_not_in_matrix", codes)
        self.assertFalse(response["blocking_errors"])
        # The writer also refuses a mitigation target equal to the inherent rating (defence in depth).
        rating = decision["payload"]["proposed_rating"]
        rating.update(inherent_impact=I[3], target_likelihood=rating["inherent_likelihood"], target_impact=I[3])
        response = AiRiskScenarioCommitService(request=self.request, payload={**payload, "dry_run": True,
                                                                              "approved": False}).execute()
        self.assertIn("proposed_target_not_lower", [w["code"] for w in response["warnings"]])

    def test_current_is_never_lowered_by_proposed_or_planned_controls(self):
        from core.models import AppliedControl

        self.commit_through_risks(self.rated_drafts())
        risk = self.risk("draft-06-01")
        self.assertTrue(risk.applied_controls.exists())  # the proposed A7 control is linked
        self.assertEqual(AppliedControl.objects.get(pk=risk.applied_controls.first().pk).status, "to_do")
        self.assertEqual((risk.current_proba, risk.current_impact, risk.current_level), (-1, -1, -1))
        self.assertIn("Current rating: not rated (no verified control evidence)", risk.description)

    def test_treatment_stays_open_until_the_approved_commit_then_is_set(self):
        from core.models import RiskScenario

        drafts = self.rated_drafts()
        for stage in ("assets", "applied_controls"):
            prepared = adapter.prepare_stage(self.request, self.engagement.id, drafts, stage)
            self.approve(self.engagement, stage, prepared["prepared_digest"])
            adapter.commit_stage(self.request, self.engagement.id, drafts, stage)
        prepared = adapter.prepare_stage(self.request, self.engagement.id, drafts, "risk_scenarios")
        self.assertEqual(RiskScenario.objects.filter(risk_assessment=self.iso_assessment).count(), 0)
        self.approve(self.engagement, "risk_scenarios", prepared["prepared_digest"])
        self.assertEqual(RiskScenario.objects.filter(risk_assessment=self.iso_assessment).count(), 0)
        # Changing the proposal after approval is refused (the approval covers the exact content).
        changed = copy.deepcopy(drafts)
        self.rate(changed, "draft-06-01", proposed_treatment="avoid", treatment_reason="Stop using the database.")
        with self.assertRaises(EngagementBlocked):
            adapter.commit_stage(self.request, self.engagement.id, changed, "risk_scenarios")
        self.assertEqual(RiskScenario.objects.filter(risk_assessment=self.iso_assessment).count(), 0)
        adapter.commit_stage(self.request, self.engagement.id, drafts, "risk_scenarios")
        self.assertEqual(self.risk("draft-06-01").treatment, "mitigate")

    def test_accept_is_only_a_proposal_and_no_acceptance_is_created(self):
        from core.models import RiskAcceptance

        before = RiskAcceptance.objects.count()
        result = self.commit_through_risks(self.rated_drafts(proposed_treatment="accept",
                                                             target_likelihood=P[3]))
        risk = self.risk("draft-06-01")
        self.assertEqual(risk.treatment, "open")
        self.assertEqual(RiskAcceptance.objects.count(), before)
        self.assertFalse(RiskAcceptance.objects.filter(risk_scenarios=risk).exists())
        self.assertEqual((risk.inherent_level, risk.residual_level),
                         (self.iso.json_definition["grid"][3][3],) * 2)
        self.assertIn("Proposal only: no risk acceptance is created.", risk.description)
        self.assertIn("proposed_acceptance_not_set", json.dumps(result, default=str))

    def test_another_matrix_leaves_the_risk_unrated(self):
        engagement = self.new_engagement(self.c.risk_assessment)  # the 3x3 test matrix
        self.commit_through_risks(self.rated_drafts(), engagement)
        risk = self.risk("draft-06-01", engagement)
        self.assertEqual((risk.inherent_level, risk.residual_level, risk.treatment), (-1, -1, "open"))
        self.assertNotIn("Proposed rating", risk.description)

    def test_rated_commit_retry_creates_no_duplicates(self):
        drafts = self.rated_drafts()
        self.commit_through_risks(drafts)
        once = grc_state()
        self.assertTrue(adapter.commit_stage(self.request, self.engagement.id, drafts, "risk_scenarios")["replay"])
        self.assertEqual(grc_state(), once)


class DifferentiationTests(TestCase):
    """Step 3: a visible note when every rated risk of a case has the same inherent cell."""

    def test_note_only_when_all_rated_risks_share_one_cell(self):
        same = [(P[2], I[2]), (P[2], I[2]), None]
        note = risk_rating.differentiation_note(same)
        self.assertIn("all 2 rated risks", note)
        self.assertIn("were not changed", note)
        self.assertIsNone(risk_rating.differentiation_note([(P[2], I[2]), (P[3], I[2])]))
        self.assertIsNone(risk_rating.differentiation_note([(P[2], I[2]), None]))
        self.assertIsNone(risk_rating.differentiation_note([]))


@override_settings(SICO_ENGAGEMENT_COMMITS_ENABLED=True, SICO_ENGAGEMENT_COMMIT_STAGE_ALLOWLIST=STAGES)
class DifferentiationReviewTests(RatedCommitBase):
    LOGS = dict(likelihood_objective_quote="Application logs are collected, but nobody reviews them",
                likelihood_reason="Nobody reviews the logs, so misuse in the payment platform goes unnoticed.",
                impact_objective_quote="some full card numbers may appear in the application logs",
                impact_reason="If card numbers are in the logs, unnoticed misuse could expose card data.",
                treatment_reason="A regular log review process would detect misuse earlier.")

    def two_rated(self, logs_impact):
        drafts = self.rated_drafts()
        self.rate(drafts, "draft-06-03", asset=LOGS_ASSET, impact=logs_impact, target_impact=I[2], **self.LOGS)
        for stage in ("assets", "applied_controls"):
            prepared = adapter.prepare_stage(self.request, self.engagement.id, drafts, stage)
            self.assertEqual(prepared["reviewer_notes"], [])
            self.approve(self.engagement, stage, prepared["prepared_digest"])
            adapter.commit_stage(self.request, self.engagement.id, drafts, stage)
        return drafts, adapter.prepare_stage(self.request, self.engagement.id, drafts, "risk_scenarios")

    def test_same_cell_shows_a_note_and_changes_nothing(self):
        drafts, prepared = self.two_rated(I[3])
        self.assertEqual(len(prepared["reviewer_notes"]), 1)
        self.assertIn("all 2 rated risks", prepared["reviewer_notes"][0])
        self.approve(self.engagement, "risk_scenarios", prepared["prepared_digest"])
        adapter.commit_stage(self.request, self.engagement.id, drafts, "risk_scenarios")
        for ref in ("draft-06-01", "draft-06-03"):
            risk = self.risk(ref)
            self.assertEqual((risk.inherent_proba, risk.inherent_impact), (3, 3), ref)
            self.assertNotIn("Reviewer note", risk.description)

    def test_different_cells_show_no_note(self):
        _, prepared = self.two_rated(I[2])
        self.assertEqual(prepared["reviewer_notes"], [])
