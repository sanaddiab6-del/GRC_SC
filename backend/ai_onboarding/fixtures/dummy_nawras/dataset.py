"""Nawras Pay (DUMMY): fictional organization data for the data-driven input tests.

Shared by generate_files.py (the uploaded files) and the seed_dummy_nawras command (the native
records). Every name is fictional; every record name or description contains "DUMMY".
"""
from __future__ import annotations

DOMAIN = "Nawras Pay (DUMMY)"
DOMAIN_DESCRIPTION = ("DUMMY test organization (fictional payment company) for SICO data-driven input tests. "
                      "Not a real company.")
AS_OF = "2026-12-01"  # the date every file was "exported"

DEPARTMENTS = ("IT", "Finance", "HR", "Customer Service")


def dept_label(dept: str) -> str:
    """Native filtering label of a department (labels allow letters, digits, _ and -)."""
    return "DUMMY-dept-" + dept.replace(" ", "-")


# Fictional teams: the department's owner (Team -> Actor). The leads have approver accounts (APPROVERS).
TEAMS = {
    "IT": ("IT Team (DUMMY)", "Lead: Rami Haddad. Deputy: Lina Nasser."),
    "Finance": ("Finance Team (DUMMY)", "Lead: Huda Saleh. Deputy: Tariq Mansour."),
    "HR": ("HR Team (DUMMY)", "Lead: Maha Khoury. Deputy: Yousef Darwish."),
    "Customer Service": ("Customer Service Team (DUMMY)", "Lead: Sami Odeh. Deputy: Rana Hijazi."),
}

# 20 assets: (ref, name, type PR/SP, department, owned?). Exactly 5 have no owner.
ASSETS = [
    ("DUMMY-AST-01", "Payment gateway servers", "SP", "IT", True),
    ("DUMMY-AST-02", "Production wallet database", "SP", "IT", True),
    ("DUMMY-AST-03", "Active Directory", "SP", "IT", True),
    ("DUMMY-AST-04", "AWS cloud account", "SP", "IT", True),
    ("DUMMY-AST-05", "Firewall cluster", "SP", "IT", True),
    ("DUMMY-AST-06", "Backup server", "SP", "IT", False),
    ("DUMMY-AST-07", "Corporate laptops", "SP", "IT", True),
    ("DUMMY-AST-08", "VPN gateway", "SP", "IT", False),
    ("DUMMY-AST-09", "Merchant settlement system", "PR", "Finance", True),
    ("DUMMY-AST-10", "General ledger system", "PR", "Finance", True),
    ("DUMMY-AST-11", "Card transaction data", "PR", "Finance", False),
    ("DUMMY-AST-12", "Payment processing service", "PR", "Finance", True),
    ("DUMMY-AST-13", "HR information system", "SP", "HR", True),
    ("DUMMY-AST-14", "Payroll data", "PR", "HR", True),
    ("DUMMY-AST-15", "Employee records", "PR", "HR", True),
    ("DUMMY-AST-16", "Recruitment portal", "SP", "HR", False),
    ("DUMMY-AST-17", "Customer support ticketing system", "SP", "Customer Service", True),
    ("DUMMY-AST-18", "Customer records", "PR", "Customer Service", True),
    ("DUMMY-AST-19", "Call recording archive", "SP", "Customer Service", False),
    ("DUMMY-AST-20", "Customer service process", "PR", "Customer Service", True),
]

# Suppliers as native entities: (name, department, country, service).
ENTITIES = [
    ("Nile Contact Center (DUMMY)", "Customer Service", "EG", "Outsourced call center with remote access to customer records"),
    ("Amazon Web Services (DUMMY record)", "IT", "US", "Cloud hosting for the payment platform"),
    ("PayEase Payroll Services (DUMMY)", "HR", "JO", "Monthly payroll processing"),
]

# Uploaded files: (file name, evidence name, department, description). Phase-1 types only.
FILES = [
    ("hr_leavers_2026.xlsx", "HR leavers list 2026 (DUMMY)", "HR",
     "DUMMY. Employees who left the company in 2026, exported by HR."),
    ("it_active_accounts_export.csv", "IT directory accounts export (DUMMY)", "IT",
     "DUMMY. Active Directory user accounts export."),
    ("prod_db_access_log.csv", "Production database access log, November 2026 (DUMMY)", "IT",
     "DUMMY. Connection log of the production wallet database."),
    ("backup_log_90_days.csv", "Backup job log, last 90 days (DUMMY)", "IT",
     "DUMMY. Nightly backup job results."),
    ("information_security_policy.pdf", "Information security policy (DUMMY)", "IT",
     "DUMMY. Company information security policy."),
    ("supplier_register.xlsx", "Supplier register (DUMMY)", "Finance",
     "DUMMY. Register of suppliers and contract terms."),
    ("asset_inventory.xlsx", "Asset inventory (DUMMY)", "IT",
     "DUMMY. Inventory of information assets."),
    ("security_training_records.xlsx", "Security awareness training records (DUMMY)", "HR",
     "DUMMY. Staff completion of the security awareness course."),
    ("log_review_register.csv", "Log review register (DUMMY)", "IT",
     "DUMMY. Register of security log reviews."),
    ("vulnerability_scan_2026-11.csv", "Vulnerability scan results, November 2026 (DUMMY)", "IT",
     "DUMMY. Internal vulnerability scan export."),
    ("document_register.docx", "Document register (DUMMY)", "IT",
     "DUMMY. Register of controlled policies and procedures."),
    ("aws_iam_mfa_export.csv", "AWS IAM users and MFA export (DUMMY)", "IT",
     "DUMMY. AWS IAM credential report (users and MFA)."),
    ("laptop_encryption_report.csv", "Laptop encryption report (DUMMY)", "IT",
     "DUMMY. Disk encryption status of company laptops."),
]

# Files that also belong to another department (extra department label, same native mechanism).
# The supplier register holds the Egypt call center row, a Customer Service supplier.
EXTRA_FILE_DEPARTMENTS = {
    "supplier_register.xlsx": ("Customer Service",),
}


# ---- Register claims (handbook-sequence plan, section 5) ----------------------------------------
# What the company SAYS about itself, as native records. Claims only: whether the files support or
# contradict them is written ONLY in docs/dummy_nawras_answer_key.md (never in these records).
# ref_id is the neutral plan ID. Owner = department team unless an approver account is named.

# Team-lead approver accounts: (id, first name, last name, email, department led).
# Attribution only: no welcome mail, unusable password. Created before any record with an approver.
APPROVER_EMAIL_DOMAIN = "nawras-pay-dummy.invalid"
APPROVERS = [
    ("U-01", "Rami", "Haddad (DUMMY)", "rami.haddad@" + APPROVER_EMAIL_DOMAIN, "IT"),
    ("U-02", "Huda", "Saleh (DUMMY)", "huda.saleh@" + APPROVER_EMAIL_DOMAIN, "Finance"),
    ("U-03", "Maha", "Khoury (DUMMY)", "maha.khoury@" + APPROVER_EMAIL_DOMAIN, "HR"),
    ("U-04", "Sami", "Odeh (DUMMY)", "sami.odeh@" + APPROVER_EMAIL_DOMAIN, "Customer Service"),
]
APPROVER_OBSERVATION = "DUMMY approver account of Nawras Pay (DUMMY). Fictional person; no login."

# The executive sponsor (handbook step 2): the account that approves the assessment mandate. Same safety
# rules as the approvers: .invalid email, no mailing, unusable password, DUMMY marker. Leads no team.
SPONSOR = ("U-05", "Nadia", "Azzam (DUMMY)", "nadia.azzam@" + APPROVER_EMAIL_DOMAIN, "Executive sponsor")
SPONSOR_OBSERVATION = ("DUMMY executive sponsor account of Nawras Pay (DUMMY). Fictional person; no password is "
                       "stored (a temporary demo password may be set by hand and removed after the demo).")


def dummy_user_emails() -> list[str]:
    """Every DUMMY account the seed creates: the four approvers and the sponsor."""
    return [a[3] for a in APPROVERS] + [SPONSOR[3]]

# Existing controls: (ref_id, name, category, status, owner department, eta or None, claim).
CONTROLS = [
    ("C-01", "MFA for AWS console users (DUMMY)", "technical", "active", "IT", None,
     "Every AWS IAM user has multi-factor authentication."),
    ("C-02", "Laptop full-disk encryption (DUMMY)", "technical", "active", "IT", None,
     "All company laptops are encrypted (BitLocker / FileVault)."),
    ("C-03", "Leaver access removal (DUMMY)", "process", "active", "HR", None,
     "Accounts are disabled on the last working day, after HR notifies IT. "
     "Documented in: Access control procedure (DUMMY)."),
    ("C-04", "Wallet database backup and restore testing (DUMMY)", "process", "active", "IT", None,
     "Nightly backup of the production wallet database; a restore test every quarter. "
     "Documented in: Backup procedure (DUMMY)."),
    ("C-05", "Named database administrator accounts (DUMMY)", "technical", "active", "IT", None,
     "Every database administrator uses a personal named account; there are no shared administrator accounts."),
    ("C-06", "Monthly security log review (DUMMY)", "process", "active", "IT", None,
     "Firewall and server logs are reviewed every month and signed off by the IT lead."),
    ("C-07", "Vulnerability remediation deadlines (DUMMY)", "process", "active", "IT", None,
     "Critical vulnerabilities are fixed within 30 days and High vulnerabilities within 90 days."),
    ("C-08", "Annual security awareness training (DUMMY)", "process", "active", "HR", None,
     "All staff complete the security awareness course every year."),
    ("C-09", "Supplier security assessment (DUMMY)", "process", "active", "Finance", None,
     "Suppliers with access to company or customer data are assessed at least every year. "
     "Documented in: Supplier management procedure (DUMMY)."),
    ("C-10", "Asset ownership (DUMMY)", "process", "active", "IT", None,
     "Every asset has a named owner."),
    ("C-11", "Firewall rule review (DUMMY)", "process", "active", "IT", None,
     "Firewall rules are reviewed every six months."),
    ("C-12", "Endpoint protection (DUMMY)", "technical", "active", "IT", None,
     "An EDR agent runs on all servers and laptops."),
    ("C-13", "Phishing-resistant security keys for AWS console administrators (DUMMY)", "technical", "to_do",
     "IT", "2027-03-31", "Planned: hardware security keys for AWS console administrators."),
]

# Policies and procedures: (ref_id, name, category, status, owner department, claim).
# category "policy" is created through the native Policy proxy; "procedure" as an AppliedControl.
# The incident response claim (plan C-14) is this P-04 record: one row for the practice.
DOCUMENTS = [
    ("P-01", "Information security policy ISP-001 (DUMMY)", "policy", "active", "IT",
     "Version 1.2. Approved by management. Reviewed every year."),
    ("P-02", "Access control procedure (DUMMY)", "procedure", "active", "IT",
     "Version 2.0. Approved 2025-04-02 by the Head of IT."),
    ("P-03", "Backup procedure (DUMMY)", "procedure", "active", "IT",
     "Version 1.4. Approved 2025-01-20 by the Head of IT."),
    ("P-04", "Incident response procedure (DUMMY)", "procedure", "in_progress", "IT",
     "Version 0.3. A draft being written. Covers incident response."),
    ("P-05", "Supplier management procedure (DUMMY)", "procedure", "active", "Finance",
     "Version 1.0. Approved 2024-08-11 by the CFO."),
    ("P-06", "Acceptable use policy (DUMMY)", "policy", "active", "HR",
     "Version 1.1. Approved 2025-06-30 by the CEO."),
    ("P-07", "Change management procedure (DUMMY)", "procedure", "active", "IT",
     "Version 1.3. Approved 2025-09-15 by the Head of IT."),
    ("P-08", "Data classification guideline (DUMMY)", "policy", "active", "IT",
     "Version 1.0. Approved 2024-11-05 by the CEO."),
]

# Vulnerability records: (ref_id, name, status, severity, asset name, claim).
# Severity uses the native scale: 4 critical, 3 high, 2 medium.
VULNERABILITIES = [
    ("CVE-2025-21298", "CVE-2025-21298 on db-wallet-01 (DUMMY)", "exploitable", 4, "Production wallet database",
     "Open."),
    ("CVE-2025-0282", "CVE-2025-0282 on vpn-gw-01 (DUMMY)", "mitigated", 4, "VPN gateway",
     "Mitigated: VPN access is restricted to IT staff."),
    ("CVE-2024-6387", "CVE-2024-6387 on gw-app-01 (DUMMY)", "fixed", 4, "Payment gateway servers",
     "Patched in September 2026."),
    ("CVE-2026-47200", "CVE-2026-47200 on gw-app-02 (DUMMY)", "fixed", 2, "Payment gateway servers",
     "Fixed."),
    ("V-06", "Firewall management interface reachable from the user network (DUMMY)", "fixed", 3,
     "Firewall cluster", "Recorded 2025-03-10. Fixed in April 2025 by restricting the interface to the admin network."),
]

# Prior risk register on the loaded ISO 27005 5x5 matrix (found by its URN).
RISK_MATRIX_URN = "urn:intuitem:risk:matrix:5x5-iso27005"
RISK_REGISTER = ("RR-2026", "Risk register 2026 (DUMMY)", "IT", "Reviewed 2026-02-10.")
# Risk scenarios: (ref_id, name, asset names, existing control ref_ids, planned control ref_ids,
#                  current probability 1-5, current impact 1-5, treatment, owner: department or approver id).
RISKS = [
    ("R-01", "Former employees keep access to company systems (DUMMY)", ("Active Directory", "Customer records"),
     ("C-03",), (), 2, 3, "mitigate", "IT"),
    ("R-02", "Wallet data cannot be recovered after ransomware or failure (DUMMY)",
     ("Production wallet database", "Backup server"), ("C-04",), (), 2, 3, "mitigate", "IT"),
    ("R-03", "Exploitation of internet-facing systems (DUMMY)", ("Payment gateway servers", "VPN gateway"),
     ("C-07",), (), 3, 4, "mitigate", "IT"),
    ("R-05", "Theft of a laptop exposes customer data (DUMMY)", ("Corporate laptops", "Customer records"),
     ("C-02",), (), 1, 3, "mitigate", "IT"),
    ("R-06", "AWS console account takeover (DUMMY)", ("AWS cloud account",), ("C-01",), ("C-13",),
     1, 4, "mitigate", "IT"),
    ("R-07", "Privileged misuse of the production database (DUMMY)", ("Production wallet database",),
     ("C-05",), (), 2, 4, "accept", "U-02"),
    ("R-08", "Security events go undetected (DUMMY)", ("Firewall cluster", "Payment gateway servers"),
     ("C-06",), (), 2, 3, "mitigate", "IT"),
    ("R-09", "Phishing leads to payment fraud (DUMMY)", ("Payment processing service",), ("C-08",), (),
     2, 4, "mitigate", "Finance"),
]
# Risk acceptance: (ref, name, scenario ref_ids, approver id, accepted on, expiry date, justification).
RISK_ACCEPTANCES = [
    ("RA-01", "Acceptance of privileged database misuse risk (DUMMY)", ("R-07",), "U-02",
     "2026-02-10", "2027-02-10", "Named administrator accounts limit misuse."),
]
