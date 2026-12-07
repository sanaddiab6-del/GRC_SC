"""Delete ONLY the fictional "Nawras Pay (DUMMY)" domain and its records (and uploaded files).

--dry-run lists what would be deleted. The domain is found by its exact name and must carry
the DUMMY description written by seed_dummy_nawras; nothing outside it is touched.
The approver and sponsor accounts (users have no folder) are found by their exact DUMMY emails from
the dataset and must carry the DUMMY marker; they are deleted after the domain. Deletion is refused
while a DUMMY account is requester or approver of a validation flow (an assessment mandate) that
would survive: outside the domain, or anywhere with --claims-only.

--claims-only removes ONLY the register claims and approver/sponsor accounts added by S0/S1 (found by the exact
ref_ids and names of the dataset), resets to empty the team leaders that are approver accounts, and
leaves the base seed (domain, departments, teams, suppliers, assets, files) untouched. It refuses when
the prior risk register holds risk scenarios the dataset does not know (they would go with it).
"""
from __future__ import annotations

from django.core.management.base import BaseCommand
from django.db import transaction

from ai_onboarding.fixtures.dummy_nawras import dataset as ds


class Command(BaseCommand):
    help = "Delete the fictional Nawras Pay (DUMMY) domain and everything inside it."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="List what would be deleted; delete nothing.")
        parser.add_argument("--claims-only", action="store_true",
                            help="Remove only the S0 register claims and approver accounts; keep the base seed.")

    def handle(self, *args, **options):
        from core.models import (AppliedControl, Asset, Evidence, EvidenceRevision, FilteringLabel, Perimeter,
                                 RiskAcceptance, RiskAssessment, RiskScenario, Team, Vulnerability)
        from iam.models import Folder, User
        from tprm.models import Entity

        users = list(User.objects.filter(email__in=ds.dummy_user_emails()).order_by("email"))
        for user in users:
            if "DUMMY" not in (user.observation or "") + (user.last_name or ""):
                raise SystemExit(f"Refused: the account {user.email} is not marked DUMMY.")
        domain = Folder.objects.filter(name=ds.DOMAIN, content_type=Folder.ContentType.DOMAIN).first()
        self.refuse_live_mandates(users, None if options["claims_only"] else domain)
        if options["claims_only"]:
            return self.claims_only(domain, users, options["dry_run"])
        if domain is None and not users:
            self.stdout.write("Nothing to delete: the DUMMY domain does not exist.")
            return
        if domain is None:
            self.stdout.write("The DUMMY domain does not exist.")
            self.stdout.write("DUMMY accounts (approvers, sponsor): " + ", ".join(u.email for u in users))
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
        self.stdout.write("DUMMY accounts (approvers, sponsor): " + (", ".join(u.email for u in users) or "none"))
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

    @staticmethod
    def refuse_live_mandates(users, domain):
        """A DUMMY account that is requester or approver of a validation flow that would survive the delete
        (outside `domain`; anywhere when domain is None) is not deleted: its mandate history would lose who
        asked or approved."""
        from django.db.models import Q

        from core.models import ValidationFlow

        if not users:
            return
        flows = ValidationFlow.objects.filter(Q(requester__in=users) | Q(approver__in=users))
        if domain is not None:
            flows = flows.exclude(folder=domain)
        refs = sorted(f.ref_id or str(f.pk) for f in flows)
        if refs:
            raise SystemExit("Refused: DUMMY accounts are requester or approver of validation flows (mandates) "
                             f"that would remain: {refs}. Remove or keep those cases first.")

    def claims_only(self, domain, users, dry: bool):
        from core.models import (AppliedControl, HistoricalMetric, RiskAcceptance, RiskAssessment, Team,
                                 Vulnerability)

        if domain is not None and "DUMMY" not in (domain.description or ""):
            raise SystemExit("Refused: the domain description does not mark it as DUMMY.")
        def in_domain(model, **kw):
            return model.objects.filter(folder=domain, **kw) if domain else model.objects.none()
        refs = [c[0] for c in ds.CONTROLS] + [d[0] for d in ds.DOCUMENTS]
        controls = list(in_domain(AppliedControl, ref_id__in=refs).order_by("ref_id"))
        vulnerabilities = list(in_domain(Vulnerability, ref_id__in=[v[0] for v in ds.VULNERABILITIES])
                               .order_by("name"))
        acceptances = list(in_domain(RiskAcceptance, name__in=[a[1] for a in ds.RISK_ACCEPTANCES]))
        registers = list(in_domain(RiskAssessment, name=ds.RISK_REGISTER[1]))
        known = {r[0] for r in ds.RISKS}
        scenarios = [s for r in registers for s in r.risk_scenarios.order_by("ref_id")]
        unknown = [s.name for s in scenarios if s.ref_id not in known]
        if unknown:
            raise SystemExit(f"Refused: the risk register also holds scenarios not added by the seed: {unknown}")
        # The platform keeps a daily metric snapshot of each risk assessment (generic object id, no FK):
        # the S0 register's snapshots go with it.
        register_ids = [r.pk for r in registers]
        metrics = HistoricalMetric.objects.filter(model="RiskAssessment", object_id__in=register_ids)
        teams = list(Team.objects.filter(leader__in=users).order_by("name")) if users else []
        if any(t.folder_id != getattr(domain, "pk", None) for t in teams):
            raise SystemExit("Refused: an approver account leads a team outside the DUMMY domain.")

        lines = ([f"AppliedControl: {c.ref_id} {c.name} [{c.category}]" for c in controls]
                 + [f"Vulnerability: {v.name}" for v in vulnerabilities]
                 + [f"RiskAssessment: {r.name}" for r in registers]
                 + [f"RiskScenario: {s.ref_id} {s.name}" for s in scenarios]
                 + [f"RiskAcceptance: {a.name}" for a in acceptances]
                 + [f"HistoricalMetric: {r.name} ({metrics.filter(object_id=r.pk).count()} daily snapshot(s))"
                    for r in registers]
                 + [f"Team leader -> None: {t.name} (was {t.leader.email})" for t in teams]
                 + [f"User: {u.email}" for u in users])
        verb = "Would remove" if dry else "Removing"
        for line in lines:
            self.stdout.write(f"  - {line}")
        self.stdout.write(f"{verb} (claims only): AppliedControl {len(controls)}, Vulnerability {len(vulnerabilities)}, "
                          f"RiskAssessment {len(registers)}, RiskScenario {len(scenarios)}, "
                          f"RiskAcceptance {len(acceptances)}, Team leader reset {len(teams)}, User {len(users)}")
        self.stdout.write("Base seed kept: domain, perimeters, labels, teams, suppliers, assets, files.")
        if dry:
            self.stdout.write("DRY RUN: nothing deleted.")
            return
        with transaction.atomic():
            for acceptance in acceptances:
                acceptance.delete()
            for register in registers:
                register.delete()  # its risk scenarios (all known, checked above) go with it
            for vulnerability in vulnerabilities:
                vulnerability.delete()
            for control in controls:
                control.delete()
            for team in teams:
                team.leader = None
                team.save(update_fields=["leader"])
            for user in users:
                user.delete()  # its actor and email address go with it
            HistoricalMetric.objects.filter(model="RiskAssessment", object_id__in=register_ids).delete()  # last
        self.stdout.write("Removed the S0 register claims and the DUMMY approver and sponsor accounts.")
