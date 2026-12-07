"""The register claims of Nawras Pay (DUMMY) are consistent with the 13 uploaded files.

Read with the platform readers, the files must support, contradict or not cover each claim exactly as
docs/dummy_nawras_answer_key.md ("Register claims: expected verdicts") says, and no claim may add a
deficiency beyond the 10 answer-key issues. The records hold claims only: no verdict words.
"""
import re
from datetime import date
from pathlib import Path

from django.test import SimpleTestCase

from ai_onboarding import scope_sources as ss
from ai_onboarding.fixtures.dummy_nawras import dataset as ds

FILES = Path(ds.__file__).resolve().parent / "files"
REF = date.fromisoformat(ds.AS_OF)  # the case reference date, never the system date
ISO_GRID = [[0, 0, 1, 1, 1], [0, 1, 1, 2, 2], [1, 1, 2, 3, 3], [1, 2, 3, 3, 4], [2, 3, 3, 4, 4]]
VERDICT_WORDS = ("contradict", "support", "wrong", "outdated", "missing", "finding", "issue", "gap",
                 "compliant", "verdict", "expired", "not covered", "answer key", "#")


def rows(name: str) -> list[dict]:
    reader = ss.READERS[name.rsplit(".", 1)[1]]
    units, _ = reader((FILES / name).read_bytes())
    return [u for u in units if u.get("values")]


def lines(name: str) -> list[str]:
    units, _ = ss.read_pdf((FILES / name).read_bytes())
    return [u["text"] for u in units]


def days(value: str) -> int:
    return (REF - date.fromisoformat(value)).days


class RegisterClaimsMatchTheFilesTests(SimpleTestCase):
    def test_no_verdict_words_in_any_seeded_text(self):
        texts = [*(c[1] + " " + c[6] for c in ds.CONTROLS), *(d[1] + " " + d[5] for d in ds.DOCUMENTS),
                 *(v[1] + " " + v[5] for v in ds.VULNERABILITIES), ds.RISK_REGISTER[1] + " " + ds.RISK_REGISTER[3],
                 *(r[1] for r in ds.RISKS), *(a[1] + " " + a[6] for a in ds.RISK_ACCEPTANCES),
                 ds.APPROVER_OBSERVATION]
        for text in texts:
            folded = text.casefold()
            for word in VERDICT_WORDS:
                self.assertNotIn(word, folded, f"{text!r} contains {word!r}")
            self.assertIsNone(re.search(r"\b[CPVR]-\d\d\b", text.replace("ISP-001", "")), text)

    def test_one_record_per_practice_and_ids(self):
        refs = [c[0] for c in ds.CONTROLS] + [d[0] for d in ds.DOCUMENTS]
        self.assertEqual(len(refs), len(set(refs)))
        self.assertNotIn("C-14", refs)  # the incident response claim is P-04
        self.assertEqual([d[0] for d in ds.DOCUMENTS if "incident" in d[1].casefold()], ["P-04"])
        self.assertEqual([c[0] for c in ds.CONTROLS if "incident" in c[1].casefold()], [])
        self.assertEqual({d[0]: d[3] for d in ds.DOCUMENTS}["P-04"], "in_progress")
        self.assertNotIn("P-09", refs)  # absent on purpose
        self.assertNotIn("R-04", [r[0] for r in ds.RISKS])
        self.assertNotIn("CVE-2025-24813", [v[0] for v in ds.VULNERABILITIES])

    def test_controls_against_the_files(self):
        mfa = rows("aws_iam_mfa_export.csv")
        self.assertEqual((len(mfa), sum(r["values"]["mfa_active"] == "true" for r in mfa)), (14, 14))  # C-01
        laptops = rows("laptop_encryption_report.csv")
        self.assertEqual({r["values"]["encryption_status"] for r in laptops}, {"Encrypted"})  # C-02
        self.assertEqual(len(laptops), 95)
        leavers = {r["values"]["Employee ID"]: r for r in rows("hr_leavers_2026.xlsx")}
        enabled = [r["values"]["EmployeeID"] for r in rows("it_active_accounts_export.csv")
                   if r["values"]["EmployeeID"] in leavers and r["values"]["AccountStatus"] == "Enabled"]
        self.assertEqual(sorted(enabled), ["E0903", "E0907", "E0911"])  # C-03 (#1)
        backups = rows("backup_log_90_days.csv")
        self.assertEqual(sum(r["values"]["status"] == "Success" for r in backups), 90)  # C-04 backup part
        self.assertEqual(sum(bool(r["values"]["restore_test"]) for r in backups), 0)  # C-04 restore part (#3)
        admin = [r["values"] for r in rows("prod_db_access_log.csv") if r["values"]["db_user"] == "db_admin"]
        self.assertEqual(len({a["os_user"] for a in admin}), 3)  # C-05 (#2)
        self.assertEqual(len({a["client_host"] for a in admin}), 3)
        reviews = sorted(r["values"]["review_date"] for r in rows("log_review_register.csv"))
        self.assertEqual((reviews[0], reviews[-1], days(reviews[-1])), ("2026-01-04", "2026-06-04", 180))  # C-06
        scan = [r["values"] for r in rows("vulnerability_scan_2026-11.csv")]
        critical = sorted(int(v["days_open"]) for v in scan if v["severity"] == "Critical" and v["status"] == "Open")
        self.assertEqual(critical, [106, 142, 178, 190])  # C-07 Critical part (#9)
        high = [int(v["days_open"]) for v in scan if v["severity"] == "High" and v["status"] == "Open"]
        self.assertEqual(max(high), 56)  # C-07 High part within 90 days
        training = [r["values"]["Status"] for r in rows("security_training_records.xlsx")]
        self.assertEqual((len(training), training.count("Not started")), (120, 48))  # C-08 (#7)
        inventory = rows("asset_inventory.xlsx")
        self.assertEqual(sorted(r["locator"]["row"] for r in inventory if not r["values"]["Owner"]),
                         [7, 9, 12, 17, 20])  # C-10 (#6)
        columns = {c.casefold() for name in ("laptop_encryption_report.csv", "it_active_accounts_export.csv")
                   for r in rows(name)[:1] for c in r["values"]}
        self.assertFalse([c for c in columns if "edr" in c or "agent" in c])  # C-12 not covered
        self.assertFalse(any("rule" in c.casefold() for f in FILES.iterdir() if f.suffix in (".csv", ".xlsx")
                             for c in (rows(f.name)[0]["values"] if rows(f.name) else {})))  # C-11 not covered

    def test_supplier_claim_uses_the_reference_date(self):
        suppliers = {r["values"]["Supplier"]: r["values"] for r in rows("supplier_register.xlsx")}
        with_data = {name: v for name, v in suppliers.items() if v["Data access"] != "None"}
        self.assertEqual(len(with_data), 4)
        never = [n for n, v in with_data.items() if v["Last security assessment"] == "Never"]
        self.assertEqual(never, ["Nile Contact Center (DUMMY)"])  # C-09 (#5)
        ages = {n: days(v["Last security assessment"]) for n, v in with_data.items() if n not in never}
        self.assertTrue(all(age <= 365 for age in ages.values()), ages)
        self.assertEqual(ages["SecurePrint (DUMMY)"], 364)  # within 365 at 2026-12-01 (370 on 2026-12-07)
        self.assertEqual(suppliers["Bright Office Cleaning (DUMMY)"]["Data access"], "None")  # outside the claim

    def test_documents_against_the_register_and_the_policy(self):
        register = {r["values"]["Document"]: r["values"] for r in rows("document_register.docx")
                    if r["unit_type"] == "docx_table_row"}
        self.assertEqual(len(register), 8)
        expected = {"P-02": ("Access control procedure", "2.0", "2025-04-02"),
                    "P-03": ("Backup procedure", "1.4", "2025-01-20"),
                    "P-05": ("Supplier management procedure", "1.0", "2024-08-11"),
                    "P-06": ("Acceptable use policy", "1.1", "2025-06-30"),
                    "P-07": ("Change management procedure", "1.3", "2025-09-15"),
                    "P-08": ("Data classification guideline", "1.0", "2024-11-05")}
        claims = {d[0]: d[5] for d in ds.DOCUMENTS}
        for ref, (document, version, approved) in expected.items():
            row = register[document]
            self.assertEqual((row["Version"], row["Status"], row["Approval date"]), (version, "Approved", approved))
            self.assertIn(f"Version {version}. Approved {approved}", claims[ref])
            self.assertGreater(days(approved), 365, ref)  # => one "Needs clarification" question, not a finding
        draft = register["Incident response procedure"]
        self.assertEqual((draft["Version"], draft["Status"], draft["Approved by"]), ("0.3", "Draft", ""))  # P-04
        policy_row = register["Information security policy"]
        self.assertEqual((policy_row["Status"], policy_row["Approved by"], policy_row["Approval date"]),
                         ("Published", "", ""))  # P-01 (#4)
        self.assertEqual(sum(1 for r in register.values() if not r["Approval date"]), 2)
        self.assertFalse([d for d in register if "vulnerab" in d.casefold()])  # P-09 absent from the register
        text = lines("information_security_policy.pdf")
        self.assertTrue(any("Last review 2021-03-14" in line for line in text))

    def test_vulnerability_records_against_the_scan(self):
        scan = {(v["cve"], v["host"]): v for v in (r["values"] for r in rows("vulnerability_scan_2026-11.csv"))}
        self.assertEqual(scan[("CVE-2025-21298", "db-wallet-01")]["status"], "Open")  # V-01 recorded open
        self.assertEqual(scan[("CVE-2025-0282", "vpn-gw-01")]["status"], "Open")  # V-02 recorded mitigated
        self.assertEqual(scan[("CVE-2024-6387", "gw-app-01")]["status"], "Open")  # V-03 recorded fixed
        self.assertEqual(scan[("CVE-2025-24813", "tick-app-01")]["status"], "Open")  # V-04 not recorded
        self.assertEqual(scan[("CVE-2026-47200", "gw-app-02")]["status"], "Fixed")  # V-05 recorded fixed
        firsts = sorted(scan[k]["first_detected"] for k in scan if scan[k]["severity"] == "Critical"
                        and scan[k]["status"] == "Open")
        self.assertEqual((firsts[0], firsts[-1]), ("2026-05-22", "2026-08-14"))  # all after the 2026-02-10 review
        self.assertFalse([v for v in scan.values() if "management interface" in v["title"].casefold()])  # V-06

    def test_risk_register_dates_levels_and_appetite(self):
        reviewed = re.search(r"\d{4}-\d\d-\d\d", ds.RISK_REGISTER[3]).group()
        self.assertLessEqual(days(reviewed), 365)  # the prior register is not overdue
        left = sorted(r["values"]["Last working day"] for r in rows("hr_leavers_2026.xlsx")
                      if r["values"]["Employee ID"] in ("E0903", "E0907", "E0911"))
        self.assertTrue(all(d > reviewed for d in left))  # R-01 basis changed after the review
        for _ref, _name, _s, approver, accepted, expiry, _why in ds.RISK_ACCEPTANCES:
            self.assertGreater(date.fromisoformat(expiry), REF)  # RA-01 is in force
            self.assertEqual(approver, "U-02")  # Finance Team lead: not a db_admin user (no self-approval)
        admins = {r["values"]["os_user"] for r in rows("prod_db_access_log.csv") if r["values"]["db_user"] == "db_admin"}
        approver = next(a for a in ds.APPROVERS if a[0] == "U-02")
        self.assertNotIn((approver[1][0] + approver[2].split()[0]).casefold(), admins)
        levels = {r[0]: ISO_GRID[r[5] - 1][r[6] - 1] for r in ds.RISKS}
        self.assertEqual(levels, {"R-01": 1, "R-02": 1, "R-03": 3, "R-05": 1, "R-06": 1, "R-07": 2,
                                  "R-08": 1, "R-09": 2})
        self.assertTrue(all(levels[r[0]] <= 2 for r in ds.RISKS if r[7] == "accept"))  # Q6: Low/Medium only
        names = {f"{a[1]} {a[2].replace(' (DUMMY)', '')}" for a in ds.APPROVERS}
        leaver_names = {r["values"].get("Name", "") for r in rows("hr_leavers_2026.xlsx")}
        self.assertFalse(names & leaver_names)
