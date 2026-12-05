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


# Fictional teams: the department's owner (Team -> Actor). People are names only, no accounts.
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
