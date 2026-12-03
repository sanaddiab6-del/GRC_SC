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
