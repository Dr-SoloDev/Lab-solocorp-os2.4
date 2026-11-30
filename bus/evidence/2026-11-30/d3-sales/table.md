| # | Case | Tool | Expected | Actual | Verdict |
|:--|:--|:--|:--|:--|:--:|
| B1 | pipeline summary counts and weighted value | `sales_pipeline_summary` | deals 5 · open 3 · total 3800 · weighted 1600 | deals=5 open=3 total=3800.0 weighted=1600.0 | **PASS** |
| B2 | summary counts email verification states | `sales_pipeline_summary` | verified 1 · guess 1 · unknown 1 · invalid 1 · risky 1 | by_email={'guess': 1, 'invalid': 1, 'risky': 1, 'unknown': 1, 'verified': 1} | **PASS** |
| B3 | summary splits value by stage | `sales_pipeline_summary` | proposal count 1 / 2000 · won 500 | proposal={'amount_usd': 2000.0, 'count': 1} won={'amount_usd': 500.0, 'count': 1} | **PASS** |
| H1 | health flags a missing next step | `sales_deal_health` | D-1: no_next_step · idle 0 | flags=['no_next_step'] idle=0.0 | **PASS** |
| H2 | health flags a stale deal | `sales_deal_health` | D-2: stale · idle 20 | flags=['stale'] idle=20.0 | **PASS** |
| H3 | health flags a zero amount | `sales_deal_health` | D-4: no_amount · stale · no_next_step | flags=['no_next_step', 'stale', 'no_amount'] | **PASS** |
| H4 | an unknown deal is refused | `sales_deal_health` | error=deal_not_found | error=deal_not_found | **PASS** |
| S1 | stale list excludes closed deals and sorts by age | `sales_stale_deals` | count 2 · [D-4, D-2] (won/lost excluded) | count=2 ids=['D-4', 'D-2'] | **PASS** |
| S2 | a stricter threshold narrows the list | `sales_stale_deals` | days=30 → only D-4 | ids=['D-4'] | **PASS** |
| F1 | forecast uses weighted open deals and the target | `sales_forecast` | weighted 1100 · won 500 · gap 3400 · coverage 0.22 | weighted=1100.0 gap=3400.0 coverage=0.22 | **PASS** |
| F2 | a zero target reports null coverage, not zero | `sales_forecast` | coverage null · note explains the zero target | coverage=None note=target is 0 until the Owner sets sales/targets.json | **PASS** |
| P1 | a clean verified email passes the gate | `sales_pre_send_check` | ok=true · issues empty · send=false | ok=True issues=[] send=False | **PASS** |
| P2 | an unverified address blocks the gate | `sales_pre_send_check` | email_verified in issues | issues=['email_verified'] | **PASS** |
| P3 | an unfilled merge tag blocks the gate | `sales_pre_send_check` | merge_tags_filled in issues | issues=['merge_tags_filled'] | **PASS** |
| P4 | a banned phrase blocks the gate | `sales_pre_send_check` | no_banned_phrases in issues | issues=['no_banned_phrases'] | **PASS** |
| P5 | more than two links block the gate | `sales_pre_send_check` | links_bounded in issues | issues=['links_bounded'] | **PASS** |
| P6 | a missing opt-out blocks the gate | `sales_pre_send_check` | opt_out_present in issues | issues=['opt_out_present'] | **PASS** |
| P7 | an empty subject and body block the gate | `sales_pre_send_check` | subject_present and body_present in issues | issues=['body_present', 'opt_out_present', 'subject_present'] | **PASS** |
| G1 | the signal catalog reports confirmation state | `sales_signals` | count 2 · confirmed 1 | count=2 confirmed=1 | **PASS** |
| G2 | a missing signal catalog is missing_data | `sales_signals` | error=missing_data | error=missing_data | **PASS** |
| V1 | an invalid stage is refused | `sales_pipeline_summary` | error=invalid_stage | error=invalid_stage | **PASS** |
| V2 | a duplicate deal id is refused | `sales_pipeline_summary` | error=duplicate_deal_id | error=duplicate_deal_id | **PASS** |
| V3 | a negative amount is refused | `sales_pipeline_summary` | error=invalid_amount | error=invalid_amount | **PASS** |
| V4 | an invalid email status is refused | `sales_pipeline_summary` | error=invalid_email_status | error=invalid_email_status | **PASS** |
| V5 | a missing pipeline is missing_data | `sales_pipeline_summary` | error=missing_data | error=missing_data | **PASS** |
| V6 | a corrupt pipeline is invalid_data | `sales_pipeline_summary` | error=invalid_data | error=invalid_data | **PASS** |
| L1 | logging an activity appends exactly one line | `sales_log_activity` | logged true · one new line · history unchanged | logged=True new_lines=1 | **PASS** |
| L2 | an invalid activity kind is refused | `sales_log_activity` | error=invalid_kind | error=invalid_kind | **PASS** |
| L3 | an activity for an unknown deal is refused | `sales_log_activity` | error=deal_not_found | error=deal_not_found | **PASS** |
| L4 | an overlong note is refused | `sales_log_activity` | error=note_too_long | error=note_too_long | **PASS** |
| X1 | contract files are untouched; exactly one activity line was added | `files` | pipeline/targets/signals hashes unchanged · activities grew by exactly one line | contract_unchanged=True new_lines=1 history_kept=True | **PASS** |
