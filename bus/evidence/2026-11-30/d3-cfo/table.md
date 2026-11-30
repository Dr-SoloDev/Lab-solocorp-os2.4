| # | Case | Tool | Expected | Actual | Verdict |
|:--|:--|:--|:--|:--|:--:|
| B1 | budget status reports the seeded numbers | `cfo_budget_status` | cto: budget 100 · spent 30 · remaining 70 · state ok · currency USD | budget=100.0 spent=30.0 left=70.0 state=ok | **PASS** |
| B2 | all departments plus the month's LLM cost and bad lines | `cfo_budget_status` | 3 departments · llm month cost 1.5 (two entries this month) · 1 bad expense line | depts=3 llm=1.5 bad=1 | **PASS** |
| B3 | a zero budget is reported as no_budget, not ok | `cfo_budget_status` | legal: state=no_budget · burn_pct=null | state=no_budget burn=None | **PASS** |
| B4 | an unknown department is refused | `cfo_budget_status` | error=unknown_department | error=unknown_department | **PASS** |
| B5 | a missing budget file is missing_data | `cfo_budget_status` | error=missing_data (no invented numbers) | error=missing_data | **PASS** |
| B6 | a corrupt budget file is invalid_data | `cfo_budget_status` | error=invalid_data | error=invalid_data | **PASS** |
| S1 | a spend within budget is approved with the numbers | `cfo_spend_request` | decision=approve · remaining_before 70 · after 20 · recorded false | decision=approve after=20.0 | **PASS** |
| S2 | a spend over budget is vetoed | `cfo_spend_request` | decision=veto · veto_reason=budget_exceeded | veto/budget_exceeded | **PASS** |
| S3 | a zero budget vetoes with no_budget_allocated | `cfo_spend_request` | veto_reason=no_budget_allocated | reason=no_budget_allocated | **PASS** |
| S4 | zero and negative amounts are refused | `cfo_spend_request` | both error=invalid_amount | zero=invalid_amount neg=invalid_amount | **PASS** |
| S5 | a missing category is refused | `cfo_spend_request` | error=missing_category | error=missing_category | **PASS** |
| S6 | a spend from an unknown department is refused | `cfo_spend_request` | error=unknown_department (sales is planned, not operational) | error=unknown_department | **PASS** |
| L1 | the LLM window excludes old entries | `cfo_llm_cost` | days=1 → cost 0.5 · failures 0 · bad_lines 1 | cost=0.5 failures=0 bad=1 | **PASS** |
| L2 | thirty days includes the recent failure | `cfo_llm_cost` | cost 1.5 · top agent coo-kit or cto | cost=1.5 top=[{'agent': 'cto', 'calls': 1, 'cost_usd': 1.0}, {'agent': 'coo-kit', 'calls': 1, 'cost_usd': 0.5}] | **PASS** |
| L3 | ninety days includes the old failed entry | `cfo_llm_cost` | cost 6.5 · failures 1 | cost=6.5 failures=1 | **PASS** |
| U1 | subscriptions normalise cycles and flag duplicates | `cfo_subscriptions` | count 4 · monthly 45 · duplicates [A] · next_due 2026-12-01 | count=4 monthly=45.0 dupes=['A'] | **PASS** |
| U2 | an unknown billing cycle is flagged and treated monthly | `cfo_subscriptions` | unknown_cycles [weekly] · the 5 is still counted in the monthly total | unknown=['weekly'] monthly=45.0 | **PASS** |
| U3 | a missing subscriptions file is missing_data | `cfo_subscriptions` | error=missing_data | error=missing_data | **PASS** |
| R1 | runway combines expenses, subscriptions and LLM | `cfo_runway` | status ok · burn 67.17 · runway 8.9 · subscriptions 45 (weekly counts monthly) | burn=67.17 runway=8.9 | **PASS** |
| R2 | zero cash is insufficient_data, not a fake runway | `cfo_runway` | status=insufficient_data | status=insufficient_data | **PASS** |
| R3 | the months argument is clamped to 1..24 | `cfo_runway` | months 0 → 1 · months 99 → 24 | low=1 high=24 | **PASS** |
| M1 | the monthly report totals match the ledger | `cfo_monthly_report` | budget 200 · spent 50 · variance 150 · llm 1.5 | totals={'budget_usd': 200.0, 'spent_usd': 50.0, 'variance_usd': 150.0} | **PASS** |
| M2 | a past month reports only its own expenses | `cfo_monthly_report` | 2026-10: spent 10 · variance 190 | spent=10.0 variance=190.0 | **PASS** |
| M3 | zero budgets produce a note, not invented numbers | `cfo_monthly_report` | total budget 0 · note mentions zero | budget=0.0 notes=['budgets are zero until the Owner sets them'] | **PASS** |
| X1 | the finance files are not modified by any call (read-only) | `files` | content hashes of budget/subscriptions/expenses/ledger are identical before and after | files=4 unchanged=True | **PASS** |
