"""S5 (handbook steps 12-15): risk methodology and risk identification on the server-side case. Nothing is
written to platform risk records (Threat, Vulnerability, RiskScenario, RiskAssessment); the only platform record
is the methodology's native ValidationFlow (step 12, decision Q1). Test DB only; the model is a fake."""
import io
import shutil
from pathlib import Path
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


class ScriptedProvider:
    """A fake model that answers from the payload (one asset per call)."""
    def __init__(self, answer):
        self.answer, self.calls = answer, []

    def generate_structured(self, **kw):
        self.calls.append(kw)
        return self.answer(kw["user_payload"])


def scripted(answer):
    return SimpleNamespace(provider=ScriptedProvider(answer),
                           config=SimpleNamespace(model="fake", timeout_seconds=60, max_output_tokens=2000))


def run_all(test, action, case, *, sel, data=None):
    """Calls the action until every asset is processed, as the page does (one asset per request); the last draft."""
    with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=sel):
        draft = test.ok(action=action, case_id=str(case.pk), data=data or {})["draft"]
        while draft["progress"]["done"] < draft["progress"]["total"]:
            draft = test.ok(action=action, case_id=str(case.pk), data=data or {})["draft"]
    return draft


def load_catalogue():
    """The threat catalogue, loaded the way it was loaded live (StoredLibrary.load(), plan section 7i)."""
    from django.conf import settings

    from core.models import StoredLibrary

    from ai_onboarding.handbook_risk import CATALOGUE_URN

    stored = StoredLibrary.objects.filter(urn=CATALOGUE_URN).first()
    if stored is None:
        path = Path(settings.BASE_DIR) / "library" / "libraries" / "intuitem-common-catalog.yaml"
        stored, error = StoredLibrary.store_library_file(path, builtin=True)
        assert stored is not None, error
    assert stored.load() is None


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

    def review(self, case, name, c, i, a):
        from ai_onboarding import handbook_scope as hs
        from core.models import Asset

        asset = Asset.objects.get(name=f"{name} (DUMMY)", folder=self.domain)
        rating = lambda level: {"level": level, "native_value": None, "rationale": f"{name} rated from the profile.",  # noqa
                                "sources": []}
        hs.work_put(self.c.admin, case, "understand", None, f"asset:{asset.pk}",
                    {"kind": "asset", "asset": asset.name, "asset_id": str(asset.pk),
                     "ratings": {"confidentiality": rating(c), "integrity": rating(i), "availability": rating(a)}})
        return asset

    def with_classification(self, reviews=()):
        """Steps 8-11 confirmed through the real service (no governance or document file chosen)."""
        case = self.with_raci()
        for review in reviews:
            self.review(case, *review)
        self.ok(action="assets_draft", case_id=str(case.pk))
        self.ok(action="confirm_assets", case_id=str(case.pk), data={})
        self.ok(action="confirm_criticality_rule", case_id=str(case.pk), data={})
        self.ok(action="classification_draft", case_id=str(case.pk))
        self.ok(action="confirm_classification", case_id=str(case.pk), data={"rows": []})
        case.refresh_from_db()
        return case

    def methodology_fields(self, case):
        draft = self.ok(action="methodology_draft", case_id=str(case.pk))["result"]
        fields = dict(draft["fields"])
        fields["review_frequency"] = "Every year and after a major change"
        fields["levels"] = [{"level": row["level"], "appetite": f"Appetite written by the lead for {row['level']}",
                             "authority": "Executive sponsor", "accepted_by": "sponsor", "urgent": False}
                            for row in fields["levels"]]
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


    def test_who_may_accept_each_level_is_a_structured_choice_with_no_default(self):
        """S7 Q1/Q2 (HB p.12): per level the lead chooses the risk owner, the sponsor or not acceptable; nothing is
        preset; a level to be urgently addressed may be accepted only by the sponsor; the text states both."""
        case = self.with_raci()
        draft, fields = self.methodology_fields(case)
        self.assertEqual({(r["accepted_by"], r["urgent"]) for r in draft["fields"]["levels"]}, {("", False)})
        self.assertEqual([c["key"] for c in draft["accepted_by_choices"]], ["risk_owner", "sponsor", "not_acceptable"])
        missing = {**fields, "levels": [{**x, "accepted_by": ""} if i == 2 else x for i, x in enumerate(fields["levels"])]}
        res = self.call(action="submit_methodology", case_id=str(case.pk), data={"fields": missing})
        self.assertEqual((res.status_code, res.data["code"]), (400, "accepted_by"))
        bad = {**fields, "levels": [{**x, "accepted_by": "risk_owner", "urgent": True} if i == 4 else x
                                    for i, x in enumerate(fields["levels"])]}
        res = self.call(action="submit_methodology", case_id=str(case.pk), data={"fields": bad})
        self.assertEqual((res.status_code, res.data["code"]), (400, "urgent_authority"))
        levels = [{**x, "accepted_by": who, "urgent": i == 4} for i, (x, who) in
                  enumerate(zip(fields["levels"], ["risk_owner", "risk_owner", "risk_owner", "sponsor", "sponsor"]))]
        view = self.ok(action="submit_methodology", case_id=str(case.pk),
                       data={"fields": {**fields, "levels": levels}})["case"]
        notes = view["methodology"]["request_notes"]
        top, high = fields["levels"][4]["level"], fields["levels"][3]["level"]
        self.assertIn(f"- {top}: appetite: Appetite written by the lead for {top}; acceptance authority: Executive "
                      "sponsor; accepted by: the sponsor named in the RACI; to be urgently addressed", notes)
        self.assertIn(f"- {fields['levels'][0]['level']}: appetite: Appetite written by the lead for "
                      f"{fields['levels'][0]['level']}; acceptance authority: Executive sponsor; accepted by: the risk "
                      "owner", notes)
        self.ok(self.sponsor, action="decide", flow_id=view["methodology"]["flow_id"], decision="accept")
        case.refresh_from_db()
        method = hr.methodology_in_force(case)
        self.assertTrue(hr.has_acceptance_rules(method))
        self.assertEqual({k: hr.acceptance_rule(method, top)[k] for k in ("accepted_by", "urgent")},
                         {"accepted_by": "sponsor", "urgent": True})
        self.assertEqual(hr.acceptance_rule(method, high)["accepted_by"], "sponsor")
        # A version approved before S7 holds only the free text: no rule, so step 18 asks for a new version.
        old = {**method, "fields": {**method["fields"], "levels": [{k: v for k, v in x.items()
                                                                   if k not in ("accepted_by", "urgent")}
                                                                  for x in method["fields"]["levels"]]}}
        self.assertFalse(hr.has_acceptance_rules(old))
        self.assertIsNone(hr.acceptance_rule(old, top))

    def test_a_new_methodology_version_is_written_again_and_replaces_the_approved_one_only_once_accepted(self):
        """S6 Q5: the lead writes the real appetite and authority in a new version (no default text); the sponsor
        approves it through ValidationFlow; ratings use the latest approved version only."""
        case = self.with_raci()
        records = risk_records()
        _draft, fields = self.methodology_fields(case)
        first = self.ok(action="submit_methodology", case_id=str(case.pk), data={"fields": fields})["case"]
        res = self.call(action="submit_methodology", case_id=str(case.pk), data={"fields": fields, "new_version": True})
        self.assertEqual((res.status_code, res.data["code"]), (409, "methodology_not_approved"))
        v1 = first["methodology"]["flow_id"]
        self.ok(self.sponsor, action="decide", flow_id=v1, decision="accept")
        # The new version starts with no appetite or authority (the proposal never fills them).
        draft = self.ok(action="methodology_draft", case_id=str(case.pk))["result"]
        self.assertEqual({(r["appetite"], r["authority"]) for r in draft["fields"]["levels"]}, {("", "")})
        res = self.call(action="submit_methodology", case_id=str(case.pk), data={"fields": fields, "new_version": True})
        self.assertEqual((res.status_code, res.data["code"]), (400, "methodology_unchanged"))
        real = {"1 - very low": "Acceptable with risk-owner approval", "2 - low": "Acceptable with risk-owner approval",
                "3 - medium": "Acceptable with risk-owner approval", "4 - high": "Requires treatment",
                "5 - very high": "Not acceptable"}
        who = {"4 - high": "Executive management only", "5 - very high": "Nobody: never accepted"}
        fields2 = {**fields, "levels": [{"level": lv, "appetite": a, "authority": who.get(lv, "The risk owner"),
                                         "accepted_by": "sponsor" if lv in who else "risk_owner",
                                         "urgent": lv == "5 - very high"} for lv, a in real.items()]}
        view = self.ok(action="submit_methodology", case_id=str(case.pk),
                       data={"fields": fields2, "new_version": True})["case"]
        nxt = view["methodology_next"]
        self.assertEqual((nxt["status"], nxt["version"], view["methodology"]["status"]), ("submitted", 2, "accepted"))
        self.assertIn(f"Version 2: replaces the approved methodology {first['methodology']['ref_id']}",
                      nxt["request_notes"])
        self.assertIn("- 4 - high: appetite: Requires treatment; acceptance authority: Executive management only",
                      nxt["request_notes"])
        self.assertTrue(view["methodology_in_force"])
        self.assertEqual(view["methodology_version"], 1)
        self.assertIn("New version 2", view["methodology_reason"])
        case.refresh_from_db()
        self.assertEqual(hr.methodology_in_force(case)["fields"]["levels"], fields["levels"])  # still version 1
        res = self.call(action="submit_methodology", case_id=str(case.pk), data={"fields": fields2, "new_version": True})
        self.assertEqual((res.status_code, res.data["code"]), (409, "methodology_open"))
        approvals = self.ok(self.sponsor, action="get")["approvals"]
        self.assertIn(("methodology_next", nxt["flow_id"]), [(a["kind"], a["flow_id"]) for a in approvals])
        self.ok(self.sponsor, action="decide", flow_id=nxt["flow_id"], decision="accept")
        view = self.ok(action="get", case_id=str(case.pk))["case"]
        self.assertEqual((view["methodology_in_force"], view["methodology_version"]), (True, 2))
        case.refresh_from_db()
        self.assertEqual([r["authority"] for r in hr.methodology_in_force(case)["fields"]["levels"]][3:],
                         ["Executive management only", "Nobody: never accepted"])
        execution = EngagementExecution.objects.get(engagement=case, stage=hr.METHOD_STAGE, batch_key=nxt["ref_id"])
        self.assertEqual((execution.status, execution.prepared_result["version"]), ("committed", 2))
        # A third version: version 2 becomes the current record, version 1 is history.
        fields3 = {**fields2, "review_frequency": "Every year, after a major change and after an incident"}
        view = self.ok(action="submit_methodology", case_id=str(case.pk),
                       data={"fields": fields3, "new_version": True})["case"]
        self.assertEqual((view["methodology"]["ref_id"], view["methodology_next"]["version"],
                          view["previous_methodologies"], view["methodology_version"]),
                         (nxt["ref_id"], 3, 1, 2))
        # Revoking the approved version 2 never brings version 1 back.
        self.ok(self.sponsor, action="decide", flow_id=nxt["flow_id"], decision="revoke", notes="Appetite to revise.")
        view = self.ok(action="get", case_id=str(case.pk))["case"]
        self.assertFalse(view["methodology_in_force"])
        self.assertEqual(risk_records(), records)  # no platform risk record written


class HandbookThreatTests(HandbookRiskBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        load_catalogue()

    def units(self, case):
        hb = case.plan["handbook"]
        assets, rows = hr._require_assets(hb)
        units, org = hr.asset_units(self.c.admin, case, hb, assets, rows)
        return assets, units, org

    def unit(self, units, asset, words):
        return next(u for u in units[asset["id"]] if words in u["text"])

    def test_step_13_follows_the_register_and_the_classification(self):
        case = self.with_raci()
        res = self.call(action="threats_draft", case_id=str(case.pk), data={})
        self.assertEqual((res.status_code, res.data["code"]), (409, "asset_register_required"))

    def test_threats_come_from_the_catalogue_with_a_checked_quote_and_never_as_events_that_happened(self):
        case = self.with_classification(reviews=[("Production wallet database", "4", "3", "3")])
        assets, _units, _org = self.units(case)
        self.assertEqual(len(assets), 20)
        gw, wallet, ad = assets[:3]

        def answer(p):
            name = p["assets"][0]["name"]
            units = p["assets"][0]["units"] + p["organization_units"]

            def item(ref, event, words, why, unit=None, quote=None, **kw):
                out = {"ref": ref, "asset": "A1", "agent": kw.get("agent", "Criminal group"), "event": event,
                       "outcome": kw.get("outcome", "Harm to the asset"), "relevance": "high",
                       "unit": unit or next(u["id"] for u in units if words in u["text"]), "quote": quote or words,
                       "why": why}
                return out
            if name == wallet["name"]:
                return {"threats": [
                    item("ICT-001", "Ransomware encrypts the database", "Production wallet database",
                         "The database holds the wallet data.", outcome="Wallet data unavailable"),
                    item("ICT-005", "Misuse of administrator access", "Production wallet database",
                         "Administrators can change it.", quote="admin console"),
                    item("ICT-001", "Ransomware again", "Production wallet database", "Duplicate of the first.")],
                    "candidates": []}
            if name == gw["name"]:
                return {"threats": [
                    item("ICT-002", "The gateway was attacked last year", "Payment gateway servers", "It processes payments."),
                    item("ICT-003", "Supplier compromise", "Payment gateway servers", "A unit of no one.", unit="U999")],
                    "candidates": []}
            if name == ad["name"]:
                candidate = item("x", "Use of an account not disabled", "Active Directory", "Accounts are managed here.",
                                 agent="Former employee")
                candidate.pop("ref")
                return {"threats": [item("ICT-003", "Supplier access to records", "remote access to customer records",
                                         "A third party has remote access.")],
                        "candidates": [{**candidate, "name": "Former employee keeps access"}]}
            return {"threats": [], "candidates": []}

        before, records = grc_state(), risk_records()
        sel = scripted(answer)
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=sel):
            draft = self.ok(action="threats_draft", case_id=str(case.pk), data={})["draft"]
        self.assertEqual(len(sel.provider.calls), 1)  # one asset per call, one call per request
        payload = sel.provider.calls[0]["user_payload"]
        self.assertEqual(len(payload["catalogue"]), 23)
        self.assertEqual([a["name"] for a in payload["assets"]], [gw["name"]])  # only that asset's data
        self.assertEqual(draft["progress"], {"done": 1, "total": 20, "current": [gw["name"]]})
        res = self.call(action="confirm_threats", case_id=str(case.pk), data={})
        self.assertEqual((res.status_code, res.data["code"]), (409, "threats_pending"))
        draft = run_all(self, "threats_draft", case, sel=sel)  # the page calls again until every asset is done
        self.assertEqual(len(sel.provider.calls), 20)
        self.assertTrue(all(len(c["user_payload"]["assets"]) == 1 for c in sel.provider.calls))
        # The schema is enforced while the model writes (opt-in of steps 13-15 only).
        self.assertTrue(all(c["constrain_output"] is True for c in sel.provider.calls))
        rows = {r["asset_id"]: r for r in draft["rows"]}
        kept = rows[wallet["id"]]["threats"]
        self.assertEqual([(t["threat"]["ref_id"], t["candidate"]) for t in kept], [("ICT-001", False)])
        self.assertEqual((kept[0]["agent"], kept[0]["event"], kept[0]["outcome"]),
                         ("Criminal group", "Ransomware encrypts the database", "Wallet data unavailable"))
        self.assertFalse(rows[wallet["id"]]["criticality_pending"])  # rated in step 11
        self.assertTrue(rows[gw["id"]]["criticality_pending"])  # Q6: not rated, still processed
        self.assertEqual(rows[gw["id"]]["threats"], [])
        ad_threats = rows[ad["id"]]["threats"]
        self.assertEqual([(t["name"], t["candidate"]) for t in ad_threats],
                         [("Third-Party / Supply Chain Attacks", False), ("Former employee keeps access", True)])
        self.assertTrue(ad_threats[1]["state"].startswith("candidate: not in the threat catalogue"))
        self.assertEqual(ad_threats[0]["source"]["kind"], "third party (platform record)")
        removed = sorted(r["reason"] for row in draft["rows"] for r in row["removed"])
        self.assertEqual(removed, ["claims_it_happened", "duplicate", "quote_not_in_source", "unit_not_supplied"])
        # R2: a restart reuses every stored asset result, no model call.
        again = scripted(lambda p: {"threats": [], "candidates": []})
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=again):
            redo = self.ok(action="threats_draft", case_id=str(case.pk), data={"restart": True})["draft"]
        self.assertEqual((again.provider.calls, redo["progress"]["done"]), ([], 20))
        ad_key = f"{ad['id']}:1"
        saved = self.ok(action="confirm_threats", case_id=str(case.pk),
                        data={"keep_candidates": [ad_key], "relevance": {f"{wallet['id']}:0": "medium"}})["result"]
        self.assertEqual([(t["key"], t["name"], t["relevance"]) for t in saved["threats"]],
                         [("T-001", "Ransomware", "medium"), ("T-002", "Third-Party / Supply Chain Attacks", "high"),
                          ("T-003", "Former employee keeps access", "high")])
        self.assertTrue(saved["threats"][2]["state"].startswith("candidate"))
        self.assertEqual(saved["findings"], [])
        dropped = self.ok(action="confirm_threats", case_id=str(case.pk), data={})["result"]
        self.assertEqual((dropped["version"], len(dropped["threats"])), (2, 2))  # candidates not kept by default
        self.assertEqual(EngagementExecution.objects.filter(engagement=case, stage=hr.THREAT_STAGE).count(), 2)
        self.assertEqual(grc_state(), before)
        self.assertEqual(risk_records(), records)


    def test_a_failed_call_is_retried_with_its_reason_then_the_asset_needs_review_and_the_run_goes_on(self):
        import json

        from ai_onboarding.llm_errors import AiProviderExecutionError

        case = self.with_classification()
        assets, _units, _org = self.units(case)
        gw, wallet = assets[0], assets[1]
        seen = {}

        def answer(p):
            name = p["assets"][0]["name"]
            seen.setdefault(name, []).append(p.get("previous_answer_refused"))
            if name == gw["name"]:  # no answer, twice
                raise AiProviderExecutionError("ai_provider_request_failed", "The request timed out.")
            if name == wallet["name"] and len(seen[name]) == 1:  # off the schema once
                return {"threats": [{"ref": "ICT-001"}], "candidates": []}
            return {"threats": [], "candidates": []}

        before, records = grc_state(), risk_records()
        draft = run_all(self, "threats_draft", case, sel=scripted(answer))  # every request answers 200
        self.assertEqual((len(seen[gw["name"]]), len(seen[wallet["name"]])), (2, 2))
        self.assertEqual(sum(len(v) for v in seen.values()), 22)  # 18 assets once, two assets twice
        self.assertIsNone(seen[wallet["name"]][0])
        self.assertIn("threats/0", seen[wallet["name"]][1])  # the retry carries the reason; the task is unchanged
        self.assertIn("ai_provider_request_failed", seen[gw["name"]][1])
        rows = {r["asset_id"]: r for r in draft["rows"]}
        self.assertEqual((rows[gw["id"]]["needs_review"], rows[gw["id"]]["done"]), (True, True))
        self.assertEqual(draft["needs_review"], [gw["name"]])
        self.assertTrue(all(r["done"] for r in draft["rows"]))  # the run went on with every other asset
        self.assertEqual(draft["progress"]["done"], 20)
        self.assertNotIn("timed out", json.dumps(draft))  # the user never sees an AI error
        saved = self.ok(action="confirm_threats", case_id=str(case.pk), data={})["result"]
        self.assertEqual(saved["needs_review"], [gw["name"]])
        # "Start again" tries the asset that needs review again (its result was never stored); the rest is reused.
        again = scripted(lambda p: {"threats": [], "candidates": []})
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=again):
            redo = self.ok(action="threats_draft", case_id=str(case.pk), data={"restart": True})["draft"]
        self.assertEqual([c["user_payload"]["assets"][0]["name"] for c in again.provider.calls], [gw["name"]])
        self.assertEqual((redo["needs_review"], redo["progress"]["done"]), ([], 20))
        self.assertEqual(grc_state(), before)
        self.assertEqual(risk_records(), records)


    def test_every_failed_call_is_logged_on_the_server_with_its_failure_reason(self):
        from ai_onboarding.llm_errors import AiProviderExecutionError

        case = self.with_classification()
        assets, _units, _org = self.units(case)
        gw = assets[0]

        def answer(p):
            if p["assets"][0]["name"] == gw["name"]:
                raise AiProviderExecutionError("local_ai_provider_schema_mismatch", "The AI response does not match.")
            return {"threats": [], "candidates": []}

        with patch.object(hr, "logger") as log:
            draft = run_all(self, "threats_draft", case, sel=scripted(answer))
        failed = [c for c in log.warning.call_args_list if c.args == ("handbook_ai_call_failed",)]
        self.assertEqual([(c.kwargs["step"], c.kwargs["asset"], c.kwargs["attempt"], c.kwargs["failure_reason"],
                           c.kwargs["next"]) for c in failed],
                         [("hb13", gw["name"], 1, "local_ai_provider_schema_mismatch", "retry"),
                          ("hb13", gw["name"], 2, "local_ai_provider_schema_mismatch", "needs review")])
        self.assertEqual(draft["needs_review"], [gw["name"]])  # logged, not shown


class HandbookWeaknessTests(HandbookRiskBase):
    def draft(self, case):
        with patch("ai_onboarding.pre_assessment_views.provider_selection", side_effect=AssertionError("no model")):
            return self.ok(action="weaknesses_draft", case_id=str(case.pk))["result"]

    def test_the_report_is_reconciled_with_the_records_by_cve_and_no_record_is_changed(self):
        case = self.with_classification()
        before, records = grc_state(), risk_records()
        draft = self.draft(case)
        self.assertEqual((draft["reference_date"], draft["scan_files"]), ("2026-12-01", ["vulnerability_scan_2026-11.csv"]))
        by_ref = {i["record"]["ref_id"]: i for i in draft["items"] if i["record"]}
        expected = {"CVE-2025-21298": ("Matches VS-001; status unchanged", "supported", False, False),
                    "CVE-2025-0282": ("Recorded as mitigated; the measure is not evidenced", "reported", False, True),
                    "CVE-2024-6387": ("Recorded as fixed; the scan of 2026-11-28 shows it open", "supported", True, False),
                    "CVE-2026-47200": ("Matches VS-013; no action", "remediated", False, False),
                    "V-06": ("Recorded as fixed; not re-verified: no supplied file covers it", "remediated", False, True)}
        self.assertEqual({k: (by_ref[k]["outcome"], by_ref[k]["hb_state"], bool(by_ref[k]["proposal"]),
                              bool(by_ref[k]["request"])) for k in expected}, expected)
        self.assertEqual(by_ref["CVE-2024-6387"]["proposal"]["to"], "exploitable")
        new = [i for i in draft["items"] if i["kind"] == "scan_new"]
        self.assertEqual([(i["evidence"][0]["cve_id"], i["proposal"]["to"], i["asset"]) for i in new],
                         [("CVE-2025-24813", "potential", "asset to confirm (host tick-app-01)")])
        groups = [i for i in draft["items"] if i["kind"] == "scan_group"]
        self.assertEqual(sum(len(g["evidence"]) for g in groups), 28)  # Q3: the 28 non-critical open rows
        self.assertEqual(len({g["asset"] for g in groups}), len(groups))  # one weakness per asset
        self.assertTrue(all(g["hb_state"] == "reported" for g in groups))
        self.assertIn("tick-app-01", draft["hosts_to_confirm"])
        self.assertEqual(sorted(draft["host_links"]), ["db-wallet-01", "gw-app-01", "gw-app-02", "vpn-gw-01"])
        self.assertEqual(draft["host_links"]["gw-app-01"], "Payment gateway servers (DUMMY)")
        # Departures against accounts (Q4): a weakness that requires testing, not a finding.
        leavers = next(i for i in draft["items"] if i["kind"] == "record_comparison")
        self.assertTrue(leavers["description"].startswith("Former personnel may retain access: 3 of 12 people who "
                                                          "left by 2026-12-01 still have an enabled account"))
        self.assertTrue(leavers["outcome"].startswith("Requires testing"))
        self.assertEqual(sorted(e["departure_row"]["row"] for e in leavers["evidence"]), [4, 8, 12])
        self.assertEqual(sorted(e["account_row"]["row"] for e in leavers["evidence"]), [71, 119, 121])
        self.assertEqual(draft["reused"], {"scan": False, "leavers": False})
        self.assertEqual(self.draft(case)["reused"], {"scan": True, "leavers": True})  # R2
        case.refresh_from_db()
        self.assertEqual({v["step"] for k, v in case.plan["handbook"]["results"].items() if k.startswith("hb14")},
                         {"hb14scan", "hb14leavers"})
        # Confirmation: a changed status needs a reason; "verified" needs evidence.
        v06 = by_ref["V-06"]["key"]
        res = self.call(action="confirm_weaknesses", case_id=str(case.pk), data={"states": {v06: "disproved"}})
        self.assertEqual((res.status_code, res.data["code"]), (400, "reason"))
        res = self.call(action="confirm_weaknesses", case_id=str(case.pk),
                        data={"states": {v06: "verified"}, "notes": {v06: "Checked with the IT lead."}})
        self.assertEqual((res.status_code, res.data["code"]), (400, "weakness_state"))
        saved = self.ok(action="confirm_weaknesses", case_id=str(case.pk), data={})["result"]
        self.assertEqual(len(saved["items"]), len(draft["items"]))
        self.assertEqual([r["key"] for r in saved["requests"]], ["W14-1", "W14-2", "W14-3"])
        self.assertEqual({r["step"] for r in saved["requests"]}, {14})
        self.assertEqual(sorted(p["kind"] for p in saved["proposals"]), ["new_record", "status_change"])
        self.assertEqual(saved["findings"], [])
        self.assertEqual(grc_state(), before)
        self.assertEqual(risk_records(), records)

    def test_ai_hypotheses_come_from_the_picked_files_with_checked_quotes_and_a_status_set_by_code(self):
        from ai_onboarding import handbook_current as hcur
        from core.models import Evidence

        case = self.with_classification()
        self.draft(case)
        register = Evidence.objects.get(name=next(f[1] for f in ds.FILES if f[0] == "supplier_register.xlsx"),
                                        folder=self.domain)
        units, _files = hcur._read_units([register])
        nile = next(u for u in units if "Nile Contact Center" in u["text"])
        case.refresh_from_db()
        hb = case.plan["handbook"]
        obs = hr.s4_observation_units(hb)
        self.assertTrue(obs and obs[0]["id"] == "S1")
        groups = hr.hypothesis_groups(units + obs, hr._require_assets(hb)[0])
        by_name = {g["asset_name"]: g for g in groups}
        # Only that asset's data: the Nile row names the customer records; a row naming no asset is organization-wide.
        self.assertIn(nile["id"], [u["id"] for u in by_name["Customer records (DUMMY)"]["units"]])
        self.assertIn("Payroll data (DUMMY)", by_name)
        obs_group = next(g for g in groups if any(u["id"] == "S1" for u in g["units"]))

        def w(text, unit, quote, why):
            return {"weakness": text, "unit": unit, "quote": quote, "why": why}

        def answer(p):
            ids = {u["id"]: u for u in p["units"]}
            out = []
            if p["asset"] == "Customer records (DUMMY)":
                out += [w("The call center supplier with access to customer records has no security clauses and no NDA.",
                          nile["id"], "Nile Contact Center", "The register row shows No for clauses and NDA."),
                        w("Supplier contracts are weak.", nile["id"], "weak supplier contracts", "Not in the unit."),
                        w("Missing NDA is verified for the supplier.", nile["id"], "Nile Contact Center",
                          "Settled wording.")]
            if p["asset"] == "Payroll data (DUMMY)":
                u = p["units"][0]
                out.append(w("Payroll data was breached through the supplier.", u["id"], " ".join(u["text"].split()[:3]),
                             "Occurrence."))
            if p["asset"] == obs_group["asset_name"] and "S1" in ids:
                out.append(w("No owner is recorded for this item.", "S1", " ".join(ids["S1"]["text"].split()[:3]),
                             "Step 10 observation."))
            return {"weaknesses": out}

        before, records = grc_state(), risk_records()
        sel = scripted(answer)
        hyp = run_all(self, "propose_weaknesses", case, sel=sel, data={"evidence_ids": [str(register.pk)]})
        self.assertEqual(len(sel.provider.calls), len(groups))  # one asset (or a few organization-wide units) per call
        self.assertTrue(all(c["constrain_output"] is True for c in sel.provider.calls))
        self.assertTrue(all(len(c["user_payload"]["units"]) <= max(hr.ORG_CHUNK, len(by_name["Customer records (DUMMY)"]["units"]))
                            for c in sel.provider.calls if c["user_payload"]["asset"] == hr.ORGANIZATION_WIDE))
        self.assertEqual(sorted((h["asset"], h["hb_state"]) for h in hyp["items"]),
                         sorted([("Customer records (DUMMY)", "reported"), (obs_group["asset_name"], "suspected")]))
        reported = next(h for h in hyp["items"] if h["hb_state"] == "reported")
        self.assertEqual(reported["evidence"][0]["source"]["file_name"], "supplier_register.xlsx")
        self.assertTrue(reported["request"].endswith("Provide the records that confirm or disprove it (HB p.14)."))
        self.assertEqual(sorted(r["reason"] for r in hyp["removed"]),
                         ["claims_it_happened", "claims_it_is_settled", "quote_not_in_source"])
        again = scripted(lambda p: {"weaknesses": []})
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=again):
            res = self.ok(action="propose_weaknesses", case_id=str(case.pk),
                          data={"evidence_ids": [str(register.pk)], "restart": True})
        self.assertEqual((again.provider.calls, res["draft"]["reused"], len(res["draft"]["items"])), ([], True, 2))  # R2
        self.draft(case)  # preparing the code part again keeps the hypotheses
        suspected = next(h["key"] for h in hyp["items"] if h["hb_state"] == "suspected")
        saved = self.ok(action="confirm_weaknesses", case_id=str(case.pk), data={"drop": [suspected]})["result"]
        ai = [i for i in saved["items"] if i.get("origin") == "ai"]
        self.assertEqual([(i["asset"], i["hb_state"]) for i in ai], [("Customer records (DUMMY)", "reported")])
        self.assertEqual(len(saved["requests"]), 4)  # V-02, V-06, departures, and the hypothesis
        self.assertEqual(saved["findings"], [])
        self.assertEqual(grc_state(), before)
        self.assertEqual(risk_records(), records)


    def test_one_group_that_keeps_failing_needs_review_and_the_other_groups_are_done(self):
        import json

        from ai_onboarding.llm_errors import AiProviderExecutionError
        from core.models import Evidence

        case = self.with_classification()
        self.draft(case)
        register = Evidence.objects.get(name=next(f[1] for f in ds.FILES if f[0] == "supplier_register.xlsx"),
                                        folder=self.domain)
        calls = []

        def answer(p):
            calls.append(p["asset"])
            if p["asset"] == "Customer records (DUMMY)":
                raise AiProviderExecutionError("local_ai_provider_schema_mismatch", "The AI response does not match.")
            return {"weaknesses": []}

        hyp = run_all(self, "propose_weaknesses", case, sel=scripted(answer), data={"evidence_ids": [str(register.pk)]})
        self.assertEqual(calls.count("Customer records (DUMMY)"), 2)
        self.assertEqual(hyp["needs_review"], ["Customer records (DUMMY)"])
        self.assertEqual(hyp["progress"]["done"], hyp["progress"]["total"])
        self.assertEqual(len(calls), hyp["progress"]["total"] + 1)  # every other group once
        self.assertNotIn("does not match", json.dumps(hyp))
        saved = self.ok(action="confirm_weaknesses", case_id=str(case.pk), data={})["result"]
        self.assertEqual(saved["findings"], [])


class PayloadProvider:
    """A fake model that answers step 13 from the payload: the given catalogue threats for the named assets."""
    def __init__(self, picks):
        self.picks, self.calls = picks, []

    def generate_structured(self, **kw):
        self.calls.append(kw)
        p = kw["user_payload"]
        out = []
        for a in p["assets"]:
            for ref, words, event in self.picks.get(a["name"], []):
                unit = next(u for u in a["units"] + p["organization_units"] if words in u["text"])
                out.append({"ref": ref, "asset": a["key"], "agent": "Criminal group", "event": event,
                            "outcome": "Harm to the asset", "relevance": "high", "unit": unit["id"], "quote": words,
                            "why": "The unit names the asset."})
        return {"threats": out, "candidates": []}


class HandbookScenarioTests(HandbookRiskBase):
    draft = HandbookWeaknessTests.draft

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        load_catalogue()

    def confirmed_steps_13_14(self):
        """Steps 13 and 14 confirmed through the real service: three assets with threats, the code weaknesses and
        the supplier hypothesis on the customer records."""
        from ai_onboarding import handbook_current as hcur
        from core.models import Evidence

        case = self.with_classification(reviews=[("Customer records", "4", "3", "2")])
        picks = {"Customer records (DUMMY)": [
                     ("ICT-003", "remote access to customer records", "A supplier with remote access exposes the records"),
                     ("ICT-001", "Customer records", "Ransomware encrypts the customer records")],
                 "Active Directory (DUMMY)": [("ICT-005", "Active Directory", "A former employee uses an open account")],
                 "Production wallet database (DUMMY)": [
                     ("ICT-001", "Production wallet database", "Ransomware encrypts the wallet database")]}
        sel = SimpleNamespace(provider=PayloadProvider(picks),
                              config=SimpleNamespace(model="fake", timeout_seconds=60, max_output_tokens=2000))
        run_all(self, "threats_draft", case, sel=sel)
        threats = self.ok(action="confirm_threats", case_id=str(case.pk), data={})["result"]["threats"]
        self.draft(case)
        register = Evidence.objects.get(name=next(f[1] for f in ds.FILES if f[0] == "supplier_register.xlsx"),
                                        folder=self.domain)
        units, _files = hcur._read_units([register])
        nile = next(u for u in units if "Nile Contact Center" in u["text"])
        hyp = {"weaknesses": [{"weakness": "The call center supplier with access to customer records has no "
                               "security clauses and no NDA.", "unit": nile["id"], "quote": "Nile Contact Center",
                               "why": "The register row shows No for both."}]}
        run_all(self, "propose_weaknesses", case, data={"evidence_ids": [str(register.pk)]},
                sel=scripted(lambda p: hyp if p["asset"] == "Customer records (DUMMY)" else {"weaknesses": []}))
        case.refresh_from_db()
        wd = case.plan["handbook"]["weaknesses_draft"]
        leavers_key = next(x["key"] for x in wd["items"] if x["kind"] == "record_comparison")
        ad_id = next(a["id"] for a in wd["register_assets"] if a["name"] == "Active Directory (DUMMY)")
        # The lead confirms the asset of the departures comparison (code never guesses it, Q2).
        weak = self.ok(action="confirm_weaknesses", case_id=str(case.pk),
                       data={"assets": {leavers_key: ad_id}})["result"]["items"]
        t = {(x["asset"], x["threat"]["ref_id"]): x["key"] for x in threats}
        w = {"supplier": next(x["id"] for x in weak if x.get("origin") == "ai"),
             "leavers": next(x["id"] for x in weak if x["kind"] == "record_comparison"),
             "wallet": next(x["id"] for x in weak if x["asset"] == "Production wallet database (DUMMY)")}
        case.refresh_from_db()
        return case, t, w

    def test_step_15_needs_confirmed_threats_and_weaknesses(self):
        case = self.with_classification()
        res = self.call(action="scenarios_draft", case_id=str(case.pk))
        self.assertEqual((res.status_code, res.data["code"]), (409, "threats_required"))

    def test_scenarios_link_confirmed_keys_in_the_handbook_formula_and_reuse_the_existing_register(self):
        from ai_onboarding import handbook_current as hcur

        case, t, w = self.confirmed_steps_13_14()
        cr, ad, wallet = "Customer records (DUMMY)", "Active Directory (DUMMY)", "Production wallet database (DUMMY)"
        reqs = [r["ref_id"] for r in hcur.requirement_index(case).values() if "supplier" in r["name"].lower()][:2]
        self.assertEqual(len(reqs), 2)

        def scen(threat, weakness, summary, existing="new"):
            return {"threat": t[threat], "weakness": w[weakness], "summary": summary,
                    "consequence": "exposure of customer data and regulatory penalties",
                    "existing": existing, "why": "The supplier has remote access to the records."}

        # An existing step 9 clause mapping of the very row the supplier weakness cites, and one of another row.
        hb = case.plan["handbook"]
        supplier = next(x for x in hb["weaknesses"]["items"] if x["id"] == w["supplier"])
        src = dict(supplier["evidence"][0]["source"])
        file_name = src.pop("file_name")
        other = {k: (f"{v}9" if isinstance(v, str) else v + 900) for k, v in src.items()}
        hb.setdefault("documents", {})["mapping"] = [
            {"ref_id": reqs[0], "quote": "x", "state": "preliminary",
             "source": {"evidence_id": "e", "file_name": file_name, "locator": src}},
            {"ref_id": reqs[1], "quote": "y", "state": "preliminary",
             "source": {"evidence_id": "e", "file_name": file_name, "locator": other}}]
        case.save(update_fields=["plan"])

        def answer(p):
            name = p["asset"]["name"]
            if name == cr:
                return {"scenarios": [
                    scen((cr, "ICT-003"), "supplier", "Customer data exposure through the outsourced call center"),
                    scen((cr, "ICT-003"), "supplier", "Same scenario again"),
                    scen((cr, "ICT-001"), "supplier", "Customer data was breached by the call center"),
                    scen((cr, "ICT-001"), "supplier", "Ransomware on the records", existing="R-03"),
                    scen((cr, "ICT-001"), "supplier", "Theft of a laptop exposes customer data (DUMMY)")]}
            if name == ad:
                return {"scenarios": [scen((ad, "ICT-005"), "leavers", "Former personnel keep access", existing="R-01")]}
            return {"scenarios": []}

        before, records = grc_state(), risk_records()
        sel = scripted(answer)
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=sel):
            first = self.ok(action="scenarios_draft", case_id=str(case.pk))["draft"]
        self.assertEqual(len(sel.provider.calls), 1)  # one asset per call, one call per request
        payload = sel.provider.calls[0]["user_payload"]
        self.assertEqual(payload["asset"]["name"], wallet)  # only that asset's threats and weaknesses
        self.assertNotIn("requirements", payload)  # the AI does not pick requirements
        self.assertNotIn("requirements", sel.provider.calls[0]["json_schema"]["properties"]["scenarios"]["items"][
            "properties"])
        self.assertEqual([x["key"] for x in payload["threats"]], [t[(wallet, "ICT-001")]])
        wallet_id = next(x["asset_id"] for x in case.plan["handbook"]["threats"]["threats"] if x["asset"] == wallet)
        items = case.plan["handbook"]["weaknesses"]["items"]
        own = [x["id"] for x in items if x.get("asset_id") == wallet_id]
        self.assertEqual(sorted(x["id"] for x in payload["weaknesses"]), sorted(own))  # the asset's own only
        self.assertIn(w["wallet"], own)
        self.assertNotIn(w["leavers"], own)  # confirmed as Active Directory's by the lead
        self.assertEqual(first["progress"], {"done": 1, "total": 3, "current": [wallet]})
        res = self.call(action="confirm_scenarios", case_id=str(case.pk), data={})
        self.assertEqual((res.status_code, res.data["code"]), (409, "scenarios_pending"))
        draft = run_all(self, "scenarios_draft", case, sel=sel)
        self.assertEqual(len(sel.provider.calls), 3)
        self.assertTrue(all(c["constrain_output"] is True for c in sel.provider.calls))
        assetless = {x["id"] for x in items if not x.get("asset_id")}
        self.assertTrue(assetless)
        self.assertFalse(assetless & {x["id"] for c in sel.provider.calls for x in c["user_payload"]["weaknesses"]})
        self.assertEqual({x["id"] for x in draft["waiting_for_asset"]}, assetless)
        self.assertEqual({x["state"] for x in draft["waiting_for_asset"]}, {hr.WAITING_FOR_ASSET})
        self.assertEqual([p["key"] for p in draft["prior"]], ["R-01", "R-02", "R-03", "R-05", "R-06", "R-07",
                                                             "R-08", "R-09"])  # R-04 has no record
        self.assertEqual(sorted(r["reason"] for r in draft["removed"]),
                         ["already_in_the_existing_register", "asset_not_in_existing_scenario", "claims_it_happened",
                          "duplicate"])
        [item] = draft["items"]
        self.assertEqual((item["asset"], item["existing"]), (cr, "new"))
        self.assertEqual(item["statement"], "A supplier with remote access exposes the records could affect "
                         "Customer records (DUMMY) because of The call center supplier with access to customer records "
                         "has no security clauses and no NDA, resulting in exposure of customer data and regulatory "
                         "penalties.")
        # Code attaches the requirement of the existing clause link of the same row only (not in the handbook).
        self.assertEqual([r["ref_id"] for r in item["requirements"]], [reqs[0]])
        self.assertEqual((item["requirements"][0]["state"], item["requirements_state"]), ("preliminary", "preliminary"))
        self.assertTrue(item["requirements"][0]["basis"].startswith("step 9 clause mapping of the same clause"))
        self.assertIn("Not in the handbook", draft["requirements_note"])
        self.assertIn("not verified", " ".join(item["assumptions"]))
        self.assertTrue(item["owner"])
        self.assertTrue(item["owner_note"])
        self.assertFalse(item["criticality_pending"])  # rated in step 11
        [link] = draft["links"]
        self.assertEqual((link["existing"], link["asset"], link["threat"]["key"], link["weakness"]["id"]),
                         ("R-01", ad, t[(ad, "ICT-005")], w["leavers"]))
        self.assertTrue(link["criticality_pending"])  # Q6: not rated, still linked
        self.assertEqual((link["requirements"], link["requirements_state"]), ([], hr.TO_BE_LINKED))  # no link exists
        again = scripted(lambda p: {"scenarios": []})
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=again):
            redo = self.ok(action="scenarios_draft", case_id=str(case.pk), data={"restart": True})["draft"]
        self.assertEqual((again.provider.calls, redo["reused"], len(redo["items"])), ([], True, 1))  # R2
        res = self.ok(action="confirm_scenarios", case_id=str(case.pk), data={})["result"]
        self.assertEqual((len(res["scenarios"]), res["links"]), (1, []))  # Q8: a link is kept only when accepted
        saved = self.ok(action="confirm_scenarios", case_id=str(case.pk), data={"accept_links": ["L1"]})["result"]
        self.assertEqual((saved["version"], saved["scenarios"][0]["id"], saved["scenarios"][0]["rating"]),
                         (2, "RS-001", "not rated (step 17)"))
        self.assertEqual([(e["key"], [x["threat"] for x in e["links"]]) for e in saved["existing"]][:2],
                         [("R-01", [t[(ad, "ICT-005")]]), ("R-02", [])])
        [req] = saved["requests"]
        self.assertEqual((req["key"], req["step"], saved["scenarios"][0]["request_key"]), ("R15-1", 15, "R15-1"))
        for q in hr.SIX_QUESTIONS:
            self.assertIn(q, req["text"])
        self.assertEqual(saved["findings"], [])
        self.assertEqual(EngagementExecution.objects.filter(engagement=case, stage=hr.SCEN_STAGE).count(), 2)
        self.assertEqual(grc_state(), before)
        self.assertEqual(risk_records(), records)

    def test_one_asset_that_keeps_failing_needs_review_and_the_register_can_still_be_confirmed(self):
        from ai_onboarding.llm_errors import AiProviderExecutionError

        case, t, w = self.confirmed_steps_13_14()
        cr, ad = "Customer records (DUMMY)", "Active Directory (DUMMY)"

        def answer(p):
            if p["asset"]["name"] == ad:
                raise AiProviderExecutionError("ai_provider_request_failed", "The request timed out.")
            if p["asset"]["name"] == cr:
                return {"scenarios": [{"threat": t[(cr, "ICT-003")], "weakness": w["supplier"],
                                       "summary": "Customer data exposure through the outsourced call center",
                                       "consequence": "exposure of customer data",
                                       "existing": "new", "why": "The call center has remote access."}]}
            return {"scenarios": []}

        sel = scripted(answer)
        draft = run_all(self, "scenarios_draft", case, sel=sel)
        self.assertEqual(len(sel.provider.calls), 4)  # wallet, customer records once; Active Directory twice
        self.assertEqual((draft["needs_review"], draft["progress"]["done"], len(draft["items"])), ([ad], 3, 1))
        saved = self.ok(action="confirm_scenarios", case_id=str(case.pk), data={})["result"]
        self.assertEqual((saved["needs_review"], [s["asset"] for s in saved["scenarios"]]), ([ad], [cr]))

    def test_a_weakness_without_a_confirmed_asset_never_reaches_the_ai_until_a_person_confirms_its_asset(self):
        case, t, w = self.confirmed_steps_13_14()
        hb = case.plan["handbook"]
        v04 = next(x for x in hb["weaknesses"]["items"] if x["kind"] == "scan_new")
        self.assertIsNone(v04["asset_id"])  # "asset to confirm (host ...)": never guessed
        sel = scripted(lambda p: {"scenarios": []})
        draft = run_all(self, "scenarios_draft", case, sel=sel)
        sent = {x["id"] for c in sel.provider.calls for x in c["user_payload"]["weaknesses"]}
        self.assertNotIn(v04["id"], sent)
        self.assertIn(v04["id"], {x["id"] for x in draft["waiting_for_asset"]})
        saved = self.ok(action="confirm_scenarios", case_id=str(case.pk), data={})["result"]
        self.assertIn(v04["id"], {x["id"] for x in saved["waiting_for_asset"]})
        # Only for a weakness that has no asset, and only an asset of the register.
        wd = hb["weaknesses_draft"]
        key = next(x["key"] for x in wd["items"] if x["kind"] == "scan_new")
        wallet = next(x for x in wd["items"] if x["asset"] == "Production wallet database (DUMMY)")
        for bad in ({wallet["key"]: wallet["asset_id"]}, {key: "not-an-asset"}):
            res = self.call(action="confirm_weaknesses", case_id=str(case.pk), data={"assets": bad})
            self.assertEqual((res.status_code, res.data["code"]), (400, "weakness_asset"))
        # The lead confirms its asset (step 14, new version): it enters step 15 for that asset only.
        leavers_key = next(x["key"] for x in wd["items"] if x["kind"] == "record_comparison")
        ad = next(a for a in wd["register_assets"] if a["name"] == "Active Directory (DUMMY)")
        res = self.ok(action="confirm_weaknesses", case_id=str(case.pk),
                      data={"assets": {key: wallet["asset_id"], leavers_key: ad["id"]}})["result"]
        row = next(x for x in res["items"] if x["kind"] == "scan_new")
        self.assertEqual((row["asset_id"], row["asset_set_by"]), (wallet["asset_id"], "the assessment lead"))
        self.assertIn("was: asset to confirm", row["asset_link"])
        self.assertNotIn(row["id"], res["waiting_for_asset"])
        again = scripted(lambda p: {"scenarios": []})
        draft = run_all(self, "scenarios_draft", case, sel=again)
        by_asset = {c["user_payload"]["asset"]["name"]: {x["id"] for x in c["user_payload"]["weaknesses"]}
                    for c in again.provider.calls}
        self.assertIn(row["id"], by_asset["Production wallet database (DUMMY)"])
        self.assertFalse(any(row["id"] in v for k, v in by_asset.items() if k != "Production wallet database (DUMMY)"))
        self.assertNotIn(row["id"], {x["id"] for x in draft["waiting_for_asset"]})

    def test_the_lead_adds_a_catalogue_threat_to_an_asset_and_confirms_a_new_version(self):
        from django.utils import timezone

        case, t, w = self.confirmed_steps_13_14()
        cr = "Customer records (DUMMY)"
        v1 = case.plan["handbook"]["threats"]["threats"]
        cr_id = next(x["asset_id"] for x in v1 if x["asset"] == cr)
        view = self.ok(action="get", case_id=str(case.pk))["case"]
        self.assertEqual(len(view["threat_choices"]), 23)  # the loaded catalogue only
        for bad in ([{"asset_id": cr_id, "threat": "Aliens land on the data center"}],
                    [{"asset_id": "not-an-asset", "threat": "ICT-002"}],
                    [{"asset_id": cr_id, "threat": "ICT-003"}],  # already listed for this asset
                    "ICT-002"):
            res = self.call(action="confirm_threats", case_id=str(case.pk), data={"add": bad})
            self.assertEqual((res.status_code, res.data["code"]), (400, "threat_add"))
        res = self.ok(action="confirm_threats", case_id=str(case.pk),
                      data={"add": [{"asset_id": cr_id, "threat": "ICT-002", "relevance": "high"}]})["result"]
        [added] = [x for x in res["threats"] if x.get("added_by")]
        self.assertEqual((res["version"], res["added_by_lead"], added["asset"], added["threat"]["ref_id"],
                          added["candidate"], added["relevance"], added["quote"]),
                         (2, 1, cr, "ICT-002", False, "high", None))
        self.assertEqual(added["state"], f"added by the assessment lead on {timezone.localdate().isoformat()}")
        self.assertEqual([(x["key"], x["ref"]) for x in res["threats"] if not x.get("added_by")],
                         [(x["key"], x["ref"]) for x in v1])  # the confirmed threats keep their keys
        sel = scripted(lambda p: {"scenarios": []})
        run_all(self, "scenarios_draft", case, sel=sel)
        [call] = [c for c in sel.provider.calls if c["user_payload"]["asset"]["name"] == cr]
        self.assertIn(added["key"], [x["key"] for x in call["user_payload"]["threats"]])  # step 15 uses it

    def test_the_lead_adds_a_scenario_by_hand_without_ai(self):
        from django.utils import timezone

        from ai_onboarding import handbook_current as hcur

        case, t, w = self.confirmed_steps_13_14()
        cr, ad = "Customer records (DUMMY)", "Active Directory (DUMMY)"
        ai = {"threat": t[(cr, "ICT-003")], "weakness": w["supplier"], "summary": "Customer data exposure via the call center",
              "consequence": "exposure of customer data", "existing": "new", "why": "Remote access."}
        [d1] = run_all(self, "scenarios_draft", case,
                       sel=scripted(lambda p: {"scenarios": [ai]} if p["asset"]["name"] == cr else {"scenarios": []}))["items"]
        hb = case.plan["handbook"]
        cr_id = next(x["asset_id"] for x in hb["threats"]["threats"] if x["asset"] == cr)
        v04 = next(x["id"] for x in hb["weaknesses"]["items"] if x["kind"] == "scan_new")
        ref = next(iter(hcur.requirement_index(case).values()))["ref_id"]
        before, records, calls = grc_state(), risk_records(), []
        for bad in ([{"asset_id": cr_id, "threat": t[(ad, "ICT-005")], "weakness": w["supplier"]}],  # another asset's
                    [{"asset_id": cr_id, "threat": t[(cr, "ICT-001")], "weakness": w["leavers"]}],  # threat / weakness
                    [{"asset_id": cr_id, "threat": t[(cr, "ICT-001")], "weakness": v04}],  # no confirmed asset
                    [{"asset_id": cr_id, "threat": t[(cr, "ICT-003")], "weakness": w["supplier"]}],  # = D1
                    [{"asset_id": cr_id, "threat": t[(cr, "ICT-001")], "weakness": w["supplier"]}] * 2,  # twice
                    {"asset_id": cr_id}):
            res = self.call(action="confirm_scenarios", case_id=str(case.pk), data={"add": bad})
            self.assertEqual((res.status_code, res.data["code"]), (400, "scenario_add"), bad)
        with patch("ai_onboarding.pre_assessment_views.provider_selection", side_effect=AssertionError("no model")):
            saved = self.ok(action="confirm_scenarios", case_id=str(case.pk), data={"add": [
                {"asset_id": cr_id, "threat": t[(cr, "ICT-001")], "weakness": w["supplier"], "requirements": [ref]}]})["result"]
        self.assertEqual([(s["id"], s.get("origin")) for s in saved["scenarios"]], [("RS-001", None), ("RS-002", "lead")])
        lead = saved["scenarios"][1]
        today = timezone.localdate().isoformat()
        self.assertEqual((lead["added"], lead["state"], lead["consequence"], saved["added_by_lead"]),
                         (f"added by the assessment lead on {today}", "identified, added by the assessment lead",
                          "Harm to the asset", 1))  # the threat's outcome when no consequence is given
        self.assertEqual(lead["statement"], "Ransomware encrypts the customer records could affect Customer records "
                         "(DUMMY) because of The call center supplier with access to customer records has no security "
                         "clauses and no NDA, resulting in Harm to the asset.")
        self.assertEqual(([r["ref_id"] for r in lead["requirements"]], lead["requirements_state"]), ([ref], "linked"))
        self.assertEqual([r["key"] for r in saved["requests"]], ["R15-1"])  # one request per asset
        self.assertEqual((grc_state(), risk_records()), (before, records))

    def test_the_lead_drops_a_scenario_with_a_reason_and_it_stays_visible_as_dropped(self):
        from django.utils import timezone

        case, t, w = self.confirmed_steps_13_14()
        cr = "Customer records (DUMMY)"

        def scen(ref, summary):
            return {"threat": t[(cr, ref)], "weakness": w["supplier"], "summary": summary,
                    "consequence": "exposure of customer data", "existing": "new", "why": "Remote access."}

        items = run_all(self, "scenarios_draft", case, sel=scripted(
            lambda p: {"scenarios": [scen("ICT-003", "Customer data exposure via the call center"),
                                     scen("ICT-001", "Ransomware on the customer records")]}
            if p["asset"]["name"] == cr else {"scenarios": []}))["items"]
        d1, d2 = (x["key"] for x in items)
        for bad in ([d2], {d2: "too short"}, {"D9": "threat does not match the supplier weakness"}):
            res = self.call(action="confirm_scenarios", case_id=str(case.pk), data={"drop": bad})
            self.assertEqual((res.status_code, res.data["code"]), (400, "drop_reason"), bad)
        reason = "threat does not match the supplier weakness"
        saved = self.ok(action="confirm_scenarios", case_id=str(case.pk), data={"drop": {d2: f"  {reason} "}})["result"]
        today = timezone.localdate().isoformat()
        self.assertEqual([s["key"] for s in saved["scenarios"]], [d1])
        [gone] = saved["dropped"]
        self.assertEqual((gone["key"], gone["summary"], gone["state"], gone["dropped"]["reason"]),
                         (d2, "Ransomware on the customer records",
                          f"dropped by the assessment lead on {today}: {reason}", reason))
        self.assertNotIn("id", gone)  # not in the register, but kept in the case
        self.assertEqual(EngagementExecution.objects.filter(engagement=case, stage=hr.SCEN_STAGE).count(), 1)

    def test_prepare_again_keeps_the_lead_links_scenarios_and_drops(self):
        from django.utils import timezone

        from ai_onboarding import handbook_current as hcur

        case, t, w = self.confirmed_steps_13_14()
        cr, ad = "Customer records (DUMMY)", "Active Directory (DUMMY)"

        def scen(ref, summary):
            return {"threat": t[(cr, ref)], "weakness": w["supplier"], "summary": summary,
                    "consequence": "exposure of customer data", "existing": "new", "why": "Remote access."}

        answer = lambda p: ({"scenarios": [scen("ICT-003", "Customer data exposure via the call center"),  # noqa
                                           scen("ICT-001", "Ransomware on the customer records")]}
                            if p["asset"]["name"] == cr else {"scenarios": []})
        d1, d2 = (x["key"] for x in run_all(self, "scenarios_draft", case, sel=scripted(answer))["items"])
        refs = [r["ref_id"] for r in hcur.requirement_index(case).values()][:3]
        ad_id = next(x["asset_id"] for x in case.plan["handbook"]["threats"]["threats"] if x["asset"] == ad)
        reason = "threat does not match the supplier weakness"
        v1 = self.ok(action="confirm_scenarios", case_id=str(case.pk), data={
            "requirements": {d1: [refs[0]]}, "drop": {d2: reason},
            "add": [{"asset_id": ad_id, "threat": t[(ad, "ICT-005")], "weakness": w["leavers"],
                     "requirements": [refs[1]]}]})["result"]
        today = timezone.localdate().isoformat()
        # Prepare again (start again): no AI call (stored results), and nothing the lead did is lost.
        again = scripted(lambda p: {"scenarios": []})
        draft = run_all(self, "scenarios_draft", case, sel=again, data={"restart": True})
        self.assertEqual(again.provider.calls, [])
        by = {(x["asset"], x["threat"]["key"]): x for x in draft["items"]}
        kept = by[(cr, t[(cr, "ICT-003")])]
        self.assertEqual([(r["ref_id"], r["state"]) for r in kept["requirements"]],
                         [(refs[0], f"linked by the assessment lead on {today}")])
        gone = by[(cr, t[(cr, "ICT-001")])]
        self.assertEqual(gone["dropped"]["state"], f"dropped by the assessment lead on {today}: {reason}")
        lead = by[(ad, t[(ad, "ICT-005")])]
        self.assertEqual((lead["origin"], lead["added"], [r["ref_id"] for r in lead["requirements"]]),
                         ("lead", f"added by the assessment lead on {today}", [refs[1]]))
        self.assertEqual(draft["carried"], {"lead_links": 2, "lead_scenarios": 1, "drops": 1, "not_carried": []})
        v2 = self.ok(action="confirm_scenarios", case_id=str(case.pk), data={})["result"]
        summary = lambda r: ([(s["summary"], [q["ref_id"] for q in s["requirements"]], s.get("origin"))  # noqa
                              for s in r["scenarios"]], [(s["summary"], s["state"]) for s in r["dropped"]])
        self.assertEqual((v2["version"], summary(v2)), (2, summary(v1)))
        # The lead may still change it: restore the drop, unlink a lead link.
        v3 = self.ok(action="confirm_scenarios", case_id=str(case.pk), data={
            "restore": [gone["key"]], "unlink": {kept["key"]: [refs[0]]}})["result"]
        self.assertEqual(v3["dropped"], [])
        row = next(s for s in v3["scenarios"] if s["key"] == kept["key"])
        self.assertEqual((row["requirements"], row["requirements_state"]), ([], hr.TO_BE_LINKED))
        self.assertEqual(next(s for s in v3["scenarios"] if s["key"] == gone["key"])["state"],
                         "identified, confirmed by the assessment lead")

    def test_after_a_confirmation_the_page_shows_the_confirmed_state_and_confirming_again_keeps_the_drops(self):
        from django.utils import timezone

        from ai_onboarding import handbook_current as hcur

        case, t, w = self.confirmed_steps_13_14()
        cr, ad = "Customer records (DUMMY)", "Active Directory (DUMMY)"

        def scen(ref, summary):
            return {"threat": t[(cr, ref)], "weakness": w["supplier"], "summary": summary,
                    "consequence": "exposure of customer data", "existing": "new", "why": "Remote access."}

        answer = lambda p: ({"scenarios": [scen("ICT-003", "Customer data exposure via the call center"),  # noqa
                                           scen("ICT-001", "Ransomware on the customer records")]}
                            if p["asset"]["name"] == cr else {"scenarios": []})
        d1, d2 = (x["key"] for x in run_all(self, "scenarios_draft", case, sel=scripted(answer))["items"])
        refs = [r["ref_id"] for r in hcur.requirement_index(case).values()][:3]
        ad_id = next(x["asset_id"] for x in case.plan["handbook"]["threats"]["threats"] if x["asset"] == ad)
        reason = "threat does not match the supplier weakness"
        v1 = self.ok(action="confirm_scenarios", case_id=str(case.pk), data={
            "requirements": {d1: [refs[0]]}, "drop": {d2: reason},
            "add": [{"asset_id": ad_id, "threat": t[(ad, "ICT-005")], "weakness": w["leavers"],
                     "requirements": [refs[1]]}]})["result"]
        today = timezone.localdate().isoformat()
        # Reload: the step 15 table shows the confirmed version, not the draft as it was before the confirmation.
        sd = self.ok(action="get", case_id=str(case.pk))["case"]["scenarios_draft"]
        by = {x["key"]: x for x in sd["items"]}
        self.assertEqual(by[d2]["dropped"]["state"], f"dropped by the assessment lead on {today}: {reason}")
        self.assertNotIn("dropped", by[d1])
        self.assertEqual([r["ref_id"] for r in by[d1]["requirements"]], [refs[0]])
        [lead] = [x for x in sd["items"] if x.get("origin") == "lead"]
        self.assertEqual((lead["asset"], lead["threat"]["key"], [r["ref_id"] for r in lead["requirements"]]),
                         (ad, t[(ad, "ICT-005")], [refs[1]]))
        self.assertEqual(sd["synced_with_version"], 1)
        # Confirming again from that page (nothing changed) never undoes what is confirmed.
        v2 = self.ok(action="confirm_scenarios", case_id=str(case.pk), data={})["result"]
        summary = lambda r: ([(s["summary"], [q["ref_id"] for q in s["requirements"]], s.get("origin"))  # noqa
                              for s in r["scenarios"]], [(s["summary"], s["state"]) for s in r["dropped"]])
        self.assertEqual((v2["version"], summary(v2)), (2, summary(v1)))
        sd = self.ok(action="get", case_id=str(case.pk))["case"]["scenarios_draft"]
        self.assertEqual(len([x for x in sd["items"] if x.get("origin") == "lead"]), 1)  # not added twice
        # The stored draft is not rewritten; the lead can still restore the drop.
        case.refresh_from_db()
        self.assertNotIn("dropped", next(x for x in case.plan["handbook"]["scenarios_draft"]["items"]
                                         if x["key"] == d2))
        v3 = self.ok(action="confirm_scenarios", case_id=str(case.pk), data={"restore": [d2]})["result"]
        self.assertEqual((v3["dropped"], len(v3["scenarios"])), ([], 3))

    def test_the_lead_links_requirements_of_the_case_framework_with_the_picker(self):
        from django.utils import timezone

        from ai_onboarding import handbook_current as hcur

        case, t, w = self.confirmed_steps_13_14()
        cr = "Customer records (DUMMY)"

        def answer(p):
            if p["asset"]["name"] != cr:
                return {"scenarios": []}
            return {"scenarios": [{"threat": t[(cr, "ICT-003")], "weakness": w["supplier"],
                                   "summary": "Customer data exposure through the outsourced call center",
                                   "consequence": "exposure of customer data", "existing": "new",
                                   "why": "The call center has remote access."}]}

        [item] = run_all(self, "scenarios_draft", case, sel=scripted(answer))["items"]
        self.assertEqual((item["requirements"], item["requirements_state"]), ([], hr.TO_BE_LINKED))
        refs = [r["ref_id"] for r in hcur.requirement_index(case).values()]
        view = self.ok(action="get", case_id=str(case.pk))["case"]
        self.assertEqual([r["ref_id"] for r in view["requirement_choices"]], refs)  # the case framework only
        for bad, code in (({item["key"]: ["Z.99"]}, "requirement_not_in_framework"),
                          ({"D9": [refs[0]]}, "requirement_link"), ({item["key"]: refs[0]}, "requirement_link")):
            res = self.call(action="confirm_scenarios", case_id=str(case.pk), data={"requirements": bad})
            self.assertEqual((res.status_code, res.data["code"]), (400, code))
        saved = self.ok(action="confirm_scenarios", case_id=str(case.pk),
                        data={"requirements": {item["key"]: [refs[1], f" {refs[1]} "]}})["result"]
        [row] = saved["scenarios"]
        [req] = row["requirements"]
        self.assertEqual((req["ref_id"], req["state"], row["requirements_state"]),
                         (refs[1], f"linked by the assessment lead on {timezone.localdate().isoformat()}", "linked"))
        self.assertIn("not in the handbook", req["basis"])
        self.assertIn("picker", saved["requirements_note"])
        # Confirming again keeps the confirmed link (never undone); only "unlink" removes it.
        again = self.ok(action="confirm_scenarios", case_id=str(case.pk), data={})["result"]
        self.assertEqual((again["version"], again["scenarios"][0]["requirements_state"]), (2, "linked"))
        gone = self.ok(action="confirm_scenarios", case_id=str(case.pk),
                       data={"unlink": {item["key"]: [refs[1]]}})["result"]
        self.assertEqual((gone["version"], gone["scenarios"][0]["requirements_state"]), (3, hr.TO_BE_LINKED))

    def test_a_platform_record_links_a_requirement_only_through_its_applied_control(self):
        from core.models import (AppliedControl, ComplianceAssessment, Perimeter, RequirementAssessment,
                                 RequirementNode, Vulnerability)

        case = self.with_classification()
        vuln = Vulnerability.objects.filter(folder=self.domain).order_by("ref_id").first()
        bare = Vulnerability.objects.filter(folder=self.domain).exclude(pk=vuln.pk).order_by("ref_id").first()
        bare.applied_controls.clear()
        nodes = list(RequirementNode.objects.filter(framework_id=case.framework_id, assessable=True)
                     .exclude(ref_id="").exclude(ref_id=None).order_by("urn")[:2])
        control = AppliedControl.objects.create(name="Patch management (link test)", folder=self.domain)
        vuln.applied_controls.set([control])
        audit = ComplianceAssessment.objects.create(
            name="Link test", version="1.0", framework_id=case.framework_id, folder=self.domain,
            perimeter=Perimeter.objects.create(name="Link test scope", folder=self.domain), status="in_progress")
        linked = RequirementAssessment.objects.create(compliance_assessment=audit, requirement=nodes[0],
                                                      folder=self.domain)
        linked.applied_controls.add(control)
        RequirementAssessment.objects.create(compliance_assessment=audit, requirement=nodes[1], folder=self.domain)
        weaknesses = [{"id": "W-001", "record": {"id": str(vuln.pk)}, "evidence": []},
                      {"id": "W-002", "record": {"id": str(bare.pk)}, "evidence": []},
                      {"id": "W-003", "record": None, "evidence": [{"source": {"file_name": "f.csv", "row": 2}}]}]
        got = hr.related_requirements(self.c.admin, case, case.plan["handbook"], weaknesses)
        self.assertEqual([r["ref_id"] for r in got["W-001"]], [nodes[0].ref_id])
        self.assertIn("applied control Patch management (link test)", got["W-001"][0]["basis"])
        self.assertEqual((got["W-002"], got["W-003"]), ([], []))  # no existing link: "to be linked" by a person

    def test_every_threat_with_every_weakness_of_an_asset_is_removed(self):
        asset = {"id": "a1", "name": "Server"}
        threats = [{"key": f"T-00{i}", "asset_id": "a1", "name": f"Threat {i}", "event": f"Event {i}"} for i in (1, 2)]
        weaknesses = [{"id": f"W-00{i}", "asset_id": "a1", "description": f"Weakness {i}", "hb_state": "reported"}
                      for i in (1, 2)]
        item = lambda tk, wk: {"asset": "A1", "threat": tk, "weakness": wk, "summary": f"{tk} {wk}",  # noqa
                               "consequence": "outage", "existing": "new", "why": "Linked."}
        full = {"scenarios": [item(a, b) for a in ("T-001", "T-002") for b in ("W-001", "W-002")]}
        kept, removed = hr.gate_scenarios(full, {"A1": asset}, threats, weaknesses, {})
        self.assertEqual((kept, {r["reason"] for r in removed}), ([], {"full_product_of_threats_and_weaknesses"}))
        chosen = {"scenarios": [item("T-001", "W-001"), item("T-002", "W-002")]}
        kept, removed = hr.gate_scenarios(chosen, {"A1": asset}, threats, weaknesses, {})
        self.assertEqual((len(kept), removed), (2, []))
        other_t = [*threats, {"key": "T-003", "asset_id": "a2", "name": "Other", "event": "Other event"}]
        other_w = [*weaknesses, {"id": "W-003", "asset_id": "a2", "description": "Other", "hb_state": "reported"}]
        other_w += [{"id": "W-004", "asset_id": None, "description": "No asset", "hb_state": "reported"}]
        wrong = {"scenarios": [item("T-003", "W-001"), item("T-001", "W-003"), item("T-001", "W-004")]}
        _kept, removed = hr.gate_scenarios(wrong, {"A1": asset}, other_t, other_w, {})
        self.assertEqual([r["reason"] for r in removed], ["threat_of_another_asset", "weakness_of_another_asset",
                                                          "weakness_without_confirmed_asset"])


class HandbookS5AnswerKeyTests(HandbookRiskBase):
    """The answer key of steps 12-15 on the dummy organization, through the real service (the model is a fake):
    plan section 5 (V-01..V-06, R-01..R-09) and section 7i."""
    draft = HandbookWeaknessTests.draft
    confirmed_steps_13_14 = HandbookScenarioTests.confirmed_steps_13_14

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        load_catalogue()

    def test_answer_key_steps_12_to_15(self):
        from core.models import Finding, ValidationFlow

        before, records, flows = grc_state(), risk_records(), ValidationFlow.objects.count()
        case, t, w = self.confirmed_steps_13_14()
        steps_1_11_flows = ValidationFlow.objects.count() - flows  # mandate and scope
        # Step 12: the methodology, approved by the RACI sponsor (Q1); appetite and authority written by the lead.
        _draft, fields = self.methodology_fields(case)
        flow_id = self.ok(action="submit_methodology", case_id=str(case.pk), data={"fields": fields})["case"][
            "methodology"]["flow_id"]
        self.ok(self.sponsor, action="decide", flow_id=flow_id, decision="accept")
        view = self.ok(action="get", case_id=str(case.pk))["case"]
        self.assertTrue(view["methodology_in_force"])
        self.assertEqual(view["methodology"]["approver_id"], str(self.sponsor.pk))
        # Step 13: catalogue threats only, each with its quote; no candidate kept.
        threats = view["threats"]["threats"]
        self.assertEqual(view["threats"]["catalogue"]["threats"], 23)
        self.assertTrue(threats and all(x["threat"] and x["quote"] and not x["candidate"] for x in threats))
        # Step 14: the six V outcomes, the departures comparison and the supplier hypothesis.
        items = view["weaknesses"]["items"]
        by_ref = {i["record"]["ref_id"]: i["outcome"] for i in items if i.get("record")}
        self.assertEqual(by_ref, {
            "CVE-2025-21298": "Matches VS-001; status unchanged",  # V-01
            "CVE-2025-0282": "Recorded as mitigated; the measure is not evidenced",  # V-02
            "CVE-2024-6387": "Recorded as fixed; the scan of 2026-11-28 shows it open",  # V-03
            "CVE-2026-47200": "Matches VS-013; no action",  # V-05
            "V-06": "Recorded as fixed; not re-verified: no supplied file covers it"})  # V-06
        [v04] = [i for i in items if i["kind"] == "scan_new"]
        self.assertEqual((v04["asset"], v04["proposal"]["kind"]), ("asset to confirm (host tick-app-01)", "new_record"))
        leavers = next(i for i in items if i["kind"] == "record_comparison")
        self.assertIn("3 of 12", leavers["description"])
        self.assertTrue(leavers["outcome"].startswith("Requires testing"))
        supplier = next(i for i in items if i["id"] == w["supplier"])
        self.assertEqual((supplier["asset"], supplier["hb_state"]), ("Customer records (DUMMY)", "reported"))
        # Step 15: R-04 (no record) proposed as a new scenario; R-01..R-09 shown as existing, never duplicated.
        cr, ad = "Customer records (DUMMY)", "Active Directory (DUMMY)"
        answers = {
            cr: {"threat": t[(cr, "ICT-003")], "weakness": w["supplier"],
                 "summary": "Customer data exposure through the outsourced call center",
                 "consequence": "exposure of customer data", "existing": "new",
                 "why": "The call center has remote access to customer records without security clauses."},
            ad: {"threat": t[(ad, "ICT-005")], "weakness": w["leavers"],
                 "summary": "Former employees keep access", "consequence": "unauthorized access to customer records",
                 "existing": "R-01", "why": "Departed people still have enabled accounts."}}
        draft = run_all(self, "scenarios_draft", case, sel=scripted(
            lambda p: {"scenarios": [answers[p["asset"]["name"]]] if p["asset"]["name"] in answers else []}))
        prior = [p["key"] for p in draft["prior"]]
        self.assertEqual(prior, ["R-01", "R-02", "R-03", "R-05", "R-06", "R-07", "R-08", "R-09"])
        saved = self.ok(action="confirm_scenarios", case_id=str(case.pk), data={"accept_links": ["L1"]})["result"]
        [r04] = saved["scenarios"]
        self.assertEqual((r04["id"], r04["asset"], r04["threat"]["name"], r04["weakness"]["id"]),
                         ("RS-001", cr, "Third-Party / Supply Chain Attacks", w["supplier"]))
        self.assertNotIn(hr.hcur._norm(r04["summary"]), {hr.hcur._norm(p["name"]) for p in draft["prior"]})
        self.assertEqual([(e["key"], len(e["links"])) for e in saved["existing"] if e["links"]], [("R-01", 1)])
        self.assertEqual([r["key"] for r in saved["requests"]], ["R15-1"])
        # No finding anywhere in S5; no platform risk record; one new ValidationFlow (the methodology).
        hb = self.ok(action="get", case_id=str(case.pk))["case"]
        self.assertEqual([hb[k]["findings"] for k in ("threats", "weaknesses", "scenarios")], [[], [], []])
        self.assertEqual(Finding.objects.count(), len(before["Finding"]))
        self.assertEqual(grc_state(), before)
        self.assertEqual(risk_records(), records)
        self.assertEqual(ValidationFlow.objects.count() - flows, steps_1_11_flows + 1)
