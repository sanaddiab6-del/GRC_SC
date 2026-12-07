"""Seed the fictional "Nawras Pay (DUMMY)" organization (data-driven input tests).

Native models only, all inside ONE new domain; every record name or description contains
"DUMMY". Idempotent: running it again creates nothing that already exists. --dry-run only
reports what would be created. Remove everything with: manage.py delete_dummy_nawras.

The domain is created without IAM groups (create_iam_groups=False) so that no role assignment
is written outside the domain; administrators see it through their root role.
Departments: one perimeter each. Assets, files (evidence) and suppliers (entities) have no
perimeter field in this platform, so each carries its department's native label
(DUMMY-dept-<department>) and, for assets and files, the department team as owner.

Register claims (what the company says about itself): existing applied controls, policies and
procedures, vulnerability records, a prior risk register on the loaded ISO 27005 5x5 matrix and one
risk acceptance. Four team-lead approver accounts are created FIRST (no welcome mail, unusable
password) and set as team leaders. One executive sponsor account (the approver of the assessment
mandate, handbook step 2) is created the same way and leads no team. Users have no folder: they are
found by their exact DUMMY email.
--dry-run lists every record it would create.
"""
from __future__ import annotations

from pathlib import Path

from datetime import date, datetime, timezone as dt_timezone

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
        # Checked before anything is written (uploaded files included).
        if self.risk_matrix() is None:
            raise SystemExit(f"Missing prerequisite: the risk matrix {ds.RISK_MATRIX_URN} is not loaded.")
        for email in ds.dummy_user_emails():
            self.approver_user(email)  # refuses a non-DUMMY account with a DUMMY email
        self.items: list[str] = []
        if self.dry:
            self.plan()
        else:
            with transaction.atomic():
                self.seed()
        if self.dry:
            for item in self.items:
                self.stdout.write(f"  + {item}")
        verb = "Would create" if self.dry else "Created"
        self.stdout.write(f"{verb}: " + ", ".join(f"{k} {v}" for k, v in self.created.items()))
        self.stdout.write("Already present: " + (", ".join(f"{k} {v}" for k, v in self.existing.items()) or "none"))

    def count(self, kind: str, created: bool, name: str = ""):
        target = self.created if created else self.existing
        target[kind] = target.get(kind, 0) + 1
        if created and name:
            self.items.append(f"{kind}: {name}")

    @staticmethod
    def risk_matrix():
        from core.models import RiskMatrix

        return RiskMatrix.objects.filter(urn=ds.RISK_MATRIX_URN).first()

    @staticmethod
    def approver_user(email: str):
        """The DUMMY account with this email, or None. A non-DUMMY account with the email is refused."""
        from iam.models import User

        user = User.objects.filter(email=email).first()
        if user is not None and "DUMMY" not in (user.observation or "") + (user.last_name or ""):
            raise SystemExit(f"Refused: the account {email} exists and is not a DUMMY account.")
        return user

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
        self.plan_claims(domain, exists)

    def plan_claims(self, domain, exists):
        from core.models import AppliedControl, RiskAcceptance, RiskAssessment, RiskScenario, Team, Vulnerability

        for _id, first, last, email, dept in ds.APPROVERS:
            user = self.approver_user(email)
            self.count("User (approver)", user is None, f"{first} {last} <{email}>")
            team = Team.objects.filter(folder=domain, name=ds.TEAMS[dept][0]).first() if domain else None
            led = team is not None and user is not None and team.leader_id == user.pk
            self.count("Team leader", not led, f"{ds.TEAMS[dept][0]} <- {first} {last}")
        _sid, first, last, email, role = ds.SPONSOR
        self.count("User (sponsor)", self.approver_user(email) is None, f"{first} {last} <{email}> [{role}]")
        for ref, name, _cat, status, *_ in ds.CONTROLS:
            self.count("AppliedControl", not exists(AppliedControl, ref_id=ref), f"{ref} {name} [{status}]")
        for ref, name, category, status, *_ in ds.DOCUMENTS:
            kind = "Policy" if category == "policy" else "AppliedControl (procedure)"
            self.count(kind, not exists(AppliedControl, ref_id=ref), f"{ref} {name} [{status}]")
        for ref, name, status, *_ in ds.VULNERABILITIES:
            self.count("Vulnerability", not exists(Vulnerability, ref_id=ref), f"{name} [{status}]")
        ref, name, *_ = ds.RISK_REGISTER
        self.count("RiskAssessment", not exists(RiskAssessment, name=name), f"{name} ({ds.RISK_MATRIX_URN})")
        for ref, name, _assets, _existing, _planned, proba, impact, treatment, _owner in ds.RISKS:
            self.count("RiskScenario", not exists(RiskScenario, ref_id=ref),
                       f"{ref} {name} [current {proba}x{impact}, {treatment}]")
        for ref, name, _scenarios, approver, accepted, expiry, _why in ds.RISK_ACCEPTANCES:
            self.count("RiskAcceptance", not exists(RiskAcceptance, name=name),
                       f"{ref} {name} [accepted {accepted}, expiry {expiry}, approver {approver}]")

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

        self.seed_claims(domain, labels, teams, actors)

    def seed_claims(self, domain, labels, teams, actors):
        from core.models import (Actor, AppliedControl, Asset, Perimeter, Policy, RiskAcceptance, RiskAssessment,
                                 RiskScenario, Vulnerability)
        from iam.models import User

        matrix = self.risk_matrix()
        if matrix is None:
            raise SystemExit(f"Missing prerequisite: the risk matrix {ds.RISK_MATRIX_URN} is not loaded.")

        # 1. Approver accounts first: every later record with an approver needs them.
        users = {}
        for uid, first, last, email, dept in ds.APPROVERS:
            user = self.approver_user(email)
            self.count("User (approver)", user is None, f"{first} {last} <{email}>")
            if user is None:
                user = User.objects._create_user(email=email, password=None, mailing=False, initial_group=None,
                                                 first_name=first, last_name=last,
                                                 observation=ds.APPROVER_OBSERVATION)
            users[uid] = user
            team = teams[dept]
            self.count("Team leader", team.leader_id != user.pk, f"{team.name} <- {first} {last}")
            if team.leader_id is None:
                team.leader = user
                team.save(update_fields=["leader"])
            elif team.leader_id != user.pk:
                raise SystemExit(f"Refused: {team.name} already has another leader.")
        _sid, first, last, email, role = ds.SPONSOR
        sponsor = self.approver_user(email)
        self.count("User (sponsor)", sponsor is None, f"{first} {last} <{email}> [{role}]")
        if sponsor is None:  # same safety rules as the approvers: no mail, unusable password, no group
            User.objects._create_user(email=email, password=None, mailing=False, initial_group=None,
                                      first_name=first, last_name=last, observation=ds.SPONSOR_OBSERVATION)
        user_actors = {uid: Actor.objects.get(user=user) for uid, user in users.items()}

        def owner(code):
            return user_actors[code] if code in user_actors else actors[code]

        assets = {a.name: a for a in Asset.objects.filter(folder=domain)}

        def asset(name):
            return assets[f"{name} (DUMMY)"]

        # 2. Existing controls, policies and procedures (one row per practice).
        controls = {}
        for ref, name, category, status, dept, eta, claim in ds.CONTROLS:
            control, made = AppliedControl.objects.get_or_create(
                folder=domain, ref_id=ref,
                defaults={"name": name, "category": category, "status": status, "description": f"DUMMY. {claim}",
                          "eta": date.fromisoformat(eta) if eta else None})
            self.count("AppliedControl", made, f"{ref} {name} [{status}]")
            control.owner.add(actors[dept])
            control.filtering_labels.add(labels[dept])
            controls[ref] = control
        for ref, name, category, status, dept, claim in ds.DOCUMENTS:
            manager = Policy.objects if category == "policy" else AppliedControl.objects
            defaults = {"name": name, "status": status, "description": f"DUMMY. {claim}"}
            if category != "policy":
                defaults["category"] = category
            document, made = manager.get_or_create(folder=domain, ref_id=ref, defaults=defaults)
            self.count("Policy" if category == "policy" else "AppliedControl (procedure)", made,
                       f"{ref} {name} [{status}]")
            document.owner.add(actors[dept])
            document.filtering_labels.add(labels[dept])

        # 3. Vulnerability records.
        for ref, name, status, severity, asset_name, claim in ds.VULNERABILITIES:
            vulnerability, made = Vulnerability.objects.get_or_create(
                folder=domain, ref_id=ref,
                defaults={"name": name, "status": status, "severity": severity, "description": f"DUMMY. {claim}"})
            self.count("Vulnerability", made, f"{name} [{status}]")
            vulnerability.assets.add(asset(asset_name))
            vulnerability.filtering_labels.add(labels["IT"])

        # 4. Prior risk register and its scenarios (current rating only, as the company recorded it).
        ref, name, dept, claim = ds.RISK_REGISTER
        register, made = RiskAssessment.objects.get_or_create(
            folder=domain, name=name,
            defaults={"ref_id": ref, "risk_matrix": matrix, "status": "done", "version": "1.0",
                      "description": f"DUMMY. {claim}",
                      "perimeter": Perimeter.objects.get(folder=domain, name=f"{dept} (DUMMY)")})
        self.count("RiskAssessment", made, f"{name} ({ds.RISK_MATRIX_URN})")
        scenarios = {}
        for sref, sname, asset_names, existing, planned, proba, impact, treatment, owner_code in ds.RISKS:
            scenario, made = RiskScenario.objects.get_or_create(
                risk_assessment=register, ref_id=sref,
                defaults={"name": sname, "description": "DUMMY. Entry of the prior risk register.",
                          "current_proba": proba - 1, "current_impact": impact - 1, "treatment": treatment})
            self.count("RiskScenario", made, f"{sref} {sname} [current {proba}x{impact}, {treatment}]")
            scenario.assets.add(*(asset(a) for a in asset_names))
            scenario.existing_applied_controls.add(*(controls[c] for c in existing))
            scenario.applied_controls.add(*(controls[c] for c in planned))
            scenario.owner.add(owner(owner_code))
            scenarios[sref] = scenario

        # 5. Risk acceptance (approver account created in step 1).
        for aref, aname, scenario_refs, approver, accepted, expiry, why in ds.RISK_ACCEPTANCES:
            acceptance, made = RiskAcceptance.objects.get_or_create(
                folder=domain, name=aname,
                defaults={"description": "DUMMY. Risk acceptance of the prior risk register.",
                          "justification": why, "state": "accepted", "approver": users[approver],
                          "accepted_at": datetime.combine(date.fromisoformat(accepted), datetime.min.time(),
                                                          tzinfo=dt_timezone.utc),
                          "expiry_date": date.fromisoformat(expiry)})
            self.count("RiskAcceptance", made, f"{aref} {aname} [accepted {accepted}, expiry {expiry}, approver {approver}]")
            acceptance.risk_scenarios.add(*(scenarios[s] for s in scenario_refs))
