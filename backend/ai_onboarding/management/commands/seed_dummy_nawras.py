"""Seed the fictional "Nawras Pay (DUMMY)" organization (data-driven input tests).

Native models only, all inside ONE new domain; every record name or description contains
"DUMMY". Idempotent: running it again creates nothing that already exists. --dry-run only
reports what would be created. Remove everything with: manage.py delete_dummy_nawras.

The domain is created without IAM groups (create_iam_groups=False) so that no role assignment
is written outside the domain; administrators see it through their root role.
Departments: one perimeter each. Assets, files (evidence) and suppliers (entities) have no
perimeter field in this platform, so each carries its department's native label
(DUMMY-dept-<department>) and, for assets and files, the department team as owner.
"""
from __future__ import annotations

from pathlib import Path

from django.core.files import File
from django.core.management.base import BaseCommand
from django.db import transaction

from ai_onboarding.fixtures.dummy_nawras import dataset as ds

FILES_DIR = Path(ds.__file__).resolve().parent / "files"


class Command(BaseCommand):
    help = "Create the fictional Nawras Pay (DUMMY) domain with its departments, assets, suppliers and files."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Report what would be created; write nothing.")

    def handle(self, *args, **options):
        self.dry = options["dry_run"]
        self.created: dict[str, int] = {}
        self.existing: dict[str, int] = {}
        missing = [f for f, *_ in ds.FILES if not (FILES_DIR / f).is_file()]
        if missing:
            raise SystemExit(f"Missing fixture files: {missing}. Run generate_files.py first.")
        if self.dry:
            self.plan()
        else:
            with transaction.atomic():
                self.seed()
        verb = "Would create" if self.dry else "Created"
        self.stdout.write(f"{verb}: " + ", ".join(f"{k} {v}" for k, v in self.created.items()))
        self.stdout.write("Already present: " + (", ".join(f"{k} {v}" for k, v in self.existing.items()) or "none"))

    def count(self, kind: str, created: bool):
        target = self.created if created else self.existing
        target[kind] = target.get(kind, 0) + 1

    # ---- dry run ------------------------------------------------------------------------------

    def plan(self):
        from core.models import Asset, Evidence, FilteringLabel, Perimeter, Team
        from iam.models import Folder
        from tprm.models import Entity

        domain = Folder.objects.filter(name=ds.DOMAIN, content_type=Folder.ContentType.DOMAIN).first()
        self.count("Domain", domain is None)

        def exists(model, **kw):
            return domain is not None and model.objects.filter(folder=domain, **kw).exists()

        for dept in ds.DEPARTMENTS:
            self.count("Perimeter", not exists(Perimeter, name=f"{dept} (DUMMY)"))
            self.count("FilteringLabel", not exists(FilteringLabel, label=ds.dept_label(dept)))
            self.count("Team", not exists(Team, name=ds.TEAMS[dept][0]))
        for name, *_ in ds.ENTITIES:
            self.count("Entity", not exists(Entity, name=name))
        for _ref, name, *_ in ds.ASSETS:
            self.count("Asset", not exists(Asset, name=f"{name} (DUMMY)"))
        for file_name, name, *_ in ds.FILES:
            self.count("Evidence (with file)", not exists(Evidence, name=name))
            evidence = Evidence.objects.filter(folder=domain, name=name).first() if domain else None
            for extra in ds.EXTRA_FILE_DEPARTMENTS.get(file_name, ()):
                if evidence is None or not evidence.filtering_labels.filter(label=ds.dept_label(extra)).exists():
                    self.count("Extra department label", True)

    # ---- seed -----------------------------------------------------------------------------------

    def seed(self):
        from core.models import Actor, Asset, Evidence, EvidenceRevision, FilteringLabel, Perimeter, Team, Terminology
        from iam.models import Folder
        from tprm.models import Entity

        root = Folder.get_root_folder()
        domain = Folder.objects.filter(name=ds.DOMAIN, content_type=Folder.ContentType.DOMAIN).first()
        self.count("Domain", domain is None)
        if domain is None:
            domain = Folder.objects.create(name=ds.DOMAIN, description=ds.DOMAIN_DESCRIPTION, parent_folder=root,
                                           content_type=Folder.ContentType.DOMAIN, create_iam_groups=False)

        labels, teams = {}, {}
        for dept in ds.DEPARTMENTS:
            _, made = Perimeter.objects.get_or_create(
                folder=domain, name=f"{dept} (DUMMY)",
                defaults={"description": f"DUMMY department perimeter: {dept}."})
            self.count("Perimeter", made)
            labels[dept], made = FilteringLabel.objects.get_or_create(folder=domain, label=ds.dept_label(dept))
            self.count("FilteringLabel", made)
            name, people = ds.TEAMS[dept]
            teams[dept], made = Team.objects.get_or_create(
                folder=domain, name=name,
                defaults={"description": f"DUMMY team of the {dept} department (fictional people). {people}"})
            self.count("Team", made)
        actors = {dept: Actor.objects.get(team=team) for dept, team in teams.items()}

        supplier = Terminology.objects.filter(field_path=Terminology.FieldPath.ENTITY_RELATIONSHIP,
                                              name="supplier").first()
        for name, dept, country, service in ds.ENTITIES:
            entity, made = Entity.objects.get_or_create(
                folder=domain, name=name,
                defaults={"description": f"DUMMY supplier of the {dept} department. Service: {service}.",
                          "country": country})
            self.count("Entity", made)
            entity.filtering_labels.add(labels[dept])
            if supplier is not None:
                entity.relationship.add(supplier)

        for ref, name, typ, dept, owned in ds.ASSETS:
            asset, made = Asset.objects.get_or_create(
                folder=domain, name=f"{name} (DUMMY)",
                defaults={"ref_id": ref, "type": typ,
                          "description": f"DUMMY asset of the {dept} department."})
            self.count("Asset", made)
            asset.filtering_labels.add(labels[dept])
            if owned:
                asset.owner.add(actors[dept])

        for file_name, name, dept, description in ds.FILES:
            evidence, made = Evidence.objects.get_or_create(
                folder=domain, name=name,
                defaults={"description": description, "status": Evidence.Status.IN_REVIEW})
            self.count("Evidence (with file)", made)
            evidence.filtering_labels.add(labels[dept])
            for extra in ds.EXTRA_FILE_DEPARTMENTS.get(file_name, ()):
                if not evidence.filtering_labels.filter(pk=labels[extra].pk).exists():
                    evidence.filtering_labels.add(labels[extra])
                    self.count("Extra department label", True)
            evidence.owner.add(actors[dept])
            if not evidence.revisions.exists():
                with open(FILES_DIR / file_name, "rb") as handle:
                    EvidenceRevision.objects.create(evidence=evidence, version=1, folder=domain,
                                                    attachment=File(handle, name=file_name),
                                                    observation="DUMMY file uploaded by the seed command.")
