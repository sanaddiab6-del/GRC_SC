"""Step 2 must work for any organization: the discovery code may not name the dummy company's files,
columns or values. The names are collected from the fixture files with the platform readers."""
import re
from pathlib import Path

from django.test import SimpleTestCase

from ai_onboarding import scope_sources as ss
from ai_onboarding.fixtures.dummy_nawras import dataset as ds

ROOT = Path(__file__).resolve().parents[1]
FILES = ROOT / "fixtures" / "dummy_nawras" / "files"
MODULES = ("discovery_checks.py", "discovery.py", "discovery_views.py",
           # S1: the case, objective and mandate, and the endpoints that now call the R1 gate
           "handbook_case.py", "handbook_case_views.py", "scope_sources_views.py", "understand_views.py",
           # S2: steps 3-5, criteria, stored results
           "handbook_scope.py", "scope_sources.py", "org_understanding.py",
           # S3: steps 6-7
           "handbook_plan.py",
           # S4: steps 8-11 (reads the supplied files)
           "handbook_current.py",
           # S5: steps 12-15 (reads the supplied files from C3 on)
           "handbook_risk.py",
           # S6: steps 16-17 (reads the supplied files for the control checks)
           "handbook_controls.py",
           # S7: step 18 (reads no file)
           "handbook_treatment.py")
# Modules that read file contents: no fixture column name may appear as a literal. The S1 modules read no
# file; their literals are platform field names (status, title, notes ...), checked for company names only.
FILE_READING = ("discovery_checks.py", "discovery.py", "discovery_views.py", "handbook_current.py",
                "handbook_risk.py", "handbook_controls.py")
READERS = {".csv": ss.read_csv, ".xlsx": ss.read_xlsx, ".docx": ss.read_docx}


def fixture_columns() -> set[str]:
    columns = set()
    for path in FILES.iterdir():
        reader = READERS.get(path.suffix)
        if reader is None:
            continue
        units, _stats = reader(path.read_bytes())
        for unit in units:
            columns |= set(unit.get("values") or {})
    return columns


class DiscoveryIsGenericTests(SimpleTestCase):
    def test_no_fixture_file_column_or_company_name_in_the_discovery_code(self):
        columns = fixture_columns()
        self.assertIn("restore_test", columns)  # the collection works
        self.assertGreater(len(columns), 40)
        files = {f[0] for f in ds.FILES} | {f[1] for f in ds.FILES} | {Path(f[0]).stem for f in ds.FILES}
        words = {"nawras", "dummy", ds.DOMAIN.casefold(), ds.APPROVER_EMAIL_DOMAIN}
        words |= {part for person in (*ds.APPROVERS, ds.SPONSOR) for part in (person[1], person[2].split(" (")[0])}
        present = [m for m in MODULES if (ROOT / m).exists()]
        self.assertIn("discovery_checks.py", present)
        for module in present:
            source = (ROOT / module).read_text(encoding="utf-8")
            folded = source.casefold()
            for name in files | words:
                self.assertNotIn(name.casefold(), folded, f"{module} names {name!r}")
            if module not in FILE_READING:
                continue
            literals = set(re.findall(r"\"([^\"\n]*)\"|'([^'\n]*)'", source))
            literals = {a or b for a, b in literals}
            found = sorted(columns & literals)
            self.assertEqual(found, [], f"{module} uses fixture column names as literals: {found}")
