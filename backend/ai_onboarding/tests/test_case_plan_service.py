"""Offline tests: SICO AI case plan (assets from the objective, draft counts per activity).

The four gold scenarios of the Pre-Assessment measurement. No DB, Docker or model calls:
the model's answer is written by hand, as the model returned it or as it could go wrong.
"""
import unittest

from ai_onboarding import case_plan_service as plan

PETRA = (
    "We are an online store in Amman selling electronics. Customers pay by card on our website and we also have "
    "3 shops with card machines. Our website runs on a hosting company server and the developer still uses the "
    "same admin password since 2022. We keep customer orders in a database but not sure if card numbers are "
    "saved there. We need PCI DSS compliance because the bank asked us."
)
ISO_CITY = (
    "Industrial group with one manufacturing plant and 5 affiliated private schools, 300+ staff. All data is "
    "hosted on internal on-premise servers, including student and parent records and confidential manufacturing "
    "data. A new internal data protection policy was approved and must be implemented within 2 months. Focus on "
    "access control to student data and protection of trade secrets."
)
NAJD = (
    "We are a water utility company in Riyadh with 150 employees. We do not have a documented cybersecurity "
    "strategy. Our IT manager is also responsible for cybersecurity because we have no separate cybersecurity "
    "team. Employees have never received any security awareness training. We take backups once a week to an "
    "external hard drive kept in the same server room. Our maintenance vendor connects remotely using one "
    "shared VPN account. We need to comply with ECC this year."
)
ZAYTOUNA = (
    "Zaytouna Medical Labs runs 3 diagnostic labs in Amman with 90 staff. Patient test results are stored in a lab "
    "system on a local server, and staff use Microsoft 365 for email. We do not have a written information security "
    "policy. We have never done a risk assessment. Accounts of employees who left the company are not removed. "
    "Backups are taken daily but have never been tested. We are not sure if staff laptops are encrypted. A hospital "
    "client asked us to get ISO 27001 certified within 9 months."
)


def asset(name, quote, asset_type="application"):
    return {"name": name, "asset_type": asset_type, "quote": quote}


PETRA_MODEL = [
    asset("Website", "Customers pay by card on our website"),
    asset("Card machines", "3 shops with card machines", "payment_device"),
    asset("Hosting server", "Our website runs on a hosting company server", "server_or_infrastructure"),
    asset("Admin account", "the developer still uses the same admin password", "identity_or_account"),
    asset("Customer orders database", "We keep customer orders in a database", "data_store"),
    # Must be dropped:
    asset("Card numbers", "not sure if card numbers are saved there", "data_store"),  # existence doubted
    asset("PCI DSS compliance", "We need PCI DSS compliance because the bank asked us"),  # not an asset
    asset("Firewall", "Our firewall blocks all traffic", "network_or_remote_access"),  # invented
    asset("Developer", "the developer still uses the same admin password", "identity_or_account"),  # a person
    asset("Website", "Our website runs on a hosting company server"),  # repeat
]
ISO_CITY_MODEL = [
    asset("On-premise servers", "All data is hosted on internal on-premise servers", "server_or_infrastructure"),
    asset("Student and parent records", "including student and parent records", "data_store"),
    asset("Confidential manufacturing data", "confidential manufacturing data", "data_store"),
    asset("Data protection policy", "A new internal data protection policy was approved", "other"),
]
NAJD_MODEL = [
    asset("External hard drive backups", "We take backups once a week to an external hard drive", "backup_media"),
    asset("Server room", "kept in the same server room", "physical_site"),
    asset("Shared VPN account", "connects remotely using one shared VPN account", "network_or_remote_access"),
    asset("Cybersecurity strategy", "We do not have a documented cybersecurity strategy", "other"),
]
ZAYTOUNA_MODEL = [
    asset("Patient test results", "Patient test results are stored in a lab system", "data_store"),
    asset("Lab system", "stored in a lab system on a local server"),
    asset("Local server", "a lab system on a local server", "server_or_infrastructure"),
    asset("Microsoft 365 email", "staff use Microsoft 365 for email", "communication_service"),
    asset("Employee accounts", "Accounts of employees who left the company", "identity_or_account"),
    asset("Backups", "Backups are taken daily but have never been tested", "backup_media"),
    asset("Staff laptops", "We are not sure if staff laptops are encrypted", "endpoint_device"),
]


def names(assets):
    return [a.name for a in assets]


class StatedDeficiencyTests(unittest.TestCase):
    def test_gold_deficiency_counts(self):
        self.assertEqual(plan.stated_deficiencies(PETRA), [
            "Our website runs on a hosting company server and the developer still uses the same admin password "
            "since 2022."])
        self.assertEqual(plan.stated_deficiencies(ISO_CITY), [])
        self.assertEqual(len(plan.stated_deficiencies(NAJD)), 5)
        self.assertEqual(plan.stated_deficiencies(ZAYTOUNA), [
            "We do not have a written information security policy.",
            "We have never done a risk assessment.",
            "Accounts of employees who left the company are not removed.",
            "Backups are taken daily but have never been tested.",
        ])

    def test_uncertain_sentence_is_not_a_deficiency(self):
        self.assertEqual(plan.stated_deficiencies("We are not sure if staff laptops are encrypted at all."), [])


class VerifyAssetTests(unittest.TestCase):
    def test_petra_keeps_stated_assets_and_drops_the_rest(self):
        assets, dropped = plan.verify_assets(PETRA_MODEL, PETRA)
        self.assertEqual(names(assets), ["Website", "Card machines", "Hosting server", "Admin account",
                                         "Customer orders database"])
        reasons = {d["name"]: d["reason"] for d in dropped}
        self.assertEqual(reasons["Card numbers"], "existence_uncertain")
        self.assertEqual(reasons["PCI DSS compliance"], "not_an_asset")
        self.assertEqual(reasons["Firewall"], "quote_not_in_objective")
        self.assertEqual(reasons["Developer"], "not_an_asset")
        self.assertEqual(reasons["Website"], "duplicate_asset")
        # Every kept asset carries the whole sentence of the objective it came from.
        for a in assets:
            self.assertIn(a.quote.casefold(), a.sentence.casefold())
            self.assertIn(a.sentence, PETRA)

    def test_governance_items_are_not_assets(self):
        self.assertEqual(names(plan.verify_assets(ISO_CITY_MODEL, ISO_CITY)[0]),
                         ["On-premise servers", "Student and parent records", "Confidential manufacturing data"])
        self.assertEqual(names(plan.verify_assets(NAJD_MODEL, NAJD)[0]),
                         ["External hard drive backups", "Server room", "Shared VPN account"])

    def test_zaytouna_limit_of_six_by_order_of_mention(self):
        assets, dropped = plan.verify_assets(ZAYTOUNA_MODEL, ZAYTOUNA)
        self.assertEqual(len(assets), plan.MAX_ASSETS)
        self.assertEqual(names(assets), ["Patient test results", "Lab system", "Local server",
                                         "Microsoft 365 email", "Employee accounts", "Backups"])
        self.assertIn({"reason": "over_asset_limit", "name": "Staff laptops"}, dropped)

    def test_name_must_be_in_its_quote(self):
        assets, dropped = plan.verify_assets([asset("CRM system", "We keep customer orders in a database")], PETRA)
        self.assertEqual(assets, [])
        self.assertEqual(dropped, [{"reason": "name_not_in_quote", "name": "CRM system"}])

    def test_bad_answers_do_not_crash(self):
        self.assertEqual(plan.verify_assets(None, PETRA), ([], [{"reason": "no_asset_list", "name": ""}]))
        assets, dropped = plan.verify_assets(["text", {"name": "", "quote": "x"}], PETRA)
        self.assertEqual(assets, [])
        self.assertEqual([d["reason"] for d in dropped], ["not_an_object", "no_name"])

    def test_keys_written_differently_are_read(self):
        assets, _ = plan.verify_assets([{"Name": "Website", "asset type": "application",
                                         "Quote": "Customers pay by card on our website"}], PETRA)
        self.assertEqual(names(assets), ["Website"])
        # Seen on qwen3:4b-instruct: "asset's_type".
        assets, _ = plan.verify_assets([{"name": "database", "asset's_type": "data_store",
                                         "quote": "We keep customer orders in a database"}], PETRA)
        self.assertEqual([a.asset_type for a in assets], ["data_store"])


class ExistenceDoubtTests(unittest.TestCase):
    def test_doubt_about_a_property_keeps_the_asset(self):
        self.assertFalse(plan.existence_doubted("We are not sure if staff laptops are encrypted.", "Staff laptops"))

    def test_doubt_about_existence_drops_the_asset(self):
        self.assertTrue(plan.existence_doubted("We are not sure if we have a firewall.", "Firewall"))
        self.assertTrue(plan.existence_doubted(
            "We keep customer orders in a database but not sure if card numbers are saved there.", "Card numbers"))

    def test_asset_named_before_the_doubt_is_kept(self):
        self.assertFalse(plan.existence_doubted(
            "We keep customer orders in a database but not sure if card numbers are saved there.",
            "Customer orders database"))

    def test_no_doubt_at_all(self):
        self.assertFalse(plan.existence_doubted("Backups are taken daily.", "Backups"))


class PlanCountTests(unittest.TestCase):
    def plan_for(self, model, objective):
        assets, _ = plan.verify_assets(model, objective)
        return plan.plan_case(assets, plan.stated_deficiencies(objective))

    def test_counts_for_the_four_scenarios(self):
        expected = {
            # assets, chain width, findings, total
            # One chain per stated weakness (Nawras, 2026-12-02): the hosting server and the admin
            # account share one weakness sentence, so one chain (Petra), the same for Najd's backups.
            "petra": (PETRA_MODEL, PETRA, 5, 4, 1, 33),
            "iso_city": (ISO_CITY_MODEL, ISO_CITY, 3, 3, 0, 25),
            "najd": (NAJD_MODEL, NAJD, 3, 2, 5, 33),
            # Over 40: policies, control tests and residual go to 1 each first (budget (a)).
            "zaytouna": (ZAYTOUNA_MODEL, ZAYTOUNA, 6, 5, 4, 42),
        }
        for key, (model, objective, assets, width, findings, total) in expected.items():
            with self.subTest(scenario=key):
                result = self.plan_for(model, objective)
                counts = result["activity_counts"]
                self.assertEqual(counts["4"], assets)
                self.assertEqual(result["chain_width"], width)
                for activity in ("5", "6", "7", "9"):
                    self.assertEqual(counts[activity], width)
                self.assertEqual(counts["11"], findings)
                self.assertEqual(counts["12"], findings)
                self.assertEqual(result["total_drafts"], total)
                self.assertLessEqual(result["total_drafts"], plan.MAX_TOTAL_DRAFTS)

    def test_zero_findings_when_nothing_is_stated(self):
        counts = self.plan_for(ISO_CITY_MODEL, ISO_CITY)["activity_counts"]
        self.assertEqual((counts["11"], counts["12"]), (0, 0))
        self.assertEqual((counts["8"], counts["10"], counts["14"], counts["16"]), (1, 1, 1, 1))

    def test_no_assets_means_no_chain(self):
        result = plan.plan_case([], [])
        self.assertEqual(result["activity_counts"]["4"], 0)
        self.assertEqual(result["activity_counts"]["5"], 0)
        self.assertEqual(result["total_drafts"], 4)  # policy, requirement review, human review, report

    def test_slots_match_counts_and_parents_exist(self):
        for model, objective in ((PETRA_MODEL, PETRA), (ISO_CITY_MODEL, ISO_CITY), (NAJD_MODEL, NAJD),
                                 (ZAYTOUNA_MODEL, ZAYTOUNA)):
            result = self.plan_for(model, objective)
            refs = {s["draft_reference"] for s in result["slots"]}
            self.assertEqual(len(refs), len(result["slots"]))
            self.assertEqual(len(result["slots"]), result["total_drafts"])
            for activity, count in result["activity_counts"].items():
                self.assertEqual(sum(1 for s in result["slots"] if s["activity"] == int(activity)), count)
            for s in result["slots"]:
                self.assertLessEqual(s["index"], 12)
                if s["parent_reference"]:
                    self.assertIn(s["parent_reference"], refs)

    def test_chain_follows_one_asset_from_threat_to_evidence(self):
        result = self.plan_for(NAJD_MODEL, NAJD)
        by_ref = {s["draft_reference"]: s for s in result["slots"]}
        evidence = by_ref["draft-09-01"]
        control = by_ref[evidence["parent_reference"]]
        risk = by_ref[control["parent_reference"]]
        threat = by_ref[risk["parent_reference"]]
        asset_slot = by_ref[threat["parent_reference"]]
        self.assertEqual(asset_slot["activity"], 4)
        self.assertEqual({evidence["subject"], control["subject"], risk["subject"], threat["subject"]},
                         {asset_slot["subject"]})

    def test_total_limit_keeps_every_asset_and_shortens_the_chain(self):
        result = self.plan_for(ZAYTOUNA_MODEL, ZAYTOUNA)
        self.assertEqual(result["activity_counts"]["4"], 6)
        self.assertEqual(result["chain_width"], 5)
        counts = result["activity_counts"]
        self.assertEqual((counts["8"], counts["13"], counts["15"]), (1, 1, 1))
        # Assets named in a deficiency sentence get their chain first.
        threat_subjects = [s["subject"] for s in result["slots"] if s["activity"] == 5]
        self.assertEqual(threat_subjects[:2], ["Employee accounts", "Backups"])

    def test_findings_and_remediation_quote_the_deficiency(self):
        result = self.plan_for(ZAYTOUNA_MODEL, ZAYTOUNA)
        findings = [s for s in result["slots"] if s["activity"] == 11]
        remediation = [s for s in result["slots"] if s["activity"] == 12]
        self.assertEqual([s["quote"] for s in findings], plan.stated_deficiencies(ZAYTOUNA))
        self.assertEqual([s["parent_reference"] for s in remediation], [s["draft_reference"] for s in findings])


MASAR = (
    "Masar Logistics is a freight forwarding company in Amman with 220 employees, a warehouse in Zarqa and 40 trucks. "
    "Our ERP (Odoo) runs on AWS and holds customer, shipment and invoice data. Customers track shipments through our "
    "web portal, which has never had a penetration test. The warehouse uses handheld scanners connected to the "
    "warehouse Wi-Fi, and the Wi-Fi password has not been changed since 2021. Trucks have GPS trackers managed through "
    "a fleet app; accounts of drivers who left the company are still active in the app. The finance team of 5 people "
    "shares one mailbox and one password. Backups of the file server at the Amman office are copied every night to a "
    "NAS in the same office. MFA is enabled on our AWS root account. We have an IT policy from 2019 that has never "
    "been reviewed."
)
MASAR_MODEL = [
    asset("ERP (Odoo)", "Our ERP (Odoo) runs on AWS"),
    asset("Web portal", "Customers track shipments through our web portal"),
    asset("Warehouse Wi-Fi", "connected to the warehouse Wi-Fi", "network_or_remote_access"),
    asset("Wi-Fi password", "the Wi-Fi password has not been changed since 2021", "identity_or_account"),
    asset("Fleet app", "GPS trackers managed through a fleet app"),
    asset("Finance mailbox", "shares one mailbox and one password", "communication_service"),
    asset("NAS", "copied every night to a NAS in the same office", "backup_media"),
]


class MasarPlanTests(unittest.TestCase):
    # Masar drafts (2026-11-29): "Wi-Fi password" took a chain, the fleet app got none.
    def setUp(self):
        self.assets, self.dropped = plan.verify_assets(MASAR_MODEL, MASAR)
        self.result = plan.plan_case(self.assets, plan.stated_deficiencies(MASAR))

    def test_a_password_is_part_of_its_asset(self):
        self.assertNotIn("Wi-Fi password", names(self.assets))
        self.assertIn({"reason": "part_of_asset", "name": "Wi-Fi password"}, self.dropped)
        self.assertIn("Warehouse Wi-Fi", names(self.assets))

    def test_assets_that_own_a_weakness_get_the_chain(self):
        chain = [s["subject"] for s in self.result["slots"] if s["activity"] == 5]
        # Every asset that owns a stated weakness gets a chain (user, 2026-11-30).
        self.assertEqual(chain, ["Web portal", "Warehouse Wi-Fi", "Fleet app", "Finance mailbox", "NAS"])
        self.assertLessEqual(self.result["total_drafts"], plan.MAX_TOTAL_DRAFTS)

    def test_owners_keep_their_chain_even_over_the_limit(self):
        original = plan.MAX_TOTAL_DRAFTS
        plan.MAX_TOTAL_DRAFTS = 30
        try:
            result = plan.plan_case(self.assets, plan.stated_deficiencies(MASAR))
        finally:
            plan.MAX_TOTAL_DRAFTS = original
        self.assertEqual(result["chain_width"], 5)

    def test_petra_admin_password_stays_an_asset(self):
        self.assertIn("Admin account", names(plan.verify_assets(PETRA_MODEL, PETRA)[0]))


class AssignRequirementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import yaml
        from pathlib import Path
        from ai_onboarding.pre_assessment_topics import build_candidates
        lib = Path(__file__).resolve().parents[2] / "library" / "libraries"
        load = lambda f: build_candidates(yaml.safe_load((lib / f).read_text(encoding="utf-8"))
                                          ["objects"]["framework"]["requirement_nodes"])
        cls.iso, cls.ecc = load("iso27001-2022.yaml"), load("ecc-1.yaml")

    def test_masar_weaknesses_get_their_own_requirement(self):
        expected = {
            "Customers track shipments through our web portal, which has never had a penetration test.": "A.8.8",
            ("The warehouse uses handheld scanners connected to the warehouse Wi-Fi, and the Wi-Fi password has "
             "not been changed since 2021."): "A.5.17",
            ("Trucks have GPS trackers managed through a fleet app; accounts of drivers who left the company are "
             "still active in the app."): "A.5.18",
            "The finance team of 5 people shares one mailbox and one password.": "A.5.16",
            "We have an IT policy from 2019 that has never been reviewed.": "A.5.1",
        }
        for sentence, ref in expected.items():
            with self.subTest(sentence=sentence[:40]):
                self.assertEqual(plan._requirement_for(sentence, self.iso, set()), ref)

    def test_a_weakness_without_topic_words_is_searched_as_governance(self):
        sentence = ("Our IT manager is also responsible for cybersecurity because we have no separate "
                    "cybersecurity team.")
        self.assertEqual(plan._requirement_for(sentence, self.ecc, set()), "1-2-1")

    def test_reviews_do_not_repeat_and_findings_share_their_review(self):
        assets, _ = plan.verify_assets(ZAYTOUNA_MODEL, ZAYTOUNA)
        result = plan.plan_case(assets, plan.stated_deficiencies(ZAYTOUNA))
        plan.assign_requirements(result["slots"], self.iso)
        reviews = [s for s in result["slots"] if s["activity"] == 10]
        refs = [s["requirement_reference"] for s in reviews]
        self.assertEqual(len(refs), len(set(refs)))
        by_quote = {s["quote"]: s["requirement_reference"] for s in reviews}
        for finding in (s for s in result["slots"] if s["activity"] == 11):
            if finding["quote"] in by_quote:
                self.assertEqual(finding["requirement_reference"], by_quote[finding["quote"]])


if __name__ == "__main__":
    unittest.main()


class OwnerAndLimitTests(unittest.TestCase):
    """Masar batch run (2026-11-29): the scanners took the Wi-Fi's chain, and the mailbox and
    the NAS were cut by the 6-asset limit."""
    MODEL = [
        asset("ERP (Odoo)", "Our ERP (Odoo) runs on AWS"),
        asset("Web portal", "Customers track shipments through our web portal"),
        asset("Handheld scanners", "The warehouse uses handheld scanners", "endpoint_device"),
        asset("Warehouse Wi-Fi", "connected to the warehouse Wi-Fi", "network_or_remote_access"),
        asset("Fleet app", "GPS trackers managed through a fleet app"),
        asset("Driver accounts", "accounts of drivers who left the company are still active", "identity_or_account"),
        asset("Finance mailbox", "shares one mailbox and one password", "communication_service"),
        asset("NAS", "copied every night to a NAS in the same office", "backup_media"),
    ]

    def test_the_weakness_belongs_to_the_closest_asset(self):
        wifi = ("The warehouse uses handheld scanners connected to the warehouse Wi-Fi, and the Wi-Fi password has "
                "not been changed since 2021.")
        self.assertEqual(plan._owner(["Handheld scanners", "Warehouse Wi-Fi"], wifi), "Warehouse Wi-Fi")
        drivers = ("Trucks have GPS trackers managed through a fleet app; accounts of drivers who left the company "
                   "are still active in the app.")
        self.assertEqual(plan._owner(["Fleet app", "GPS trackers"], drivers), "Fleet app")

    def test_assets_with_a_weakness_are_kept_first(self):
        assets, dropped = plan.verify_assets(self.MODEL, MASAR)
        kept = names(assets)
        for owner in ("Web portal", "Warehouse Wi-Fi", "Finance mailbox", "NAS"):
            self.assertIn(owner, kept)
        self.assertEqual(len(kept), plan.MAX_ASSETS)
        self.assertEqual([a.index for a in assets], list(range(1, len(assets) + 1)))
        self.assertTrue(all(d["reason"] == "over_asset_limit" for d in dropped))


class WholeWordTests(unittest.TestCase):
    """Masar batch run (2026-11-30): "accountant" matched "accounts" by its first five letters,
    so the driver accounts owned the training sentence."""

    def test_whole_words_and_plurals_only(self):
        self.assertFalse(plan.name_in_text("Driver accounts", "an accountant's laptop was infected"))
        self.assertTrue(plan.name_in_text("Employee accounts", "Accounts of employees who left the company"))
        self.assertTrue(plan.name_in_text("Daily backups", "Backups are taken daily"))
        self.assertTrue(plan.name_in_text("Warehouse Wi-Fi", "connected to the warehouse Wi-Fi"))
        self.assertTrue(plan.name_in_text("Card machines", "3 shops with card machines"))


class NamelessCredentialTests(unittest.TestCase):
    """Masar batch run (2026-11-30): "one password" was counted as an asset and took the Wi-Fi's
    weakness, so the Wi-Fi itself was cut."""

    def test_a_nameless_password_belongs_to_the_asset_of_its_sentence(self):
        model = [asset("Shared mailbox", "shares one mailbox and one password", "communication_service"),
                 asset("One password", "shares one mailbox and one password", "identity_or_account"),
                 asset("Warehouse Wi-Fi", "connected to the warehouse Wi-Fi", "network_or_remote_access")]
        assets, dropped = plan.verify_assets(model, MASAR)
        self.assertEqual(names(assets), ["Warehouse Wi-Fi", "Shared mailbox"])
        self.assertIn({"reason": "part_of_asset", "name": "One password"}, dropped)

    def test_admin_password_keeps_its_own_name(self):
        self.assertIn("Admin account", names(plan.verify_assets(PETRA_MODEL, PETRA)[0]))
        self.assertFalse(plan._credential_of("Admin password", ["Website", "Hosting company server"],
                                             "Our website runs on a hosting company server and the developer still "
                                             "uses the same admin password since 2022."))

