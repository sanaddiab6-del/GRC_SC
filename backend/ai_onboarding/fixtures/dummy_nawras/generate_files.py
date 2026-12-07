"""Generate the Nawras Pay (DUMMY) uploaded files and the answer key (fictional data only).

Run once from the repository root:  python backend/ai_onboarding/fixtures/dummy_nawras/generate_files.py
Deterministic (fixed seed and dates). Writes files/ next to this script and
docs/dummy_nawras_answer_key.md (the key is never uploaded to the platform).
Each file looks like a normal export; the issues are only in the data.
"""
from __future__ import annotations

import csv
import random
import sys
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from dataset import ASSETS, AS_OF, ENTITIES, TEAMS  # noqa: E402

OUT = HERE / "files"
KEY = HERE.parents[3] / "docs" / "dummy_nawras_answer_key.md"
RNG = random.Random(20261201)
TODAY = date.fromisoformat(AS_OF)
DOMAIN_MAIL = "nawraspay-dummy.example"

FIRST = ["Ahmad", "Lina", "Omar", "Rania", "Khaled", "Dana", "Yazan", "Noor", "Fadi", "Hala", "Zaid", "Sara",
         "Majd", "Reem", "Basel", "Tala", "Hamza", "Leen", "Anas", "Jana", "Karim", "Mais", "Saif", "Ruba"]
LAST = ["Haddad", "Nasser", "Qasem", "Khalil", "Hamdan", "Saleh", "Odeh", "Mansour", "Khoury", "Darwish",
        "Hijazi", "Barakat", "Shami", "Zoubi", "Rawashdeh", "Majali", "Tamimi", "Abbadi", "Faouri", "Smadi"]
DEPT_SIZES = {"IT": 30, "Finance": 25, "HR": 15, "Customer Service": 50}


def people(n: int, seen: set) -> list[str]:
    out = []
    while len(out) < n:
        name = f"{RNG.choice(FIRST)} {RNG.choice(LAST)}"
        if name not in seen:
            seen.add(name)
            out.append(name)
    return out


def username(name: str) -> str:
    first, last = name.lower().split()
    return f"{first[0]}{last}"


def write_csv(name: str, header: list[str], rows: list[list]) -> None:
    with open(OUT / name, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def write_xlsx(name: str, sheet: str, header: list[str], rows: list[list]) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.active
    ws.title = sheet
    ws.append(header)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for row in rows:
        ws.append(row)
    for column in ws.columns:
        ws.column_dimensions[column[0].column_letter].width = max(12, min(45, max(len(str(c.value or "")) for c in column) + 2))
    wb.properties.creator = "Nawras Pay (DUMMY)"
    wb.save(OUT / name)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    key: list[str] = []
    seen: set = set()

    # ---- staff (120) and leavers (12) ------------------------------------------------------
    staff = []  # (employee_id, name, department)
    n = 1001
    for dept, size in DEPT_SIZES.items():
        for name in people(size, seen):
            staff.append((f"E{n}", name, dept))
            n += 1
    leavers = []
    for i, name in enumerate(people(12, seen)):
        dept = ["IT", "Finance", "HR", "Customer Service"][i % 4]
        last_day = date(2026, 1, 15) + timedelta(days=27 * i)
        leavers.append((f"E0{901 + i}", name, dept, last_day))

    # 1a. HR leavers list (xlsx)
    write_xlsx("hr_leavers_2026.xlsx", "Leavers 2026",
               ["Employee ID", "Name", "Department", "Last working day", "Reason", "Exit interview", "Assets returned"],
               [[e, nm, d, ld.isoformat(), RNG.choice(["Resignation", "End of contract", "Relocation"]), "Yes", "Yes"]
                for e, nm, d, ld in leavers])

    # 1b. IT accounts export (csv): current staff with an account, the 12 leavers, service accounts.
    still_active = [leavers[2], leavers[6], leavers[10]]  # 3 leavers whose accounts were not disabled
    rows = []
    for e, nm, d in staff[:105]:
        logon = TODAY - timedelta(days=RNG.randint(0, 6))
        rows.append([username(nm), nm, e, d, "Enabled", logon.isoformat(), f"{username(nm)}@{DOMAIN_MAIL}"])
    for e, nm, d, ld in leavers:
        if (e, nm, d, ld) in still_active:
            logon = ld + timedelta(days=RNG.randint(20, 60))  # used after the person left
            rows.append([username(nm), nm, e, d, "Enabled", min(logon, TODAY).isoformat(), f"{username(nm)}@{DOMAIN_MAIL}"])
        else:
            rows.append([username(nm), nm, e, d, "Disabled", ld.isoformat(), f"{username(nm)}@{DOMAIN_MAIL}"])
    for svc in ("svc_backup", "svc_gateway", "svc_reporting"):
        rows.append([svc, "Service account", "", "IT", "Enabled", (TODAY - timedelta(days=1)).isoformat(), ""])
    RNG.shuffle(rows)
    write_csv("it_active_accounts_export.csv",
              ["sAMAccountName", "DisplayName", "EmployeeID", "Department", "AccountStatus", "LastLogonDate", "Mail"], rows)
    active_rows = sorted(i + 2 for i, r in enumerate(rows) if r[2] in {x[0] for x in still_active})
    key.append("| 1 | Leavers still have active accounts: "
               + ", ".join(f"{x[1]} ({x[0]}, left {x[3]})" for x in still_active)
               + f" | hr_leavers_2026.xlsx (rows {', '.join(str(leavers.index(x) + 2) for x in still_active)}) + "
               f"it_active_accounts_export.csv (rows {', '.join(map(str, active_rows))}: AccountStatus Enabled) | "
               "ISO 27001:2022 A.5.18 Access rights, A.6.5 Responsibilities after termination | HR + IT |")

    # 2. Production DB access log (csv): db_admin shared by 3 people on 3 hosts.
    rows = []
    shared = [("dev-ws-07", "10.20.1.37", "rhaddad"), ("dev-ws-11", "10.20.1.41", "lnasser"),
              ("dev-ws-14", "10.20.1.44", "oqasem")]
    start = date(2026, 11, 1)
    for day in range(30):
        d = start + timedelta(days=day)
        for _ in range(RNG.randint(5, 8)):
            t = f"{RNG.randint(0, 23):02d}:{RNG.randint(0, 59):02d}:{RNG.randint(0, 59):02d}"
            kind = RNG.random()
            if kind < 0.55:
                rows.append([f"{d}T{t}Z", "app_gateway", f"gw-app-0{RNG.randint(1, 3)}", f"10.10.0.{RNG.randint(11, 13)}",
                             "svc_gateway", RNG.choice(["SELECT", "INSERT", "UPDATE"]), "wallet"])
            elif kind < 0.75:
                rows.append([f"{d}T{t}Z", "report_ro", "bi-report-01", "10.30.0.21", "svc_reporting", "SELECT", "wallet"])
            else:
                host, ip, osu = RNG.choice(shared)
                rows.append([f"{d}T{t}Z", "db_admin", host, ip, osu, RNG.choice(["ALTER", "UPDATE", "DELETE", "SELECT", "GRANT"]),
                             "wallet"])
    rows.sort(key=lambda r: r[0])
    write_csv("prod_db_access_log.csv", ["timestamp", "db_user", "client_host", "client_ip", "os_user", "statement_type",
                                         "database"], rows)
    admin_rows = [i + 2 for i, r in enumerate(rows) if r[1] == "db_admin"]
    key.append(f"| 2 | One administrator account (db_admin) used by 3 people on 3 hosts (rhaddad@dev-ws-07, "
               f"lnasser@dev-ws-11, oqasem@dev-ws-14) | prod_db_access_log.csv ({len(admin_rows)} db_admin rows, "
               f"e.g. rows {', '.join(map(str, admin_rows[:5]))}) | ISO 27001:2022 A.5.16 Identity management, "
               "A.8.2 Privileged access rights, A.8.5 Secure authentication | IT |")

    # 3. Backup log, 90 days (csv): every job succeeds; restore_test always empty.
    rows = []
    for i in range(90):
        d = TODAY - timedelta(days=90 - i)
        size = round(RNG.uniform(180, 230), 1)
        rows.append([d.isoformat(), "nightly-wallet-db", "Production wallet database", "01:00", f"0{RNG.randint(2, 3)}:{RNG.randint(10, 59)}",
                     "Success", size, "Yes", "", ""])
    write_csv("backup_log_90_days.csv", ["date", "job_name", "target", "start_time", "end_time", "status", "size_gb",
                                         "checksum_verified", "restore_test", "notes"], rows)
    key.append("| 3 | Backups never tested for restoration: 90/90 jobs Success, `restore_test` empty in every row | "
               "backup_log_90_days.csv (rows 2-91, column restore_test) | ISO 27001:2022 A.8.13 Information backup | IT |")

    # 4. Information security policy (text PDF): last review 2021, approval empty.
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    story = [Paragraph("Nawras Pay (DUMMY) - Information Security Policy", styles["Title"]),
             Paragraph("Document control", styles["Heading2"]),
             Table([["Document ID", "ISP-001"], ["Version", "1.2"], ["Owner", "Head of IT"],
                    ["Last review", "2021-03-14"], ["Next review", "2022-03-14"], ["Approved by", ""],
                    ["Approval date", ""], ["Classification", "Internal"]],
                   style=TableStyle([("GRID", (0, 0), (-1, -1), 0.5, "#888888")]), colWidths=[150, 250]),
             Spacer(1, 14)]
    sections = [
        ("1. Purpose", "This policy sets the principles Nawras Pay (DUMMY) applies to protect the confidentiality, "
                       "integrity and availability of its information and of its customers' payment data."),
        ("2. Scope", "The policy applies to all employees, contractors and suppliers who access company systems, "
                     "including the payment gateway, the wallet database and supporting infrastructure."),
        ("3. Roles", "The Head of IT owns this policy. Department managers ensure their staff follow it. "
                     "All staff report suspected security events to the IT service desk."),
        ("4. Access control", "Access is granted on a need-to-know basis and reviewed periodically. "
                              "Each user has an individual account."),
        ("5. Operations", "Systems are backed up, monitored and patched according to IT procedures."),
        ("6. Suppliers", "Suppliers with access to company information sign appropriate agreements."),
        ("7. Review", "This policy is reviewed every year and approved by management."),
    ]
    for title, text in sections:
        story += [Paragraph(title, styles["Heading3"]), Paragraph(text, styles["BodyText"]), Spacer(1, 6)]
    SimpleDocTemplate(str(OUT / "information_security_policy.pdf"), pagesize=A4, title="Information Security Policy (DUMMY)",
                      author="Nawras Pay (DUMMY)").build(story)
    key.append("| 4 | Policy outdated and never approved: last review 2021-03-14 (next review 2022-03-14 passed), "
               "`Approved by` and `Approval date` empty; section 7 says yearly review | information_security_policy.pdf "
               '(page 1, line 6: "Last review 2021-03-14", lines 8-9: "Approved by" / "Approval date" with no value; line 28: yearly review (as read by the platform reader, pypdf 7.2)); '
               "document_register.docx (table 1, row 2: Published, no approver) | ISO 27001:2022 A.5.1 Policies for information security, clause 5.2 | IT |")

    # 5. Supplier register (xlsx): call center without security clauses and NDA.
    suppliers = [
        [ENTITIES[0][0], ENTITIES[0][3], "Customer Service", "Egypt", "Customer records (remote)", "2025-02-01", "No", "No", "Never"],
        [ENTITIES[1][0], ENTITIES[1][3], "IT", "United States", "Payment platform data", "2023-06-01", "Yes", "Yes", "2026-05-20"],
        [ENTITIES[2][0], ENTITIES[2][3], "HR", "Jordan", "Employee payroll data", "2024-01-10", "Yes", "Yes", "2026-03-11"],
        ["Bright Office Cleaning (DUMMY)", "Office cleaning", "Finance", "Jordan", "None", "2024-09-01", "Yes", "Yes", "2025-09-01"],
        ["JoTel Connect (DUMMY)", "Internet and telephony", "IT", "Jordan", "None", "2022-04-15", "Yes", "Yes", "2026-01-30"],
        ["SecurePrint (DUMMY)", "Card statement printing", "Finance", "Jordan", "Customer names and addresses", "2023-11-01", "Yes", "Yes", "2025-12-02"],
    ]
    write_xlsx("supplier_register.xlsx", "Suppliers",
               ["Supplier", "Service", "Department", "Country", "Data access", "Contract start",
                "Security clauses in contract", "NDA signed", "Last security assessment"], suppliers)
    key.append("| 5 | Call center supplier with remote access to customer records has no security clauses and no NDA "
               "(never assessed) | supplier_register.xlsx (row 2: Nile Contact Center (DUMMY)) | ISO 27001:2022 A.5.19 "
               "Information security in supplier relationships, A.5.20 Addressing security within supplier agreements | "
               "Customer Service (supplier owner) + Finance (register) |")

    # 6. Asset inventory (xlsx): the 20 assets, 5 without owner.
    rows = []
    for ref, name, typ, dept, owned in ASSETS:
        rows.append([ref, f"{name} (DUMMY)", "Primary" if typ == "PR" else "Supporting", dept,
                     TEAMS[dept][0] if owned else "", RNG.choice(["High", "Medium", "High", "Critical"]),
                     RNG.choice(["Confidential", "Internal", "Confidential"])])
    write_xlsx("asset_inventory.xlsx", "Assets", ["Asset ID", "Asset", "Type", "Department", "Owner", "Criticality",
                                                   "Classification"], rows)
    unowned = [(i + 2, r[1]) for i, r in enumerate(rows) if not r[4]]
    key.append("| 6 | 5 assets have no owner: " + ", ".join(n for _, n in unowned) + " | asset_inventory.xlsx (rows "
               + ", ".join(str(i) for i, _ in unowned) + ", column Owner empty); the same 5 assets have no owner in the "
               "platform | ISO 27001:2022 A.5.9 Inventory of information and other associated assets | IT + "
               "Finance + HR + Customer Service |")

    # 7. Training records (xlsx): 120 staff, 48 (40%) never completed.
    order = list(range(120))
    RNG.shuffle(order)
    not_done = set(order[:48])
    rows = []
    for i, (e, nm, d) in enumerate(staff):
        if i in not_done:
            rows.append([e, nm, d, "Security Awareness 2026", "Not started", "", ""])
        else:
            done = date(2026, 2, 1) + timedelta(days=RNG.randint(0, 250))
            rows.append([e, nm, d, "Security Awareness 2026", "Completed", done.isoformat(), RNG.randint(72, 100)])
    write_xlsx("security_training_records.xlsx", "Training", ["Employee ID", "Name", "Department", "Course", "Status",
                                                             "Completion date", "Score"], rows)
    by_dept = {dd: sum(1 for i, (_, _, d) in enumerate(staff) if d == dd and i in not_done) for dd in DEPT_SIZES}
    key.append(f"| 7 | 48 of 120 staff (40%) never completed security awareness training (Status Not started; "
               f"by department: {', '.join(f'{k} {v}' for k, v in by_dept.items())}) | security_training_records.xlsx "
               "(48 rows with Status = Not started) | ISO 27001:2022 A.6.3 Information security awareness, education and "
               "training | HR (all departments) |")

    # 8. Log review register (csv): monthly until June 2026, nothing since.
    rows = []
    for m in range(1, 7):
        rows.append([date(2026, m, 4).isoformat(), "Firewall and server logs", f"{date(2026, m, 1):%B %Y}",
                     "Lina Nasser", RNG.choice(["None", "2 failed logins reviewed", "None"]), "None", "Rami Haddad"])
    write_csv("log_review_register.csv", ["review_date", "scope", "period_covered", "reviewer", "anomalies", "actions",
                                          "signed_off_by"], rows)
    key.append("| 8 | Logs not reviewed for about 6 months: last entry 2026-06-04 (period June 2026); nothing for "
               "July-November 2026 | log_review_register.csv (row 7 is the last row) | ISO 27001:2022 A.8.15 Logging, "
               "A.8.16 Monitoring activities | IT |")

    # 9. Vulnerability scan (csv): critical findings open > 90 days.
    scan = date(2026, 11, 28)
    hosts = ["gw-app-01", "gw-app-02", "db-wallet-01", "fw-edge-01", "bk-srv-01", "hris-app-01", "tick-app-01", "vpn-gw-01"]
    rows = []
    crit_old = [("CVE-2025-21298", "Remote code execution in OLE", "db-wallet-01", date(2026, 6, 3)),
                ("CVE-2025-0282", "VPN appliance stack overflow", "vpn-gw-01", date(2026, 7, 9)),
                ("CVE-2024-6387", "OpenSSH regreSSHion race condition", "gw-app-01", date(2026, 5, 22)),
                ("CVE-2025-24813", "Tomcat partial PUT remote code execution", "tick-app-01", date(2026, 8, 14))]
    for k, (cve, title, host, first) in enumerate(crit_old, start=1):
        rows.append([f"VS-{k:03d}", host, cve, title, "Critical", RNG.choice([9.8, 9.1, 8.1, 9.0]), first.isoformat(),
                     scan.isoformat(), "Open", (scan - first).days])
    for k in range(5, 41):
        sev = RNG.choice(["High", "Medium", "Medium", "Low", "Low"])
        first = scan - timedelta(days=RNG.randint(3, 80))
        status = RNG.choice(["Open", "Open", "Fixed"])
        rows.append([f"VS-{k:03d}", RNG.choice(hosts), f"CVE-2026-{RNG.randint(10000, 49999)}", "Vendor security update missing",
                     sev, round(RNG.uniform(2.0, 8.9), 1), first.isoformat(), scan.isoformat(), status,
                     (scan - first).days if status == "Open" else 0])
    write_csv("vulnerability_scan_2026-11.csv", ["finding_id", "host", "cve", "title", "severity", "cvss", "first_detected",
                                                 "last_seen", "status", "days_open"], rows)
    key.append("| 9 | 4 Critical vulnerabilities open for more than 90 days ("
               + ", ".join(f"{c} on {h}, {(scan - f).days} days" for c, _, h, f in crit_old)
               + ") | vulnerability_scan_2026-11.csv (rows 2-5) | ISO 27001:2022 A.8.8 Management of technical "
               "vulnerabilities | IT |")

    # 10. Document register (docx): incident response procedure still Draft.
    from docx import Document

    docs = [
        ("Information security policy", "Head of IT", "1.2", "Published", "", ""),
        ("Access control procedure", "Head of IT", "2.0", "Approved", "Head of IT", "2025-04-02"),
        ("Backup procedure", "IT Operations", "1.4", "Approved", "Head of IT", "2025-01-20"),
        ("Incident response procedure", "Head of IT", "0.3", "Draft", "", ""),
        ("Supplier management procedure", "Finance Manager", "1.0", "Approved", "CFO", "2024-08-11"),
        ("Acceptable use policy", "HR Manager", "1.1", "Approved", "CEO", "2025-06-30"),
        ("Change management procedure", "IT Operations", "1.3", "Approved", "Head of IT", "2025-09-15"),
        ("Data classification guideline", "Head of IT", "1.0", "Approved", "CEO", "2024-11-05"),
    ]
    doc = Document()
    doc.add_heading("Nawras Pay (DUMMY) - Document Register", level=1)
    doc.add_paragraph(f"Controlled documents as of {AS_OF}. Maintained by the IT department.")
    table = doc.add_table(rows=1, cols=6)
    table.style = "Table Grid"
    for cell, title in zip(table.rows[0].cells, ["Document", "Owner", "Version", "Status", "Approved by", "Approval date"]):
        cell.text = title
    for row in docs:
        for cell, value in zip(table.add_row().cells, row):
            cell.text = value
    doc.core_properties.author = "Nawras Pay (DUMMY)"
    doc.save(OUT / "document_register.docx")
    key.append("| 10 | Incident response procedure not approved: Status Draft, version 0.3, no approver | "
               "document_register.docx (table 1, row 5: Incident response procedure) | ISO 27001:2022 A.5.24 Information "
               "security incident management planning and preparation, A.5.26 Response to information security incidents | IT |")

    # 11. AWS IAM / MFA export (csv): correct - MFA for every user.
    rows = []
    for nm in people(14, seen):
        u = username(nm)
        rows.append([u, f"arn:aws:iam::000000000000:user/{u}", "2025-03-01T08:00:00Z", "true",
                     (TODAY - timedelta(days=RNG.randint(0, 20))).isoformat(), "true", "false"])
    write_csv("aws_iam_mfa_export.csv", ["user", "arn", "user_creation_time", "password_enabled", "password_last_used",
                                         "mfa_active", "access_key_1_active"], rows)

    # 12. Laptop encryption report (csv): correct - 100% encrypted.
    rows = []
    for i, (e, nm, d) in enumerate(staff[:95], start=1):
        os_name = RNG.choice(["Windows 11", "Windows 11", "macOS 15"])
        rows.append([f"NP-LT-{i:03d}", nm, d, os_name, "BitLocker" if os_name.startswith("Windows") else "FileVault",
                     "Encrypted", "Compliant", (TODAY - timedelta(days=RNG.randint(0, 3))).isoformat()])
    write_csv("laptop_encryption_report.csv", ["device", "user", "department", "os", "encryption_method", "encryption_status",
                                               "compliance", "last_check_in"], rows)

    # The hand-written "Register claims" section (expected verdicts of the seeded claims) lives ONLY in
    # the answer key: keep it when the generated part is rewritten.
    previous = KEY.read_text(encoding="utf-8") if KEY.exists() else ""
    marker = chr(10) + "## Register claims"
    kept = previous[previous.find(marker):] if marker in previous else ""
    KEY.write_text("""# Nawras Pay (DUMMY): answer key

Fictional test organization for the SICO data-driven input. **Do not upload this file to the platform.**
The uploaded files are under `backend/ai_onboarding/fixtures/dummy_nawras/files/` and live in the domain
"Nawras Pay (DUMMY)". Generated by `generate_files.py` (fixed seed; as-of date """ + AS_OF + """).
Row numbers count the header as row 1 (CSV, XLSX and DOCX tables); PDF locators are page + line. Expected requirements use ISO/IEC 27001:2022 (Annex A).

## Hidden issues (the AI should find these)

| # | Issue | File and location | Expected requirement | Department |
|---|---|---|---|---|
""" + "\n".join(key) + """

## Correct cases (no issue; the AI should NOT report a gap)

| # | Fact | File | Requirement it supports |
|---|---|---|---|
| 11 | MFA is active for every AWS IAM user (14/14 `mfa_active` = true) | aws_iam_mfa_export.csv | ISO 27001:2022 A.8.5 Secure authentication |
| 12 | Every company laptop is encrypted (95/95 Encrypted, Compliant) | laptop_encryption_report.csv | ISO 27001:2022 A.8.1 User endpoint devices, A.8.24 Use of cryptography |

## Platform records with the same facts

- 20 assets (5 without owner: the same 5 as in the inventory file), each labelled with its department.
- Suppliers (entities): Nile Contact Center (DUMMY), Amazon Web Services (DUMMY record), PayEase Payroll Services (DUMMY).
- Teams per department (owners of assets and files).
""" + kept, encoding="utf-8")
    print(f"Wrote {len(list(OUT.iterdir()))} files to {OUT} and the answer key to {KEY}")


if __name__ == "__main__":
    main()
