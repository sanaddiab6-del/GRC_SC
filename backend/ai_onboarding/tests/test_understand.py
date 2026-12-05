"""Step 1 "Understand the organization" on the PostgreSQL test database (fake model, DUMMY fixtures)."""
import io
import json
import shutil
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from django.core.files.base import ContentFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIRequestFactory, force_authenticate

from ai_onboarding import org_understanding as ou
from ai_onboarding.fixtures.dummy_nawras import dataset as ds
from ai_onboarding.tests.test_native_capability_check import _Context, grc_state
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
        from iam.models import Folder

        cls.c = _Context.build()
        call_command("seed_dummy_nawras", stdout=io.StringIO())
        cls.domain = Folder.objects.get(name=ds.DOMAIN)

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
        refused = self.post(action="context", domain_id=str(self.domain.pk))
        self.assertEqual(refused.status_code, 400)  # a framework must be chosen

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
        self.assertIn(ou._norm_key(f"{accounts['id']} row 71"), ctx.citable)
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
        check = lambda s: ou.check_sentence(s, ctx)[0]  # noqa: E731
        self.assertEqual(check("Directory accounts are exported with their status [F99 row 3]."), "unknown_source")
        self.assertEqual(check("An account shows status \"Locked forever\" in the export "
                               f"[{accounts} row 71]."), "quote_not_in_source")
        self.assertIsNone(check(f"The export lists the account of Jana Hamdan as \"Enabled\" [{accounts} row 71]."))
        self.assertEqual(check("The company runs a payment platform."), "no_citation")
        self.assertEqual(check(f"The export lists 450 accounts [{accounts} row 71]."), "invented_number")
        self.assertEqual(check(f"Accounts are managed in Oracle Identity Manager [{accounts} row 71]."), "invented_name")
        self.assertEqual(check(f"This account is non-compliant [{accounts} row 71]."), "verdict_not_allowed")

    def test_purpose_text_is_not_evidence(self):
        ctx = self.ctx(purpose="We believe all backups are restore tested every month by IT.")
        backup = self.file_id(ctx, "backup_log_90_days.csv")
        self.assertEqual(ou.check_sentence("All backups are restore tested every month [purpose].", ctx)[0],
                         "unknown_source")
        self.assertEqual(ou.check_sentence(f"All backups are restore tested every month by IT [{backup} row 2].", ctx)[0],
                         "objective_used_as_evidence")
        self.assertIsNone(ou.check_sentence(f"A nightly backup job runs for the production wallet database "
                                            f"[{backup} row 2].", ctx)[0])
        self.assertNotIn("purpose", json.dumps(sorted(ctx.citable)))

    # -- drafts ---------------------------------------------------------------------------------

    def test_asset_review_rates_on_the_native_scale_and_owner_comes_from_the_record(self):
        ctx = self.ctx()
        unowned = self.asset(ctx, "Backup server (DUMMY)")
        cite = unowned["cite"]
        output = {"confidentiality": {"level": "3", "rationale": f"The backup server holds copies of the wallet database [{cite}]."},
                  "integrity": {"level": "4", "rationale": "Backups must be exact copies."},
                  "availability": {"level": "not_rated", "rationale": f"No availability need is recorded [{cite}]."}}
        sel = selection(output)
        draft = ou.generate_draft(sel, ctx, "asset", asset=unowned)
        self.assertEqual(draft["owner"], {"present": False, "owners": [], "note": "Owner missing (computed from the record)."})
        self.assertEqual((draft["ratings"]["confidentiality"]["level"], draft["ratings"]["confidentiality"]["native_value"]),
                         ("3", 2))  # scale 1-4: displayed 3 = stored 2
        self.assertEqual(draft["ratings"]["integrity"]["level"], "not_rated")  # uncited rationale
        self.assertEqual(draft["ratings"]["availability"]["level"], "not_rated")
        self.assertEqual(sel.provider.payloads[0]["scale"]["levels"], ["1", "2", "3", "4"])
        self.assertNotIn("units", json.dumps(sel.provider.payloads[0]))
        owned = ou.gate_draft("asset", output, ctx, asset=self.asset(ctx, "Active Directory (DUMMY)"),
                              to_value={"1": 0, "2": 1, "3": 2, "4": 3})
        self.assertTrue(owned["owner"]["present"])

    def test_scope_draft_lists_records_by_code_and_flags_the_5_assets_without_owner(self):
        ctx = self.ctx()
        supplier = self.file_id(ctx, "supplier_register.xlsx")
        output = {"information_types": [f"The supplier register records customer records access by a call center [{supplier} row 2].",
                                        "Card data is stored everywhere."],
                  "exclusions": [], "missing_information": ["Restore test records for the backups."]}
        draft = ou.gate_draft("scope", output, ctx)
        owners = [m for m in draft["missing_information"] if m.get("by_code") and m["text"].startswith("Owner not recorded")]
        self.assertEqual(sorted(m["text"].split(" for ")[1].split(" [")[0] for m in owners),
                         ["Backup server (DUMMY)", "Call recording archive (DUMMY)", "Card transaction data (DUMMY)",
                          "Recruitment portal (DUMMY)", "VPN gateway (DUMMY)"])
        self.assertEqual(len(draft["included"]["assets"]), 20)
        self.assertEqual(draft["included"]["departments"], ["Customer Service", "Finance", "HR", "IT"])
        self.assertEqual(len(draft["information_types"]), 1)
        self.assertEqual(draft["removed"][0]["reason"], "no_citation")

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
