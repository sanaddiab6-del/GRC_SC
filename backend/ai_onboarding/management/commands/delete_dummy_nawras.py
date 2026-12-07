"""Delete ONLY the fictional "Nawras Pay (DUMMY)" domain and its records (and uploaded files).

--dry-run lists what would be deleted. The domain is found by its exact name and must carry
the DUMMY description written by seed_dummy_nawras; nothing outside it is touched.
The approver accounts (users have no folder) are found by their exact DUMMY emails from the dataset
and must carry the DUMMY marker; they are deleted after the domain.
"""
from __future__ import annotations

from django.core.management.base import BaseCommand
from django.db import transaction

from ai_onboarding.fixtures.dummy_nawras import dataset as ds


class Command(BaseCommand):
    help = "Delete the fictional Nawras Pay (DUMMY) domain and everything inside it."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="List what would be deleted; delete nothing.")

    def handle(self, *args, **options):
        from core.models import (AppliedControl, Asset, Evidence, EvidenceRevision, FilteringLabel, Perimeter,
                                 RiskAcceptance, RiskAssessment, RiskScenario, Team, Vulnerability)
        from iam.models import Folder, User
        from tprm.models import Entity

        users = list(User.objects.filter(email__in=[a[3] for a in ds.APPROVERS]).order_by("email"))
        for user in users:
            if "DUMMY" not in (user.observation or "") + (user.last_name or ""):
                raise SystemExit(f"Refused: the account {user.email} is not marked DUMMY.")
        domain = Folder.objects.filter(name=ds.DOMAIN, content_type=Folder.ContentType.DOMAIN).first()
        if domain is None and not users:
            self.stdout.write("Nothing to delete: the DUMMY domain does not exist.")
            return
        if domain is None:
            self.stdout.write("The DUMMY domain does not exist.")
            self.stdout.write("Approver accounts: " + ", ".join(u.email for u in users))
            if options["dry_run"]:
                self.stdout.write("DRY RUN: nothing deleted.")
                return
            with transaction.atomic():
                for user in users:
                    user.delete()
            self.stdout.write("Deleted the DUMMY approver accounts.")
            return
        if "DUMMY" not in (domain.description or ""):
            raise SystemExit("Refused: the domain description does not mark it as DUMMY.")
        if Folder.objects.filter(parent_folder=domain).exists():
            raise SystemExit("Refused: the DUMMY domain has sub-folders; check them first.")
        counts = {model.__name__: model.objects.filter(folder=domain).count()
                  for model in (Perimeter, FilteringLabel, Team, Entity, Asset, Evidence, EvidenceRevision,
                                AppliedControl, Vulnerability, RiskAssessment, RiskScenario, RiskAcceptance)}
        files = [r.attachment.name for r in EvidenceRevision.objects.filter(folder=domain) if r.attachment]
        self.stdout.write(f"Domain {domain.pk} '{domain.name}': " + ", ".join(f"{k} {v}" for k, v in counts.items()))
        self.stdout.write(f"Uploaded files: {len(files)}")
        self.stdout.write("Approver accounts: " + (", ".join(u.email for u in users) or "none"))
        if options["dry_run"]:
            self.stdout.write("DRY RUN: nothing deleted.")
            return
        with transaction.atomic():
            for evidence in Evidence.objects.filter(folder=domain):
                evidence.delete()  # removes its uploaded files as well
            domain.delete()  # everything else in the domain (cascade)
            for user in users:
                user.delete()  # after the domain: its actor, email address and team links go with it
        self.stdout.write("Deleted the DUMMY domain and its records.")
