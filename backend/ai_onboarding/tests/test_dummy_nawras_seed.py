"""seed_dummy_nawras / delete_dummy_nawras on the PostgreSQL test database (files in a temp dir)."""
import io
import os
import tempfile

from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings

from ai_onboarding.fixtures.dummy_nawras import dataset as ds
from ai_onboarding.tests.test_native_capability_check import _Context, grc_state
from ai_onboarding.tests.test_risk_rating import iso_matrix

def full_fingerprint() -> dict:
    """Every row and every field of every table of the core, iam, tprm and account apps (auto-created M2M
    tables included). Audit and session tables, and unmanaged models (no table), are not included."""
    from django.apps import apps

    state = {}
    for model in apps.get_models(include_auto_created=True):
        if model._meta.app_label not in {"core", "iam", "tprm", "account"} or model._meta.proxy:
            continue
        if not model._meta.managed:  # no table of its own (e.g. a settings view): registered only when imported
            continue
        rows = sorted(tuple(sorted((k, str(v)) for k, v in row.items())) for row in model._base_manager.values())
        state[model._meta.db_table] = rows
    return state


BASE = ("Domain 1, Perimeter 4, FilteringLabel 4, Team 4, Entity 3, Asset 20, Evidence (with file) 13")
CLAIMS = ("User (approver) 4, Team leader 4, User (sponsor) 1, AppliedControl 13, Policy 3, AppliedControl (procedure) 5, "
          "Vulnerability 5, RiskAssessment 1, RiskScenario 8, RiskAcceptance 1")


class DummyNawrasSeedTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.c = _Context.build()  # other data that must stay untouched

    def run_cmd(self, name, *args):
        out = io.StringIO()
        call_command(name, *args, stdout=out)
        return out.getvalue()

    def test_seed_refuses_without_the_iso_matrix_and_writes_nothing(self):
        from iam.models import Folder, User

        users = User.objects.count()
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            for args in (("--dry-run",), ()):
                with self.assertRaises(SystemExit) as refused:
                    self.run_cmd("seed_dummy_nawras", *args)
                self.assertIn(ds.RISK_MATRIX_URN, str(refused.exception))
            self.assertFalse(Folder.objects.filter(name=ds.DOMAIN).exists())
            self.assertEqual(User.objects.count(), users)
            self.assertEqual([f for _, _, fs in os.walk(media) for f in fs], [])

    def test_seed_is_idempotent_and_delete_removes_only_the_dummy_records(self):
        from core.models import (Actor, AppliedControl, Asset, Evidence, EvidenceRevision, FilteringLabel, Perimeter,
                                 Policy, RiskAcceptance, RiskAssessment, RiskScenario, Team, Vulnerability)
        from iam.models import Folder, RoleAssignment, User, UserGroup
        from tprm.models import Entity

        matrix = iso_matrix()
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            before = grc_state()
            outside = (RoleAssignment.objects.count(), UserGroup.objects.count(), Folder.objects.count(),
                       User.objects.count(), Actor.objects.count())
            dry = self.run_cmd("seed_dummy_nawras", "--dry-run")
            self.assertIn(f"Would create: {BASE}, Extra department label 1, {CLAIMS}", dry)
            listed = [line for line in dry.splitlines() if line.startswith("  + ")]
            self.assertEqual(len(listed), 4 + 4 + 1 + 13 + 8 + 5 + 1 + 8 + 1)  # every new claim record, by name
            for _id, first, last, email, _dept in ds.APPROVERS:
                self.assertIn(f"  + User (approver): {first} {last} <{email}>", dry)
            _sid, first, last, email, role = ds.SPONSOR
            self.assertIn(f"  + User (sponsor): {first} {last} <{email}> [{role}]", dry)
            self.assertIn("  + AppliedControl (procedure): P-04 Incident response procedure (DUMMY) [in_progress]", dry)
            self.assertFalse(Folder.objects.filter(name=ds.DOMAIN).exists())
            self.assertEqual(User.objects.count(), outside[3])

            self.run_cmd("seed_dummy_nawras")
            again = self.run_cmd("seed_dummy_nawras")
            self.assertEqual(again.splitlines()[0].strip(), "Created:")  # second run: nothing new
            self.assertIn(f"Already present: {BASE}, {CLAIMS}", again)
            self.assertEqual(len(mail.outbox), 0)  # approver and sponsor accounts: no welcome mail

            domain = Folder.objects.get(name=ds.DOMAIN)
            counts = {m.__name__: m.objects.filter(folder=domain).count()
                      for m in (Perimeter, FilteringLabel, Team, Entity, Asset, Evidence, EvidenceRevision,
                                AppliedControl, Vulnerability, RiskAssessment, RiskScenario, RiskAcceptance)}
            self.assertEqual(counts, {"Perimeter": 4, "FilteringLabel": 4, "Team": 4, "Entity": 3, "Asset": 20,
                                      "Evidence": 13, "EvidenceRevision": 13, "AppliedControl": 21,
                                      "Vulnerability": 5, "RiskAssessment": 1, "RiskScenario": 8,
                                      "RiskAcceptance": 1})
            assets = Asset.objects.filter(folder=domain)
            self.assertEqual(sum(1 for a in assets if not a.owner.exists()), 5)
            self.assertTrue(all("DUMMY" in a.name for a in assets))
            for evidence in Evidence.objects.filter(folder=domain):
                expected = 2 if evidence.name.startswith("Supplier register") else 1  # + Customer Service
                self.assertEqual(evidence.filtering_labels.count(), expected)
                self.assertTrue(evidence.last_revision.attachment)

            # Approver accounts: DUMMY names, unusable password, team leaders; created before RA-01.
            users = {u.email: u for u in User.objects.filter(email__in=[a[3] for a in ds.APPROVERS])}
            self.assertEqual(len(users), 4)
            for _id, _first, last, email, dept in ds.APPROVERS:
                user = users[email]
                self.assertIn("(DUMMY)", user.last_name)
                self.assertFalse(user.has_usable_password())
                self.assertEqual(Team.objects.get(folder=domain, name=ds.TEAMS[dept][0]).leader, user)
            # The executive sponsor: same safety rules, no team, no group, no role.
            sponsor = User.objects.get(email=ds.SPONSOR[3])
            self.assertTrue(sponsor.email.endswith(".invalid"))
            self.assertIn("(DUMMY)", sponsor.last_name)
            self.assertIn("DUMMY", sponsor.observation)
            self.assertFalse(sponsor.has_usable_password())
            self.assertFalse(sponsor.user_groups.exists())
            self.assertFalse(Team.objects.filter(leader=sponsor).exists())
            users[sponsor.email] = sponsor
            acceptance = RiskAcceptance.objects.get(folder=domain)
            self.assertEqual(acceptance.approver.email, ds.APPROVERS[1][3])  # U-02, Finance Team lead
            self.assertLess(acceptance.approver.date_joined, acceptance.created_at)
            self.assertEqual((acceptance.state, str(acceptance.expiry_date)), ("accepted", "2027-02-10"))
            self.assertEqual([s.ref_id for s in acceptance.risk_scenarios.all()], ["R-07"])

            # One AppliedControl row per practice; incident response is P-04 only.
            controls = AppliedControl.objects.filter(folder=domain)
            self.assertEqual(len({c.ref_id for c in controls}), controls.count())
            self.assertEqual(len({c.name.casefold() for c in controls}), controls.count())
            self.assertEqual([c.ref_id for c in controls if "incident" in c.name.casefold()], ["P-04"])
            self.assertEqual(controls.get(ref_id="P-04").status, "in_progress")
            self.assertEqual(controls.get(ref_id="C-13").status, "to_do")
            self.assertEqual(sorted(p.ref_id for p in Policy.objects.filter(folder=domain)), ["P-01", "P-06", "P-08"])

            # Prior register on the ISO matrix; levels as the plan states; no High/Critical accepted.
            register = RiskAssessment.objects.get(folder=domain)
            self.assertEqual(register.risk_matrix, matrix)
            grid = matrix.json_definition["grid"]
            levels = {s.ref_id: s.current_level for s in RiskScenario.objects.filter(risk_assessment=register)}
            self.assertEqual(levels, {"R-01": 1, "R-02": 1, "R-03": 3, "R-05": 1, "R-06": 1, "R-07": 2,
                                      "R-08": 1, "R-09": 2})
            for scenario in RiskScenario.objects.filter(risk_assessment=register, treatment="accept"):
                self.assertLessEqual(grid[scenario.current_proba][scenario.current_impact], 2)  # Low/Medium only
            r06 = RiskScenario.objects.get(risk_assessment=register, ref_id="R-06")
            self.assertEqual([c.ref_id for c in r06.existing_applied_controls.all()], ["C-01"])
            self.assertEqual([c.ref_id for c in r06.applied_controls.all()], ["C-13"])

            self.assertEqual((RoleAssignment.objects.count(), UserGroup.objects.count()), outside[:2])
            dry_delete = self.run_cmd("delete_dummy_nawras", "--dry-run")
            self.assertIn("DRY RUN", dry_delete)
            self.assertIn("AppliedControl 21, Vulnerability 5, RiskAssessment 1, RiskScenario 8, RiskAcceptance 1",
                          dry_delete)
            self.assertIn("DUMMY accounts (approvers, sponsor): " + ", ".join(sorted(users)), dry_delete)
            self.assertTrue(Folder.objects.filter(pk=domain.pk).exists())
            self.assertEqual(User.objects.count(), outside[3] + 5)
            self.run_cmd("delete_dummy_nawras")
            self.assertFalse(Folder.objects.filter(pk=domain.pk).exists())
            self.assertEqual(grc_state(), before)
            self.assertEqual((Folder.objects.count(), User.objects.count(), Actor.objects.count()), outside[2:])
            self.assertFalse(User.objects.filter(email__in=list(users)).exists())
            self.assertEqual([f for _, _, fs in os.walk(media) for f in fs], [])

    def test_claims_only_delete_restores_the_exact_pre_s0_state(self):
        """Base seed -> fingerprint -> S0 claims -> delete --claims-only -> the same fingerprint, every row and
        every field (updated_at included) of every core / iam / tprm / account table and their M2M tables."""
        from unittest.mock import patch

        from ai_onboarding.management.commands.seed_dummy_nawras import Command as Seed
        from core.models import Team
        from iam.models import Folder, User

        iso_matrix()
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            with patch.object(Seed, "seed_claims", lambda *args, **kwargs: None):
                self.run_cmd("seed_dummy_nawras")  # the base seed only (the state before S0)
            pre_s0 = full_fingerprint()
            domain = Folder.objects.get(name=ds.DOMAIN)
            self.assertEqual(list(Team.objects.filter(folder=domain).values_list("leader", flat=True)), [None] * 4)

            self.run_cmd("seed_dummy_nawras")  # S0/S1: claims + approver and sponsor accounts on top of the base
            self.assertNotEqual(full_fingerprint(), pre_s0)
            dry = self.run_cmd("delete_dummy_nawras", "--claims-only", "--dry-run")
            self.assertIn("Would remove (claims only): AppliedControl 21, Vulnerability 5, RiskAssessment 1, "
                          "RiskScenario 8, RiskAcceptance 1, Team leader reset 4, User 5", dry)
            listed = [line for line in dry.splitlines() if line.startswith("  - ")]
            self.assertEqual(len(listed), 21 + 5 + 1 + 8 + 1 + 1 + 4 + 5)  # + the register's metric history
            for word in ("Asset:", "Evidence", "Entity:", "Perimeter:", "FilteringLabel:"):
                self.assertFalse([line for line in listed if word in line], word)  # nothing from the base seed
            self.assertEqual(len([line for line in listed if line.startswith("  - Team leader -> None:")]), 4)
            self.assertIn("DRY RUN: nothing deleted.", dry)
            self.assertEqual(User.objects.filter(email__in=ds.dummy_user_emails()).count(), 5)

            self.run_cmd("delete_dummy_nawras", "--claims-only")
            after = full_fingerprint()
            self.assertEqual(after.keys(), pre_s0.keys())
            for table in pre_s0:
                self.assertEqual(after[table], pre_s0[table], table)
            self.assertEqual(sum(1 for _, _, fs in os.walk(media) for _ in fs), 13)  # the base files stay

    def test_claims_only_refuses_when_the_register_has_scenarios_not_from_the_seed(self):
        from core.models import RiskAssessment, RiskScenario

        iso_matrix()
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            self.run_cmd("seed_dummy_nawras")
            register = RiskAssessment.objects.get(name=ds.RISK_REGISTER[1])
            RiskScenario.objects.create(risk_assessment=register, name="Added later by a person (DUMMY)", ref_id="X-01")
            with self.assertRaises(SystemExit) as refused:
                self.run_cmd("delete_dummy_nawras", "--claims-only")
            self.assertIn("not added by the seed", str(refused.exception))
            self.assertEqual(RiskScenario.objects.filter(risk_assessment=register).count(), 9)

    def test_seed_refuses_to_take_over_a_real_account_with_the_same_email(self):
        from iam.models import Folder, User

        iso_matrix()
        User.objects.create_user(email=ds.APPROVERS[0][3], first_name="Real", last_name="Person")
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            with self.assertRaises(SystemExit) as refused:
                self.run_cmd("seed_dummy_nawras")
            self.assertIn("not a DUMMY account", str(refused.exception))
            self.assertFalse(Folder.objects.filter(name=ds.DOMAIN).exists())
            with self.assertRaises(SystemExit):
                self.run_cmd("delete_dummy_nawras", "--dry-run")

    def test_seed_refuses_to_take_over_a_real_account_with_the_sponsor_email(self):
        from iam.models import Folder, User

        iso_matrix()
        User.objects.create_user(email=ds.SPONSOR[3], first_name="Real", last_name="Person")
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            with self.assertRaises(SystemExit) as refused:
                self.run_cmd("seed_dummy_nawras", "--dry-run")
            self.assertIn("not a DUMMY account", str(refused.exception))
            self.assertFalse(Folder.objects.filter(name=ds.DOMAIN).exists())

    def test_delete_refuses_while_a_dummy_account_holds_a_mandate(self):
        """A mandate (ValidationFlow) approved by the sponsor keeps the account: --claims-only refuses; the full
        delete removes the domain's flows with the domain."""
        from core.models import FlowEvent, ValidationFlow
        from iam.models import Folder, User

        iso_matrix()
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            self.run_cmd("seed_dummy_nawras")
            domain = Folder.objects.get(name=ds.DOMAIN)
            sponsor = User.objects.get(email=ds.SPONSOR[3])
            requester = User.objects.create_user(email="requester@example.invalid")
            flow = ValidationFlow.objects.create(folder=domain, requester=requester, approver=sponsor,
                                                 request_notes="Mandate (DUMMY test)")
            FlowEvent.objects.create(validation_flow=flow, event_type="submitted", event_actor=requester,
                                     folder=domain)
            for args in (("--claims-only", "--dry-run"), ("--claims-only",)):
                with self.assertRaises(SystemExit) as refused:
                    self.run_cmd("delete_dummy_nawras", *args)
                self.assertIn(flow.ref_id, str(refused.exception))
            self.assertTrue(User.objects.filter(pk=sponsor.pk).exists())
            self.run_cmd("delete_dummy_nawras")  # the flow is inside the domain: it goes with it
            self.assertFalse(ValidationFlow.objects.filter(pk=flow.pk).exists())
            self.assertFalse(User.objects.filter(email__in=ds.dummy_user_emails()).exists())
            self.assertTrue(User.objects.filter(pk=requester.pk).exists())
