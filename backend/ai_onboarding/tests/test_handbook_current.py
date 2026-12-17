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

    # -- step 9 ---------------------------------------------------------------------------------

    def documents(self, case):
        res = self.call(action="documents_draft", case_id=str(case.pk))
        self.assertEqual(res.status_code, 200, res.data)
        return res.data["result"]

    def test_document_inventory_statuses_come_from_the_register_the_text_and_the_records(self):
        case = self.with_raci()
        before = grc_state()
        draft = self.documents(case)
        rows = {r["name"]: r for r in draft["rows"]}
        policy = rows["Information security policy"]
        self.assertEqual((policy["state"], policy["text"]), (
            "outdated", "Published; approval not recorded; last review 2021-03-14; next review 2022-03-14 passed"))
        self.assertEqual(policy["record"]["ref_id"], "P-01")
        self.assertEqual(policy["match"], "matched by name — confirm")
        self.assertEqual((rows["Incident response procedure"]["state"], rows["Incident response procedure"]["text"]),
                         ("draft", "Draft 0.3, not approved"))
        self.assertEqual((rows["Access control procedure"]["state"], rows["Access control procedure"]["text"]),
                         ("approved", "Approved 2025-04-02"))
        self.assertFalse(rows["Access control procedure"]["content_supplied"])
        self.assertEqual(rows["Vulnerability management policy or procedure"]["state"], "not_in_register")
        self.assertNotIn("missing", " ".join(r["state_label"].casefold() for r in draft["rows"]))
        # The approval-date question is asked ONCE for the register, not once per document.
        self.assertEqual([q["text"] for q in draft["questions"]], [
            "6 of 8 documents in document_register.docx were last approved more than 365 days ago "
            "(2 have no Approval date) — were they reviewed since?"])
        self.assertEqual(sorted(r["record"]["ref_id"] for r in draft["rows"] if r["question"]),
                         ["P-02", "P-03", "P-05", "P-06", "P-07", "P-08"])
        self.assertEqual({r["step"] for r in draft["requests"]}, {9})
        self.assertEqual(grc_state(), before)

    def test_a_document_that_is_not_supplied_is_requested_never_called_missing(self):
        from core.models import Policy

        case = self.with_raci()
        Policy.objects.create(folder=self.domain, name="Cryptography policy (test)", ref_id="T-1", status="active")
        draft = self.documents(case)
        row = next(r for r in draft["rows"] if r["name"] == "Cryptography policy (test)")
        self.assertEqual(row["state"], "not_supplied")
        self.assertIn("existence unverified", row["state_label"])
        request = next(r for r in draft["requests"] if r["records"] and r["records"][0]["id"] == row["record"]["id"])
        self.assertIn("its existence is unverified", request["text"])

    def test_the_inventory_is_stored_under_its_key_and_reused(self):
        from core.models import Policy

        case = self.with_raci()
        first = self.documents(case)
        self.assertTrue(first["result_key"].startswith("hb09:"))
        self.assertFalse(first["reused"])
        case.refresh_from_db()
        stored = case.plan["handbook"]["results"][first["result_key"]]
        self.assertEqual((stored["step"], stored["inputs"]["reference_date"]), ("hb09", "2026-12-01"))
        again = self.documents(case)
        self.assertEqual((again["result_key"], again["reused"]), (first["result_key"], True))
        Policy.objects.create(folder=self.domain, name="Cryptography policy (test)", ref_id="T-1", status="active")
        changed = self.documents(case)  # another record: another key
        self.assertNotEqual(changed["result_key"], first["result_key"])

    def test_the_clause_mapping_keeps_only_exact_quotes_of_framework_requirements(self):
        case = self.with_raci()
        self.documents(case)
        policy = self.evidence("information_security_policy.pdf")
        unit, _units = self.unit_with(policy, "owns this policy")
        ref = next(iter(hcur.requirement_index(case).values()))["ref_id"]
        output = {"mappings": [
            {"unit": unit["id"], "quote": "owns this policy", "ref_id": ref},
            {"unit": unit["id"], "quote": "owns this policy", "ref_id": "Z.99.99"},
            {"unit": unit["id"], "quote": "the board approves it", "ref_id": ref}]}
        sel = selection(output)
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=sel):
            res = self.call(action="map_clauses", case_id=str(case.pk))
        self.assertEqual(res.status_code, 200, res.data)
        mapping = res.data["draft"]
        self.assertEqual(len(sel.provider.calls), 1)
        files = {u["file"] for u in sel.provider.calls[0]["user_payload"]["units"]}
        self.assertEqual(files, {unit["file_name"]})  # the register's metadata rows are not sent
        self.assertEqual([(m["ref_id"], m["state"]) for m in mapping["mappings"]], [(ref, "preliminary")])
        self.assertEqual(sorted(r["reason"] for r in mapping["removed"]),
                         ["quote_not_in_source", "requirement_not_in_framework"])
        again = selection({"mappings": []})
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=again):
            res = self.call(action="map_clauses", case_id=str(case.pk))
        self.assertEqual((again.provider.calls, res.data["draft"]["reused"]), ([], True))
        res = self.call(action="confirm_documents", case_id=str(case.pk), data={"drop_mappings": ["0"]})
        self.assertEqual(res.status_code, 200, res.data)
        saved = res.data["result"]
        self.assertEqual((saved["version"], saved["mapping"], saved["findings"]), (1, [], []))
        self.assertEqual(len(saved["questions"]), 1)
        self.assertEqual(EngagementExecution.objects.filter(engagement=case, stage=hcur.DOC_STAGE).count(), 1)

    # -- step 10 --------------------------------------------------------------------------------

    def assets(self, case):
        res = self.call(action="assets_draft", case_id=str(case.pk))
        self.assertEqual(res.status_code, 200, res.data)
        return res.data["result"]

    def test_the_inventory_is_reconciled_with_the_platform_by_asset_id_first(self):
        case = self.with_raci()
        before = grc_state()
        draft = self.assets(case)
        self.assertEqual(len(draft["files"]), 1)
        f = draft["files"][0]
        self.assertEqual(f["file_name"], "asset_inventory.xlsx")
        self.assertEqual((f["counts"]["file_rows"], f["counts"]["matched_by_id"], f["counts"]["matched_by_name"],
                          f["counts"]["not_in_platform"], f["counts"]["not_in_file"]), (20, 20, 0, 0, 0))
        unowned = sorted(f"{name} (DUMMY)" for _ref, name, _t, _d, owned in ds.ASSETS if not owned)
        self.assertEqual(len(f["observations"]), 5)
        self.assertEqual(sorted(o["text"].split("No owner is recorded for ")[1].split(" (")[0] + " (DUMMY)"
                                for o in f["observations"]), unowned)
        self.assertIn("asset_inventory.xlsx row", f["observations"][0]["text"])
        self.assertIn("the platform record", f["observations"][0]["text"])
        self.assertEqual([r["step"] for r in draft["requests"]], [10])
        self.assertTrue(draft["result_key"].startswith("hb10:"))
        self.assertEqual(self.assets(case)["reused"], True)
        self.assertEqual(grc_state(), before)

    def test_without_an_id_match_an_exact_name_match_must_be_confirmed_and_nothing_is_fuzzy(self):
        from core.models import Asset

        case = self.with_raci()
        backup = Asset.objects.get(name="Backup server (DUMMY)", folder=self.domain)
        backup.ref_id = "OTHER-1"
        backup.save()
        vpn = Asset.objects.get(name="VPN gateway (DUMMY)", folder=self.domain)
        vpn.ref_id, vpn.name = "OTHER-2", "VPN gateways (DUMMY)"
        vpn.save()
        draft = self.assets(case)
        f = draft["files"][0]
        rows = {r["file_name"]: r for r in f["rows"]}
        self.assertEqual((rows["Backup server (DUMMY)"]["match"], rows["Backup server (DUMMY)"]["match_label"]),
                         ("name", "match by name — confirm"))
        self.assertEqual(rows["VPN gateway (DUMMY)"]["match"], "not_in_platform")
        self.assertIn("do not call it missing", rows["VPN gateway (DUMMY)"]["match_label"])
        self.assertEqual([p["asset"]["name"] for p in f["platform_only"]], ["VPN gateways (DUMMY)"])
        res = self.call(action="confirm_assets", case_id=str(case.pk), data={})
        self.assertEqual((res.status_code, res.data["code"]), (400, "name_match"))
        res = self.call(action="confirm_assets", case_id=str(case.pk),
                        data={"name_matches": {str(backup.pk): "accept"}})
        self.assertEqual(res.status_code, 200, res.data)
        saved = res.data["result"]
        self.assertEqual((saved["version"], saved["findings"]), (1, []))
        self.assertEqual(EngagementExecution.objects.filter(engagement=case, stage=hcur.ASSET_STAGE).count(), 1)

    def test_other_assets_from_the_files_are_candidates_only_and_each_quote_is_checked(self):
        case = self.with_raci()
        self.assets(case)
        scan = self.evidence("vulnerability_scan_2026-11.csv")
        units, _files = hcur._read_units([scan])
        unit = units[0]
        host = unit["text"].split("host: ")[1].split(" |")[0]
        output = {"candidates": [
            {"name": host, "unit": unit["id"], "quote": f"host: {host}", "why": "A host named in the scan export."},
            {"name": "Payment gateway servers", "unit": unit["id"], "quote": f"host: {host}",
             "why": "Named in the scan export."},
            {"name": "Firewall cluster", "unit": unit["id"], "quote": f"host: {host}", "why": "A host in the scan."}]}
        sel = selection(output)
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=sel):
            res = self.call(action="propose_assets", case_id=str(case.pk), data={"evidence_ids": [str(scan.pk)]})
        self.assertEqual(res.status_code, 200, res.data)
        out = res.data["draft"]
        self.assertEqual([(c["name"], c["state"]) for c in out["candidates"]], [(host, "candidate")])
        self.assertEqual(sorted(r["reason"] for r in out["removed"]), ["quote_not_in_source", "quote_not_in_source"])
        before = grc_state()
        res = self.call(action="confirm_assets", case_id=str(case.pk), data={"keep_candidates": ["0"]})
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual([c["state"] for c in res.data["result"]["candidates"]], ["candidate"])
        self.assertEqual(grc_state(), before)  # no asset is created in the platform

    # -- step 11 --------------------------------------------------------------------------------

    def with_register(self):
        case = self.with_raci()
        self.assets(case)
        res = self.call(action="confirm_assets", case_id=str(case.pk), data={})
        self.assertEqual(res.status_code, 200, res.data)
        return case

    def review(self, case, name, c, i, a):
        from ai_onboarding import handbook_scope as hs
        from core.models import Asset

        asset = Asset.objects.get(name=f"{name} (DUMMY)", folder=self.domain)
        rating = lambda level: {"level": level, "native_value": None, "rationale": "Rated from the profile.",  # noqa
                                "sources": []}
        hs.work_put(self.c.admin, case, "understand", None, f"asset:{asset.pk}",
                    {"kind": "asset", "asset": asset.name, "asset_id": str(asset.pk),
                     "ratings": {"confidentiality": rating(c), "integrity": rating(i), "availability": rating(a)}})
        return asset

    def test_the_criticality_rule_is_the_handbooks_default_confirmed_per_assessment(self):
        case = self.with_register()
        res = self.call(action="classification_draft", case_id=str(case.pk))
        self.assertEqual((res.status_code, res.data["code"]), (409, "criticality_rule_required"))
        res = self.call(action="confirm_criticality_rule", case_id=str(case.pk), data={})
        self.assertEqual(res.status_code, 200, res.data)
        rule = res.data["result"]
        self.assertEqual(rule["map"], {"1": "Low", "2": "Low", "3": "Medium", "4": "High"})
        self.assertEqual((rule["edited"], rule["version"]), (False, 1))
        res = self.call(action="confirm_criticality_rule", case_id=str(case.pk), data={"map": {"4": "Critical"}})
        self.assertEqual((res.data["result"]["edited"], res.data["result"]["version"]), (True, 2))
        res = self.call(action="confirm_criticality_rule", case_id=str(case.pk), data={"map": {"4": "Severe"}})
        self.assertEqual((res.status_code, res.data["code"]), (400, "criticality_rule"))
        self.assertEqual((rule["basis"], rule["basis_by_person"]), (hcur.RULE_BASIS, False))
        basis = "handbook p.10–11 illustrative rule adapted to the platform's 1–4 scale — assessment decision"
        res = self.call(action="confirm_criticality_rule", case_id=str(case.pk),
                        data={"map": {"4": "Critical", "3": "High", "2": "Medium", "1": "Low"}, "basis": basis})
        self.assertEqual(res.status_code, 200, res.data)
        saved = res.data["result"]
        self.assertEqual((saved["basis"], saved["basis_by_person"], saved["version"]), (basis, True, 3))
        self.assertEqual(saved["map"], {"1": "Low", "2": "Medium", "3": "High", "4": "Critical"})
        self.assertEqual(res.data["case"]["criticality_rule"]["basis"], basis)
        res = self.call(action="confirm_criticality_rule", case_id=str(case.pk), data={"basis": "short"})
        self.assertEqual((res.status_code, res.data["code"]), (400, "basis"))

    def test_classification_reuses_the_understand_reviews_and_the_lead_confirms_on_behalf_of_the_owner(self):
        case = self.with_register()
        wallet = self.review(case, "Production wallet database", "4", "3", "3")
        vpn = self.review(case, "VPN gateway", "3", "not_rated", "4")
        case.refresh_from_db()
        understand = case.plan["handbook"]["work"]["understand"]
        self.call(action="confirm_criticality_rule", case_id=str(case.pk), data={})
        res = self.call(action="classification_draft", case_id=str(case.pk))
        self.assertEqual(res.status_code, 200, res.data)
        rows = {r["asset_id"]: r for r in res.data["result"]["rows"]}
        self.assertEqual(len(rows), 20)
        w = rows[str(wallet.pk)]
        self.assertEqual((w["ratings"]["confidentiality"]["level"], w["highest"], w["criticality"]), ("4", "4", "High"))
        self.assertTrue(w["file_criticality"])
        self.assertTrue(w["criticality_comparison"])
        self.assertTrue(w["information_classification"]["source"].startswith("as stated in asset_inventory.xlsx"))
        v = rows[str(vpn.pk)]
        self.assertIsNone(v["criticality"])
        self.assertIn("integrity not rated", v["criticality_note"])
        case.refresh_from_db()
        self.assertEqual(case.plan["handbook"]["work"]["understand"], understand)  # step 1's store is unchanged
        before = grc_state()
        bad = [{"asset_id": str(wallet.pk), "levels": {"confidentiality": "3"}}]
        res = self.call(action="confirm_classification", case_id=str(case.pk), data={"rows": bad})
        self.assertEqual((res.status_code, res.data["code"]), (400, "reason"))
        future = [{"asset_id": str(wallet.pk), "owner_confirmation": {"owner": "Rami Haddad (DUMMY)",
                                                                      "method": "meeting", "on": "2999-01-01"}}]
        res = self.call(action="confirm_classification", case_id=str(case.pk), data={"rows": future})
        self.assertEqual((res.status_code, res.data["code"]), (400, "owner_confirmation"))
        good = [{"asset_id": str(wallet.pk), "owner_confirmation": {"owner": "Rami Haddad (DUMMY)", "method": "meeting",
                                                                    "on": "2026-12-10"}},
                {"asset_id": str(vpn.pk), "levels": {"integrity": "3"}, "reason": "Agreed with IT at the kickoff."}]
        res = self.call(action="confirm_classification", case_id=str(case.pk), data={"rows": good})
        self.assertEqual(res.status_code, 200, res.data)
        saved = {r["asset_id"]: r for r in res.data["result"]["rows"]}
        self.assertTrue(saved[str(wallet.pk)]["owner_state"].startswith("confirmed on behalf of Rami Haddad (DUMMY) by "))
        self.assertTrue(saved[str(wallet.pk)]["owner_state"].endswith("(meeting, 2026-12-10)"))
        self.assertEqual(saved[str(vpn.pk)]["criticality"], "High")
        self.assertEqual(saved[str(vpn.pk)]["ratings"]["integrity"]["from"], "set by the assessment lead")
        self.assertEqual(saved[str(vpn.pk)]["owner_state"], "awaiting the owner's confirmation")
        self.assertEqual(len(res.data["result"]["requests"]), 19)
        self.assertEqual({r["step"] for r in res.data["result"]["requests"]}, {11})
        self.assertEqual(res.data["result"]["findings"], [])
        self.assertEqual(grc_state(), before)

    # -- answer key (plan section 5, Nawras Pay (DUMMY), reference date 2026-12-01) ----------------

    def test_s4_on_the_dummy_organization_gives_the_expected_outcomes_and_no_finding(self):
        from core.models import Finding

        case = self.with_raci()
        plan = self.call(action="plan_draft", case_id=str(case.pk), data={"start_date": "2027-01-04"}).data["result"]
        if not plan["drl"]:
            plan["drl"] = [{"request": "Access review records for the evidence period.", "owner": plan["tasks"][0]["owner"],
                            "due": "2027-01-11"}]
        res = self.call(action="confirm_plan", case_id=str(case.pk), data={"plan": plan})
        self.assertEqual(res.status_code, 200, res.data)
        case.refresh_from_db()
        project_plan = case.plan["handbook"]["project_plan"]
        before, findings = grc_state(), Finding.objects.count()
        with patch("ai_onboarding.pre_assessment_views.provider_selection", side_effect=AssertionError("no model")):
            # Step 8: no governance file is supplied, so requests only.
            gov = self.call(action="governance_draft", case_id=str(case.pk), data={}).data["draft"]
            self.assertEqual([a["state"] for a in gov["areas"]], ["requested"] * 6)
            self.call(action="confirm_governance", case_id=str(case.pk), data={})
            # Step 9: P-01..P-09 as in plan section 5b.
            docs = self.documents(case)
            by_ref = {r["record"]["ref_id"]: r for r in docs["rows"] if r["record"]}
            expected = {"P-01": "Published; approval not recorded; last review 2021-03-14; next review 2022-03-14 passed",
                        "P-02": "Approved 2025-04-02", "P-03": "Approved 2025-01-20", "P-04": "Draft 0.3, not approved",
                        "P-05": "Approved 2024-08-11", "P-06": "Approved 2025-06-30", "P-07": "Approved 2025-09-15",
                        "P-08": "Approved 2024-11-05"}
            self.assertEqual({k: by_ref[k]["text"] for k in expected}, expected)
            self.assertEqual({k: by_ref[k]["state"] for k in expected},
                             {"P-01": "outdated", "P-04": "draft", **{k: "approved" for k in
                                                                     ("P-02", "P-03", "P-05", "P-06", "P-07", "P-08")}})
            p09 = next(r for r in docs["rows"] if r["name"] == "Vulnerability management policy or procedure")
            self.assertEqual(p09["state_label"], "Not in the register: request; existence unverified")
            self.assertEqual(len(docs["questions"]), 1)  # asked ONCE for the register
            self.assertEqual(docs["questions"][0]["text"],
                             "6 of 8 documents in document_register.docx were last approved more than 365 days ago "
                             "(2 have no Approval date) — were they reviewed since?")
            self.assertEqual(sorted(r["record"]["ref_id"] for r in docs["rows"] if r["question"]),
                             ["P-02", "P-03", "P-05", "P-06", "P-07", "P-08"])
            self.assertEqual(sorted(r["area"] for r in docs["rows"] if r["state"] == "not_in_register"),
                             ["Asset management", "Risk management", "Vulnerability management"])
            self.call(action="confirm_documents", case_id=str(case.pk), data={})
            # Step 10: 20 assets against 20 inventory rows; the 5 missing owners are observations.
            assets = self.assets(case)
            counts = assets["files"][0]["counts"]
            self.assertEqual((counts["file_rows"], counts["matched_by_id"], counts["not_in_platform"],
                              counts["not_in_file"]), (20, 20, 0, 0))
            self.assertEqual(len(assets["files"][0]["observations"]), 5)
            self.call(action="confirm_assets", case_id=str(case.pk), data={})
            # Step 11: the rule, then the classification from the stored reviews (none stored here: all to rate).
            self.call(action="confirm_criticality_rule", case_id=str(case.pk), data={})
            cl = self.call(action="classification_draft", case_id=str(case.pk)).data["result"]
            self.assertEqual(len(cl["rows"]), 20)
            res = self.call(action="confirm_classification", case_id=str(case.pk), data={"rows": []})
            self.assertEqual(res.status_code, 200, res.data)
        view = res.data["case"]
        for name in ("governance", "documents", "asset_register", "classification"):
            self.assertEqual(view[name]["findings"], [], name)
        self.assertEqual(Finding.objects.count(), findings)  # 0 findings in this stage
        self.assertEqual(grc_state(), before)  # nothing written to platform records
        self.assertEqual({r["step"] for r in view["s4_requests"]}, {8, 9, 10, 11})
        case.refresh_from_db()
        self.assertEqual(case.plan["handbook"]["project_plan"], project_plan)  # no new plan version, DRL unchanged
        labels = [r["state_label"] for r in view["documents"]["rows"]] + [a["state"] for a in view["governance"]["areas"]]
        self.assertFalse([x for x in labels if x.casefold().startswith("missing")])
