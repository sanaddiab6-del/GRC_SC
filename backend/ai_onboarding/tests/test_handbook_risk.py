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
        assets, units, org = self.units(case)
        self.assertEqual(len(assets), 20)
        gw, wallet, ad = assets[:3]
        nile = next(u for u in org if "remote access to customer records" in u["text"])
        w = self.unit(units, wallet, "Production wallet database")
        output = {"threats": [
            {"ref": "ICT-001", "asset": "A2", "agent": "Criminal group", "event": "Ransomware encrypts the database",
             "outcome": "Wallet data unavailable", "relevance": "high", "unit": w["id"],
             "quote": "Production wallet database", "why": "The database holds the wallet data."},
            {"ref": "ICT-005", "asset": "A2", "agent": "Insider", "event": "Misuse of administrator access",
             "outcome": "Unauthorized change", "relevance": "medium", "unit": w["id"], "quote": "admin console",
             "why": "Administrators can change it."},
            {"ref": "ICT-002", "asset": "A1", "agent": "Phisher", "event": "The gateway was attacked last year",
             "outcome": "Fraud", "relevance": "high", "unit": self.unit(units, gw, "Payment gateway servers")["id"],
             "quote": "Payment gateway servers", "why": "It processes payments."},
            {"ref": "ICT-003", "asset": "A1", "agent": "Supplier", "event": "Supplier compromise",
             "outcome": "Exposure", "relevance": "low", "unit": w["id"], "quote": "Production wallet database",
             "why": "Another asset's unit."},
            {"ref": "ICT-001", "asset": "A2", "agent": "Criminal group", "event": "Ransomware again",
             "outcome": "Wallet data unavailable", "relevance": "high", "unit": w["id"],
             "quote": "Production wallet database", "why": "Duplicate of the first."},
            {"ref": "ICT-003", "asset": "A3", "agent": "Supplier", "event": "Supplier access to records",
             "outcome": "Exposure of records", "relevance": "medium", "unit": nile["id"],
             "quote": "remote access to customer records", "why": "A third party has remote access."}],
            "candidates": [
            {"name": "Former employee keeps access", "asset": "A3", "agent": "Former employee",
             "event": "Use of an account not disabled", "outcome": "Unauthorized access", "relevance": "high",
             "unit": self.unit(units, ad, "Active Directory")["id"], "quote": "Active Directory",
             "why": "Accounts are managed here."}]}
        before, records = grc_state(), risk_records()
        sel = selection(output, {"threats": [], "candidates": []})
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=sel):
            draft = self.ok(action="threats_draft", case_id=str(case.pk), data={})["draft"]
        self.assertEqual(len(sel.provider.calls), 1)
        payload = sel.provider.calls[0]["user_payload"]
        self.assertEqual(len(payload["catalogue"]), 23)
        self.assertEqual([a["name"] for a in payload["assets"]], [a["name"] for a in assets[:3]])
        self.assertEqual(draft["progress"], {"done": 3, "total": 20, "current": [a["name"] for a in assets[:3]]})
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
        res = self.call(action="confirm_threats", case_id=str(case.pk), data={})
        self.assertEqual((res.status_code, res.data["code"]), (409, "threats_pending"))
        # The page calls again until every asset is processed (batches, R5).
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=sel):
            while draft["progress"]["done"] < draft["progress"]["total"]:
                draft = self.ok(action="threats_draft", case_id=str(case.pk), data={})["draft"]
        self.assertEqual(len(sel.provider.calls), 7)
        # R2: a restart reuses every stored asset result, no model call.
        again = selection({"threats": [], "candidates": []})
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=again):
            redo = self.ok(action="threats_draft", case_id=str(case.pk), data={"restart": True})["draft"]
        self.assertEqual((again.provider.calls, redo["progress"]["done"]), ([], 20))
        ad_key = f"{ad['id']}:1"
        saved = self.ok(action="confirm_threats", case_id=str(case.pk),
                        data={"keep_candidates": [ad_key], "relevance": {f"{wallet['id']}:0": "medium"}})["result"]
        self.assertEqual([(t["key"], t["name"], t["relevance"]) for t in saved["threats"]],
                         [("T-001", "Ransomware", "medium"), ("T-002", "Third-Party / Supply Chain Attacks", "medium"),
                          ("T-003", "Former employee keeps access", "high")])
        self.assertTrue(saved["threats"][2]["state"].startswith("candidate"))
        self.assertEqual(saved["findings"], [])
        dropped = self.ok(action="confirm_threats", case_id=str(case.pk), data={})["result"]
        self.assertEqual((dropped["version"], len(dropped["threats"])), (2, 2))  # candidates not kept by default
        self.assertEqual(EngagementExecution.objects.filter(engagement=case, stage=hr.THREAT_STAGE).count(), 2)
        self.assertEqual(grc_state(), before)
        self.assertEqual(risk_records(), records)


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
        obs = hr.s4_observation_units(case.plan["handbook"])
        self.assertTrue(obs and obs[0]["id"] == "S1")
        output = {"weaknesses": [
            {"asset": "Customer records (DUMMY)", "weakness": "The call center supplier with access to customer "
             "records has no security clauses and no NDA.", "unit": nile["id"], "quote": "Nile Contact Center",
             "why": "The register row shows No for clauses and NDA."},
            {"asset": "Customer records (DUMMY)", "weakness": "Supplier contracts are weak.", "unit": nile["id"],
             "quote": "weak supplier contracts", "why": "Not in the unit."},
            {"asset": "Customer records (DUMMY)", "weakness": "Missing NDA is verified for the supplier.",
             "unit": nile["id"], "quote": "Nile Contact Center", "why": "Settled wording."},
            {"asset": "Backup server (DUMMY)", "weakness": "No owner is recorded for the backup server.",
             "unit": obs[0]["id"], "quote": obs[0]["text"][:40].rsplit(" ", 1)[0], "why": "Step 10 observation."},
            {"asset": "Payroll data (DUMMY)", "weakness": "Payroll data was breached through the supplier.",
             "unit": nile["id"], "quote": "Nile Contact Center", "why": "Occurrence."}]}
        before, records = grc_state(), risk_records()
        sel = selection(output)
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=sel):
            res = self.ok(action="propose_weaknesses", case_id=str(case.pk), data={"evidence_ids": [str(register.pk)]})
        hyp = res["draft"]
        self.assertEqual(len(sel.provider.calls), 1)
        self.assertEqual([(h["asset"], h["hb_state"], h["key"]) for h in hyp["items"]],
                         [("Customer records (DUMMY)", "reported", "H1"), ("Backup server (DUMMY)", "suspected", "H2")])
        self.assertEqual(hyp["items"][0]["evidence"][0]["source"]["file_name"], "supplier_register.xlsx")
        self.assertTrue(hyp["items"][0]["request"].endswith("Provide the records that confirm or disprove it (HB p.14)."))
        self.assertEqual(sorted(r["reason"] for r in hyp["removed"]),
                         ["claims_it_happened", "claims_it_is_settled", "quote_not_in_source"])
        again = selection({"weaknesses": []})
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=again):
            res = self.ok(action="propose_weaknesses", case_id=str(case.pk), data={"evidence_ids": [str(register.pk)]})
        self.assertEqual((again.provider.calls, res["draft"]["reused"]), ([], True))  # R2
        self.draft(case)  # preparing the code part again keeps the hypotheses
        saved = self.ok(action="confirm_weaknesses", case_id=str(case.pk), data={"drop": ["H2"]})["result"]
        ai = [i for i in saved["items"] if i.get("origin") == "ai"]
        self.assertEqual([(i["asset"], i["hb_state"]) for i in ai], [("Customer records (DUMMY)", "reported")])
        self.assertEqual(len(saved["requests"]), 4)  # V-02, V-06, departures, and the hypothesis
        self.assertEqual(saved["findings"], [])
        self.assertEqual(grc_state(), before)
        self.assertEqual(risk_records(), records)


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
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=sel):
            draft = self.ok(action="threats_draft", case_id=str(case.pk), data={"batch_size": 6})["draft"]
            while draft["progress"]["done"] < draft["progress"]["total"]:
                draft = self.ok(action="threats_draft", case_id=str(case.pk), data={"batch_size": 6})["draft"]
        threats = self.ok(action="confirm_threats", case_id=str(case.pk), data={})["result"]["threats"]
        self.draft(case)
        register = Evidence.objects.get(name=next(f[1] for f in ds.FILES if f[0] == "supplier_register.xlsx"),
                                        folder=self.domain)
        units, _files = hcur._read_units([register])
        nile = next(u for u in units if "Nile Contact Center" in u["text"])
        hyp = {"weaknesses": [{"asset": "Customer records (DUMMY)", "weakness": "The call center supplier with "
                               "access to customer records has no security clauses and no NDA.", "unit": nile["id"],
                               "quote": "Nile Contact Center", "why": "The register row shows No for both."}]}
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=selection(hyp)):
            self.ok(action="propose_weaknesses", case_id=str(case.pk), data={"evidence_ids": [str(register.pk)]})
        weak = self.ok(action="confirm_weaknesses", case_id=str(case.pk), data={})["result"]["items"]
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
        assets = {a["name"]: f"A{i + 1}" for i, a in enumerate(hr._require_assets(case.plan["handbook"])[0])}
        reqs = [r["ref_id"] for r in hcur.requirement_index(case).values() if "supplier" in r["name"].lower()][:2]
        self.assertEqual(len(reqs), 2)

        def scen(asset, threat, weakness, title, existing="new", requirements=()):
            return {"asset": assets[asset], "threat": t[threat], "weakness": w[weakness], "summary": title,
                    "consequence": "exposure of customer data and regulatory penalties", "requirements":
                    list(requirements), "existing": existing, "why": "The supplier has remote access to the records."}

        output = {"scenarios": [
            scen(cr, (cr, "ICT-003"), "supplier", "Customer data exposure through the outsourced call center",
                 requirements=[*reqs, "Z.99"]),
            scen(ad, (ad, "ICT-005"), "leavers", "Former personnel keep access", existing="R-01"),
            scen(cr, (cr, "ICT-003"), "supplier", "Same scenario again"),
            scen(wallet, (wallet, "ICT-001"), "supplier", "Wallet ransomware through the supplier"),
            scen(cr, (wallet, "ICT-001"), "supplier", "Wallet threat on the records"),
            scen(cr, (cr, "ICT-001"), "supplier", "Customer data was breached by the call center"),
            scen(cr, (cr, "ICT-001"), "supplier", "Ransomware on the records", existing="R-03"),
            scen(cr, (cr, "ICT-001"), "supplier", "Theft of a laptop exposes customer data (DUMMY)")]}
        before, records = grc_state(), risk_records()
        sel = selection(output)
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=sel):
            draft = self.ok(action="scenarios_draft", case_id=str(case.pk))["draft"]
        self.assertEqual(len(sel.provider.calls), 1)
        payload = sel.provider.calls[0]["user_payload"]
        self.assertEqual(sorted(a["name"] for a in payload["assets"]), sorted([cr, ad, wallet]))
        self.assertEqual([p["key"] for p in draft["prior"]], ["R-01", "R-02", "R-03", "R-05", "R-06", "R-07",
                                                             "R-08", "R-09"])  # R-04 has no record
        self.assertEqual(sorted(r["reason"] for r in draft["removed"]),
                         ["already_in_the_existing_register", "asset_not_in_existing_scenario", "claims_it_happened",
                          "duplicate", "threat_of_another_asset", "weakness_of_another_asset"])
        [item] = draft["items"]
        self.assertEqual((item["asset"], item["existing"]), (cr, "new"))
        self.assertEqual(item["statement"], "A supplier with remote access exposes the records could affect "
                         "Customer records (DUMMY) because of the call center supplier with access to customer records "
                         "has no security clauses and no NDA, resulting in exposure of customer data and regulatory "
                         "penalties.".replace("because of the", "because of The"))
        self.assertEqual([r["ref_id"] for r in item["requirements"]], reqs)
        self.assertEqual({r["state"] for r in item["requirements"]}, {"preliminary"})
        self.assertEqual(item["requirements_not_in_framework"], ["Z.99"])
        self.assertIn("not verified", " ".join(item["assumptions"]))
        self.assertTrue(item["owner"])
        self.assertTrue(item["owner_note"])
        self.assertFalse(item["criticality_pending"])  # rated in step 11
        [link] = draft["links"]
        self.assertEqual((link["existing"], link["asset"], link["threat"]["key"], link["weakness"]["id"]),
                         ("R-01", ad, t[(ad, "ICT-005")], w["leavers"]))
        self.assertTrue(link["criticality_pending"])  # Q6: not rated, still linked
        again = selection({"scenarios": []})
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=again):
            redo = self.ok(action="scenarios_draft", case_id=str(case.pk))["draft"]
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

    def test_every_threat_with_every_weakness_of_an_asset_is_removed(self):
        asset = {"id": "a1", "name": "Server"}
        threats = [{"key": f"T-00{i}", "asset_id": "a1", "name": f"Threat {i}", "event": f"Event {i}"} for i in (1, 2)]
        weaknesses = [{"id": f"W-00{i}", "asset_id": "a1", "description": f"Weakness {i}", "hb_state": "reported"}
                      for i in (1, 2)]
        item = lambda tk, wk: {"asset": "A1", "threat": tk, "weakness": wk, "summary": f"{tk} {wk}",  # noqa
                               "consequence": "outage", "requirements": [], "existing": "new", "why": "Linked."}
        full = {"scenarios": [item(a, b) for a in ("T-001", "T-002") for b in ("W-001", "W-002")]}
        kept, removed = hr.gate_scenarios(full, {"A1": asset}, threats, weaknesses, {}, {})
        self.assertEqual((kept, {r["reason"] for r in removed}), ([], {"full_product_of_threats_and_weaknesses"}))
        chosen = {"scenarios": [item("T-001", "W-001"), item("T-002", "W-002")]}
        kept, removed = hr.gate_scenarios(chosen, {"A1": asset}, threats, weaknesses, {}, {})
        self.assertEqual((len(kept), removed), (2, []))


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
        assets = {a["name"]: f"A{i + 1}" for i, a in enumerate(hr._require_assets(case.plan["handbook"])[0])}
        cr, ad = "Customer records (DUMMY)", "Active Directory (DUMMY)"
        output = {"scenarios": [
            {"asset": assets[cr], "threat": t[(cr, "ICT-003")], "weakness": w["supplier"],
             "summary": "Customer data exposure through the outsourced call center",
             "consequence": "exposure of customer data", "requirements": [], "existing": "new",
             "why": "The call center has remote access to customer records without security clauses."},
            {"asset": assets[ad], "threat": t[(ad, "ICT-005")], "weakness": w["leavers"],
             "summary": "Former employees keep access", "consequence": "unauthorized access to customer records",
             "requirements": [], "existing": "R-01", "why": "Departed people still have enabled accounts."}]}
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=selection(output)):
            draft = self.ok(action="scenarios_draft", case_id=str(case.pk))["draft"]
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
