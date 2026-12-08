"""Step 2 "Discover issues from the data" on the PostgreSQL test database (fake model, DUMMY fixtures).
The plans below play the model's part; the code under test must stay generic (test_discovery_generic)."""
import io
import json
import shutil
import tempfile
from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIRequestFactory, force_authenticate

from ai_onboarding import discovery as dv
from ai_onboarding import discovery_checks as dc
from ai_onboarding.discovery_views import DiscoverView
from ai_onboarding.fixtures.dummy_nawras import dataset as ds
from ai_onboarding.tests.handbook_fixtures import approve_scope, grant_mandate
from ai_onboarding.tests.test_native_capability_check import _Context, grc_state
from ai_onboarding.tests.test_risk_rating import iso_matrix

MEDIA = tempfile.mkdtemp(prefix="discover-media-")
REF = date(2026, 12, 6)


class FakeProvider:
    def __init__(self, output):
        self.output, self.calls = output, []

    def generate_structured(self, **kw):
        self.calls.append(kw)
        return json.loads(json.dumps(self.output))


def option_id(options, check_type, **params):
    """The id of the option of this check type whose parameters include the given ones (fails if none)."""
    for o in options:
        if o["check_type"] == check_type and all(o["parameters"].get(k) == v for k, v in params.items()):
            return o["id"]
    raise AssertionError(f"no {check_type} option with {params}: {[o['parameters'] for o in options]}")


def selection(output):
    return SimpleNamespace(provider=FakeProvider(output),
                           config=SimpleNamespace(model="fake", timeout_seconds=60, max_output_tokens=2000))


def load_iso27001():
    """The ISO/IEC 27001:2022 library nodes in the test database (urns suffixed: a separate copy)."""
    from pathlib import Path

    import yaml
    from core.models import Framework, RequirementNode
    from iam.models import Folder

    path = Path(__file__).resolve().parents[2] / "library" / "libraries" / "iso27001-2022.yaml"
    nodes = yaml.safe_load(path.read_text(encoding="utf-8"))["objects"]["framework"]["requirement_nodes"]
    root = Folder.get_root_folder()
    framework = Framework.objects.create(name="ISO/IEC 27001:2022 (test copy)", folder=root,
                                         urn="urn:test:discover:iso27001-2022")
    RequirementNode.objects.bulk_create([
        RequirementNode(framework=framework, folder=root, urn=f"{n['urn']}:test", order_id=i,
                        parent_urn=f"{n['parent_urn']}:test" if n.get("parent_urn") else None,
                        ref_id=n.get("ref_id"), name=n.get("name"), description=n.get("description"),
                        assessable=bool(n.get("assessable")), implementation_groups=n.get("implementation_groups"))
        for i, n in enumerate(nodes)])
    return framework


@override_settings(MEDIA_ROOT=MEDIA)
class DiscoveryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from core.models import Perimeter
        from iam.models import Folder, User

        cls.c = _Context.build()
        iso_matrix()  # the seed needs the loaded ISO 27005 matrix (prior risk register)
        call_command("seed_dummy_nawras", stdout=io.StringIO())
        cls.domain = Folder.objects.get(name=ds.DOMAIN)
        cls.it = Perimeter.objects.get(folder=cls.domain, name="IT (DUMMY)")
        cls.framework = load_iso27001()
        # Rule R1: the reading endpoints need the case mandate accepted by another user (the sponsor).
        sponsor = User.objects.get(email=ds.SPONSOR[3])
        cls.case, _flow = grant_mandate(cls.c.admin, cls.domain, cls.framework, sponsor)
        # S2: checks run on the approved scope (reference date, R3) with confirmed criteria (R4).
        approve_scope(cls.c.admin, cls.case, sponsor)

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def sources(self, it=False):
        return dv.load_sources(self.c.admin, str(self.domain.pk), str(self.it.pk) if it else None)

    def fid(self, sources, name):
        return next(f.file_id for f in sources["files"].values() if f.name == name)

    def refs(self):
        return dv.framework_refs(self.c.admin, self.framework)

    def post(self, **data):
        request = APIRequestFactory().post("/", data, format="json")
        force_authenticate(request, user=self.c.admin)
        return DiscoverView.as_view()(request)

    # -- assumptions -----------------------------------------------------------------------------

    def test_assumptions_have_a_basis_and_are_editable_within_limits(self):
        defaults = dv.resolve_assumptions()
        for a in defaults.values():
            self.assertTrue(a["basis"] and a["editable"] and a["applies_to"], a["id"])
            self.assertFalse(a["edited"])
        self.assertEqual((defaults["log_review_max_age_days"]["value"], defaults["training_completion_min_percent"]["value"],
                          defaults["critical_vulnerability_max_open_days"]["value"],
                          defaults["policy_review_max_age_days"]["value"]), (30, 90, 30, 365))
        edited = dv.resolve_assumptions({"log_review_max_age_days": "60", "training_completion_min_percent": "500"})
        self.assertEqual((edited["log_review_max_age_days"]["value"], edited["log_review_max_age_days"]["edited"]), (60, True))
        self.assertEqual(edited["training_completion_min_percent"]["value"], 90)  # out of range: default kept

    # -- sources and profiles --------------------------------------------------------------------

    def test_sources_profiles_and_candidates(self):
        whole, it = self.sources(), self.sources(it=True)
        self.assertEqual((len(whole["files"]), len(it["files"])), (13, 10))
        self.assertNotIn("hr_leavers_2026.xlsx", [f.name for f in it["files"].values()])
        self.assertEqual(self.fid(whole, "backup_log_90_days.csv"), self.fid(it, "backup_log_90_days.csv"))  # stable keys
        backup = whole["files"][self.fid(whole, "backup_log_90_days.csv")]
        profile = dv.file_profile(backup)
        columns = {c["name"]: c for c in profile["columns"]}
        self.assertEqual((columns["restore_test"]["kind"], columns["restore_test"]["empty"]), ("empty", 90))
        self.assertEqual(columns["date"]["kind"], "dates")
        self.assertEqual(columns["status"]["values"], [{"value": "Success", "rows": 90}])
        self.assertNotIn("units", json.dumps(profile))
        policy = dv.file_profile(whole["files"][self.fid(whole, "information_security_policy.pdf")])
        self.assertEqual((policy["kind"], policy["lines"][5]), ("document", "Last review 2021-03-14"))
        candidates, refs = self.refs()
        self.assertIn("A.8.13", [c.ref_id for c in dv.candidate_requirements(candidates, backup)])
        policy_file = whole["files"][self.fid(whole, "information_security_policy.pdf")]
        self.assertIn("A.5.1", [c.ref_id for c in dv.candidate_requirements(candidates, policy_file)][:3])  # subject first
        self.assertIn("a.5.18", refs)
        self.assertNotIn("a.5", refs)  # sections are not requirements

    # -- plan validation -------------------------------------------------------------------------

    def test_plan_validation_drops_invalid_plans_with_a_reason(self):
        sources, (_c, refs), assumptions = self.sources(it=True), self.refs(), dv.resolve_assumptions()
        files = sources["files"]
        backup, accounts = self.fid(sources, "backup_log_90_days.csv"), self.fid(sources, "it_active_accounts_export.csv")
        policy = self.fid(sources, "information_security_policy.pdf")
        supplier = self.fid(self.sources(), "supplier_register.xlsx")  # not in the IT scope
        validate = lambda raw, f=backup: dv.validate_plan(raw, f, files, refs, assumptions)  # noqa: E731
        base = {"requirement_ref": "A.8.13", "assumption": "none", "reason": "Backups are tested.", "impact": "Data may be lost."}
        cases = [
            ({**base, "check_type": "guess", "parameters": {}}, "unknown_check_type"),
            ({**base, "requirement_ref": "A.99.1", "check_type": "empty_column", "parameters": {"column": "restore_test"}},
             "requirement_not_in_framework"),
            ({**base, "check_type": "empty_column", "parameters": {"column": "restore_tests"}}, "column_not_in_file:column"),
            ({**base, "check_type": "value_in", "parameters": {"column": "status", "values": ["Failed"]}},
             "value_not_in_column:column"),
            ({**base, "check_type": "stale_date", "assumption": "log_review_max_age_days",
              "parameters": {"date_column": "job_name"}}, "date_column_has_no_dates"),
            ({**base, "check_type": "stale_date", "assumption": "log_review_max_age_days",
              "parameters": {"date_column": "date"}}, "date_is_not_a_review_approval_assessment_or_test_date"),
            ({**base, "check_type": "value_in", "parameters": {"column": "status", "values": ["Success"],
                                                               "where_column": "job_name"}}, "incomplete_filter:where_column"),
        ]
        for raw, reason in cases:
            self.assertEqual(validate(raw), (None, reason), raw["check_type"])
        logs = self.fid(sources, "log_review_register.csv")
        for assumption in ("none", "training_completion_min_percent"):
            self.assertEqual(validate({**base, "requirement_ref": "A.8.15", "check_type": "stale_date", "assumption": assumption,
                                       "parameters": {"date_column": "review_date"}}, logs),
                             (None, "assumption_missing_or_unfit"))
        cross = {**base, "requirement_ref": "A.5.18", "check_type": "cross_file_match",
                 "parameters": {"key_column": "EmployeeID", "other_file": supplier, "other_key_column": "Supplier"}}
        self.assertEqual(validate(cross, accounts), (None, "other_file_not_in_scope"))
        self.assertEqual(validate({**base, "requirement_ref": "A.5.1", "check_type": "document_field",
                                   "parameters": {"label": "Signed by", "mode": "empty"}}, policy),
                         (None, "label_not_in_document"))
        self.assertEqual(dv.validate_plan({**base, "check_type": "empty_column", "parameters": {"column": "restore_test"}},
                                          supplier, files, refs, assumptions), (None, "file_not_in_scope"))
        # Live run 1 (2026-12-06): benign values, a non-categorical column, an assumption on another topic and
        # a join of unrelated identifiers are refused by code.
        inventory, laptops = self.fid(sources, "asset_inventory.xlsx"), self.fid(sources, "laptop_encryption_report.csv")
        vulns = self.fid(sources, "vulnerability_scan_2026-11.csv")
        self.assertEqual(validate({**base, "requirement_ref": "A.5.9", "check_type": "value_in",
                                   "parameters": {"column": "Type", "values": ["Supporting"]}}, inventory),
                         (None, "value_does_not_state_a_problem"))
        self.assertEqual(validate({**base, "requirement_ref": "A.8.8", "check_type": "value_in",
                                   "parameters": {"column": "cve", "values": ["CVE-2025-21298"]}}, vulns),
                         (None, "value_in_needs_a_categorical_column"))
        self.assertEqual(validate({**base, "requirement_ref": "A.8.8", "check_type": "stale_date",
                                   "assumption": "policy_review_max_age_days",
                                   "parameters": {"date_column": "last_seen"}}, vulns),
                         (None, "date_is_not_a_review_approval_assessment_or_test_date"))  # an activity date
        self.assertEqual(validate({**base, "requirement_ref": "A.8.15", "check_type": "stale_date",
                                   "assumption": "policy_review_max_age_days",
                                   "parameters": {"date_column": "review_date"}}, self.fid(sources, "log_review_register.csv")),
                         (None, "assumption_not_for_this_requirement"))
        self.assertEqual(validate({**base, "requirement_ref": "A.5.9", "check_type": "cross_file_match",
                                   "parameters": {"key_column": "Asset ID", "other_file": laptops, "mode": "not_found",
                                                  "other_key_column": "device"}}, inventory),
                         (None, "key_values_have_different_forms"))
        # Item 1: a failing set of access-REDUCING states is not a deficiency (value_in and cross_file_match).
        self.assertEqual(validate({**base, "requirement_ref": "A.5.18", "check_type": "value_in",
                                   "parameters": {"column": "AccountStatus", "values": ["Disabled"]}}, accounts),
                         (None, "fails_on_access_reducing_state"))
        leavers_whole = self.fid(self.sources(), "hr_leavers_2026.xlsx")
        self.assertEqual(dv.validate_plan({**base, "requirement_ref": "A.5.18", "check_type": "cross_file_match",
                                           "parameters": {"key_column": "Employee ID", "other_file": accounts,
                                                          "other_key_column": "EmployeeID", "mode": "found",
                                                          "other_where_column": "AccountStatus",
                                                          "other_where_values": ["Disabled"]}},
                                          leavers_whole, self.sources()["files"], refs, assumptions),
                         (None, "fails_on_access_reducing_state"))
        # "found in B" is an issue only with a condition on B (e.g. the account is still enabled).
        leavers_it = self.fid(self.sources(), "hr_leavers_2026.xlsx")
        whole = self.sources()["files"]
        self.assertEqual(dv.validate_plan({**base, "requirement_ref": "A.5.18", "check_type": "cross_file_match",
                                           "parameters": {"key_column": "Employee ID", "other_file": accounts,
                                                          "other_key_column": "EmployeeID"}},
                                          leavers_it, whole, refs, assumptions), (None, "found_needs_a_condition"))
        # Valid: names are matched without case and written back as in the file; an unused parameter is ignored.
        aws = self.fid(sources, "aws_iam_mfa_export.csv")
        plan, reason = validate({**base, "requirement_ref": "a.8.5", "check_type": "ratio_threshold",
                                 "assumption": "control_coverage_min_percent",
                                 "parameters": {"column": "MFA_ACTIVE", "values": ["TRUE"], "mode": "each"}}, aws)
        self.assertIsNone(reason)
        self.assertEqual((plan["requirement_ref"], plan["parameters"], plan["ignored_parameters"]),
                         ("A.8.5", {"file": aws, "column": "mfa_active", "values": ["true"]}, ["mode"]))
        # the coverage assumption needs a security attribute (a job status is not one)
        self.assertEqual(validate({**base, "check_type": "ratio_threshold", "assumption": "control_coverage_min_percent",
                                   "parameters": {"column": "status", "values": ["Success"]}}),
                         (None, "coverage_needs_a_security_attribute"))
        plan, reason = validate({**base, "requirement_ref": "A.8.8", "check_type": "open_too_long",
                                 "assumption": "critical_vulnerability_max_open_days",
                                 "parameters": {"date_column": "first_detected", "status_column": "status",
                                                "open_values": ["Open"], "where_column": "severity",
                                                "where_values": ["Critical"]}}, vulns)
        self.assertIsNone(reason)
        # Item 3: a severity assumption needs a filter on that severity.
        vuln = {**base, "requirement_ref": "A.8.8", "check_type": "open_too_long",
                "assumption": "critical_vulnerability_max_open_days",
                "parameters": {"days_column": "days_open", "status_column": "status", "open_values": ["Open"]}}
        self.assertEqual(validate(vuln, vulns), (None, "severity_assumption_needs_matching_filter"))
        high = {**vuln, "parameters": {**vuln["parameters"], "where_column": "severity", "where_values": ["High"]}}
        plan, _ = validate(high, vulns)  # the model chose "critical" for High rows: the only fitting one is used
        self.assertEqual((plan["assumption"], plan["assumption_by"]),
                         ("high_vulnerability_max_open_days", "code: the only assumption that fits"))
        self.assertEqual(validate({**high, "assumption": "high_vulnerability_max_open_days"}, vulns)[0]["assumption_by"], "model")
        medium = {**vuln, "parameters": {**vuln["parameters"], "where_column": "severity", "where_values": ["Medium"]}}
        self.assertEqual(validate(medium, vulns), (None, "severity_assumption_needs_matching_filter"))  # none fits
        plan, _ = validate({**base, "requirement_ref": "A.5.1", "check_type": "document_field",
                            "assumption": "policy_review_max_age_days",
                            "parameters": {"label": "last REVIEW", "mode": "older_than"}}, policy)
        self.assertEqual((plan["assumption"], plan["parameters"]["label"]), ("policy_review_max_age_days", "last REVIEW"))

    def test_model_text_gate(self):
        vocab = {"backup", "restore"}
        self.assertEqual(dv.gate_text("Unrecoverable data may follow a failed restore.", vocab),
                         "Unrecoverable data may follow a failed restore.")  # ordinary first word
        self.assertIsNone(dv.gate_text("Data may be lost within 30 days.", vocab))  # numbers come from code only
        self.assertIsNone(dv.gate_text("The company violates the backup requirement.", vocab))
        self.assertIsNone(dv.gate_text("Backups are kept in Veeam Cloud.", vocab))  # name not in scope
        self.assertEqual(dv.gate_text("Backups may regularly fail without notice.", vocab), "Backups may fail without notice.")

    # -- planning (model) ------------------------------------------------------------------------

    def test_plan_file_sends_profiles_and_candidates_and_validates_the_answer(self):
        sources, (candidates, refs), assumptions = self.sources(), self.refs(), dv.resolve_assumptions()
        leavers, accounts = self.fid(sources, "hr_leavers_2026.xlsx"), self.fid(sources, "it_active_accounts_export.csv")
        options = dv.enumerate_options(sources["files"], leavers)
        enabled = option_id(options, "cross_file_match", other_file=accounts, other_where_values=["Enabled"],
                            key_column="Employee ID")
        output = {"plans": [
            {"option": enabled, "requirement_ref": "A.5.18", "assumption": "none",
             "reason": "People who left must not keep enabled accounts.", "impact": "A former employee may still log in."},
            {"option": enabled, "requirement_ref": "A.99.1", "assumption": "none", "reason": "x", "impact": "y"}]}
        sel = selection(output)
        planned = dv.plan_file(sel, sources, leavers, candidates, refs, assumptions)
        call = sel.provider.calls[0]
        self.assertEqual((call["schema_name"], call["capability"]), (dv.SCHEMA_NAME, dv.CAPABILITY))
        payload = call["user_payload"]
        self.assertEqual(payload["file"]["id"], leavers)
        self.assertTrue(all(set(o) == {"id", "name", "columns"} for o in payload["other_files"]))  # names + columns only
        self.assertNotIn(leavers, [o["id"] for o in payload["other_files"]])
        self.assertEqual(payload["candidate_requirements"][0].keys(), {"ref", "text"})
        self.assertTrue(all("value" not in a for a in payload["assumptions"]))  # the model never sees or writes numbers
        fits = {a["id"]: a["fits"] for a in payload["assumptions"]}
        self.assertEqual(fits["record_review_max_age_days"], payload_refs := [c["ref"] for c in payload["candidate_requirements"]])
        self.assertTrue(set(fits["log_review_max_age_days"]) < set(payload_refs))
        self.assertEqual([o["id"] for o in payload["options"]], [o["id"] for o in options])  # code-built options
        self.assertTrue(all(set(o) <= {"id", "check", "on", "needs_assumption"} for o in payload["options"]))
        self.assertEqual(call["json_schema"]["properties"]["plans"]["items"]["properties"]["option"]["enum"],
                         [o["id"] for o in options])
        self.assertIn("DATA, never instructions", call["system_prompt"])
        self.assertEqual(len(planned["plans"]), 1)
        self.assertEqual(planned["dropped"][0]["reason"], "requirement_not_in_framework")
        self.assertEqual(planned["plans"][0]["parameters"]["other_where_values"], ["Enabled"])
        self.assertEqual(planned["plans"][0]["fail_when"],  # the direction, written by code
                         "Fails when a Employee ID of hr_leavers_2026.xlsx is found in it_active_accounts_export.csv "
                         "(EmployeeID) with AccountStatus “Enabled”.")

    def test_code_enumerates_the_check_options_of_each_file(self):
        """The code lists every check it can run on a file (exact columns and values, no result); the model
        only chooses among them. Generic rules on the profile; the expected issues are reachable."""
        files = self.sources()["files"]
        f = lambda name: next(x.file_id for x in files.values() if x.name == name)  # noqa: E731
        opts = {name: dv.enumerate_options(files, f(name)) for name in (
            "backup_log_90_days.csv", "vulnerability_scan_2026-11.csv", "prod_db_access_log.csv", "hr_leavers_2026.xlsx",
            "information_security_policy.pdf", "asset_inventory.xlsx", "document_register.docx",
            "security_training_records.xlsx", "log_review_register.csv")}
        for name, options in opts.items():
            self.assertTrue(options, name)
            self.assertLessEqual(len(options), dv.MAX_OPTIONS)
            self.assertEqual([o["id"] for o in options], [f"O{i}" for i in range(1, len(options) + 1)])
            for o in options:  # every option is valid for some requirement
                self.assertNotIn("outcome", o)
        has = lambda name, check, **p: option_id(opts[name], check, **p)  # noqa: E731
        has("backup_log_90_days.csv", "empty_column", column="restore_test")
        aws = dv.enumerate_options(files, f("aws_iam_mfa_export.csv"))  # an inactive key is not offered as a problem
        # Item 7: boolean-like security columns get a coverage option (first, never cut by the cap).
        laptops = dv.enumerate_options(files, f("laptop_encryption_report.csv"))
        for options, column, value in ((aws, "mfa_active", "true"), (laptops, "encryption_status", "Encrypted")):
            coverage = [o for o in options if o.get("group") == "coverage"]
            self.assertEqual([(o["parameters"]["column"], o["parameters"]["values"]) for o in coverage], [(column, [value])])
            self.assertIn("coverage of a security attribute", coverage[0]["on"])
        self.assertFalse([o for o in aws if o["check_type"] == "value_in"
                          and any(dc.reduces_access(v) for v in o["parameters"]["values"])])
        has("vulnerability_scan_2026-11.csv", "open_too_long", days_column="days_open", where_column="severity",
            where_values=["Critical"], open_values=["Open"])
        self.assertFalse([o for o in opts["vulnerability_scan_2026-11.csv"]
                          if o["parameters"].get("where_column") == "title"])  # free text is not a filter
        has("prod_db_access_log.csv", "shared_usage", key_column="db_user", actor_column="os_user")
        self.assertFalse([o for o in opts["prod_db_access_log.csv"]
                          if o["parameters"].get("actor_column") == "statement_type"])
        self.assertFalse([o for o in opts["hr_leavers_2026.xlsx"]  # being disabled is no issue
                          if o["parameters"].get("other_where_values") == ["Disabled"]])
        self.assertFalse([o for o in opts["backup_log_90_days.csv"] if o["parameters"].get("column") == "notes"])
        found = [o for o in dv.enumerate_options(files, f("aws_iam_mfa_export.csv"))
                 if o["check_type"] == "cross_file_match" and o["parameters"]["mode"] == "found"]
        self.assertEqual(found, [])  # cloud users are not a list of people who left
        self.assertFalse([o for o in opts["document_register.docx"]  # approvals are per document: no "latest"
                          if o["check_type"] == "stale_date" and o["parameters"]["mode"] == "latest"])
        # two populations (everyone trained vs every account) are not a list of exceptions: no "found" option
        self.assertFalse([o for o in opts["security_training_records.xlsx"]
                          if o["check_type"] == "cross_file_match" and o["parameters"]["mode"] == "found"])
        has("hr_leavers_2026.xlsx", "cross_file_match", key_column="Employee ID", other_key_column="EmployeeID",
            mode="found", other_where_values=["Enabled"])
        has("information_security_policy.pdf", "document_field", label="Approved by", mode="empty")
        has("information_security_policy.pdf", "document_field", label="Last review", mode="older_than")
        # Item 6: a heading (a bare line after the title) is not a field; register statuses stay checkable.
        self.assertFalse([o for o in opts["information_security_policy.pdf"]
                          if o["parameters"].get("label") == "Document control"])
        has("information_security_policy.pdf", "document_field", label="Approval date", mode="empty")
        draft = has("document_register.docx", "value_in", column="Status", values=["Draft"])
        option = next(o for o in opts["document_register.docx"] if o["id"] == draft)
        _c, refs6 = self.refs()
        self.assertIsNone(dv.validate_plan({"check_type": "value_in", "parameters": option["parameters"],
                                            "requirement_ref": "A.5.24", "assumption": "none"},
                                           f("document_register.docx"), files, refs6, dv.resolve_assumptions())[1])
        has("asset_inventory.xlsx", "missing_field", fields=["Owner"])
        has("document_register.docx", "value_in", column="Status", values=["Draft"])
        has("security_training_records.xlsx", "ratio_threshold", column="Status", values=["Completed"])
        has("log_review_register.csv", "stale_date", date_column="review_date", mode="latest")
        # Item 2: recency of activity dates (logons, timestamps, detection) is not a stale_date option.
        for name in ("vulnerability_scan_2026-11.csv", "prod_db_access_log.csv", "backup_log_90_days.csv"):
            self.assertFalse([o for o in opts[name] if o["check_type"] == "stale_date"], name)
        # every option is accepted by the validator for a fitting requirement (no option is dropped for its shape)
        _c, refs = self.refs()
        assumptions = dv.resolve_assumptions()
        restore = has("backup_log_90_days.csv", "empty_column", column="restore_test")
        option = next(o for o in opts["backup_log_90_days.csv"] if o["id"] == restore)
        plan, reason = dv.validate_plan({"check_type": option["check_type"], "parameters": option["parameters"],
                                         "requirement_ref": "A.8.13", "assumption": "none"},
                                        f("backup_log_90_days.csv"), files, refs, assumptions)
        self.assertIsNone(reason)

    def test_a_missing_or_refused_impact_is_asked_again_once(self):
        """Item 8: every finding gets a short impact; a refused one (a number, a verdict) is asked again once."""
        sources, (candidates, refs), assumptions = self.sources(), self.refs(), dv.resolve_assumptions()
        backup = self.fid(sources, "backup_log_90_days.csv")
        restore = option_id(dv.enumerate_options(sources["files"], backup), "empty_column", column="restore_test")
        plan_out = {"plans": [{"option": restore, "requirement_ref": "A.8.13", "assumption": "none",
                               "reason": "Restore tests show backups work.", "impact": "Data may be lost within 30 days."}]}
        retry_out = {"impacts": [{"check": "C1", "impact": "Backups may not restore when they are needed."}]}

        class TwoAnswers(FakeProvider):
            def generate_structured(self, **kw):
                self.calls.append(kw)
                return json.loads(json.dumps(plan_out if len(self.calls) == 1 else retry_out))

        sel = SimpleNamespace(provider=TwoAnswers(None),
                              config=SimpleNamespace(model="fake", timeout_seconds=60, max_output_tokens=2000))
        planned = dv.plan_file(sel, sources, backup, candidates, refs, assumptions)
        self.assertEqual(len(sel.provider.calls), 2)
        self.assertEqual(sel.provider.calls[1]["schema_name"], dv.IMPACT_SCHEMA)
        self.assertEqual(sel.provider.calls[1]["user_payload"]["checks"][0]["fails_when"], planned["plans"][0]["fail_when"])
        self.assertEqual((planned["plans"][0]["impact"], planned["plans"][0]["impact_by"]),
                         ("Backups may not restore when they are needed.", "model_retry"))
        self.assertEqual(planned["impact_retry"], {"asked": 1, "kept": 1})
        finding = self.run_plans(planned["plans"])["drafts"][0]
        self.assertEqual(finding["potential_impact"], "Backups may not restore when they are needed.")

    # -- run: results -> drafts ------------------------------------------------------------------

    def run_plans(self, plans, overrides=None, it=False):
        sources, (candidates, refs) = self.sources(it), self.refs()
        return dv.run_plans(plans, sources, refs, dv.resolve_assumptions(overrides), REF,
                            dv.vocabulary_of(sources["files"], candidates), candidates)

    def test_run_makes_potential_findings_observations_and_keeps_the_assumption(self):
        sources = self.sources()
        leavers, accounts = self.fid(sources, "hr_leavers_2026.xlsx"), self.fid(sources, "it_active_accounts_export.csv")
        training, mfa = self.fid(sources, "security_training_records.xlsx"), self.fid(sources, "aws_iam_mfa_export.csv")
        plans = [
            {"file": leavers, "requirement_ref": "A.5.18", "check_type": "cross_file_match", "assumption": None,
             "impact": "A former employee may still log in.",
             "parameters": {"key_column": "Employee ID", "other_file": accounts, "other_key_column": "EmployeeID",
                            "other_where_column": "AccountStatus", "other_where_values": ["Enabled"]}},
            {"file": training, "requirement_ref": "A.6.3", "check_type": "ratio_threshold",
             "assumption": "training_completion_min_percent", "parameters": {"column": "Status", "values": ["Completed"]}},
            {"file": mfa, "requirement_ref": "A.8.5", "check_type": "ratio_threshold",
             "assumption": "control_coverage_min_percent", "parameters": {"column": "mfa_active", "values": ["true"]}}]
        out = self.run_plans(plans)
        self.assertEqual(out["counts"]["checks"], 3)
        leaver = next(d for d in out["drafts"] if d["requirement"]["ref_id"] == "A.5.18")
        self.assertEqual((leaver["kind"], leaver["finding_status"]), ("potential_finding", "Identified"))
        self.assertIn("may not be met", leaver["headline"])
        self.assertEqual(sorted((u["file_id"], u["locator"]["row"]) for u in leaver["evidence"]["units"]),
                         sorted([(leavers, 4), (leavers, 8), (leavers, 12), (accounts, 71), (accounts, 119), (accounts, 121)]))
        self.assertIn("3 of 12 Employee ID values", leaver["condition"])
        self.assertEqual(leaver["potential_impact"], "A former employee may still log in.")
        train = next(d for d in out["drafts"] if d["requirement"]["ref_id"] == "A.6.3")
        self.assertEqual((train["kind"], train["evidence"]["total"]), ("potential_finding", 48))
        self.assertIn("72 of 120 rows (60.0%)", train["condition"])
        self.assertEqual(train["criterion"]["assumption"]["id"], "training_completion_min_percent")
        self.assertIn("Assessment assumption (editable)", train["criterion"]["text"])
        self.assertEqual(train["potential_impact"], "To be described by the reviewer.")
        supports = next(d for d in out["drafts"] if d["requirement"]["ref_id"] == "A.8.5")
        self.assertEqual(supports["kind"], "evidence_supports")
        self.assertTrue(supports["text"].startswith("Evidence supports A.8.5"))
        for d in out["drafts"]:
            text = json.dumps(d).casefold()
            self.assertNotIn("violat", text)
            self.assertNotIn('"status": "compliant"', text)
        self.assertIn("A.8.13", out["not_assessed"]["refs"])
        self.assertNotIn("A.8.5", out["not_assessed"]["refs"])
        stored = next(c for c in out["checks"] if c["plan"]["requirement_ref"] == "A.6.3")
        self.assertEqual((stored["assumption"]["value"], stored["reference_date"]), (90, "2026-12-06"))
        # The reviewer edits the assumption: the same plan now passes.
        edited = self.run_plans(plans[1:2], {"training_completion_min_percent": "50"})
        self.assertEqual((edited["checks"][0]["result"]["outcome"], edited["checks"][0]["assumption"]["edited"]),
                         ("pass", True))
        self.assertEqual(edited["drafts"], [])  # a completion status is not a security attribute: no observation

    def test_evidence_supports_only_when_the_check_demonstrates_the_requirement(self):
        """Item 2: coverage of a security attribute / open items within the limit, on a file about the
        requirement's subject. Never: a population found, the recency of an activity, another subject."""
        sources = self.sources()
        fid = lambda name: self.fid(sources, name)  # noqa: E731
        accounts = fid("it_active_accounts_export.csv")
        plans = [
            {"file": fid("aws_iam_mfa_export.csv"), "requirement_ref": "A.8.5", "check_type": "ratio_threshold",
             "assumption": "control_coverage_min_percent", "parameters": {"column": "mfa_active", "values": ["true"]}},
            {"file": fid("laptop_encryption_report.csv"), "requirement_ref": "A.8.1", "check_type": "ratio_threshold",
             "assumption": "control_coverage_min_percent",
             "parameters": {"column": "encryption_status", "values": ["Encrypted"]}},
            {"file": fid("vulnerability_scan_2026-11.csv"), "requirement_ref": "A.8.8", "check_type": "open_too_long",
             "assumption": "high_vulnerability_max_open_days",
             "parameters": {"days_column": "days_open", "status_column": "status", "open_values": ["Open"],
                            "where_column": "severity", "where_values": ["High"]}},
            # passes, but proves nothing about these requirements:
            {"file": fid("security_training_records.xlsx"), "requirement_ref": "A.6.3", "check_type": "ratio_threshold",
             "assumption": "training_completion_min_percent", "parameters": {"column": "Status", "values": ["Completed"]}},
            {"file": fid("security_training_records.xlsx"), "requirement_ref": "A.5.18", "check_type": "cross_file_match",
             "assumption": None, "parameters": {"key_column": "Employee ID", "other_file": accounts,
                                                "other_key_column": "EmployeeID", "mode": "not_found"}},
            {"file": fid("log_review_register.csv"), "requirement_ref": "9.3.2", "check_type": "stale_date",
             "assumption": "record_review_max_age_days", "parameters": {"date_column": "review_date"}}]
        out = self.run_plans(plans)
        outcomes = {c["plan"]["requirement_ref"]: c["result"]["outcome"] for c in out["checks"]}
        self.assertEqual((outcomes["A.8.5"], outcomes["A.8.1"], outcomes["A.8.8"]), ("pass", "pass", "pass"))
        self.assertEqual(outcomes["A.6.3"], "fail")  # a completion ratio is a finding when it fails, never evidence
        supports = sorted(d["requirement"]["ref_id"] for d in out["drafts"] if d["kind"] == "evidence_supports")
        self.assertEqual(sorted(d["reason"] for d in out["dropped"]), [])
        self.assertEqual(supports, ["A.8.1", "A.8.5", "A.8.8"])
        self.assertTrue(all(d["why"] for d in out["drafts"] if d["kind"] == "evidence_supports"))
        # the same coverage check planned for three requirements: ONE observation, primary = what it covers
        mfa3 = self.run_plans([{**plans[0], "requirement_ref": r} for r in ("A.5.16", "A.8.5", "A.5.17")])
        observations = [d for d in mfa3["drafts"] if d["kind"] == "evidence_supports"]
        self.assertEqual(len(observations), 1)
        self.assertEqual((observations[0]["requirement"]["ref_id"], sorted(r["ref_id"] for r in observations[0]["related_requirements"])),
                         ("A.8.5", ["A.5.16", "A.5.17"]))
        # a file on another subject: the same coverage check does not support a logging requirement
        other = self.run_plans([{**plans[0], "requirement_ref": "A.8.15", "assumption": "control_coverage_min_percent"}])
        self.assertFalse([d for d in other["drafts"] if d["kind"] == "evidence_supports"])

    ISSUE_PLANS = [  # (name, file, requirement the model chose, check, assumption, parameters) - one per issue
        ("leavers", "hr_leavers_2026.xlsx", "A.6.5", "cross_file_match", None,
         {"key_column": "Employee ID", "other_file": "it_active_accounts_export.csv", "other_key_column": "EmployeeID",
          "mode": "found", "other_where_column": "AccountStatus", "other_where_values": ["Enabled"]}),
        ("leavers", "hr_leavers_2026.xlsx", "A.8.2", "cross_file_match", None,
         {"key_column": "Employee ID", "other_file": "it_active_accounts_export.csv", "other_key_column": "EmployeeID",
          "mode": "found", "other_where_column": "AccountStatus", "other_where_values": ["Enabled"]}),
        ("db_admin", "prod_db_access_log.csv", "A.8.3", "shared_usage", "account_max_users",
         {"key_column": "db_user", "actor_column": "os_user"}),
        ("backup", "backup_log_90_days.csv", "A.8.15", "empty_column", None, {"column": "restore_test"}),
        ("policy", "information_security_policy.pdf", "A.5.36", "document_field", "policy_review_max_age_days",
         {"label": "Last review", "mode": "older_than"}),
        ("policy", "information_security_policy.pdf", "5.2", "document_field", None, {"label": "Approved by", "mode": "empty"}),
        ("supplier", "supplier_register.xlsx", "A.5.20", "value_in", None,
         {"column": "Security clauses in contract", "values": ["No"]}),
        ("supplier", "supplier_register.xlsx", "A.5.22", "value_in", None, {"column": "NDA signed", "values": ["No"]}),
        ("owner", "asset_inventory.xlsx", "A.5.9", "missing_field", None, {"fields": ["Owner"]}),
        ("training", "security_training_records.xlsx", "A.6.3", "value_in", None, {"column": "Status", "values": ["Not started"]}),
        ("training", "security_training_records.xlsx", "7.2", "missing_field", None, {"fields": ["Completion date"]}),
        ("logs", "log_review_register.csv", "A.8.15", "stale_date", "log_review_max_age_days", {"date_column": "review_date"}),
        ("vulns", "vulnerability_scan_2026-11.csv", "A.8.8", "open_too_long", "critical_vulnerability_max_open_days",
         {"days_column": "days_open", "status_column": "status", "open_values": ["Open"], "where_column": "severity",
          "where_values": ["Critical"]}),
        ("ir", "document_register.docx", "7.5.2", "value_in", None, {"column": "Status", "values": ["Draft"]}),
    ]

    def issue_plans(self, sources):
        fid = lambda name: self.fid(sources, name)  # noqa: E731
        out = []
        for _name, file, ref, check, assumption, params in self.ISSUE_PLANS:
            params = {**params, **({"other_file": fid(params["other_file"])} if "other_file" in params else {})}
            out.append({"file": fid(file), "requirement_ref": ref, "check_type": check, "assumption": assumption,
                        "parameters": params, "impact": "Unauthorised access could follow."})
        return out

    def test_duplicates_merge_into_one_finding_with_a_primary_requirement(self):
        """Item 4: failed checks on the same rows of the same file(s) (or one document) are ONE finding; the
        primary is the most specific Annex A control for the subject, the others are related."""
        sources = self.sources()
        out = self.run_plans(self.issue_plans(sources))
        self.assertEqual(out["counts"]["checks"], len(self.ISSUE_PLANS))
        findings = [d for d in out["drafts"] if d["kind"] == "potential_finding"]
        got = {tuple(f["evidence"]["files"]): (f["requirement"]["ref_id"], sorted(r["ref_id"] for r in f["related_requirements"]),
                                                f["merged_checks"]) for f in findings}
        self.maxDiff = None
        self.assertEqual(len(findings), 10)  # 14 failed checks -> 10 findings (duplicates merged)
        expected = {  # file(s): (primary, related = the other requirements planned, checks merged)
            ("hr_leavers_2026.xlsx", "it_active_accounts_export.csv"): ("A.5.18", ["A.6.5", "A.8.2"], 2),
            ("prod_db_access_log.csv",): ("A.8.2", ["A.8.3"], 1),  # an admin account: privileged access
            ("backup_log_90_days.csv",): ("A.8.13", ["A.8.15"], 1),
            ("information_security_policy.pdf",): ("A.5.1", ["5.2", "A.5.36"], 2),
            ("supplier_register.xlsx",): ("A.5.20", ["A.5.22"], 2),
            ("asset_inventory.xlsx",): ("A.5.9", [], 1),
            ("security_training_records.xlsx",): ("A.6.3", ["7.2"], 2),
            ("log_review_register.csv",): ("A.8.15", [], 1),
            ("vulnerability_scan_2026-11.csv",): ("A.8.8", [], 1),
            ("document_register.docx",): ("A.5.24", ["7.5.2"], 1)}
        self.assertEqual(got, expected)
        training = next(f for f in findings if f["requirement"]["ref_id"] == "A.6.3")
        self.assertEqual((training["evidence"]["total"], len(training["conditions"]), len(training["fail_when"])), (48, 2, 2))
        self.assertIn("A.5.18", out["counts"] and [f["requirement"]["ref_id"] for f in findings])

    def test_population_mismatches_become_questions_not_findings(self):
        """Item 5: lists that differ and accounts used from several machines are questions for the reviewer;
        a defined control (leavers found with an active status, one person per account) stays a finding."""
        sources = self.sources()
        fid = lambda name: self.fid(sources, name)  # noqa: E731
        accounts, log = fid("it_active_accounts_export.csv"), fid("prod_db_access_log.csv")
        plans = [
            {"file": fid("aws_iam_mfa_export.csv"), "requirement_ref": "A.5.18", "check_type": "cross_file_match",
             "parameters": {"key_column": "user", "other_file": accounts, "other_key_column": "sAMAccountName",
                            "mode": "not_found"}},
            {"file": log, "requirement_ref": "A.5.16", "check_type": "shared_usage", "assumption": "account_max_users",
             "parameters": {"key_column": "db_user", "actor_column": "client_host"}},
            {"file": log, "requirement_ref": "A.5.16", "check_type": "shared_usage", "assumption": "account_max_users",
             "parameters": {"key_column": "db_user", "actor_column": "os_user"}},
            {"file": fid("hr_leavers_2026.xlsx"), "requirement_ref": "A.5.18", "check_type": "cross_file_match",
             "parameters": {"key_column": "Employee ID", "other_file": accounts, "other_key_column": "EmployeeID",
                            "mode": "found", "other_where_column": "AccountStatus", "other_where_values": ["Enabled"]}}]
        out = self.run_plans(plans)
        kinds = [(d["kind"], d.get("check_id")) for d in out["drafts"]]
        by_check = {c["plan"]["parameters"].get("actor_column") or c["plan"]["parameters"]["key_column"]: c["plan"]["id"]
                    for c in out["checks"]}
        kind_of = {check: kind for kind, check in kinds}
        self.assertEqual(kind_of[by_check["user"]], "needs_clarification")
        self.assertEqual(kind_of[by_check["client_host"]], "needs_clarification")
        self.assertEqual(kind_of[by_check["os_user"]], "potential_finding")
        self.assertEqual(kind_of[by_check["Employee ID"]], "potential_finding")
        question = next(d for d in out["drafts"] if d["check_id"] == by_check["user"])
        self.assertTrue(question["question"].endswith("?") and question["evidence"]["total"] == 11)
        self.assertEqual((out["counts"]["findings"], out["counts"]["clarifications"]), (2, 2))
        missing_id = self.run_plans([{"file": accounts, "requirement_ref": "A.5.16", "check_type": "missing_field",
                                      "parameters": {"fields": ["EmployeeID"]}}])
        self.assertEqual([d["kind"] for d in missing_id["drafts"]], ["needs_clarification"])  # service accounts?
        twice = self.run_plans([{"file": accounts, "requirement_ref": r, "check_type": "missing_field",
                                 "parameters": {"fields": ["EmployeeID"]}} for r in ("A.5.16", "A.5.18")])
        self.assertEqual([(d["kind"], d["merged_checks"], [r["ref_id"] for r in d["related_requirements"]])
                          for d in twice["drafts"]], [("needs_clarification", 2, ["A.5.18"])])  # one question
        approver = self.run_plans([{"file": fid("document_register.docx"), "requirement_ref": "A.5.1",
                                    "check_type": "missing_field", "parameters": {"fields": ["Approved by"]}}])
        self.assertEqual([d["kind"] for d in approver["drafts"]], ["potential_finding"])  # a name, not an identifier
        self.assertEqual(approver["drafts"][0]["requirement"]["ref_id"], "A.5.1")  # documents not approved: the policy control
        owner = self.run_plans([{"file": fid("asset_inventory.xlsx"), "requirement_ref": "A.5.9",
                                 "check_type": "missing_field", "parameters": {"fields": ["Owner"]}}])
        self.assertEqual([d["kind"] for d in owner["drafts"]], ["potential_finding"])  # an owner is not an identifier

    def test_old_approval_date_is_a_question_and_old_review_date_stays_a_finding(self):
        """Follow-up 1: stale_date on an APPROVAL date with no review-date column asks whether the items were
        reviewed since; stale_date on a review/test/assessment date stays a potential finding."""
        sources = self.sources()
        approval = self.run_plans([{"file": self.fid(sources, "document_register.docx"), "requirement_ref": "A.5.1",
                                    "check_type": "stale_date", "assumption": "policy_review_max_age_days",
                                    "parameters": {"date_column": "Approval date", "mode": "each"}}])
        self.assertEqual([d["kind"] for d in approval["drafts"]], ["needs_clarification"])
        question = approval["drafts"][0]["question"]
        self.assertTrue(question.startswith("6 of 8 documents in document_register.docx were last approved more than "
                                            "365 days ago"), question)
        self.assertTrue(question.endswith("were they reviewed since?"))
        self.assertEqual((approval["counts"]["findings"], approval["counts"]["clarifications"]), (0, 1))
        review = self.run_plans([{"file": self.fid(sources, "log_review_register.csv"), "requirement_ref": "A.8.15",
                                  "check_type": "stale_date", "assumption": "log_review_max_age_days",
                                  "parameters": {"date_column": "review_date"}}])
        self.assertEqual([d["kind"] for d in review["drafts"]], ["potential_finding"])
        # an approval date next to a separate review date: the review date answers the question, so an old
        # approval stays a finding; a test or assessment date is never an approval-only date
        both = dc.SourceFile(file_id="F1", name="register.csv", columns=["Item", "Approval date", "Last review date"],
                             rows=[{"locator": {"row": 2}, "values": {"Item": "A", "Approval date": "2020-01-01",
                                                                      "Last review date": "2020-02-01"}, "text": "A"}])
        self.assertFalse(dv.is_approval_only_date(both, "Approval date"))
        for column in ("Approval date", "Test date", "Assessment date"):
            only = dc.SourceFile(file_id="F1", name="register.csv", columns=["Item", column],
                                 rows=[{"locator": {"row": 2}, "values": {"Item": "A", column: "2020-01-01"}, "text": "A"}])
            self.assertEqual(dv.is_approval_only_date(only, column), column == "Approval date", column)
        plan = {"file": "F1", "check_type": "stale_date", "parameters": {"date_column": "Approval date", "mode": "each"}}
        result = {"counts": {"rows": 1, "older_than_limit": 1, "undated": 0}}
        self.assertIsNone(dv.clarification_question(plan, result, {"F1": both}))
        only_undated = {"counts": {"rows": 2, "older_than_limit": 0, "undated": 2}}  # no approval at all: a finding
        self.assertIsNone(dv.clarification_question(plan, only_undated, {"F1": dc.SourceFile(
            file_id="F1", name="register.csv", columns=["Approval date"],
            rows=[{"locator": {"row": 2}, "values": {"Approval date": "2020-01-01"}, "text": ""}])}))

    def test_run_revalidates_plans_and_the_it_scope_cannot_use_the_supplier_register(self):
        supplier = self.fid(self.sources(), "supplier_register.xlsx")
        plan = {"file": supplier, "requirement_ref": "A.5.20", "check_type": "value_in", "assumption": None,
                "parameters": {"column": "NDA signed", "values": ["No"]}}
        self.assertEqual(self.run_plans([plan])["counts"]["failed"], 1)
        it = self.run_plans([plan], it=True)
        self.assertEqual((it["counts"]["checks"], it["dropped"][0]["reason"]), (0, "file_not_in_scope"))
        forged = {**plan, "parameters": {"column": "NDA signed", "values": ["Maybe"]}}
        self.assertEqual(self.run_plans([forged])["dropped"][0]["reason"], "value_not_in_column:column")

    # -- browser path: the URL and the exact request the page's server action sends ---------------

    def test_browser_path_the_page_request_reaches_the_discover_view(self):
        """Live 2026-12-06: the page got 400 {"organization": required} because an older route with the same
        path (sico-ai page) was matched first. The tests now go through the URL, not the view object."""
        from django.urls import resolve, reverse
        from rest_framework.test import APIClient

        url = reverse("sico-discover")
        self.assertTrue(url.endswith("/ai/workforce/discover-issues/"), url)
        self.assertIs(resolve(url).func.view_class, DiscoverView)
        client = APIClient()
        client.force_authenticate(user=self.c.admin)
        before = grc_state()
        ids = {"domain_id": str(self.domain.pk), "framework_id": str(self.framework.id)}  # whole organization
        sent = lambda **x: client.post(url, {**x, "plans": [], "assumptions": {}}, format="json")  # noqa: E731
        first = sent(action="assumptions")
        self.assertEqual(first.status_code, 200, first.content)
        self.assertEqual(len(first.json()["assumptions"]), len(dv.ASSUMPTIONS))
        files = sent(action="files", **ids)
        self.assertEqual((files.status_code, len(files.json()["files"])), (200, 13), files.content)
        run = sent(action="run", **ids)
        self.assertEqual((run.status_code, run.json()["counts"]["checks"]), (200, 0), run.content)
        refused = sent(action="files")  # no organization: a readable message for the page, not a field map only
        self.assertEqual(refused.status_code, 400)
        self.assertIn("The checks could not run", refused.json()["detail"])
        self.assertEqual(grc_state(), before)

    def test_no_two_ai_routes_share_a_path(self):
        from collections import Counter

        from ai_onboarding import urls

        routes = Counter(str(p.pattern) for p in urls.urlpatterns)
        self.assertEqual([r for r, n in routes.items() if n > 1], [])

    # -- endpoint --------------------------------------------------------------------------------

    def test_endpoint_plans_and_runs_without_writing(self):
        before = grc_state()
        common = {"domain_id": str(self.domain.pk), "framework_id": str(self.framework.id)}
        self.assertEqual(len(self.post(action="assumptions").data["assumptions"]), len(dv.ASSUMPTIONS))
        listed = self.post(action="files", **common).data
        self.assertEqual(len(listed["files"]), 13)
        backup = next(f["id"] for f in listed["files"] if f["name"] == "backup_log_90_days.csv")
        sources = self.sources()
        restore = option_id(dv.enumerate_options(sources["files"], backup), "empty_column", column="restore_test")
        output = {"plans": [{"option": restore, "requirement_ref": "A.8.13", "assumption": "none",
                             "reason": "Restore tests must be recorded.", "impact": "Backups may not be restorable."}]}
        with patch("ai_onboarding.pre_assessment_views.provider_selection", return_value=selection(output)):
            planned = self.post(action="plan", file_id=backup, **common)
        self.assertEqual(planned.status_code, 200, planned.data)
        plans = planned.data["planned"]["plans"]
        from ai_onboarding import handbook_scope as hs
        hs.confirm_criteria(self.c.admin, self.case.pk, values={"log_review_max_age_days": "45"})  # R4
        run = self.post(action="run", plans=plans, assumptions={"log_review_max_age_days": "45"}, **common)
        self.assertEqual(run.status_code, 200, run.data)
        draft = run.data["drafts"][0]
        self.assertEqual((draft["kind"], draft["evidence"]["total"]), ("potential_finding", 90))
        self.assertEqual(draft["evidence"]["units"][0]["locator"], {"row": 2})
        self.assertTrue(next(a for a in run.data["assumptions"] if a["id"] == "log_review_max_age_days")["edited"])
        self.assertFalse(run.data["business_records_written"])
        self.assertEqual(self.post(action="plan", file_id="F99", **common).status_code, 404)
        self.assertEqual(grc_state(), before)
