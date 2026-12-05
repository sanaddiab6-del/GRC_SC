# Step 1 "Understand the organization": live results (2026-12-05)

Qwen qwen3:4b-instruct on Nawras Pay (DUMMY), framework ISO/IEC 27001:2022, compliance gap assessment, purpose
"Prepare for the ISO 27001 certification audit next year." Drafts only; the main DB was unchanged (all counts compared).

| Scope | Context | Drafts | Run time |
|---|---|---|---|
| IT | 10,714 characters; 10 files, 8 assets; 648 citable sources | 11/11 made | 4.1 min |
| Whole organization | 17,103 characters; 13 files, 20 assets; 941 citable sources | 17/23 made (6 asset reviews failed: invalid or unfinished JSON 5, provider unreachable 1) | 8.6 min |

## Drafts

- **Objective:** made for both scopes. It names the organization, scope, framework and type; no facts about the current state.
- **Profile:**
  - IT: 2 cited statements kept, e.g. "depends on Amazon Web Services (DUMMY record) for cloud hosting … [S1]". 2 were removed (`unknown_source`).
  - Whole organization: **0 kept**. All 4 were removed (`no_citation`): the model wrote no citation key.
- **Scope:**
  - Departments, assets, suppliers, teams and files are listed by code.
  - Information types: 0 kept in both runs (uncited).
  - Missing information: IT 7 (2 from the records, 5 from the model); whole organization 13 (5 from the records, 8 from the model).
- **Asset reviews:** C/I/A on the native scale "1-4", each with a cited rationale. For example, Payment gateway servers is C 4 / I 3 / A 4, citing [F2 sheet Assets row 2] of asset_inventory.xlsx. A level without a supported rationale became "not rated" (IT 3 of 24 levels).

## Answer key: the 5 assets without owner

- The whole-organization scope lists all 5 as "Owner not recorded" (written by code): Backup server, Call recording archive, Card transaction data, Recruitment portal, VPN gateway.
- The asset reviews mark them "Owner missing", except Card transaction data, whose review failed.
- The IT scope flags its 2: Backup server and VPN gateway.

## Gate rejections

| Scope | no_citation | invented_name | invented_number | unknown_source |
|---|---|---|---|---|
| IT | 8 | 6 | 0 | 2 |
| Whole organization | 15 | 5 | 4 | 2 |

No verdict sentence and no purpose-as-evidence sentence reached the gates.

## Known limits / next fixes (not done)

- **Citations:** the model often omits the citation key. Move the citation into a separate required field (`cite: [keys]`) instead of inline brackets.
- **Asset reviews:** 6 failed with invalid or unfinished JSON. Raise their output limit, and retry once on a technical failure.
- **Name check:** it is strict (capitalised words not in the cited sources or inputs). It removed some correct sentences that used ordinary capitalised words.

## After the quality fixes (commits 5e82239 and the live-run-2 fix): live run 3, same inputs

| Scope | Profile (cited, accepted) | Scope: information types | Asset reviews | Gate rejections | Run time |
|---|---|---|---|---|---|
| IT | 7 | 2 (card and payment data, backup data) | 8/8 (7 rated, 1 "needs review": schema mismatch twice) | invented_name 6, unknown_source 3, invented_number 2 | 3.8 min |
| Whole organization | 27, merged from 4 department profiles (CS 7, Finance 7, HR 6, IT 7) | 4 (card and payment, customer, employee and HR, backup) | 20/20 (17 rated, 3 "needs review") | in the drafts: unknown_source 4, invented_name 3, invented_number 1; in the department profiles: unknown_source 3, invented_name 1, invented_number 1 | 7.8 min |

- **Objective:** made for both scopes. It states the purpose; the purpose check now applies to facts only.
- **Accepted statements:** 0 invented names, 0 invented numbers and 0 verdicts. Every rejected one was removed by the gates.
- **The 5 assets without owner:** flagged by code in the whole-organization scope (all 5), and "Owner missing" in their asset reviews.
- **Main DB:** unchanged.

Remaining limit: 4 asset reviews in total failed twice with `local_ai_provider_schema_mismatch` and are marked "needs review".
