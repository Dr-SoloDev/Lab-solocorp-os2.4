| # | Case | Tool | Expected | Actual | Verdict |
|:--|:--|:--|:--|:--|:--:|
| P1 | busd advertises exactly the operational departments in the org map | `coo_bus_policy` | contract=handoff/1 · operational == config/departments.json (source of truth) | contract=handoff/1 depts=['content-creator', 'coo', 'cto', 'legal', 'product'] | **PASS** |
| P2 | policy states the SLA and the envelope cap | `coo_bus_policy` | sla_hours=24 · max_envelope_bytes=8192 · rate_limit_per_hour=30 | sla=24 cap=8192 rate=30 | **PASS** |
| H1 | a valid handoff is delivered to the recipient channel | `coo_dispatch_handoff` | status=ok · handoff.pending · envelope file exists with contract/from/to/sla | id=ho-ad027f3e88ae4264 envelope=on-disk | **PASS** |
| H2 | the recipient sees the handoff in its inbox | `coo_inbox` | product inbox has 1 pending handoff with the dispatched id | count=1 first=ho-ad027f3e88ae4264 | **PASS** |
| H3 | a handoff can be read back by id | `coo_inbox` | the recipient record carries the same id, work_item, priority and artifacts | id=ho-ad027f3e88ae4264 item=D3-H1 status=pending | **PASS** |
| H4 | the envelope carries paths, not payloads | `coo_dispatch_handoff` | envelope keys are exactly the contract fields; artifacts is a list of strings | keys=['acked_at', 'artifacts', 'contract', 'created_at', 'deadline', 'from', 'handoff_id', 'note', 'priority', 'sla_hours', 'status', 'to', 'trace_id', 'work_item'] extra=[] | **PASS** |
| A1 | ack moves the handoff to accepted and stamps the time | `coo_ack` | status=ok · handoff.accepted · acked_at set | status=accepted acked_at=set | **PASS** |
| A2 | a second ack is a conflict | `coo_ack` | http 409 · error ALREADY_ACKNOWLEDGED | http=409 code=ALREADY_ACKNOWLEDGED | **PASS** |
| A3 | a handoff can be rejected | `coo_ack` | rejected is a valid ack and is reflected in the ledger | status=rejected | **PASS** |
| V1 | a planned department may not receive a handoff | `coo_dispatch_handoff` | http 422 · error NOT_OPERATIONAL (cfo is planned, not operational) | http=422 code=NOT_OPERATIONAL | **PASS** |
| V2 | an unknown department is refused | `coo_dispatch_handoff` | http 422 · error NOT_OPERATIONAL (nope is not in the org map) | http=422 code=NOT_OPERATIONAL | **PASS** |
| V3 | self-handoff is refused | `coo_dispatch_handoff` | http 422 · error SELF_HANDOFF (from == to) | http=422 code=SELF_HANDOFF | **PASS** |
| V4 | an empty work item is refused | `coo_dispatch_handoff` | http 422 · error MISSING_WORK_ITEM (work_item is whitespace) | http=422 code=MISSING_WORK_ITEM | **PASS** |
| V5 | a handoff with no artifact and no deadline is refused | `coo_dispatch_handoff` | http 422 · error MISSING_PAYLOAD (nothing to point at) | http=422 code=MISSING_PAYLOAD | **PASS** |
| V6 | an artifact path may not escape the repo | `coo_dispatch_handoff` | http 422 · error INVALID_ARTIFACTS ('..' in path) | http=422 code=INVALID_ARTIFACTS | **PASS** |
| V7 | an absolute artifact path is refused | `coo_dispatch_handoff` | http 422 · error INVALID_ARTIFACTS (starts with /) | http=422 code=INVALID_ARTIFACTS | **PASS** |
| V8 | an invalid priority is refused | `coo_dispatch_handoff` | http 422 · error INVALID_PRIORITY (P9 is not allowed) | http=422 code=INVALID_PRIORITY | **PASS** |
| V9 | a malformed deadline is refused | `coo_dispatch_handoff` | http 422 · error INVALID_DEADLINE (not ISO-8601) | http=422 code=INVALID_DEADLINE | **PASS** |
| V10 | an oversized envelope is refused (paths, not payloads) | `coo_dispatch_handoff` | http 422 · error ENVELOPE_TOO_LARGE (multibyte paths exceed 8 KB) | http=422 code=ENVELOPE_TOO_LARGE | **PASS** |
| V11 | the ack status is validated | `coo_ack` | http 422 · error INVALID_STATUS | http=422 code=INVALID_STATUS | **PASS** |
| S1 | an overdue handoff is flagged by the SLA report | `coo_sla_report` | overdue >= 1 and the new handoff is in the overdue set | pending=1 overdue=1 | **PASS** |
| S2 | an overdue handoff can be escalated to the CEO | `coo_escalate` | status=ok · escalation open · title names from→to | status=ok escalation=esc-ba38cc9d1524 | **PASS** |
| S3 | escalating an unknown handoff is refused | `coo_escalate` | http 404 · error HANDOFF_NOT_FOUND | http=404 code=HANDOFF_NOT_FOUND | **PASS** |
| D1 | the daily digest reflects queue, pending and overdue | `coo_daily_digest` | status=ok · handoffs.pending >= 1 · overdue >= 1 · needs_attention=true | pending=1 overdue=1 attention=True | **PASS** |
| R1 | a sender is rate limited after 30 handoffs in an hour | `coo_dispatch_handoff` | 31st handoff in an hour → 429 RATE_LIMITED | http=429 code=RATE_LIMITED | **PASS** |
| X1 | a handoff works while the COO MCP is stopped | `busd /v1/handoff` | HTTP 200 with a pending handoff (the COO is not in the delivery path) | http=200 id=ho-52756e1c8bef4dd0 | **PASS** |
| X2 | a bus outage is reported, not raised | `coo_daily_digest` | error=bus_unavailable (the tool returns, the server stays up) | error=bus_unavailable message=URLError: <urlopen error [Errno 111] Connection refused> | **PASS** |
