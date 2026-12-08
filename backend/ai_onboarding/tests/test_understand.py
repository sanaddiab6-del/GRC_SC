"""Step 1 "Understand the organization" on the PostgreSQL test database (fake model, DUMMY fixtures)."""
import io
import json
import shutil
import tempfile
import uuid
from types import SimpleNamespace
from unittest.mock import patch

from django.core.files.base import ContentFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIRequestFactory, force_authenticate

from ai_onboarding import org_understanding as ou
from ai_onboarding.fixtures.dummy_nawras import dataset as ds
from ai_onboarding.tests.handbook_fixtures import grant_mandate, read_flagged
from ai_onboarding.tests.test_native_capability_check import _Context, grc_state
from ai_onboarding.tests.test_risk_rating import iso_matrix
from ai_onboarding.understand_views import UnderstandView

MEDIA = tempfile.mkdtemp(prefix="understand-media-")


class FakeProvider:
    def __init__(self, output):
        self.output, self.payloads = output, []

    def generate_structured(self, **kw):
        self.payloads.append(kw["user_payload"])
        return json.loads(json.dumps(self.output))


def selection(output):
    return SimpleNamespace(provider=FakeProvider(output),
                           config=SimpleNamespace(model="fake", timeout_seconds=60, max_output_tokens=1200))


@override_settings(MEDIA_ROOT=MEDIA)
class UnderstandTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from iam.models import Folder, User

        cls.c = _Context.build()
        iso_matrix()  # the seed needs the loaded ISO 27005 matrix (prior risk register)
        call_command("seed_dummy_nawras", stdout=io.StringIO())
        cls.domain = Folder.objects.get(name=ds.DOMAIN)
        # Rule R1: the reading endpoints need the case mandate accepted by another user (the sponsor).
        case, _flow = grant_mandate(cls.c.admin, cls.domain, cls.c.framework, User.objects.get(email=ds.SPONSOR[3]))
        read_flagged(cls.c.admin, case)  # S2 fix C: a person decided the flagged sources

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def ctx(self, department=None, purpose=""):
        from core.models import Perimeter

        perimeter = Perimeter.objects.get(folder=self.domain, name=f"{department} (DUMMY)") if department else None
        return ou.build_context(self.c.admin, domain_id=str(self.domain.pk),
                                perimeter_id=str(perimeter.pk) if perimeter else None, framework=self.c.framework,
                                assessment_type="Compliance gap assessment", purpose=purpose)

    def file_id(self, ctx, name):
        return next(f["id"] for f in ctx.view["files"] if f["name"] == name)

    def asset(self, ctx, name):
        return next(a for a in ctx.assets if a["name"] == name)

    def post(self, **data):
        request = APIRequestFactory().post("/", data, format="json")
        force_authenticate(request, user=self.c.admin)
        return UnderstandView.as_view()(request)

    # -- input bar ------------------------------------------------------------------------------

    def test_input_bar_lists_readable_organizations_frameworks_and_types(self):
        data = self.post(action="inputs").data
        org = next(o for o in data["organizations"] if o["name"] == ds.DOMAIN)
        self.assertEqual(sorted(d["department"] for d in org["departments"]), ["Customer Service", "Finance", "HR", "IT"])
        self.assertIn(str(self.c.framework.id), [f["id"] for f in data["frameworks"]])
        self.assertEqual([t["name"] for t in data["assessment_types"]],
                         ["Compliance gap assessment", "Certification readiness", "Post-incident review",
                          "New system assessment", "Write your own…"])
        # S2 fix A: the framework, type and purpose come from the case; a result is bound to the current case.
        refused = self.post(action="context", domain_id=str(self.domain.pk), case_id=str(uuid.uuid4()))
        self.assertEqual(refused.status_code, 409)
        self.assertEqual(refused.data["code"], "other_case")

    # -- context --------------------------------------------------------------------------------

    def test_context_has_file_profiles_not_whole_files_and_stays_small(self):
        ctx = self.ctx()
        size = len(json.dumps(ctx.view, ensure_ascii=False))
        self.assertLessEqual(size, ou.MAX_CONTEXT_CHARS)
        self.assertEqual(len(ctx.view["files"]), 13)
        for f in ctx.view["files"]:
            self.assertLessEqual(len(f["samples"]), 3)
            self.assertNotIn("units", f)
        accounts = next(f for f in ctx.view["files"] if f["name"] == "it_active_accounts_export.csv")
        self.assertEqual((accounts["rows"], accounts["columns"][:2]), (120, ["sAMAccountName", "DisplayName"]))
        self.assertEqual(next(f for f in ctx.view["files"] if f["name"] == "backup_log_90_days.csv")["date_range"],
                         ["2026-09-02", "2026-11-30"])
        # Every unit is citable even though only 3 samples per file are sent.
        self.assertIn(ou._norm_key(f"{accounts['id']}:row71"), ctx.citable)
        self.assertEqual(len(ctx.view["records"]["assets"]), 20)
        print(f"\nCONTEXT_CHARS {size}")

    def test_context_size_limit_with_many_files(self):
        from core.models import Evidence, EvidenceRevision, FilteringLabel

        label = FilteringLabel.objects.get(folder=self.domain, label="DUMMY-dept-IT")
        wide = ",".join(f"column_{i}" for i in range(40)) + "\n" + ",".join("x" * 30 for _ in range(40)) + "\n"
        for n in range(60):
            evidence = Evidence.objects.create(folder=self.domain, name=f"Extra export {n} (DUMMY)", description="DUMMY")
            evidence.filtering_labels.add(label)
            EvidenceRevision.objects.create(evidence=evidence, version=1,
                                            attachment=ContentFile(wide.encode(), name=f"extra_{n}.csv"))
        ctx = self.ctx()
        self.assertLessEqual(len(json.dumps(ctx.view, ensure_ascii=False)), ou.MAX_CONTEXT_CHARS)
        self.assertTrue(all(len(f["columns"]) <= ou.MAX_COLUMNS for f in ctx.view["files"]))

    # -- gates ----------------------------------------------------------------------------------

    def test_citation_gate(self):
        ctx = self.ctx()
        accounts = self.file_id(ctx, "it_active_accounts_export.csv")
        check = lambda text, key: ou.check_statement(text, key, ctx)[0]  # noqa: E731
        self.assertEqual(check("Directory accounts are exported with their status.", "F99:row3"), "unknown_source")
        self.assertEqual(check("An account shows status \"Locked forever\" in the export.", f"{accounts}:row71"),
                         "quote_not_in_source")
        self.assertIsNone(check("The export lists the account of Jana Hamdan as \"Enabled\".", f"{accounts}:row71"))
        self.assertIsNone(check("The export lists the account of Jana Hamdan.", f"{accounts} row 71"))  # same key
        self.assertEqual(check("The company runs a payment platform.", None), "no_citation")
        self.assertEqual(check("The export lists 450 accounts.", f"{accounts}:row71"), "invented_number")
        self.assertEqual(check("Accounts are managed in Oracle Identity Manager.", f"{accounts}:row71"), "invented_name")
        self.assertEqual(check("This account is non-compliant.", f"{accounts}:row71"), "verdict_not_allowed")

    # -- fix 1: the citation is a required field -----------------------------------------------

    def test_source_key_is_a_required_field_and_inline_brackets_are_refused(self):
        ctx = self.ctx()
        accounts = self.file_id(ctx, "it_active_accounts_export.csv")
        self.assertEqual(ou.check_statement(f"The export lists Jana Hamdan [{accounts}:row71].", f"{accounts}:row71",
                                            ctx)[0], "inline_citation_not_accepted")
        self.assertEqual(ou.check_statement(f"The export lists Jana Hamdan [{accounts}:row71].", None, ctx)[0],
                         "inline_citation_not_accepted")
        schema = ou._schema("profile", ["1", "2", "3", "4"])
        item = schema["properties"]["statements"]["items"]
        self.assertEqual(item["required"], ["text", "source_key", "topic"])
        self.assertEqual(item["properties"]["text"]["pattern"], r"^[^\[\]]*$")
        draft = ou.gate_draft("profile", {"statements": [
            {"topic": "business", "text": "The export lists Jana Hamdan.", "source_key": f"{accounts}:row71"},
            {"topic": "business", "text": f"The company has accounts [{accounts}:row71].", "source_key": ""}]}, ctx)
        self.assertEqual([s["text"] for s in draft["statements"]], ["The export lists Jana Hamdan."])
        self.assertEqual(draft["removed"][0]["reason"], "inline_citation_not_accepted")

    # -- fix 2: a name may come from any source in scope ---------------------------------------

    def test_names_from_any_source_in_scope_numbers_only_from_the_cited_one(self):
        ctx = self.ctx()
        backup = self.file_id(ctx, "backup_log_90_days.csv")
        # "Jana Hamdan" is in the accounts export, not in the backup log row that is cited.
        self.assertIsNone(ou.check_statement("Jana Hamdan appears among the staff of the company.", f"{backup}:row2", ctx)[0])
        self.assertEqual(ou.check_statement("Backups are copied to Veeam Cloud.", f"{backup}:row2", ctx)[0],
                         "invented_name")
        self.assertEqual(ou.check_statement("The backup job runs at 23:45.", f"{backup}:row2", ctx)[0], "invented_number")
        # PayEase (the HR payroll supplier) is in the organization's scope but not in the IT scope.
        self.assertIsNone(ou.check_statement("Payroll is processed by PayEase.", f"{backup}:row2", ctx)[0])
        it_ctx = self.ctx("IT")
        self.assertEqual(ou.check_statement("Payroll is processed by PayEase.",
                                            f"{self.file_id(it_ctx, 'backup_log_90_days.csv')}:row2", it_ctx)[0],
                         "invented_name")

    def test_purpose_text_is_not_evidence(self):
        ctx = self.ctx(purpose="We believe all backups are restore tested every month by IT.")
        backup = self.file_id(ctx, "backup_log_90_days.csv")
        self.assertEqual(ou.check_statement("All backups are restore tested every month.", "purpose", ctx)[0],
                         "unknown_source")
        self.assertEqual(ou.check_statement("All backups are restore tested every month by IT.", f"{backup}:row2", ctx)[0],
                         "objective_used_as_evidence")
        self.assertIsNone(ou.check_statement("A nightly backup job runs for the production wallet database.",
                                             f"{backup}:row2", ctx)[0])

    # -- fix 3: the organization profile is merged from department profiles --------------------

    def test_keys_are_stable_and_the_organization_profile_merges_department_statements(self):
        whole, it_ctx = self.ctx(), self.ctx("IT")
        self.assertEqual(self.file_id(whole, "backup_log_90_days.csv"), self.file_id(it_ctx, "backup_log_90_days.csv"))
        backup = self.file_id(whole, "backup_log_90_days.csv")
        statements = [
            {"topic": "processes", "text": "A nightly backup job runs for the production wallet database.",
             "source_key": f"{backup}:row2", "department": "IT"},
            {"topic": "processes", "text": "A nightly backup job runs for the production wallet database.",
             "source_key": f"{backup}:row2", "department": "Finance"},
            {"topic": "business", "text": "Backups are copied to Veeam Cloud.", "source_key": f"{backup}:row2",
             "department": "IT"}]
        merged = ou.merge_profiles(whole, statements)
        self.assertEqual(len(merged["statements"]), 1)  # duplicate merged
        self.assertEqual(merged["removed"][0]["reason"], "invented_name")  # same gates again
        self.assertTrue(merged["merged_from_departments"])
        self.assertEqual(merged["statements"][0]["sources"][0]["file"], "backup_log_90_days.csv")

    # -- fix 4: asset reviews retry once, then "needs review" ----------------------------------

    def test_asset_review_retries_once_then_needs_review(self):
        from ai_onboarding.llm_errors import AiProviderError

        ctx = self.ctx()
        asset = self.asset(ctx, "Backup server (DUMMY)")
        good = {name: {"level": "3", "rationale": "The backup server holds wallet database copies.", "source_key": asset["cite"]}
                for name in ou.CIA}

        class Flaky:
            def __init__(self, failures):
                self.failures, self.calls = failures, []

            def generate_structured(self, **kw):
                self.calls.append(kw)
                if len(self.calls) <= self.failures:
                    raise AiProviderError("local_ai_invalid_json", "The local AI provider did not return a valid JSON object.")
                return json.loads(json.dumps(good))

        once = SimpleNamespace(provider=Flaky(1), config=SimpleNamespace(model="m", timeout_seconds=60, max_output_tokens=1200))
        draft = ou.generate_draft(once, ctx, "asset", asset=asset)
        self.assertEqual(len(once.provider.calls), 2)
        self.assertEqual(draft["ratings"]["confidentiality"]["level"], "3")
        self.assertEqual(once.provider.calls[0]["max_output_tokens"], ou.ASSET_TOKENS)
        twice = SimpleNamespace(provider=Flaky(2), config=once.config)
        draft = ou.generate_draft(twice, ctx, "asset", asset=asset)
        self.assertEqual(draft["status"], ou.NEEDS_REVIEW)
        self.assertIn("failed twice", draft["reason"])
        self.assertTrue(all(r["level"] == "not_rated" for r in draft["ratings"].values()))

    # -- fix 5: information types are candidates found by code -------------------------------

    def test_information_types_are_code_candidates_described_with_a_source(self):
        ctx = self.ctx()
        types = {t["type"]: t["sources"] for t in ctx.info_types}
        for expected in ("Card and payment transaction data", "Employee and HR data", "Logs and monitoring data",
                         "Identity and access data"):
            self.assertIn(expected, types)
        training = self.file_id(ctx, "security_training_records.xlsx")
        backup = self.file_id(ctx, "backup_log_90_days.csv")
        self.assertIn(training, types["Employee and HR data"])
        draft = ou.gate_draft("scope", {"information_types": [
            {"type": "Employee and HR data", "text": "Training records list staff by department.",
             "source_key": f"{training}:Training:row2"},
            {"type": "Employee and HR data", "text": "The backup job copies the wallet database.",
             "source_key": f"{backup}:row2"},
            {"type": "Medical data", "text": "The company keeps staff records.", "source_key": f"{training}:Training:row2"}],
            "exclusions": [], "missing_information": []}, ctx)
        self.assertEqual([i["text"] for i in draft["information_types"]], ["Training records list staff by department."])
        self.assertEqual(sorted(r["reason"] for r in draft["removed"]), ["source_not_of_this_type", "type_not_a_candidate"])
        schema = ou._schema("scope", ["1"], [t["type"] for t in ctx.info_types])
        self.assertEqual(schema["properties"]["information_types"]["items"]["properties"]["type"]["enum"],
                         [t["type"] for t in ctx.info_types])

    # -- earlier checks, new format ------------------------------------------------------------

    def test_asset_review_rates_on_the_native_scale_and_owner_comes_from_the_record(self):
        ctx = self.ctx()
        unowned = self.asset(ctx, "Backup server (DUMMY)")
        key = unowned["cite"]
        output = {"confidentiality": {"level": "3", "rationale": "The backup server holds copies of the wallet database.",
                                      "source_key": key},
                  "integrity": {"level": "4", "rationale": "Backups must be exact copies.", "source_key": "nowhere"},
                  "availability": {"level": "not_rated", "rationale": "No availability need is recorded.", "source_key": key}}
        sel = selection(output)
        draft = ou.generate_draft(sel, ctx, "asset", asset=unowned)
        self.assertEqual(draft["owner"], {"present": False, "owners": [], "note": "Owner missing (computed from the record)."})
        self.assertEqual((draft["ratings"]["confidentiality"]["level"], draft["ratings"]["confidentiality"]["native_value"]),
                         ("3", 2))  # scale 1-4: displayed 3 = stored 2
        self.assertEqual(draft["ratings"]["integrity"]["level"], "not_rated")  # unknown source
        self.assertEqual(draft["ratings"]["availability"]["level"], "not_rated")
        self.assertEqual(sel.provider.payloads[0]["scale"]["levels"], ["1", "2", "3", "4"])
        self.assertNotIn("units", json.dumps(sel.provider.payloads[0]))
        owned = ou.gate_draft("asset", output, ctx, asset=self.asset(ctx, "Active Directory (DUMMY)"),
                              to_value={"1": 0, "2": 1, "3": 2, "4": 3})
        self.assertTrue(owned["owner"]["present"])

    def test_scope_draft_lists_records_by_code_and_flags_the_5_assets_without_owner(self):
        ctx = self.ctx()
        draft = ou.gate_draft("scope", {"information_types": [], "exclusions": [],
                                        "missing_information": [{"text": "Restore test records for the backups."}]}, ctx)
        owners = [m for m in draft["missing_information"] if m.get("by_code") and m["text"].startswith("Owner not recorded")]
        self.assertEqual(sorted(m["text"].split(" for ")[1].rsplit(" (", 1)[0] for m in owners),
                         ["Backup server (DUMMY)", "Call recording archive (DUMMY)", "Card transaction data (DUMMY)",
                          "Recruitment portal (DUMMY)", "VPN gateway (DUMMY)"])
        self.assertEqual(len(draft["included"]["assets"]), 20)
        self.assertEqual(draft["included"]["departments"], ["Customer Service", "Finance", "HR", "IT"])
        self.assertEqual(draft["missing_information"][-1]["text"], "Restore test records for the backups.")

    def test_draft_endpoint_writes_nothing(self):
        before = grc_state()
        output = {"objective": f"This compliance gap assessment reviews {ds.DOMAIN} for the whole organization "
                               f"against {self.c.framework.name}."}
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=selection(output)):
            response = self.post(action="draft", kind="objective", domain_id=str(self.domain.pk),
                                 framework_id=str(self.c.framework.id))
        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(response.data["business_records_written"])
        self.assertIn("compliance gap assessment", response.data["draft"]["objective"])
        self.assertEqual(grc_state(), before)

    # -- live run 2 fixes: objective may restate the purpose; scope retries; candidate keys are real

    def test_objective_may_restate_the_purpose(self):
        ctx = self.ctx(purpose="Prepare for the certification audit of the company next year.")
        draft = ou.gate_draft("objective", {"objective": "This compliance gap assessment will prepare for the "
                                                         "certification audit of the company next year."}, ctx)
        self.assertNotEqual(draft["objective"], "not_rated")

    def test_candidate_keys_are_citable(self):
        ctx = self.ctx()
        for t in ctx.info_types:
            self.assertTrue(t["cite_one_of"])
            for example in t["cite_one_of"]:
                self.assertIn(ou._norm_key(example["source_key"]), ctx.citable, t["type"])

    def test_scope_retries_then_needs_review_with_the_code_parts(self):
        from ai_onboarding.llm_errors import AiProviderError

        class Down:
            calls = 0

            def generate_structured(self, **kw):
                Down.calls += 1
                raise AiProviderError("ai_provider_request_failed", "timed out")

        sel = SimpleNamespace(provider=Down(), config=SimpleNamespace(model="m", timeout_seconds=60, max_output_tokens=1200))
        draft = ou.generate_draft(sel, self.ctx(), "scope")
        self.assertEqual(Down.calls, 3)  # 2 scope attempts + the focused missing-information call
        self.assertEqual(draft["status"], ou.NEEDS_REVIEW)
        self.assertEqual(draft["missing_information_by_model"],
                         {"accepted": 0, "retried": True, "failure": "ai_provider_request_failed"})
        self.assertEqual(len([m for m in draft["missing_information"] if m.get("by_code")]), 5)
        self.assertTrue(draft["information_type_candidates"])

    def test_scope_missing_information_from_the_model_always_runs(self):
        """Step 2 precision item 10: when the scope answer keeps no model missing-information statement, one
        focused call asks for it alone; accepted statements are shown and counted."""
        answers = [{"information_types": [], "exclusions": [], "missing_information": []},
                   {"missing_information": [{"text": "Restore test records for the backups are not in the files."},
                                            {"text": "The approval record of the information security policy."}]}]

        class Two:
            calls = []

            def generate_structured(self, **kw):
                Two.calls.append(kw)
                return json.loads(json.dumps(answers[len(Two.calls) - 1]))

        sel = SimpleNamespace(provider=Two(), config=SimpleNamespace(model="m", timeout_seconds=60, max_output_tokens=1200))
        draft = ou.generate_draft(sel, self.ctx(), "scope")
        self.assertEqual(len(Two.calls), 2)
        self.assertIn("not a judgement", Two.calls[1]["user_payload"]["task"])
        model = [m["text"] for m in draft["missing_information"] if not m.get("by_code")]
        self.assertEqual(len(model), 2)
        self.assertEqual(draft["missing_information_by_model"], {"accepted": 2, "retried": True})
        # a scope answer that already has model statements: no extra call
        Two.calls, answers[0] = [], {"information_types": [], "exclusions": [],
                                     "missing_information": [{"text": "Restore test records for the backups."}]}
        draft = ou.generate_draft(sel, self.ctx(), "scope")
        self.assertEqual((len(Two.calls), draft["missing_information_by_model"]), (1, {"accepted": 1, "retried": False}))

    # -- asset review fix 1 (2026-12-06): only sources about this asset ------------------------

    def test_asset_review_may_cite_only_its_record_inventory_row_and_profile_statements_about_it(self):
        ctx = self.ctx("IT")
        gateway = self.asset(ctx, "Payment gateway servers (DUMMY)")
        inventory = self.file_id(ctx, "asset_inventory.xlsx")
        backup = self.file_id(ctx, "backup_log_90_days.csv")
        profile = [
            {"text": "Payment gateway servers are a supporting asset of the IT department.", "source_key": gateway["cite"]},
            {"text": "A nightly backup job runs for the production wallet database.", "source_key": f"{backup}:row2"},
            {"text": "Payment gateway servers run on Oracle Linux.", "source_key": gateway["cite"]}]  # invented name
        allowed = ou.asset_sources(ctx, gateway, profile)
        self.assertEqual({f["key"] for f in allowed.values()},
                         {gateway["cite"], f"{inventory}:Assets:row2", f"{inventory}:row2", "P1"})
        self.assertIn("DUMMY-AST-01", allowed[ou._norm_key(f"{inventory}:row2")]["text"])
        self.assertEqual(allowed[ou._norm_key("P1")]["text"], profile[0]["text"])
        # Another asset gets its own row, not the gateway's.
        backup_server = ou.asset_sources(ctx, self.asset(ctx, "Backup server (DUMMY)"))
        self.assertNotIn(ou._norm_key(f"{inventory}:row2"), backup_server)
        self.assertIn(ou._norm_key(f"{inventory}:row7"), backup_server)

        output = {"confidentiality": {"level": "4", "source_key": f"{inventory}:row2",
                                      "rationale": "The inventory lists the payment gateway servers of the IT department."},
                  "integrity": {"level": "3", "source_key": f"{backup}:row2",
                                "rationale": "The gateway handles the production wallet database jobs."},
                  "availability": {"level": "4", "source_key": "P1",
                                   "rationale": "Payment gateway servers are a supporting asset of the IT department."}}
        sel = selection(output)
        draft = ou.generate_draft(sel, ctx, "asset", asset=gateway, profile_statements=profile)
        payload = sel.provider.payloads[0]["context"]
        self.assertNotIn("department_files", payload)
        self.assertEqual([r["key"] for r in payload["inventory_rows"]], [f"{inventory}:Assets:row2"])
        self.assertEqual(payload["profile_statements"], [{"key": "P1", "text": profile[0]["text"]}])
        self.assertEqual(payload["allowed_source_keys"], [gateway["cite"], f"{inventory}:Assets:row2", "P1"])
        self.assertNotIn("backup_log_90_days.csv", json.dumps(payload))
        ratings = draft["ratings"]
        self.assertEqual(ratings["confidentiality"]["level"], "4")
        self.assertEqual(ratings["confidentiality"]["sources"][0]["file"], "asset_inventory.xlsx")
        self.assertEqual((ratings["integrity"]["level"], ratings["integrity"]["gate"]),
                         ("not_rated", "source_not_about_this_asset"))
        self.assertEqual(ratings["availability"]["level"], "4")
        self.assertEqual(ratings["availability"]["sources"][0]["kind"], "profile_statement")
        # Through the endpoint: the profile statements reach the asset review.
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=selection(output)) as made:
            from core.models import Perimeter

            response = self.post(action="draft", kind="asset", asset_cite=gateway["cite"], domain_id=str(self.domain.pk),
                                 perimeter_id=str(Perimeter.objects.get(folder=self.domain, name="IT (DUMMY)").pk),
                                 framework_id=str(self.c.framework.id), profile_statements=profile)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(made.return_value.provider.payloads[0]["context"]["profile_statements"][0]["key"], "P1")

    # -- asset review fix 2: the business-impact rubric ----------------------------------------

    def test_asset_review_prompt_has_a_business_impact_rubric_without_control_status(self):
        ctx = self.ctx("IT")
        gateway = self.asset(ctx, "Payment gateway servers (DUMMY)")
        sel = selection({name: {"level": "not_rated", "rationale": "Nothing in the sources.", "source_key": gateway["cite"]}
                         for name in ou.CIA})
        ou.generate_draft(sel, ctx, "asset", asset=gateway)
        payload = sel.provider.payloads[0]
        rubric = payload["rubric"]
        self.assertEqual(set(rubric), {"rule", *ou.CIA})
        for name in ou.CIA:
            self.assertEqual(list(rubric[name]), ["1", "2", "3", "4"])  # the native 1-4 labels
        self.assertIn("Card or payment data", rubric["confidentiality"]["4"])
        self.assertIn("payment or transaction processing", rubric["availability"]["4"])
        for word in ("business impact", "Do NOT use control status", "backups", "encryption", "monitoring",
                     "redundancy", "reviews"):
            self.assertIn(word, rubric["rule"])
        self.assertIn("never how well the asset is protected", payload["task"])
        # Another scale: the four bands are given lowest to highest.
        self.assertIn("bands_lowest_to_highest_map_onto_the_scale", ou.rubric(["low", "moderate", "high"]))

    # -- asset review fix 3: control status is not a reason; unsupported qualifiers are removed

    def test_control_status_rationale_is_not_rated(self):
        ctx = self.ctx("IT")
        gateway = self.asset(ctx, "Payment gateway servers (DUMMY)")
        key = gateway["cite"]
        output = {"confidentiality": {"level": "3", "source_key": key,
                                      "rationale": "Backups of the gateway succeed and checksums match."},
                  "integrity": {"level": "3", "source_key": key, "rationale": "There is no HA evidence for the gateway."},
                  "availability": {"level": "4", "source_key": key,
                                   "rationale": "The payment gateway servers support payment processing for the company."}}
        draft = ou.generate_draft(selection(output), ctx, "asset", asset=gateway)
        self.assertEqual((draft["ratings"]["confidentiality"]["level"], draft["ratings"]["confidentiality"]["gate"]),
                         ("not_rated", "control_status_rationale"))
        self.assertEqual(draft["ratings"]["integrity"]["gate"], "control_status_rationale")
        self.assertEqual(draft["ratings"]["availability"]["level"], "4")
        for text in ("The gateway logs show no outage.", "Card data on the servers is encrypted.",
                     "The servers are monitored and reviewed monthly.", "A redundant high-availability pair runs it."):
            self.assertTrue(ou.control_status_words(text, gateway["name"]), text)
        # The asset's own name is not control status: the Backup server holds backups.
        self.assertEqual(ou.control_status_words("The backup server holds backups of the wallet database.",
                                                 "Backup server (DUMMY)"), [])

    def test_unsupported_positive_qualifiers_are_removed_in_every_draft(self):
        ctx = self.ctx("IT")
        backup = self.file_id(ctx, "backup_log_90_days.csv")
        profile = ou.gate_draft("profile", {"statements": [
            {"topic": "processes", "text": "A backup job runs regularly for the production wallet database.",
             "source_key": f"{backup}:row2"},
            {"topic": "processes", "text": "The backup job copies the wallet database, ensuring data is recoverable.",
             "source_key": f"{backup}:row2"},
            {"topic": "processes", "text": "The backup process ensures that the wallet database is safe.",
             "source_key": f"{backup}:row2"}]}, ctx)
        self.assertEqual([s["text"] for s in profile["statements"]],
                         ["A backup job runs for the production wallet database.",
                          "The backup job copies the wallet database."])
        self.assertEqual(profile["statements"][0]["qualifiers_removed"], ["regularly"])
        self.assertEqual(profile["removed"][0]["reason"], "unsupported_qualifier")
        objective = ou.gate_draft("objective", {"objective": f"This compliance gap assessment reviews {ds.DOMAIN} "
                                                             "against the framework to ensure reliable operations."}, ctx)
        self.assertEqual(objective["objective"], f"This compliance gap assessment reviews {ds.DOMAIN} against the framework.")
        scope = ou.gate_draft("scope", {"information_types": [], "exclusions": [], "missing_information": [
            {"text": "Records that show staff properly handle card data."}]}, ctx)
        self.assertEqual(scope["missing_information"][-1]["text"], "Records that show staff handle card data.")
        # Kept when the cited unit states it.
        self.assertEqual(ou.strip_qualifiers("Accounts are reviewed regularly.", "Reviews run regularly")[1], [])
        self.assertEqual(ou.strip_qualifiers("Payroll uses a secure portal.", "")[0], "Payroll uses a portal.")

    # -- asset review fix 4: system/product names in scope are accepted in information types --

    def test_names_of_systems_in_scope_are_accepted_in_information_type_statements(self):
        ctx = self.ctx("IT")
        accounts = self.file_id(ctx, "it_active_accounts_export.csv")
        aws = self.file_id(ctx, "aws_iam_mfa_export.csv")
        draft = ou.gate_draft("scope", {"information_types": [
            {"type": "Identity and access data", "text": "Identity and access data includes Active Directory user accounts.",
             "source_key": f"{accounts}:row2"},
            {"type": "Identity and access data", "text": "Identity and access data includes AWS IAM users and their MFA status.",
             "source_key": f"{aws}:row2"},
            {"type": "Identity and access data", "text": "Active Directory's export lists the user accounts.",
             "source_key": f"{accounts}:row2"},
            {"type": "Identity and access data", "text": "User accounts are kept in Microsoft Active Directory.",
             "source_key": f"{accounts}:row2"},
            {"type": "Identity and access data", "text": "Users are managed in Okta.", "source_key": f"{accounts}:row2"}],
            "exclusions": [], "missing_information": []}, ctx)
        self.assertEqual([i["text"] for i in draft["information_types"]],
                         ["Identity and access data includes Active Directory user accounts.",
                          "Identity and access data includes AWS IAM users and their MFA status.",
                          "Active Directory's export lists the user accounts."])
        self.assertEqual([r["reason"] for r in draft["removed"]], ["invented_name", "invented_name"])  # not in scope
        # A name found only in an in-scope evidence record (its name or description) is accepted.
        self.assertIn("directory", ctx.scope_words)
        self.assertTrue({"credential", "report"} <= ctx.scope_words)  # "AWS IAM credential report (users and MFA)"

    # -- asset review fix 5: a schema mismatch is explained, then "needs review" (no more retries)

    def test_schema_mismatch_reason_is_recorded_and_the_asset_needs_review(self):
        from jsonschema import ValidationError

        from ai_onboarding.llm_errors import AiProviderExecutionError

        ctx = self.ctx("IT")
        vpn = self.asset(ctx, "VPN gateway (DUMMY)")
        schema = ou._schema("asset", ["1", "2", "3", "4"])

        class Mismatch:
            calls = 0

            def generate_structured(self, **kw):  # as llm_provider does: the jsonschema error is chained
                Mismatch.calls += 1
                bad = {"confidentiality": {"level": 4, "rationale": "VPN access for staff.", "source_key": vpn["cite"]}}
                try:
                    from jsonschema import Draft202012Validator

                    Draft202012Validator(schema).validate(bad)
                except ValidationError as exc:
                    raise AiProviderExecutionError("local_ai_provider_schema_mismatch",
                                                   "The AI response does not match the required output schema.") from exc

        sel = SimpleNamespace(provider=Mismatch(), config=SimpleNamespace(model="m", timeout_seconds=60, max_output_tokens=1200))
        with patch.object(ou.logger, "warning") as log:
            draft = ou.generate_draft(sel, ctx, "asset", asset=vpn)
        self.assertEqual(Mismatch.calls, 2)  # one retry, no further
        self.assertEqual(draft["status"], ou.NEEDS_REVIEW)
        self.assertEqual([d["attempt"] for d in draft["failure_details"]], [1, 2])
        detail = draft["failure_details"][0]
        self.assertTrue(detail["reason"] and detail["rule"] and detail["path"], detail)
        self.assertNotIn("output_excerpt", detail)  # the model output stays in the log
        self.assertEqual(log.call_count, 2)
        logged = log.call_args.kwargs
        self.assertEqual((logged["asset"], logged["failure"]), (vpn["cite"], "local_ai_provider_schema_mismatch"))
        self.assertIn("output_excerpt", logged)

    def test_rubric_words_are_not_names_in_asset_rationales(self):
        # Live run 2026-12-06: every I/A rationale began "Errors in ..." / "Loss of ..." and was refused as a name.
        ctx = self.ctx("IT")
        gateway = self.asset(ctx, "Payment gateway servers (DUMMY)")
        row = f"{self.file_id(ctx, 'asset_inventory.xlsx')}:Assets:row2"
        output = {"confidentiality": {"level": "4", "source_key": row,
                                      "rationale": "The payment gateway servers handle card and payment data."},
                  "integrity": {"level": "4", "source_key": row,
                                "rationale": "Errors in the payment gateway servers would alter payments and transactions."},
                  "availability": {"level": "4", "source_key": row,
                                   "rationale": "Loss of the payment gateway servers would stop payment processing via Stripe."}}
        draft = ou.generate_draft(selection(output), ctx, "asset", asset=gateway)
        self.assertEqual([draft["ratings"][n]["level"] for n in ou.CIA], ["4", "4", "not_rated"])
        self.assertEqual(draft["ratings"]["availability"]["gate"], "invented_name")  # Stripe is not in scope
