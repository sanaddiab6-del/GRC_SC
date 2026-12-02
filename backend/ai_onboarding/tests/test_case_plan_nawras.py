"""Nawras Pay case drafts (2026-12-02): shared-account fixes, invented implementation and names,
"violates", cut fields, internal ids, one chain per stated weakness. No model call, no database."""
import unittest

from ai_onboarding import case_plan_gates as gates
from ai_onboarding import case_plan_service as plan
from ai_onboarding import quality_sico_drafts_v5 as v5

OBJECTIVE = (
    "Nawras Pay is a payment company in Amman. Our platform runs on AWS. The three backend developers share one "
    "administrator account on the production database. MFA is enabled on the AWS console for all administrators. "
    "Daily database backups are taken, but they have never been tested for restoration."
)
SHARED = "The three backend developers share one administrator account on the production database."


def failure(code, content, *, own_types=("shared",), quote=SHARED, attrs=()):
    texts = ["Applied control: Production database — accounts", content, *attrs]
    return gates.planned_draft_failure(code=code, title=texts[0], content=content, texts=texts, planned_quote=quote,
                                       own_weaknesses=[SHARED], objective=OBJECTIVE, own_types=own_types)


class SharedAccountTests(unittest.TestCase):
    def test_keeping_the_shared_account_for_fewer_people_is_rejected(self):
        for text in ("Restrict the shared account to one developer and log its use.",
                     "The test passes if only one admin account exists on the database.",
                     "A single designated developer holds the shared administrator password.",
                     "Keep the shared admin account but rotate its password monthly."):
            with self.subTest(text=text):
                self.assertTrue(gates.keeps_shared_account([text]))
                self.assertEqual(failure("applied_controls", text), "shared_account_kept")
                self.assertEqual(failure("control_effectiveness", text), "shared_account_kept")

    def test_individual_named_accounts_pass(self):
        text = ("Replace the shared administrator account with one individual named account per developer, "
                "then disable the shared account.")
        self.assertEqual(gates.keeps_shared_account([text]), [])
        self.assertIsNone(failure("applied_controls", text))

    def test_only_for_a_shared_weakness(self):
        text = "Restrict the shared account to one developer."
        self.assertNotEqual(gates.planned_draft_failure(
            code="applied_controls", title="Applied control: Backups", content=text, texts=[text],
            planned_quote="", own_weaknesses=[], objective=OBJECTIVE, own_types=("not_maintained",)),
            "shared_account_kept")

    def test_is_repairable(self):
        self.assertIn("shared_account_kept", gates.REPAIRABLE_FAILURES)
        bad = gates.offending_sentences(["Use named accounts per person. Restrict the shared account to one developer."],
                                        code="applied_controls", planned_quote=SHARED, own_weaknesses=[SHARED],
                                        objective=OBJECTIVE, own_types=("shared",))
        self.assertIn(("Restrict the shared account to one developer.", "shared_account_kept"), bad)


class InventedImplementationTests(unittest.TestCase):
    def test_implementation_stated_as_fact(self):
        for text in ("Backups are implemented via AWS RDS snapshots.", "A control is implemented for this risk.",
                     "Role-based access is already in place."):
            with self.subTest(text=text):
                self.assertEqual(gates.invented_implementations([text], OBJECTIVE), [text])

    def test_proposals_conditions_and_the_objective_itself_pass(self):
        for text in ("Backups should be implemented with restore tests.", "Once MFA is enabled, review the logs.",
                     "MFA is enabled on the AWS console for all administrators.",
                     "Implement individual accounts and confirm them with the owner."):
            with self.subTest(text=text):
                self.assertEqual(gates.invented_implementations([text], OBJECTIVE), [])

    def test_only_for_controls_and_control_tests(self):
        text = "A control is implemented for this risk."
        self.assertEqual(failure("applied_controls", text, own_types=()), "invented_implementation")
        self.assertNotEqual(failure("threats", text, own_types=()), "invented_implementation")


class InventedNameTests(unittest.TestCase):
    def test_products_and_roles_not_in_the_objective(self):
        self.assertEqual(gates.invented_names(["Backups run on AWS RDS."], OBJECTIVE), ["Backups run on AWS RDS."])
        self.assertEqual(gates.invented_names(["The CISO approves the change."], OBJECTIVE),
                         ["The CISO approves the change."])
        self.assertEqual(gates.invented_names(["Enable MFA on the AWS console."], OBJECTIVE), [])

    def test_every_planned_activity(self):
        self.assertEqual(failure("assets", "The database is hosted on Azure.", own_types=()), "invented_name")


class FindingWordingTests(unittest.TestCase):
    def test_violates_is_rejected_in_findings_only(self):
        text = "The shared administrator account violates A.5.16 identity management."
        self.assertEqual(gates.definitive_violations([text]), [text])
        self.assertEqual(failure("audit_findings", text, own_types=()), "definitive_violation")
        self.assertEqual(gates.definitive_violations(["The shared account may not meet A.5.16."]), [])

    def test_a_repair_must_not_leave_text_pointing_back(self):
        self.assertTrue(gates.starts_with_reference("This gap means more than one person uses the account."))
        self.assertTrue(gates.starts_with_reference("It may not meet A.5.16."))
        self.assertFalse(gates.starts_with_reference("The shared account may not meet A.5.16."))


class FieldCutTests(unittest.TestCase):
    def test_a_field_at_its_limit_is_cut_at_a_sentence_end(self):
        text = "First complete sentence here. Second sentence is cut mid-wo"
        self.assertEqual(v5.drop_unfinished_sentence(text, len(text)), "First complete sentence here.")

    def test_a_field_that_cannot_be_cut_is_rejected_not_shown_mid_word(self):
        text = "One long sentence without any end that was cut mid-wo"
        with self.assertRaisesRegex(ValueError, "field_cut_mid_sentence"):
            v5.drop_unfinished_sentence(text, len(text))
        text = "Short. Then a much longer sentence that the model was writing when it was cut mid-wo"
        with self.assertRaisesRegex(ValueError, "field_cut_mid_sentence"):
            v5.drop_unfinished_sentence(text, len(text), min_length=40)

    def test_a_complete_field_at_its_limit_is_kept(self):
        text = "First sentence. Second sentence ends here."
        self.assertEqual(v5.drop_unfinished_sentence(text, len(text)), text)

    def test_code_written_text_is_never_cut_mid_word(self):
        self.assertEqual(v5.cut_at_sentence("One sentence. Two sentences here.", 20), "One sentence.")
        out = v5.cut_at_sentence("A very long requirement label without any sentence end at all", 30)
        self.assertTrue(out.endswith("…"))
        self.assertLessEqual(len(out), 30)
        self.assertNotIn("labe…", out)


class InternalIdTests(unittest.TestCase):
    UUID = "e2f34432-1c8a-4c55-9b7e-0a1b2c3d4e5f"

    def draft(self, text):
        return {"title": "Policy: Access", "content": text, "evidence_request": "x", "verification_question": "y",
                "attributes": [{"field": "policy_scope", "proposed_value": f"requirement {self.UUID}"}]}

    def test_known_id_becomes_its_reference(self):
        out = v5.without_internal_ids(self.draft(f"Meets requirement {self.UUID}."), {self.UUID: "A.5.1"})
        self.assertEqual(out["content"], "Meets requirement A.5.1.")
        self.assertEqual(out["attributes"][0]["proposed_value"], "requirement A.5.1")

    def test_unknown_id_rejects_the_draft(self):
        self.assertIsNone(v5.without_internal_ids(self.draft("No id here."), {}))

    def test_hint_exists_for_every_new_code(self):
        for code in ("shared_account_kept", "invented_implementation", "invented_name", "definitive_violation",
                     "field_cut_mid_sentence", "repair_left_dangling_text", "internal_id_in_text"):
            self.assertIn(code, v5.REJECTION_HINTS)


class OneChainPerWeaknessTests(unittest.TestCase):
    def test_two_assets_of_one_weakness_get_one_chain(self):
        objective = ("The three backend developers share one administrator account on the production database. "
                     "Daily database backups are taken, but they have never been tested for restoration. "
                     "Our website runs on AWS.")
        sentences = plan.objective_sentences(objective)

        def asset(i, name, s):
            return plan.VerifiedAsset(index=i, name=name, asset_type="other", quote=name, sentence=sentences[s],
                                      position=objective.find(name))

        assets = [asset(1, "administrator account", 0), asset(2, "production database", 0),
                  asset(3, "database backups", 1), asset(4, "website", 2)]
        out = plan.plan_case(assets, plan.stated_deficiencies(objective))
        threats = [s for s in out["slots"] if s["activity"] == 5]
        quotes = [t["quote"] for t in threats]
        self.assertEqual(quotes.count(sentences[0]), 1)
        self.assertIn(sentences[1], quotes)
        self.assertEqual(out["chain_width"], 3)
        self.assertEqual(sum(1 for s in out["slots"] if s["activity"] == 4), 4)  # every asset still listed


if __name__ == "__main__":
    unittest.main()
