# Risk engine progress (plan M06, steps 12, 17, 18)

Branch `feature/sico-grc-45`, not pushed. Flags stay off. Tests run on the disposable PostgreSQL test database only.

## Decisions

| Date | Decision |
|---|---|
| 2026-12-03 | Methodology: **5x5 ISO-27005** (`urn:intuitem:risk:matrix:5x5-iso27005`). It is stored on the platform but not loaded; the code reads the loaded RiskMatrix if present, else the library file. |
| 2026-12-03 | "accept" is a proposal only. The treatment stays `open` and no RiskAcceptance is created (APPROVED). |

## WP 1: Risk engine (commit 21f0ba0)

- **Gates:** `risk_rating.py` checks five things:
  - the label must be the matrix's own label;
  - the quote must be an exact run of at least 4 words from the objective;
  - the reason must not state an incident, loss, history, year or figure the objective does not state;
  - the target must be ≤ inherent;
  - for accept, the target must equal the inherent rating.

  A failed gate gives `not_rated` and the draft is still kept.
- **Writer:** the risk_scenarios writer takes an optional `proposed_rating`:
  - inherent and residual (= proposed target) are scored by `risk_scoring`;
  - current is never set;
  - mitigate, transfer and avoid set the treatment only on the approved commit.
- **Adapter:** gates the rating again on the engagement objective and on the assessment's own matrix.
- **Live Nawras run:** 3/3 A6 drafts were rated, but all three were "3 - likely / 3 - serious", every target equalled the inherent rating, and the impact quote was the weakness sentence.

## WP 2: Rating quality (A6)

### Step 1: Rubric and the affected asset in the A6 context

- **Rubric:** `risk_rating.LIKELIHOOD_RUBRIC` / `IMPACT_RUBRIC` give a GRC meaning for each label of the 5x5 matrix. The prompt sends this meaning for each label in `risk_rating_scale`.
  - Likelihood follows the exposure the objective states: shared credentials, no review, active accounts of leavers, or third-party remote access with no agreement push it higher.
  - Impact follows the affected data or asset: customer financial or personal data is higher; internal operational data is lower.
- **Affected asset:** the A4 asset draft named by the planned subject is sent as `affected_asset_profile`: its name, information classification and business purpose.
- **Context fields:** the case page sends only those two attributes for asset drafts (`PreviousDraft.proposed_attributes`; every other field is dropped).
  - The frontend change needs an image rebuild before it is live (not done).

### Step 2: Code gates (a failed field becomes `not_rated`; the draft is not rejected)

A rating now has two separate fields, likelihood and impact. Each field is kept or set to `not_rated` on its own, so the reviewer sees which one failed. The inherent rating (and the native save) needs both fields.

| Gate | Drop code |
|---|---|
| The likelihood quote's sentence only supposes a fact ("we think", "may", "might", "not sure", "probably", "could") | `likelihood_quote_uncertain` |
| The impact quote names neither the affected asset nor its data. Anchor words come from the A4 draft's name, classification and business purpose; generic words like "confidential" and "store" are ignored | `impact_quote_names_no_asset_or_data` |
| The impact quote is the likelihood sentence, and that sentence names no data from the asset's classification or purpose | `impact_quote_is_the_likelihood_sentence` |
| The affected asset is not known (no A4 draft for the planned subject) | `affected_asset_unknown` |
| For mitigate/transfer/avoid, the target is not lower than inherent on likelihood or impact | `target_not_lower_than_inherent` |

- **Accept:** the code sets the target to the inherent rating and ignores the model's target (`set_by_code: accept_keeps_inherent`).
- **Adapter:** gates the rating again with the A4 asset draft of the chain.
- **Writer (defence in depth):**
  - refuses a mitigate/transfer/avoid target equal to inherent (`proposed_target_not_lower`);
  - refuses an accept target that differs from inherent (`proposed_accept_changes_rating`).
- **Prompt:** the rules now state these gates.

### Step 3: Differentiation note

- **When:** every rated risk of a case has the same inherent cell. "Rated" means both likelihood and impact were kept; the note needs at least 2 rated risks.
- **What:** the reviewer gets a visible note: "Reviewer note: all N rated risks of this case have the same inherent rating (…). Check that each rating follows its own stated exposure and affected data before approving. The proposed values were not changed."
- **Where:** `risk_rating.differentiation_note`, returned as `reviewer_notes` by the case adapter's `prepare_stage` for the risk_scenarios dry-run.
  - The note is not part of the payload, the digest or the saved description.
  - Nothing is rejected or changed.
- **Limit:** the case page does not display ratings or this note yet (UI out of scope).

### Tests (PostgreSQL test DB)

- `test_risk_rating.py`: 24 tests.
- With the 52 earlier tests: 76 passed.
- All `ai_onboarding` tests: 509 passed. The one failure is a pre-existing guard that requires the database name `sico_integration_test`.

### Verification (2026-12-03)

- **Gold replay of the A6 gate:** 28/28 (17 WP 1 cases rewritten as per-field expectations, plus 11 rating-quality cases). Replaying the gate on the live run's raw ratings gives identical results (2/2).
- **Live Qwen, one Nawras case-plan run (drafts only):**
  - 15.5 minutes; 32 of 44 drafts accepted.
  - The main DB is unchanged (counts and the latest assessment `updated_at` were checked before and after).
  - **A6 drafts:** two were made (06-01 production database, 06-03 application logs). Three were not made because their A5 parent failed `unstated_weakness_as_fact` on every attempt; this is unrelated to rating.

| Draft | Likelihood (quote) | Impact proposed (quote) | Kept | Treatment | Target proposed |
|---|---|---|---|---|---|
| 06-01 | 4 - very likely ("The three backend developers share one administrator account on the production database.") | 4 - critical ("store and manage transactional payment records for online merchants") | likelihood, treatment | mitigate | 3 - likely / 3 - serious (lower) |
| 06-03 | 4 - very likely ("Application logs are collected, but nobody reviews them.") | 3 - serious ("Application logs contain sensitive transaction data.") | likelihood, treatment | mitigate | 3 - likely / 2 - significant (lower) |

- **What changed from WP 1:**
  - Likelihood follows the rubric: 4 - very likely for a shared account and for unreviewed logs, where WP 1 gave 3.
  - The proposed impacts follow the asset's data.
  - The proposed targets are now lower than inherent.
- **Outcome:** both impacts became `not_rated` (`quote_not_in_objective`). The model quoted the asset profile (its business purpose and classification), not the objective. As a result, inherent and target are `not_rated` for both drafts, and no differentiation note was raised (no rated risks).
- **Next fix (awaiting approval):** tell the model that the impact quote must come from `case_objective_for_rating_quotes` and never from `affected_asset_profile`. The profile only says which data words the quote must name.
