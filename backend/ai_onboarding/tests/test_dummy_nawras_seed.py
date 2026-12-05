"""seed_dummy_nawras / delete_dummy_nawras on the PostgreSQL test database (files in a temp dir)."""
import io
import tempfile

from django.core.management import call_command
from django.test import TestCase, override_settings

from ai_onboarding.fixtures.dummy_nawras import dataset as ds
from ai_onboarding.tests.test_native_capability_check import _Context, grc_state


class DummyNawrasSeedTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.c = _Context.build()  # other data that must stay untouched

    def run_cmd(self, name, *args):
        out = io.StringIO()
        call_command(name, *args, stdout=out)
        return out.getvalue()

    def test_seed_is_idempotent_and_delete_removes_only_the_dummy_domain(self):
        from core.models import Asset, Evidence, EvidenceRevision, FilteringLabel, Perimeter, Team
        from iam.models import Folder, RoleAssignment, UserGroup
        from tprm.models import Entity

        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            before = grc_state()
            outside = (RoleAssignment.objects.count(), UserGroup.objects.count(), Folder.objects.count())
            dry = self.run_cmd("seed_dummy_nawras", "--dry-run")
            self.assertIn("Would create: Domain 1, Perimeter 4, FilteringLabel 4, Team 4, Entity 3, Asset 20, "
                          "Evidence (with file) 13, Extra department label 1", dry)
            self.assertFalse(Folder.objects.filter(name=ds.DOMAIN).exists())
            self.run_cmd("seed_dummy_nawras")
            again = self.run_cmd("seed_dummy_nawras")
            # Second run: nothing new, everything already present (idempotent).
            self.assertEqual(again.splitlines()[0].strip(), "Created:")
            self.assertIn("Already present: Domain 1, Perimeter 4, FilteringLabel 4, Team 4, Entity 3, Asset 20, "
                          "Evidence (with file) 13", again)
            domain = Folder.objects.get(name=ds.DOMAIN)
            counts = {m.__name__: m.objects.filter(folder=domain).count()
                      for m in (Perimeter, FilteringLabel, Team, Entity, Asset, Evidence, EvidenceRevision)}
            self.assertEqual(counts, {"Perimeter": 4, "FilteringLabel": 4, "Team": 4, "Entity": 3, "Asset": 20,
                                      "Evidence": 13, "EvidenceRevision": 13})
            assets = Asset.objects.filter(folder=domain)
            self.assertEqual(sum(1 for a in assets if not a.owner.exists()), 5)
            self.assertTrue(all("DUMMY" in a.name for a in assets))
            for evidence in Evidence.objects.filter(folder=domain):
                expected = 2 if evidence.name.startswith("Supplier register") else 1  # + Customer Service
                self.assertEqual(evidence.filtering_labels.count(), expected)
                self.assertTrue(evidence.last_revision.attachment)
            self.assertEqual((RoleAssignment.objects.count(), UserGroup.objects.count()), outside[:2])
            self.assertIn("DRY RUN", self.run_cmd("delete_dummy_nawras", "--dry-run"))
            self.assertTrue(Folder.objects.filter(pk=domain.pk).exists())
            self.run_cmd("delete_dummy_nawras")
            self.assertFalse(Folder.objects.filter(pk=domain.pk).exists())
            self.assertEqual(grc_state(), before)
            self.assertEqual(Folder.objects.count(), outside[2])
            import os
            self.assertEqual([f for _, _, fs in os.walk(media) for f in fs], [])
