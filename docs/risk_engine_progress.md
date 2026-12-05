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

### Fix: the impact quote comes only from the objective (commit 7e85557)

- **Prompt:** `impact_objective_quote` is copied only from `case_objective_for_rating_quotes`. `affected_asset_profile` only says which data words the quote must name. If no objective sentence names the affected data, `not_rated` is correct.
- **`impact_preferred_objective_sentence`:** the asset's own verbatim objective sentence. It is the case plan's quote for the A4 draft, sent by the page as `planned_quote`. The fallback is the A6 slot's quote: the case plan gives the whole chain the same sentence. The sentence is sent only if it is in the objective. Prompt: "quote this sentence for impact if it names the affected data".
- **Unchanged:** the A5 `unstated_weakness_as_fact` gate (out of scope; chain cuts are a separate WP).
- **Tests:** ai_onboarding 510 passed. The only failure is the pre-existing database-name guard.

**Live Qwen, one Nawras run (drafts only):**
- 21.8 minutes; 40 of 44 drafts accepted. The main DB is unchanged.
- Gold replay: 28/28. Replaying the gate on the live raw ratings gives identical results (4/4).
- A6 drafts: four were made. 06-05 was not made because its A5 parent failed (A5 gate untouched).

| Draft | Likelihood (quote) | Impact proposed (quote) | Result | Treatment | Target |
|---|---|---|---|---|---|
| 06-01 Production database | 4 - very likely (shared admin account sentence) | 4 - critical (the same sentence) | impact `not_rated`: `impact_quote_is_the_likelihood_sentence` | mitigate | `not_rated` (proposed 3 / 3) |
| 06-02 Internal systems | 4 - very likely ("Accounts of employees who left the company are still active in our internal systems.") | 3 - serious (the same sentence) | impact `not_rated`: `impact_quote_is_the_likelihood_sentence` | mitigate | `not_rated` (proposed 3 / 2) |
| 06-03 Application logs | 4 - very likely ("Application logs are collected, but nobody reviews them.") | 3 - serious (the same sentence) | impact `not_rated`: `impact_quote_is_the_likelihood_sentence` | mitigate | `not_rated` (proposed 3 / 2) |
| 06-04 Customer records | 4 - very likely (call-center sentence) | 4 - critical (call-center sentence: it names "customer records") | **rated**: inherent 4 - high | mitigate | 3 - likely / 3 - serious = 3 - medium |

- **Reading:**
  - The model now always quotes the asset sentence for impact.
  - When that sentence names no data (06-01, 06-02, 06-03), the gate correctly makes impact `not_rated`. It did so even where another sentence names the data: for the production database, "processes card payments for online merchants".
  - Only one risk is rated, so there is no differentiation note.

### WP 2 closed (2026-12-03): known limits

- **Nawras result:** 1 of 4 A6 drafts was fully rated (06-04 customer records). The other three have a likelihood but their impact is `not_rated`.
- **Why:** the model picks the asset's own sentence for impact even when that sentence does not name the affected data, and the gate then correctly makes impact `not_rated`.
  - For the production database, another sentence does name the data ("processes card payments for online merchants"), but the model did not use it.
- **Future fix (not now):** the code pre-selects the objective sentence or sentences that contain the asset's data anchors and passes only those as the allowed impact quotes (an enum or a short list), so the model cannot quote a sentence without data.
- **Not changed (separate WP):** the A5 `unstated_weakness_as_fact` gate still cuts some chains (06-05 was not made in the last run).

## WP 3: "Review & save to SICO" in the case page (2026-12-03)

After a case finishes, the user reviews the accepted drafts and saves them as native records, one stage at a time. Every save goes through the existing adapter and the engagement path: prepare (dry-run) → approval of the exact digest by this user → commit. There is no new writer, and the commit flags are only read.

- **Backend glue:** `ai_onboarding/case_draft_save_views.py`.
  - `POST ai/workforce/case-drafts/save/scope/` (read-only) lists the readable domains with their risk assessments and audits. Each risk assessment shows its matrix and whether it rates proposals (5x5 ISO-27005). The domain whose name matches the organization is the default.
  - `POST ai/workforce/case-drafts/save/review/` has three actions:
    - `plan`: for each stage (assets, controls, risks, evidence & findings, remediation), the drafts that will be saved and the skipped ones with a reason (rejected by a gate, parent not saved, out of scope, no risk assessment). Risks carry their rating view. No write.
    - `preview`: creates or reuses the case's engagement (same user, domain, assessments and objective) and runs the dry-run of the next unsaved stage. Returns its digest, warnings, blocking errors and reviewer notes.
    - `save`: refused with 403 if the flags are off. Otherwise it records the approval of the previewed digest (409 if it differs) and commits through the adapter.
  - A draft changed after the preview is refused by the coordinator (409). Another user gets 404.
- **Case page** (`sico-ai-next`): one panel after generation, in the style of the pre-assessment result card.
  - Scope selectors: domain, risk assessment, optional audit.
  - One card per stage: what will be saved and a "Skipped (n)" list with reasons.
  - Each risk shows Likelihood, Impact, Inherent, Treatment and Target as "Proposed: …" or "Not rated". Current always shows "Not rated – needs evidence".
  - Buttons: "Preview <stage>" → a checkbox "I reviewed exactly this preview" → "Approve & save <stage>". The result shows "Open …" links to each new asset, control, risk, evidence and finding.
  - With the flag off, the panel shows a clear message, the preview works and the save button stays disabled.
- **Tests (PostgreSQL test DB):**
  - `test_case_draft_save.py`: 10 tests (plan save/skip lists without writes, no risk assessment, rating view, preview → save of every stage with links, flag off, changed after preview, explicit review required, another user, scope).
  - All ai_onboarding tests: 520 passed. The one failure is the pre-existing database-name guard.
- **svelte-check:**
  - The full project run runs out of memory (4 GB heap).
  - A run limited to the route (a temporary tsconfig, deleted afterwards): 0 errors in the two changed files. The 371 errors reported are pre-existing, in other files.
- **Not done:**
  - No image rebuild, so the panel is not live.
  - The flags stay off.
  - No live DB change.
- **Known limits:**
  - The drafts are held by the browser. Only the risk rating gate runs again at save time; the content gates do not. The human approval covers the exact content.
  - Saving needs an existing domain; the panel does not create domains or risk assessments.
  - Risks are rated only on a 5x5 ISO-27005 risk assessment, and that matrix is not loaded on the live platform.

## WP 4: Save panel fixes from the live Nawras test (2026-12-05)

### 1. Wrong "Saved" status after Resume

- **Problem:** after "Resume automatic generation", draft-04-04 was newly accepted and listed under Assets as "Saved", with no record link, but it was not saved. The panel marked a whole stage "Saved" as soon as it had one receipt.
- **Fix:**
  - A draft is "saved" only if a receipt of this case holds its native record. A threat is saved when its risk is saved.
  - A stage is "Saved" only if every draft in it is saved. Otherwise it shows "Not saved yet" with `unsaved_count` / `saved_count`.
- **Saving the new drafts:** a stage can now be saved in several rounds. Each round runs the same prepare → approve → commit path with only the drafts no earlier round saved.
  - The first round keeps the batch key `sico-case-drafts-v1`, so existing receipts stay valid.
  - A later round is named by its drafts (`sico-case-drafts-v1-<hash>`), so a retry replays and never saves twice.
- **Children follow the same rule.** A new risk makes its threat, control and evidence pending, and they are saved in later rounds of their own stages.
- **Tests:**
  - a new asset is saved in its own round with no duplicate;
  - a new risk and its children are saved in later rounds with the same totals as a single save;
  - saving a saved stage writes nothing.
- **Delete script:** the one-case script (outside the repo) now reads every round's receipts.

### 2. The page lost its results on navigation

- **Problem:** after leaving `/sico-ai-next` and coming back, the drafts came back from the tab checkpoint, but the framework source did not. It is in the checkpoint but was never restored. The save panel and the pre-assessment depend on it, so they and the record links stayed hidden until "Resume".
- **Fix:** on page load, with no model call:
  - The framework source (id and digest only) is restored. Its requirement rows load again before any new generation.
  - The rejection codes of failed slots are kept in the checkpoint and restored.
  - The save panel's scope (domain, risk assessment, audit) is kept in the checkpoint. On load, the panel asks SICO again for the scope and the plan, so it shows the saved state and the record links.

### 3. Outdated texts

- **Case page:** the header now says nothing is saved while drafts are generated, and that accepted drafts can be saved from "Review & save to SICO" after review.
  - The results header says "Saved only after your review" instead of "No records saved".
  - The progress notices and the checkpoint import say "not saved yet" instead of "unsaved".
- **Risk preview warning:** the writer's generic `advisory_rating_not_persisted` warning ("ratings are not saved") is removed from the risk preview. It is replaced by `ratings_not_saved_matrix` only when the selected risk assessment does not use 5x5 ISO-27005.
- **Saved risk descriptions:** new case risks end with "No risk acceptance or closure was performed." (new optional `closing_note` of the risk writer), not the legacy sentence "Recorded from the AI onboarding Step 8A advisory suggestion…".
  - Existing records are not edited.
  - Other callers of the writer keep the legacy sentence, which their relationship backfill relies on.
- **Tests:** the warning appears only off ISO; new risks have no Step 8A sentence; the legacy path is unchanged.

### 4. Inherent risk of the Nawras risks (live DB, read-only)

- **Stored:** RA-NAWRAS-001 (5x5 ISO-27005) has the inherent rating in the native fields:
  - R.01: inherent proba 3 / impact 2 / level 3, residual 2/2/2, current -1;
  - R.03 and R.04: inherent 3/3/3, residual 2/2/2, current -1;
  - R.02: not rated (-1);
  - every risk has treatment `mitigate`.
- **Hidden by:** the platform feature flag **"Inherent risk"** (Settings → Feature flags; `global_settings` `feature-flags`.`inherent_risk`).
  - It is not set, so it defaults to False.
  - The risk-scenario pages hide `inherent_proba`, `inherent_impact` and `inherent_level` while it is off (`crud.ts` flaggedFields).
  - Not changed.
