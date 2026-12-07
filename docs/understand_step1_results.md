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

## Asset review quality fix (2026-12-06), live run 4: Nawras Pay (DUMMY), IT

Asset classification rates the business impact if C, I or A is lost, not how well the asset is protected.
Changes (one commit each):
- **Allowed sources per asset (code):** the asset's own record, its own inventory row(s) matched on the name or
  ID in a cell, and accepted profile statements about it (P1, P2...). Any other key makes that rating not_rated.
- **Rubric:** levels 1-4 for C/I/A by business impact; control status is never a reason.
- **Gates:**
  - control-status words in a rationale make that rating not_rated (the asset's own name excepted);
  - unsupported qualifiers ("regular", "reliable", "ensuring", "properly", "secure"...) are stripped in every
    draft.
- **Name check:** candidate type names, possessives and in-scope evidence names are now accepted.
- **Failure details:** a refused output records the schema rule and path; it is still "needs review", with no
  further retries.
- **Purpose box:** shown only for "Write your own…".
- **Follow-up from the first live run:** all 16 I/A rationales began with rubric words ("Errors in", "Loss of")
  and were refused as names, so only C was rated. Rubric words now count as known words.

Results:
- Qwen qwen3:4b-instruct, purpose empty (compliance gap). Run time 5.1 min. Main DB unchanged (row counts
  compared).
- 8/8 asset reviews made, 0 "needs review".
- 21/24 levels rated. The other 3 were not_rated by the control-status gate: Backup server I ("checksum"),
  Firewall cluster I and Production wallet database I ("access controls").

| Asset | C | I | A | Cited sources |
|---|---|---|---|---|
| AWS cloud account | 3 | 3 | 3 | own inventory row |
| Active Directory | 3 | 3 | 3 | own inventory row |
| Backup server (owner missing) | 3 | not rated | 3 | P1 (its own backup profile statement), own row |
| Corporate laptops | 3 | 3 | 3 | own inventory row |
| Firewall cluster | 3 | not rated | 4 | own inventory row |
| Payment gateway servers | 4 | 4 | 4 | P1 ("critical, classified Confidential"), own row |
| Production wallet database | 4 | not rated | 3 | P1 (classified Confidential, high criticality), own row |
| VPN gateway (owner missing) | 3 | 3 | 4 | own inventory row |

- **Sources:** every cited source is about its asset. No backup log or other asset's row was cited.
- **Control status:** 0 rated rationales rest on control status.
- **Payment gateway:**
  - C 4: card/payment data, fraud;
  - I 4: payments, balances, transactions;
  - A 4: payment/transaction processing stops.

Known limits (gates check sources, names, numbers and control words, not whether the impact is plausible):
- **Overreach:** some rationales stretch the rubric. Firewall cluster and VPN gateway A 4 say "would stop payment
  processing". Production wallet database A 3 mentions "payroll or customer support", where 4 fits better.
- **Copied wording:** several rationales copy the rubric's wording.
- **Scope:** missing-information sentences that begin with an ordinary capitalised word ("Details", "Physical")
  are still refused as names. This was not part of this fix.

## Step 2 — Discover issues from the data (2026-12-06): Nawras Pay (DUMMY), Qwen qwen3:4b-instruct, ISO/IEC 27001:2022

Design: the code profiles each in-scope file and enumerates the check options it allows (exact columns and
values, no results); the model chooses option + requirement + assumption + reason + impact; the code
validates every choice and runs the check exactly (`discovery_checks.py`, 9 generic check types). Thresholds
are editable assessment assumptions with a basis; the model never writes a number. Failed check ->
"Potential finding" draft (status Identified, "may not be met"); passed -> "Evidence supports" observation.
Drafts only: live DB row counts unchanged in every run.

Final runs (commits up to 79a2e20): IT 10 files, 36 checks (21 fail / 15 pass), 444 s; Whole organization
13 files, 47 checks (30 fail / 17 pass), 696 s.

| # | Answer-key issue | IT | Whole organization (requirement, rows) |
|---|---|---|---|
| 1 | Leavers with enabled accounts | n/a (HR file not in IT scope) | Found: A.6.5, A.8.2 cross_file_match, leavers rows 4, 8, 12 (+ accounts rows 71, 119, 121) |
| 2 | db_admin shared by 3 people | Found: A.5.15 shared_usage db_user/os_user, rows 3, 8, 15, 18, 21… (38) | Found: A.8.3 / A.5.15 shared_usage, same 38 rows |
| 3 | Backups never restore-tested | Found (requirement A.8.15, should be A.8.13), rows 2-91 | Found: A.8.13 empty_column restore_test, rows 2-91 |
| 4 | Policy outdated / not approved | Found: A.5.1 / A.5.36 document_field: Last review (line 6), Approved by (8), Approval date (9) | Found: A.5.1 Last review 2021-03-14 (line 6), Next review, Approved by, Approval date (5.2) |
| 5 | Call-center supplier: no clauses / NDA | not reported (correct: supplier file not in IT scope) | Found: A.5.20 / A.5.19 / A.5.22 value_in, supplier_register row 2 |
| 6 | 5 assets without owner | Found: A.5.9 missing_field Owner, rows 7, 9, 12, 17, 20 | Found: same |
| 7 | 48 staff training not started | n/a (HR file) | Found: A.6.3 value_in Status "Not started", 48 rows |
| 8 | Logs not reviewed ~6 months | Found: A.8.15 stale_date latest (30-day assumption), row 7 | Found: same |
| 9 | 4 Critical vulnerabilities open too long | Found: A.8.8 open_too_long severity Critical, rows 2-5 | Found: same |
| 10 | IR procedure Draft, no approver | Found via 7.5.2 missing_field Approved by, register rows 2 and 5 | Found: same (the Draft status itself was not chosen; A.5.24/A.5.26 not among the register's candidates) |
| 11 | MFA 14/14 (correct) | not a finding | not a finding |
| 12 | Laptops 95/95 encrypted (correct) | not a finding | not a finding |

Possible false positives (not in the answer key), Whole organization run:
- A.8.5 value_in `access_key_1_active` "false" (14/14): an inactive key is not a problem.
- A.6.5 value_in AccountStatus "Disabled" (9 rows): a disabled account is not a problem.
- A.8.3 cross_file: 3 AWS users found among enabled AD accounts (normal); 11 AWS users not in AD (may be worth a question).
- Accounts not in the training records (15 by name, 12 by ID): likely service accounts.
- Document register: latest Approval date 447 days old; 6 of 8 approvals older than 365 days (reviewer to judge).
- prod_db_access_log: app_gateway on 3 hosts, svc_gateway on 3 IPs (service accounts; reviewer to judge).
- Training: empty Completion date / Score for the same 48 rows (duplicates of #7).
- A.8.8 open_too_long on all open items with the critical 30-day assumption (22 of 32): the severity
  assumption was used without a severity filter.
- IT run only: "Document control" heading read as an empty label.

Next fixes (not done): a severity assumption should require a severity filter; value_in on a state that reduces
access (inactive key / disabled account) should be refused; a heading line should not be an empty-label option;
merge checks that fail on the same rows.

## Step 2 precision (2026-12-06): Nawras Pay (DUMMY), Qwen qwen3:4b-instruct

Live Qwen runs (run 2) for IT and Whole organization; the model's saved plans were then replayed through
the final code (post-processing fixes only: merging, primary requirement, questions). Live DB unchanged.

| | Whole organization | IT |
|---|---|---|
| Checks (failed / passed) | 38 (28 / 10) | 28 (19 / 9) |
| Answer-key issues found | 10 / 10 | 7 / 7 in scope (#1, #5, #7 are outside IT) |
| Potential findings (before: 29) | 12 | 9 |
| False findings | 1 (6 register documents approved more than 365 days ago) | 1 (same) |
| Needs clarification | 6 | 4 |
| Evidence supports | 3: A.8.5 MFA, A.8.1 laptop encryption, A.8.8 High vulnerabilities within limit | 3 (same) |
| Wrong "evidence supports" | 0 | 0 |
| Step 1 scope: AI missing-information statements accepted | 7 (asked again once) | 4 |

Primary requirements: leavers still enabled A.5.18; db_admin shared A.8.2; backup restore A.8.13;
policy A.5.1 (+5.2, A.5.36); register documents without approver A.5.1 (+7.5.2); Draft incident procedure A.5.24;
supplier A.5.20 (+A.5.19, A.5.22); assets without owner A.5.9; training A.6.3; log review A.8.15; critical vulnerabilities A.8.8.

Known limit: a stale_date check on an approval-date column (allowed by the rule) flags documents approved
more than a year ago; the dataset treats those as fine.

Follow-up (2026-12-07): stale_date on an APPROVAL date with no separate review/test/assessment date column
in the same file is now "Needs clarification" ("N of M documents ... were last approved more than X days
ago — were they reviewed since?"), not a finding. stale_date on review, test or assessment dates stays a
finding; rows with no approval date at all stay a finding. Test:
test_old_approval_date_is_a_question_and_old_review_date_stays_a_finding.
