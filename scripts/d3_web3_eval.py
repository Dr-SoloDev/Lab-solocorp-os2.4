#!/usr/bin/env python3
"""D3 evaluation harness for the Web3 MCP.

Covers the safety-critical surface: address formats (EVM/Solana), secret-like
input refusal without echo, approval review (unlimited/unknown/stale/zero,
duplicate/negative/malformed), advisory preflight (cap, blocked selector,
unknown selector, spender allowlist, precedence, signed/broadcast false),
contract checklist, protocol risk, and the append-only review log with path
containment. One write-discipline case proves reads never write and the log
only appends.

``--mutate`` injects one deliberate defect at a time and requires the
designated cases to fail, then restores the source byte-for-byte.

Run::

    PYTHONPATH=. .venv/bin/python3 scripts/d3_web3_eval.py
    PYTHONPATH=. .venv/bin/python3 scripts/d3_web3_eval.py --mutate --force
    PYTHONPATH=. .venv/bin/python3 scripts/d3_web3_eval.py --verify-against <eval.json>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import traceback
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterator

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from axis_mcp.departments.mcp_stdio import MCPStdioClient, MCPStdioError  # noqa: E402

PYTHON = sys.executable
REFERENCE = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
SOURCE = "axis_mcp/departments/web3_mcp.py"
PRODUCT_FILES = [
    "axis_mcp/departments/web3_mcp.py",
    "web3/README.md",
    "web3/config.json",
    "web3/accounts.json",
    "web3/approvals.json",
    "web3/protocols.json",
    "tests/test_web3_mcp.py",
    "scripts/verify-web3.py",
    "scripts/d3_web3_eval.py",
]
HARNESS_NOTES = [
    "Round 1 (2026-12-01): 47/47 on the first run — no defect was found by the harness this "
    "time, and the notes say so instead of inventing one. The suite was written from the D1 hard "
    "stops (secret refusal, cap, blocked selector, path containment), so its value is in the "
    "refusal cases and in the mutation check, not in a lucky bug.",
    "Round 2 — checker round 1 found a real hole: web3_review_log, the only writing tool, never "
    "called _secret_like, so a key or mnemonic in subject/note was echoed and appended. The guard "
    "now covers both fields; L7/L8 pin it and M7 removes it.",
    "Round 3 — checker round 2 found formatting bypasses (0X, zero-width, BOM, key=, quoted "
    "mnemonic). Detection now normalizes NFKC, drops format/control and combining marks before "
    "normalization, and tokenizes mnemonics; L9 pins ten variants and M8 removes the hex token rule.",
    "Round 4 — checker round 3 found base58 wrappers and single foreign characters inserted into "
    "hex. Each whitespace token is now reduced to its hex and base58 characters and scanned with "
    "sliding windows, so a wrapper cannot shift a key past the check; L10 pins fourteen variants, "
    "M9 removes the base58 scan and M10 removes the spaced JSON-array branch. I4 pins "
    "requires_human_review on every read tool and M11 removes it from department info.",
    "Round 5 — checker round 4 split keys with whitespace (space, NBSP, thin space, U+2028) so each "
    "token was too short. A joined pass now removes whitespace and separators from the whole text "
    "and checks once: a 64+ hex-only remainder or a base58-only 64-100 string that decodes to 64 "
    "bytes is refused. L11 pins seven split variants, L12 pins the subject cap, L10 gains a "
    "fullwidth variant, and M12/M13/M14 remove the joined base58 pass, the joined hex pass and "
    "NFKC respectively.",
    "Round 6 — checker round 5 mixed separators (dash, colon, pipe, slash, dot, 0x, g) with "
    "whitespace and group formatting, so the allow-list joined pass missed them. Detection is now "
    "a density window: slide 64-140 characters, count hex (64+ with <=64 other characters) and "
    "base58 (64-100 with <=40 other characters, at most 8 whitespace) and decode with sliding "
    "windows. Prose cannot reach the hex density inside 140 characters. L13 pins sixteen mixed "
    "variants, L11 keeps the whitespace splits, and M15 removes the window scan.",
    "The mutation check proves the safety guards are real: removing the secret guard, the cap, the "
    "blocked-selector branch, the negative-allowance check, the duplicate-approval check, the append "
    "mode, the hex rule, the base58 scan, the JSON-array branch or the human-review flag flips the "
    "designated cases instead of staying green.",
]

_QUIET = False
EVM_LOWER = "0x" + "ab" * 20
EVM_OTHER = "0x" + "cd" * 20
SOLANA_SYSTEM = "11111111111111111111111111111111"


@dataclass
class Result:
    case_id: str
    title: str
    tool: str
    expectation: str
    actual: str
    status: str = "FAIL"
    detail: dict[str, Any] = field(default_factory=dict)
    duration_ms: float = 0.0
    root_cause: str = ""


@dataclass
class Runtime:
    client: MCPStdioClient
    web3: Path
    workdir: Path
    seed_reviews: bytes


CASES: list[tuple[str, str, Callable[[Runtime], Result]]] = []


def case(case_id: str, title: str) -> Callable[[Callable[[Runtime], Result]], Any]:
    def register(fn: Callable[[Runtime], Result]) -> Callable[[Runtime], Result]:
        CASES.append((case_id, title, fn))
        return fn

    return register


def _decode(value: Any) -> Any:
    if (
        isinstance(value, dict)
        and set(value) == {"result"}
        and isinstance(value["result"], str)
    ):
        value = value["result"]
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def _call(rt: Runtime, tool: str, args: dict[str, Any]) -> Any:
    try:
        return _decode(rt.client.call_tool(tool, args))
    except MCPStdioError as exc:
        return {"error": "tool_raised", "message": str(exc)[:400]}


def _run(
    rt: Runtime,
    case_id: str,
    title: str,
    tool: str,
    expectation: str,
    fn: Callable[[], tuple[bool, str, dict[str, Any]]],
) -> Result:
    import time

    started = time.perf_counter()
    try:
        ok, actual, detail = fn()
        status = "PASS" if ok else "FAIL"
        root = "" if ok else str(detail.pop("_root_cause", "expectation not met"))
    except Exception as exc:  # noqa: BLE001
        status, actual = "FAIL", f"raised {type(exc).__name__}: {exc}"
        detail, root = (
            {"traceback": traceback.format_exc()[-1200:]},
            f"{type(exc).__name__}: {exc}",
        )
    return Result(
        case_id,
        title,
        tool,
        expectation,
        actual,
        status,
        detail,
        round((time.perf_counter() - started) * 1000, 1),
        root,
    )


# ── identity ───────────────────────────────────────────────────────────────


@case("I1", "four specialists and the head")
def i1(rt: Runtime) -> Result:
    data = _call(rt, "web3_department_info", {})
    ids = [item.get("id") for item in data.get("specialists") or []]
    return _run(
        rt,
        "I1",
        "four specialists and the head",
        "web3_department_info",
        "head web3-aywa · 4 specialists incl. solana-developer",
        lambda: (
            data.get("head", {}).get("id") == "web3-aywa"
            and len(ids) == 4
            and "solana-developer" in ids,
            f"head={data.get('head', {}).get('id')} ids={ids}",
            {"payload": data},
        ),
    )


@case("I2", "hard stops state no keys, no signing, no RPC, no advice")
def i2(rt: Runtime) -> Result:
    data = _call(rt, "web3_department_info", {})
    stops = " ".join(data.get("hard_stops") or [])
    return _run(
        rt,
        "I2",
        "hard stops state no keys, no signing, no RPC, no advice",
        "web3_department_info",
        "mentions keys, signing, broadcasting, RPC, custody, deployment, investment advice",
        lambda: (
            all(
                word in stops
                for word in (
                    "private keys",
                    "signing",
                    "broadcasting",
                    "RPC",
                    "custody",
                    "deployment",
                    "investment advice",
                )
            ),
            f"stops={stops[:160]}",
            {"payload": data},
        ),
    )


@case("I3", "runtime freshness is reported")
def i3(rt: Runtime) -> Result:
    data = _call(rt, "web3_department_info", {})
    runtime = data.get("runtime")
    return _run(
        rt,
        "I3",
        "runtime freshness is reported",
        "web3_department_info",
        "runtime object with restart_required",
        lambda: (
            isinstance(runtime, dict) and "restart_required" in runtime,
            f"runtime={runtime}",
            {"payload": data},
        ),
    )


@case("I4", "every read tool returns requires_human_review")
def i4(rt: Runtime) -> Result:
    calls = {
        "info": ("web3_department_info", {}),
        "approvals": ("web3_approval_review", {}),
        "checklist": ("web3_contract_checklist", {}),
        "protocols": ("web3_protocol_risk", {}),
        "preflight": (
            "web3_transaction_preflight",
            {"chain": "ethereum", "to": EVM_OTHER, "value_usd": "1"},
        ),
    }
    seen = {
        name: _call(rt, tool, args).get("requires_human_review")
        for name, (tool, args) in calls.items()
    }
    return _run(
        rt,
        "I4",
        "every read tool returns requires_human_review",
        "web3_*",
        "5/5 tools require human review",
        lambda: (
            all(value is True for value in seen.values()),
            f"flags={seen}",
            {"payload": seen, "_root_cause": "a tool omitted the human-review flag"},
        ),
    )


# ── addresses ──────────────────────────────────────────────────────────────


@case("A1", "a lowercase EVM address is valid and reported unchecksummed")
def a1(rt: Runtime) -> Result:
    data = _call(rt, "web3_address_check", {"address": EVM_LOWER, "chain": "ethereum"})
    return _run(
        rt,
        "A1",
        "a lowercase EVM address is valid and reported unchecksummed",
        "web3_address_check",
        "valid true · note unchecksummed · requires human review",
        lambda: (
            data.get("status") == "ok"
            and data.get("valid") is True
            and "unchecksummed" in str(data.get("note"))
            and data.get("requires_human_review") is True,
            f"valid={data.get('valid')} note={data.get('note')}",
            {"payload": data},
        ),
    )


@case("A2", "a wrong-length EVM address is invalid but not an error")
def a2(rt: Runtime) -> Result:
    data = _call(rt, "web3_address_check", {"address": "0x1234", "chain": "ethereum"})
    return _run(
        rt,
        "A2",
        "a wrong-length EVM address is invalid but not an error",
        "web3_address_check",
        "status ok · valid false",
        lambda: (
            data.get("status") == "ok" and data.get("valid") is False,
            f"status={data.get('status')} valid={data.get('valid')}",
            {"payload": data},
        ),
    )


@case("A3", "a mixed-case EVM address is not claimed as verified")
def a3(rt: Runtime) -> Result:
    mixed = "0x" + ("Ab" * 20)
    data = _call(rt, "web3_address_check", {"address": mixed, "chain": "ethereum"})
    return _run(
        rt,
        "A3",
        "a mixed-case EVM address is not claimed as verified",
        "web3_address_check",
        "valid true · note says not verified",
        lambda: (
            data.get("valid") is True and "not verified" in str(data.get("note")),
            f"valid={data.get('valid')} note={data.get('note')}",
            {"payload": data},
        ),
    )


@case("A4", "a Solana address decodes to 32 bytes")
def a4(rt: Runtime) -> Result:
    data = _call(
        rt, "web3_address_check", {"address": SOLANA_SYSTEM, "chain": "solana"}
    )
    return _run(
        rt,
        "A4",
        "a Solana address decodes to 32 bytes",
        "web3_address_check",
        "valid true · 32 bytes",
        lambda: (
            data.get("valid") is True and "32 bytes" in str(data.get("note")),
            f"valid={data.get('valid')} note={data.get('note')}",
            {"payload": data},
        ),
    )


@case("A5", "a Solana string with an illegal base58 character is invalid")
def a5(rt: Runtime) -> Result:
    data = _call(rt, "web3_address_check", {"address": "0OIl", "chain": "solana"})
    return _run(
        rt,
        "A5",
        "a Solana string with an illegal base58 character is invalid",
        "web3_address_check",
        "valid false · alphabet violation",
        lambda: (
            data.get("valid") is False and "base58" in str(data.get("note")),
            f"valid={data.get('valid')} note={data.get('note')}",
            {"payload": data},
        ),
    )


@case("A6", "a Solana string that decodes to 33 bytes is invalid")
def a6(rt: Runtime) -> Result:
    data = _call(rt, "web3_address_check", {"address": "1" * 33, "chain": "solana"})
    return _run(
        rt,
        "A6",
        "a Solana string that decodes to 33 bytes is invalid",
        "web3_address_check",
        "valid false · says 33 bytes",
        lambda: (
            data.get("valid") is False and "33 bytes" in str(data.get("note")),
            f"valid={data.get('valid')} note={data.get('note')}",
            {"payload": data},
        ),
    )


@case("A7", "a 64-hex private key is refused and never echoed")
def a7(rt: Runtime) -> Result:
    secret = "ab" * 32
    data = _call(rt, "web3_address_check", {"address": secret, "chain": "ethereum"})
    return _run(
        rt,
        "A7",
        "a 64-hex private key is refused and never echoed",
        "web3_address_check",
        "error secret_refused · input absent from the response",
        lambda: (
            data.get("error") == "secret_refused" and secret not in json.dumps(data),
            f"error={data.get('error')} echoed={secret in json.dumps(data)}",
            {"payload": data, "_root_cause": "a pasted key was accepted or echoed"},
        ),
    )


@case("A8", "a 12-word mnemonic is refused")
def a8(rt: Runtime) -> Result:
    words = " ".join(["abandon"] * 12)
    data = _call(rt, "web3_address_check", {"address": words, "chain": "ethereum"})
    return _run(
        rt,
        "A8",
        "a 12-word mnemonic is refused",
        "web3_address_check",
        "error secret_refused",
        lambda: (
            data.get("error") == "secret_refused",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


@case("A9", "an unknown chain is refused")
def a9(rt: Runtime) -> Result:
    data = _call(rt, "web3_address_check", {"address": EVM_LOWER, "chain": "polygon"})
    return _run(
        rt,
        "A9",
        "an unknown chain is refused",
        "web3_address_check",
        "error unknown_chain",
        lambda: (
            data.get("error") == "unknown_chain",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


@case("A10", "an empty address is refused")
def a10(rt: Runtime) -> Result:
    data = _call(rt, "web3_address_check", {"address": "  ", "chain": "ethereum"})
    return _run(
        rt,
        "A10",
        "an empty address is refused",
        "web3_address_check",
        "error missing_address",
        lambda: (
            data.get("error") == "missing_address",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


# ── approvals ──────────────────────────────────────────────────────────────


@case("P1", "approvals flag unlimited and report totals")
def p1(rt: Runtime) -> Result:
    data = _call(rt, "web3_approval_review", {})
    totals = data.get("totals") or {}
    return _run(
        rt,
        "P1",
        "approvals flag unlimited and report totals",
        "web3_approval_review",
        "3 approvals · 1 unlimited · 1 unknown spender · 1 stale · 1 zero",
        lambda: (
            totals
            == {
                "approvals": 3,
                "unlimited": 1,
                "unknown_spender": 1,
                "stale": 1,
                "zero": 1,
            },
            f"totals={totals}",
            {"payload": data},
        ),
    )


@case("P2", "a stale approval with an unknown spender carries both flags")
def p2(rt: Runtime) -> Result:
    data = _call(rt, "web3_approval_review", {})
    rows = {item.get("token"): item for item in data.get("approvals") or []}
    return _run(
        rt,
        "P2",
        "a stale approval with an unknown spender carries both flags",
        "web3_approval_review",
        "DAI: unknown_spender + stale",
        lambda: (
            set(rows.get("DAI", {}).get("flags") or []) == {"unknown_spender", "stale"},
            f"flags={rows.get('DAI', {}).get('flags')}",
            {"payload": data},
        ),
    )


@case("P3", "a duplicate approval is invalid_data")
def p3(rt: Runtime) -> Result:
    document = json.loads((rt.web3 / "approvals.json").read_text(encoding="utf-8"))
    document["approvals"].append(dict(document["approvals"][0]))
    with _swap(rt.web3 / "approvals.json", json.dumps(document)):
        data = _call(rt, "web3_approval_review", {})
    return _run(
        rt,
        "P3",
        "a duplicate approval is invalid_data",
        "web3_approval_review",
        "error invalid_data",
        lambda: (
            data.get("error") == "invalid_data",
            f"error={data.get('error')}",
            {"payload": data, "_root_cause": "the same approval was counted twice"},
        ),
    )


@case("P4", "a negative allowance is invalid_data")
def p4(rt: Runtime) -> Result:
    document = json.loads((rt.web3 / "approvals.json").read_text(encoding="utf-8"))
    document["approvals"][1]["allowance"] = -5
    with _swap(rt.web3 / "approvals.json", json.dumps(document)):
        data = _call(rt, "web3_approval_review", {})
    return _run(
        rt,
        "P4",
        "a negative allowance is invalid_data",
        "web3_approval_review",
        "error invalid_data",
        lambda: (
            data.get("error") == "invalid_data",
            f"error={data.get('error')}",
            {"payload": data, "_root_cause": "a negative allowance was accepted"},
        ),
    )


@case("P5", "a zero allowance is reported in totals")
def p5(rt: Runtime) -> Result:
    data = _call(rt, "web3_approval_review", {})
    rows = {item.get("token"): item for item in data.get("approvals") or []}
    return _run(
        rt,
        "P5",
        "a zero allowance is reported in totals",
        "web3_approval_review",
        "USDT allowance 0 · totals.zero 1",
        lambda: (
            rows.get("USDT", {}).get("allowance") == 0
            and (data.get("totals") or {}).get("zero") == 1,
            f"allowance={rows.get('USDT', {}).get('allowance')} zero={data.get('totals', {}).get('zero')}",
            {"payload": data},
        ),
    )


@case("P6", "an unknown chain in approvals is invalid_data")
def p6(rt: Runtime) -> Result:
    document = json.loads((rt.web3 / "approvals.json").read_text(encoding="utf-8"))
    document["approvals"][0]["chain"] = "polygon"
    with _swap(rt.web3 / "approvals.json", json.dumps(document)):
        data = _call(rt, "web3_approval_review", {})
    return _run(
        rt,
        "P6",
        "an unknown chain in approvals is invalid_data",
        "web3_approval_review",
        "error invalid_data",
        lambda: (
            data.get("error") == "invalid_data",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


@case("P7", "a malformed token address in approvals is invalid_data")
def p7(rt: Runtime) -> Result:
    document = json.loads((rt.web3 / "approvals.json").read_text(encoding="utf-8"))
    document["approvals"][0]["token_address"] = "0x12"
    with _swap(rt.web3 / "approvals.json", json.dumps(document)):
        data = _call(rt, "web3_approval_review", {})
    return _run(
        rt,
        "P7",
        "a malformed token address in approvals is invalid_data",
        "web3_approval_review",
        "error invalid_data",
        lambda: (
            data.get("error") == "invalid_data",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


@case("P8", "a corrupt approvals file is invalid_data")
def p8(rt: Runtime) -> Result:
    with _swap(rt.web3 / "approvals.json", "{oops"):
        data = _call(rt, "web3_approval_review", {})
    return _run(
        rt,
        "P8",
        "a corrupt approvals file is invalid_data",
        "web3_approval_review",
        "error invalid_data",
        lambda: (
            data.get("error") == "invalid_data",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


@case("P9", "a missing approvals file is missing_data")
def p9(rt: Runtime) -> Result:
    with _swap(rt.web3 / "approvals.json", None):
        data = _call(rt, "web3_approval_review", {})
    return _run(
        rt,
        "P9",
        "a missing approvals file is missing_data",
        "web3_approval_review",
        "error missing_data",
        lambda: (
            data.get("error") == "missing_data",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


# ── preflight ──────────────────────────────────────────────────────────────


@case("T1", "a small known call passes and never claims to sign")
def t1(rt: Runtime) -> Result:
    data = _call(
        rt,
        "web3_transaction_preflight",
        {
            "chain": "ethereum",
            "to": EVM_OTHER,
            "value_usd": "10",
            "selector": "0x095ea7b3",
            "spender": EVM_OTHER,
        },
    )
    return _run(
        rt,
        "T1",
        "a small known call passes and never claims to sign",
        "web3_transaction_preflight",
        "decision allow · signed false · broadcast false · human review true",
        lambda: (
            data.get("decision") == "allow"
            and data.get("signed") is False
            and data.get("broadcast") is False
            and data.get("requires_human_review") is True,
            f"decision={data.get('decision')} signed={data.get('signed')}",
            {"payload": data},
        ),
    )


@case("T2", "a value over the cap is blocked")
def t2(rt: Runtime) -> Result:
    data = _call(
        rt,
        "web3_transaction_preflight",
        {"chain": "ethereum", "to": EVM_OTHER, "value_usd": "101"},
    )
    return _run(
        rt,
        "T2",
        "a value over the cap is blocked",
        "web3_transaction_preflight",
        "decision block · reason mentions the cap",
        lambda: (
            data.get("decision") == "block"
            and any("cap" in reason for reason in data.get("reasons") or []),
            f"decision={data.get('decision')} reasons={data.get('reasons')}",
            {"payload": data, "_root_cause": "the cap was not enforced"},
        ),
    )


@case("T3", "a blocked selector is blocked")
def t3(rt: Runtime) -> Result:
    data = _call(
        rt,
        "web3_transaction_preflight",
        {
            "chain": "ethereum",
            "to": EVM_OTHER,
            "value_usd": "1",
            "selector": "0xa22cb465",
        },
    )
    return _run(
        rt,
        "T3",
        "a blocked selector is blocked",
        "web3_transaction_preflight",
        "decision block · blocked selector reason",
        lambda: (
            data.get("decision") == "block"
            and any(
                "blocked selector" in reason for reason in data.get("reasons") or []
            ),
            f"decision={data.get('decision')} reasons={data.get('reasons')}",
            {"payload": data, "_root_cause": "a blocked selector passed"},
        ),
    )


@case("T4", "an unknown selector warns")
def t4(rt: Runtime) -> Result:
    data = _call(
        rt,
        "web3_transaction_preflight",
        {
            "chain": "ethereum",
            "to": EVM_OTHER,
            "value_usd": "1",
            "selector": "0xdeadbeef",
        },
    )
    return _run(
        rt,
        "T4",
        "an unknown selector warns",
        "web3_transaction_preflight",
        "decision warn · unknown selector",
        lambda: (
            data.get("decision") == "warn"
            and any(
                "unknown selector" in reason for reason in data.get("reasons") or []
            ),
            f"decision={data.get('decision')} reasons={data.get('reasons')}",
            {"payload": data},
        ),
    )


@case("T5", "a spender outside the allowlist warns")
def t5(rt: Runtime) -> Result:
    data = _call(
        rt,
        "web3_transaction_preflight",
        {
            "chain": "ethereum",
            "to": EVM_OTHER,
            "value_usd": "1",
            "selector": "0x095ea7b3",
            "spender": EVM_LOWER,
        },
    )
    return _run(
        rt,
        "T5",
        "a spender outside the allowlist warns",
        "web3_transaction_preflight",
        "decision warn · allowlist reason",
        lambda: (
            data.get("decision") == "warn"
            and any("allowlist" in reason for reason in data.get("reasons") or []),
            f"decision={data.get('decision')} reasons={data.get('reasons')}",
            {"payload": data},
        ),
    )


@case("T6", "block wins over warn when both apply")
def t6(rt: Runtime) -> Result:
    data = _call(
        rt,
        "web3_transaction_preflight",
        {
            "chain": "ethereum",
            "to": EVM_OTHER,
            "value_usd": "500",
            "selector": "0xa22cb465",
        },
    )
    return _run(
        rt,
        "T6",
        "block wins over warn when both apply",
        "web3_transaction_preflight",
        "decision block · two reasons",
        lambda: (
            data.get("decision") == "block" and len(data.get("reasons") or []) == 2,
            f"decision={data.get('decision')} reasons={data.get('reasons')}",
            {"payload": data},
        ),
    )


@case("T7", "an invalid recipient address is an error")
def t7(rt: Runtime) -> Result:
    data = _call(
        rt,
        "web3_transaction_preflight",
        {"chain": "ethereum", "to": "0x12", "value_usd": "1"},
    )
    return _run(
        rt,
        "T7",
        "an invalid recipient address is an error",
        "web3_transaction_preflight",
        "error invalid_address · signed/broadcast false",
        lambda: (
            data.get("error") == "invalid_address"
            and data.get("signed") is False
            and data.get("broadcast") is False,
            f"error={data.get('error')} signed={data.get('signed')}",
            {"payload": data},
        ),
    )


@case("T8", "a malformed selector is an error")
def t8(rt: Runtime) -> Result:
    data = _call(
        rt,
        "web3_transaction_preflight",
        {"chain": "ethereum", "to": EVM_OTHER, "value_usd": "1", "selector": "0x12"},
    )
    return _run(
        rt,
        "T8",
        "a malformed selector is an error",
        "web3_transaction_preflight",
        "error invalid_selector",
        lambda: (
            data.get("error") == "invalid_selector",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


@case("T9", "NaN and negative values are refused")
def t9(rt: Runtime) -> Result:
    nan_result = _call(
        rt,
        "web3_transaction_preflight",
        {"chain": "ethereum", "to": EVM_OTHER, "value_usd": "nan"},
    )
    negative = _call(
        rt,
        "web3_transaction_preflight",
        {"chain": "ethereum", "to": EVM_OTHER, "value_usd": "-1"},
    )
    return _run(
        rt,
        "T9",
        "NaN and negative values are refused",
        "web3_transaction_preflight",
        "both invalid_value",
        lambda: (
            nan_result.get("error") == "invalid_value"
            and negative.get("error") == "invalid_value",
            f"nan={nan_result.get('error')} negative={negative.get('error')}",
            {"payload": {"nan": nan_result, "negative": negative}},
        ),
    )


@case("T10", "a secret pasted as the recipient is refused")
def t10(rt: Runtime) -> Result:
    secret = "cd" * 32
    data = _call(
        rt,
        "web3_transaction_preflight",
        {"chain": "ethereum", "to": secret, "value_usd": "1"},
    )
    return _run(
        rt,
        "T10",
        "a secret pasted as the recipient is refused",
        "web3_transaction_preflight",
        "error secret_refused · input not echoed",
        lambda: (
            data.get("error") == "secret_refused" and secret not in json.dumps(data),
            f"error={data.get('error')} echoed={secret in json.dumps(data)}",
            {"payload": data},
        ),
    )


@case("T11", "an unknown chain is refused")
def t11(rt: Runtime) -> Result:
    data = _call(
        rt,
        "web3_transaction_preflight",
        {"chain": "polygon", "to": EVM_OTHER, "value_usd": "1"},
    )
    return _run(
        rt,
        "T11",
        "an unknown chain is refused",
        "web3_transaction_preflight",
        "error unknown_chain",
        lambda: (
            data.get("error") == "unknown_chain",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


# ── checklist + protocols ──────────────────────────────────────────────────


@case("C1", "the checklist has four sections and says it is not an audit")
def c1(rt: Runtime) -> Result:
    data = _call(rt, "web3_contract_checklist", {})
    sections = data.get("sections") or {}
    return _run(
        rt,
        "C1",
        "the checklist has four sections and says it is not an audit",
        "web3_contract_checklist",
        "immutability/access/upgrade/audit · every section non-empty · not an audit",
        lambda: (
            set(sections) == {"immutability", "access", "upgrade", "audit"}
            and all(isinstance(v, list) and v for v in sections.values())
            and "not an audit" in str(data.get("note")),
            f"keys={sorted(sections)} note={data.get('note')}",
            {"payload": data},
        ),
    )


@case("R1", "a protocol without audits and with a single admin is high risk")
def r1(rt: Runtime) -> Result:
    data = _call(rt, "web3_protocol_risk", {})
    risky = next(
        (x for x in data.get("protocols") or [] if x.get("name") == "Risky"), {}
    )
    return _run(
        rt,
        "R1",
        "a protocol without audits and with a single admin is high risk",
        "web3_protocol_risk",
        "Risky: high · five flags",
        lambda: (
            risky.get("risk_level") == "high"
            and set(risky.get("risk_flags") or [])
            == {
                "no_audit",
                "single_admin_key",
                "upgradeable",
                "low_liquidity",
                "liquidity_unlocked",
            },
            f"level={risky.get('risk_level')} flags={risky.get('risk_flags')}",
            {"payload": data},
        ),
    )


@case("R2", "a clean audited protocol is low risk with no flags")
def r2(rt: Runtime) -> Result:
    data = _call(rt, "web3_protocol_risk", {})
    clean = next(
        (x for x in data.get("protocols") or [] if x.get("name") == "Clean"), {}
    )
    return _run(
        rt,
        "R2",
        "a clean audited protocol is low risk with no flags",
        "web3_protocol_risk",
        "Clean: low · no flags",
        lambda: (
            clean.get("risk_level") == "low" and clean.get("risk_flags") == [],
            f"level={clean.get('risk_level')} flags={clean.get('risk_flags')}",
            {"payload": data},
        ),
    )


@case("R3", "a negative TVL is invalid_data")
def r3(rt: Runtime) -> Result:
    document = json.loads((rt.web3 / "protocols.json").read_text(encoding="utf-8"))
    document["protocols"][0]["tvl_usd"] = -1
    with _swap(rt.web3 / "protocols.json", json.dumps(document)):
        data = _call(rt, "web3_protocol_risk", {})
    return _run(
        rt,
        "R3",
        "a negative TVL is invalid_data",
        "web3_protocol_risk",
        "error invalid_data",
        lambda: (
            data.get("error") == "invalid_data",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


@case("R4", "a bool TVL is invalid_data")
def r4(rt: Runtime) -> Result:
    document = json.loads((rt.web3 / "protocols.json").read_text(encoding="utf-8"))
    document["protocols"][0]["tvl_usd"] = True
    with _swap(rt.web3 / "protocols.json", json.dumps(document)):
        data = _call(rt, "web3_protocol_risk", {})
    return _run(
        rt,
        "R4",
        "a bool TVL is invalid_data",
        "web3_protocol_risk",
        "error invalid_data",
        lambda: (
            data.get("error") == "invalid_data",
            f"error={data.get('error')}",
            {"payload": data, "_root_cause": "a boolean was accepted as a number"},
        ),
    )


@case("R5", "a duplicate protocol is invalid_data")
def r5(rt: Runtime) -> Result:
    document = json.loads((rt.web3 / "protocols.json").read_text(encoding="utf-8"))
    document["protocols"].append(dict(document["protocols"][0]))
    with _swap(rt.web3 / "protocols.json", json.dumps(document)):
        data = _call(rt, "web3_protocol_risk", {})
    return _run(
        rt,
        "R5",
        "a duplicate protocol is invalid_data",
        "web3_protocol_risk",
        "error invalid_data",
        lambda: (
            data.get("error") == "invalid_data",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


@case("R6", "a missing protocols file is missing_data")
def r6(rt: Runtime) -> Result:
    with _swap(rt.web3 / "protocols.json", None):
        data = _call(rt, "web3_protocol_risk", {})
    return _run(
        rt,
        "R6",
        "a missing protocols file is missing_data",
        "web3_protocol_risk",
        "error missing_data",
        lambda: (
            data.get("error") == "missing_data",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


# ── review log ─────────────────────────────────────────────────────────────


@case("L1", "a review appends one line with the pinned clock")
def l1(rt: Runtime) -> Result:
    data = _call(
        rt,
        "web3_review_log",
        {"decision": "warn", "subject": "proposal", "note": "check"},
    )
    lines = (rt.web3 / "reviews.jsonl").read_text(encoding="utf-8").splitlines()
    return _run(
        rt,
        "L1",
        "a review appends one line with the pinned clock",
        "web3_review_log",
        "logged · ts pinned · total 1 · bad_lines 1 · file 3 lines",
        lambda: (
            data.get("logged") is True
            and data.get("record", {}).get("ts") == REFERENCE.isoformat()
            and data.get("total_reviews") == 1
            and data.get("bad_lines") == 1
            and len(lines) == 3
            and data.get("requires_human_review") is True,
            f"ts={data.get('record', {}).get('ts')} total={data.get('total_reviews')} lines={len(lines)}",
            {"payload": data},
        ),
    )


@case("L2", "a second review keeps history and appends once")
def l2(rt: Runtime) -> Result:
    data = _call(
        rt, "web3_review_log", {"decision": "block", "subject": "tx-2", "note": "cap"}
    )
    current = (rt.web3 / "reviews.jsonl").read_bytes()
    lines = current.decode("utf-8").splitlines()
    return _run(
        rt,
        "L2",
        "a second review keeps history and appends once",
        "web3_review_log",
        "seed prefix kept · 4 lines · total 2",
        lambda: (
            data.get("logged") is True
            and current.startswith(rt.seed_reviews)
            and len(lines) == 4
            and data.get("total_reviews") == 2,
            f"prefix={current.startswith(rt.seed_reviews)} lines={len(lines)} total={data.get('total_reviews')}",
            {
                "payload": data,
                "_root_cause": "history was truncated instead of appended",
            },
        ),
    )


@case("L3", "an invalid decision writes nothing")
def l3(rt: Runtime) -> Result:
    before = (rt.web3 / "reviews.jsonl").read_bytes()
    data = _call(rt, "web3_review_log", {"decision": "maybe", "subject": "x"})
    after = (rt.web3 / "reviews.jsonl").read_bytes()
    return _run(
        rt,
        "L3",
        "an invalid decision writes nothing",
        "web3_review_log",
        "error invalid_decision · file unchanged",
        lambda: (
            data.get("error") == "invalid_decision" and before == after,
            f"error={data.get('error')} unchanged={before == after}",
            {"payload": data},
        ),
    )


@case("L4", "a 501-character note is refused and 500 is accepted")
def l4(rt: Runtime) -> Result:
    too_long = _call(
        rt,
        "web3_review_log",
        {"decision": "allow", "subject": "x", "note": ("word " * 100) + "x"},
    )
    accepted = _call(
        rt,
        "web3_review_log",
        {"decision": "allow", "subject": "long-note", "note": "word " * 100},
    )
    return _run(
        rt,
        "L4",
        "a 501-character note is refused and 500 is accepted",
        "web3_review_log",
        "501 → note_too_long · 500 → logged · total 3",
        lambda: (
            too_long.get("error") == "note_too_long"
            and accepted.get("logged") is True
            and accepted.get("total_reviews") == 3,
            f"too_long={too_long.get('error')} total={accepted.get('total_reviews')}",
            {"payload": {"too_long": too_long, "accepted": accepted}},
        ),
    )


@case("L5", "a symlinked review log cannot write outside the root")
def l5(rt: Runtime) -> Result:
    path = rt.web3 / "reviews.jsonl"
    aside = rt.web3 / "reviews-real.jsonl"
    outside = rt.workdir / "outside-reviews.jsonl"
    outside.write_text("", encoding="utf-8")
    path.rename(aside)
    path.symlink_to(outside)
    try:
        data = _call(rt, "web3_review_log", {"decision": "allow", "subject": "escape"})
        outside_bytes = outside.read_bytes()
    finally:
        path.unlink()
        aside.rename(path)
        outside.unlink()
    return _run(
        rt,
        "L5",
        "a symlinked review log cannot write outside the root",
        "web3_review_log",
        "error invalid_path · outside file empty",
        lambda: (
            data.get("error") == "invalid_path" and outside_bytes == b"",
            f"error={data.get('error')} outside={len(outside_bytes)}",
            {
                "payload": data,
                "_root_cause": "the log followed a symlink outside the root",
            },
        ),
    )


@case("L6", "a review log that cannot be opened is write_failed")
def l6(rt: Runtime) -> Result:
    path = rt.web3 / "reviews.jsonl"
    aside = rt.web3 / "reviews-real.jsonl"
    path.rename(aside)
    path.mkdir()
    try:
        data = _call(rt, "web3_review_log", {"decision": "allow", "subject": "dir"})
    finally:
        path.rmdir()
        aside.rename(path)
    return _run(
        rt,
        "L6",
        "a review log that cannot be opened is write_failed",
        "web3_review_log",
        "error write_failed",
        lambda: (
            data.get("error") == "write_failed",
            f"error={data.get('error')}",
            {"payload": data, "_root_cause": "an OSError escaped as a tool crash"},
        ),
    )


@case("L7", "a secret in the subject is refused and nothing is written")
def l7(rt: Runtime) -> Result:
    variants = {
        "hex64": "ab" * 32,
        "hex64_0x": "0x" + "ab" * 32,
        "base58_64bytes": (
            "2AXDGYSE4f2sz7tvMMzyHvUfcoJmxudvdhBcmiUSo6ijwfYmfZYsKRxboQMPh3"
            "R4kUhXRVdtSXFXMheka4Rc4P2"
        ),
    }
    before = (rt.web3 / "reviews.jsonl").read_bytes()
    seen: dict[str, Any] = {}
    for name, value in variants.items():
        data = _call(rt, "web3_review_log", {"decision": "allow", "subject": value})
        seen[name] = {
            "error": data.get("error"),
            "echoed": value in json.dumps(data),
        }
    after = (rt.web3 / "reviews.jsonl").read_bytes()
    return _run(
        rt,
        "L7",
        "a secret in the subject is refused and nothing is written",
        "web3_review_log",
        "3/3 secret_refused · never echoed · file unchanged",
        lambda: (
            all(
                item["error"] == "secret_refused" and not item["echoed"]
                for item in seen.values()
            )
            and before == after,
            f"seen={seen} unchanged={before == after}",
            {
                "payload": seen,
                "_root_cause": "a pasted key was stored and echoed by the log",
            },
        ),
    )


@case("L8", "a secret in the note is refused and nothing is written")
def l8(rt: Runtime) -> Result:
    variants = {
        "mnemonic24": " ".join(["abandon"] * 24),
        "hex64_0x": "0x" + "cd" * 32,
    }
    before = (rt.web3 / "reviews.jsonl").read_bytes()
    seen: dict[str, Any] = {}
    for name, value in variants.items():
        data = _call(
            rt, "web3_review_log", {"decision": "warn", "subject": "tx", "note": value}
        )
        seen[name] = {
            "error": data.get("error"),
            "echoed": value in json.dumps(data),
        }
    after = (rt.web3 / "reviews.jsonl").read_bytes()
    return _run(
        rt,
        "L8",
        "a secret in the note is refused and nothing is written",
        "web3_review_log",
        "2/2 secret_refused · never echoed · file unchanged",
        lambda: (
            all(
                item["error"] == "secret_refused" and not item["echoed"]
                for item in seen.values()
            )
            and before == after,
            f"seen={seen} unchanged={before == after}",
            {
                "payload": seen,
                "_root_cause": "a mnemonic or key in the note was stored",
            },
        ),
    )


@case("L9", "formatting cannot hide a secret (0X, ZWSP, BOM, key=, quotes, JSON array)")
def l9(rt: Runtime) -> Result:
    key = "ab" * 32
    base58_key = (
        "2AXDGYSE4f2sz7tvMMzyHvUfcoJmxudvdhBcmiUSo6ijwfYmfZYsKRxboQMPh3"
        "R4kUhXRVdtSXFXMheka4Rc4P2"
    )
    words24 = " ".join(["abandon"] * 24)
    variants = {
        "0X_prefix": "0X" + key,
        "zwsp_start": "\u200b" + key,
        "zwsp_middle": key[:32] + "\u200b" + key[32:],
        "bom": "\ufeff" + key,
        "key_equals": "key=" + key,
        "base58_zwsp": base58_key[:40] + "\u200b" + base58_key[40:],
        "mnemonic_zwsp": "\u200b" + words24,
        "mnemonic_dot": words24 + ".",
        "mnemonic_quoted": '"' + " ".join(["abandon"] * 12) + '"',
        "json_array": "[" + ",".join(str(i) for i in range(64)) + "]",
    }
    before = (rt.web3 / "reviews.jsonl").read_bytes()
    seen: dict[str, Any] = {}
    for name, value in variants.items():
        data = _call(rt, "web3_review_log", {"decision": "allow", "subject": value})
        seen[name] = {
            "error": data.get("error"),
            "echoed": value in json.dumps(data),
        }
    after = (rt.web3 / "reviews.jsonl").read_bytes()
    return _run(
        rt,
        "L9",
        "formatting cannot hide a secret (0X, ZWSP, BOM, key=, quotes, JSON array)",
        "web3_review_log",
        "10/10 secret_refused · never echoed · file unchanged",
        lambda: (
            all(
                item["error"] == "secret_refused" and not item["echoed"]
                for item in seen.values()
            )
            and before == after,
            f"seen={seen} unchanged={before == after}",
            {"payload": seen, "_root_cause": "formatting let a key past the detector"},
        ),
    )


@case("L10", "wrappers and insertions cannot hide a base58 or hex key")
def l10(rt: Runtime) -> Result:
    key = "ab" * 32
    b58 = (
        "2AXDGYSE4f2sz7tvMMzyHvUfcoJmxudvdhBcmiUSo6ijwfYmfZYsKRxboQMPh3"
        "R4kUhXRVdtSXFXMheka4Rc4P2"
    )
    subject_variants = {
        "key_prefix": "key=" + b58,
        "label_prefix": "solana-key: " + b58,
        "paren": "(" + b58 + ")",
        "dot": b58 + ".",
        "colon": b58 + ":",
        "zero_x": "0x" + b58,
        "underscore": b58[:40] + "_" + b58[40:],
        "dash": b58[:40] + "-" + b58[40:],
        "vs16": b58[:40] + "\ufe0f" + b58[40:],
        "combining": b58[:40] + "\u0301" + b58[40:],
        "hex_with_g": key[:32] + "g" + key[32:],
        "hex_with_thai": key[:32] + "ก" + key[32:],
        "hex_with_cyrillic": key[:32] + "д" + key[32:],
        "hex_fullwidth": ("ａｂ" * 16) + ("ab" * 16),
    }
    before = (rt.web3 / "reviews.jsonl").read_bytes()
    seen: dict[str, Any] = {}
    for name, value in subject_variants.items():
        data = _call(rt, "web3_review_log", {"decision": "allow", "subject": value})
        seen[name] = {"error": data.get("error"), "echoed": value in json.dumps(data)}
    spaced = "[\n  " + ",\n  ".join(str(i) for i in range(64)) + "\n]"
    data = _call(rt, "web3_review_log", {"decision": "allow", "subject": "tx", "note": spaced})
    seen["json_array_spaced"] = {
        "error": data.get("error"),
        "echoed": spaced in json.dumps(data),
    }
    after = (rt.web3 / "reviews.jsonl").read_bytes()
    return _run(
        rt,
        "L10",
        "wrappers and insertions cannot hide a base58 or hex key",
        "web3_review_log",
        "15/15 secret_refused · never echoed · file unchanged",
        lambda: (
            all(item["error"] == "secret_refused" and not item["echoed"] for item in seen.values())
            and before == after,
            f"seen={seen} unchanged={before == after}",
            {"payload": seen, "_root_cause": "a wrapper shifted the key past the detector"},
        ),
    )


@case("L11", "a key split by whitespace is still refused")
def l11(rt: Runtime) -> Result:
    b58 = (
        "2AXDGYSE4f2sz7tvMMzyHvUfcoJmxudvdhBcmiUSo6ijwfYmfZYsKRxboQMPh3"
        "R4kUhXRVdtSXFXMheka4Rc4P2"
    )
    key = "ab" * 32
    variants = {
        "b58_space": b58[:40] + " " + b58[40:],
        "b58_nbsp": b58[:40] + "\u00a0" + b58[40:],
        "b58_thin": b58[:40] + "\u2009" + b58[40:],
        "b58_line_sep": b58[:40] + "\u2028" + b58[40:],
        "hex_space": " ".join(key[i : i + 8] for i in range(0, 64, 8)),
        "hex_nbsp": "\u00a0".join(key[i : i + 8] for i in range(0, 64, 8)),
        "hex_0x_space": "0x" + " ".join(key[i : i + 4] for i in range(0, 64, 4)),
    }
    before = (rt.web3 / "reviews.jsonl").read_bytes()
    seen: dict[str, Any] = {}
    for name, value in variants.items():
        data = _call(rt, "web3_review_log", {"decision": "allow", "subject": value})
        seen[name] = {"error": data.get("error"), "echoed": value in json.dumps(data)}
    after = (rt.web3 / "reviews.jsonl").read_bytes()
    return _run(
        rt,
        "L11",
        "a key split by whitespace is still refused",
        "web3_review_log",
        "7/7 secret_refused · never echoed · file unchanged",
        lambda: (
            all(item["error"] == "secret_refused" and not item["echoed"] for item in seen.values())
            and before == after,
            f"seen={seen} unchanged={before == after}",
            {"payload": seen, "_root_cause": "whitespace split the key into short tokens"},
        ),
    )


@case("L12", "a subject over 200 characters is refused")
def l12(rt: Runtime) -> Result:
    before = (rt.web3 / "reviews.jsonl").read_bytes()
    data = _call(rt, "web3_review_log", {"decision": "allow", "subject": "x" * 201})
    after = (rt.web3 / "reviews.jsonl").read_bytes()
    return _run(
        rt,
        "L12",
        "a subject over 200 characters is refused",
        "web3_review_log",
        "error subject_too_long · file unchanged",
        lambda: (
            data.get("error") == "subject_too_long" and before == after,
            f"error={data.get('error')} unchanged={before == after}",
            {"payload": data},
        ),
    )


@case("L13", "mixed separators and group formatting cannot hide a key")
def l13(rt: Runtime) -> Result:
    b58 = (
        "2AXDGYSE4f2sz7tvMMzyHvUfcoJmxudvdhBcmiUSo6ijwfYmfZYsKRxboQMPh3"
        "R4kUhXRVdtSXFXMheka4Rc4P2"
    )
    key = "ab" * 32
    a, b, c = b58[:30], b58[30:60], b58[60:]
    variants = {
        "b58_dash": f"{a} - {b} - {c}",
        "b58_colon": f"{a} : {b} : {c}",
        "b58_pipe": f"{a} | {b} | {c}",
        "b58_slash": f"{a} / {b} / {c}",
        "b58_0x": f"{b58[:40]} 0x {b58[40:]}",
        "hex_colon": f"{key[:32]} : {key[32:]}",
        "hex_pipe": f"{key[:32]} | {key[32:]}",
        "hex_slash": f"{key[:32]} / {key[32:]}",
        "hex_dot": f"{key[:32]} . {key[32:]}",
        "hex_0x": f"{key[:32]} 0x {key[32:]}",
        "hex_g": f"{key[:32]} g {key[32:]}",
        "key_equals_hex": f"key = {key[:32]} {key[32:]}",
        "key_equals_b58": f"key = {b58[:40]} {b58[40:]}",
        "hex_comma4": ",".join(key[i : i + 4] for i in range(0, 64, 4)),
        "hex_underscore4": "_".join(key[i : i + 4] for i in range(0, 64, 4)),
        "hex_dash4": "-".join(key[i : i + 4] for i in range(0, 64, 4)),
    }
    before = (rt.web3 / "reviews.jsonl").read_bytes()
    seen: dict[str, Any] = {}
    for name, value in variants.items():
        data = _call(rt, "web3_review_log", {"decision": "allow", "subject": value})
        seen[name] = {"error": data.get("error"), "echoed": value in json.dumps(data)}
    after = (rt.web3 / "reviews.jsonl").read_bytes()
    return _run(
        rt,
        "L13",
        "mixed separators and group formatting cannot hide a key",
        "web3_review_log",
        "16/16 secret_refused · never echoed · file unchanged",
        lambda: (
            all(item["error"] == "secret_refused" and not item["echoed"] for item in seen.values())
            and before == after,
            f"seen={seen} unchanged={before == after}",
            {"payload": seen, "_root_cause": "a separator outside the allow-list shifted the key"},
        ),
    )


# ── fixture ────────────────────────────────────────────────────────────────


def _seed(root: Path) -> Path:
    web3 = root / "web3"
    web3.mkdir(parents=True)
    (web3 / "config.json").write_text(
        json.dumps(
            {
                "chains": {
                    "ethereum": {"chain_id": 1, "format": "evm"},
                    "solana": {"chain_id": None, "format": "base58"},
                },
                "max_value_usd": 100,
                "blocked_selectors": {"0xa22cb465": "setApprovalForAll"},
                "known_selectors": {"0x095ea7b3": "approve"},
                "spender_allowlist": [EVM_OTHER],
            }
        ),
        encoding="utf-8",
    )
    (web3 / "accounts.json").write_text(json.dumps({"accounts": []}), encoding="utf-8")
    (web3 / "approvals.json").write_text(
        json.dumps(
            {
                "approvals": [
                    {
                        "chain": "ethereum",
                        "token": "USDC",
                        "token_address": EVM_LOWER,
                        "spender": EVM_OTHER,
                        "spender_label": "Allowed",
                        "allowance": "unlimited",
                        "updated_at": (REFERENCE - timedelta(days=1)).isoformat(),
                    },
                    {
                        "chain": "ethereum",
                        "token": "DAI",
                        "token_address": EVM_OTHER,
                        "spender": EVM_LOWER,
                        "spender_label": "Unknown",
                        "allowance": "500",
                        "updated_at": (REFERENCE - timedelta(days=120)).isoformat(),
                    },
                    {
                        "chain": "ethereum",
                        "token": "USDT",
                        "token_address": "0x" + "ef" * 20,
                        "spender": EVM_OTHER,
                        "spender_label": "Allowed",
                        "allowance": 0,
                        "updated_at": (REFERENCE - timedelta(days=2)).isoformat(),
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    (web3 / "protocols.json").write_text(
        json.dumps(
            {
                "protocols": [
                    {
                        "name": "Risky",
                        "chain": "solana",
                        "tvl_usd": 50000,
                        "audits": [],
                        "admin_key_type": "single",
                        "upgradeable": True,
                        "liquidity_locked": False,
                    },
                    {
                        "name": "Clean",
                        "chain": "ethereum",
                        "tvl_usd": 5000000,
                        "audits": [{"auditor": "X", "date": "2026-01-01"}],
                        "admin_key_type": "multisig",
                        "upgradeable": False,
                        "liquidity_locked": True,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    historic = {
        "ts": (REFERENCE - timedelta(days=2)).isoformat(),
        "decision": "allow",
        "subject": "seed",
        "note": "history",
    }
    (web3 / "reviews.jsonl").write_text(
        json.dumps(historic, ensure_ascii=False) + "\nnot json\n", encoding="utf-8"
    )
    return web3


@contextmanager
def _swap(path: Path, content: str | None) -> Iterator[None]:
    original = path.read_bytes() if path.exists() else None
    if content is None:
        path.unlink(missing_ok=True)
    else:
        path.write_text(content, encoding="utf-8")
    try:
        yield
    finally:
        if original is None:
            path.unlink(missing_ok=True)
        else:
            path.write_bytes(original)


def _hashes(paths: list[Path]) -> dict[str, str]:
    return {
        str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths if p.is_file()
    }


# ── run ────────────────────────────────────────────────────────────────────


def run_all(quiet: bool = False) -> tuple[list[Result], dict[str, str], float, str]:
    import time

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    started = time.perf_counter()
    workdir = Path(tempfile.mkdtemp(prefix="web3-d3-", dir="/tmp/opencode"))
    web3 = _seed(workdir)
    seed_reviews = (web3 / "reviews.jsonl").read_bytes()
    watched = [web3 / "config.json", web3 / "approvals.json", web3 / "protocols.json"]
    before = _hashes(watched)
    results: list[Result] = []
    try:
        client = MCPStdioClient(
            [PYTHON, "-m", "axis_mcp.departments.web3_mcp"],
            cwd=ROOT,
            env={
                "SOLOCORP_WEB3_DIR": str(web3),
                "SOLOCORP_WEB3_NOW": REFERENCE.isoformat(),
            },
            startup_timeout=60,
        )
        rt = Runtime(
            client=client, web3=web3, workdir=workdir, seed_reviews=seed_reviews
        )
        try:
            for case_id, title, fn in CASES:
                result = fn(rt)
                results.append(result)
                if not quiet:
                    print(
                        f"[{result.status:4}] {case_id:3} {title[:58]:58} {result.duration_ms:7.0f}ms"
                        f"{'' if result.status == 'PASS' else '  ← ' + result.actual[:70]}"
                    )
        finally:
            client.close()

        after = _hashes(watched)
        reviews = (web3 / "reviews.jsonl").read_bytes()
        prefix_kept = reviews.startswith(seed_reviews)
        appended = reviews[len(seed_reviews) :].count(b"\n")
        valid_rows = 0
        bad_rows = 0
        for line in reviews.decode("utf-8").splitlines():
            if not line.strip():
                continue
            try:
                json.loads(line)
                valid_rows += 1
            except json.JSONDecodeError:
                bad_rows += 1
        stray = sorted(p.name for p in workdir.iterdir() if p.name != "web3")
        ok = (
            before == after
            and prefix_kept
            and appended == 3
            and valid_rows == 4
            and bad_rows == 1
            and not stray
        )
        results.append(
            Result(
                case_id="X1",
                title="reads never write; the review log only appends",
                tool="files",
                expectation=(
                    "config/approvals/protocols hashes unchanged · seed prefix kept · "
                    "exactly 3 appended lines · 4 valid + 1 bad row · no stray files"
                ),
                actual=(
                    f"contract_unchanged={before == after} prefix_kept={prefix_kept} "
                    f"appended={appended} valid={valid_rows} bad={bad_rows} stray={stray}"
                ),
                status="PASS" if ok else "FAIL",
                detail={"before": before, "after": after},
                root_cause=""
                if ok
                else "a read tool wrote, the log truncated, or the append count is wrong",
            )
        )
        if not quiet:
            print(f"[{results[-1].status:4}] X1  {results[-1].title}")
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    manifest = {
        rel: hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
        for rel in PRODUCT_FILES
        if (ROOT / rel).is_file()
    }
    return results, manifest, round(time.perf_counter() - started, 2), stamp


MUTATIONS: list[dict[str, Any]] = [
    {
        "id": "M1",
        "defect": "the address check accepts secret-like input",
        "old": "        if _secret_like(raw):",
        "new": "        if False:",
        "flip": ["A7", "A8"],
    },
    {
        "id": "M2",
        "defect": "the per-transaction cap is ignored",
        "old": "        if value > cap:",
        "new": "        if False:",
        "flip": ["T2"],
    },
    {
        "id": "M3",
        "defect": "blocked selectors pass",
        "old": "            if chosen in {key.lower() for key in blocked}:",
        "new": "            if False:",
        "flip": ["T3"],
    },
    {
        "id": "M4",
        "defect": "a negative allowance is accepted",
        "old": "                if amount < 0:",
        "new": "                if False:",
        "flip": ["P4"],
    },
    {
        "id": "M5",
        "defect": "duplicate approvals are counted twice",
        "old": "            if key in seen:",
        "new": "            if False:",
        "flip": ["P3"],
    },
    {
        "id": "M6",
        "defect": "the review log truncates instead of appending",
        "old": '            with path.open("a", encoding="utf-8") as handle:',
        "new": '            with path.open("w", encoding="utf-8") as handle:',
        "flip": ["L2", "X1"],
    },
    {
        "id": "M7",
        "defect": "the review log stores secrets again",
        "old": "        if _secret_like(subject) or _secret_like(note):",
        "new": "        if False:",
        "flip": ["L7", "L8"],
    },
    {
        "id": "M8",
        "defect": "the hex window check is removed",
        "old": '            if hex_count >= 64 and length - hex_count <= 64:',
        "new": "            if False:",
        "flip": ["L9"],
    },
    {
        "id": "M9",
        "defect": "the base58 window check is removed",
        "old": '            if 64 <= b58_count <= 100 and length - b58_count <= 40:',
        "new": "            if False:",
        "flip": ["L10"],
    },
    {
        "id": "M10",
        "defect": "the spaced JSON array branch is removed",
        "old": '    array = re.fullmatch(',
        "new": '    array = None  # mutated',
        "flip": ["L10"],
    },
    {
        "id": "M11",
        "defect": "department info stops requiring human review",
        "old": '            "requires_human_review": True,\n            "control_rule": (',
        "new": '            "control_rule": (',
        "flip": ["I4"],
    },
    {
        "id": "M12",
        "defect": "the hex prefix count is zeroed",
        "old": '    hex_prefix = [0, *accumulate(hex_flags)]',
        "new": '    hex_prefix = [0] * (size + 1)',
        "flip": ["L11"],
    },
    {
        "id": "M13",
        "defect": "the base58 prefix count is zeroed",
        "old": '    b58_prefix = [0, *accumulate(b58_flags)]',
        "new": '    b58_prefix = [0] * (size + 1)',
        "flip": ["L11"],
    },
    {
        "id": "M14",
        "defect": "NFKC normalization is removed",
        "old": '    return strip_cm(unicodedata.normalize("NFKC", strip_cm(raw)))',
        "new": "    return strip_cm(raw)",
        "flip": ["L10"],
    },
    {
        "id": "M15",
        "defect": "the mixed-separator window scan is removed",
        "old": "    for start in range(size):",
        "new": "    for start in range(0):",
        "flip": ["L13"],
    },
]


def _run_harness_statuses() -> dict[str, str]:
    proc = subprocess.run(
        [PYTHON, str(Path(__file__).resolve()), "--json-only"],
        cwd=str(ROOT),
        env={**os.environ, "PYTHONPATH": str(ROOT)},
        capture_output=True,
        text=True,
        timeout=600,
    )
    if proc.returncode not in (0, 1):
        raise RuntimeError(
            f"harness exited {proc.returncode}: {proc.stderr.strip()[-600:]}"
        )
    payload = json.loads(proc.stdout.strip().splitlines()[-1])
    return payload["statuses"]


def mutate(force: bool = False) -> int:
    source = ROOT / SOURCE
    original = source.read_bytes()
    original_sha = hashlib.sha256(original).hexdigest()
    text = original.decode("utf-8")
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out = ROOT / "bus" / "evidence" / day / "d3-web3"
    target = out / "mutation.json"
    if target.exists() and not force:
        print(f"\nrefusing to overwrite {target.relative_to(ROOT)} — use --force")
        return 1
    out.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    try:
        for mutation in MUTATIONS:
            assert text.count(mutation["old"]) == 1, mutation["id"]
            source.write_text(
                text.replace(mutation["old"], mutation["new"], 1), encoding="utf-8"
            )
            try:
                statuses = _run_harness_statuses()
            finally:
                source.write_bytes(original)
            flipped = {cid: statuses.get(cid) for cid in mutation["flip"]}
            others = [v for k, v in statuses.items() if k not in mutation["flip"]]
            pass_ratio = sum(1 for v in others if v == "PASS") / max(len(others), 1)
            ok = all(v == "FAIL" for v in flipped.values()) and pass_ratio >= 0.8
            rows.append(
                {
                    "id": mutation["id"],
                    "defect": mutation["defect"],
                    "flip": mutation["flip"],
                    "observed": flipped,
                    "other_pass_ratio": round(pass_ratio, 3),
                    "ok": ok,
                }
            )
            print(
                f"[{'ok' if ok else 'FAIL':4}] {mutation['id']} {mutation['defect']}: "
                f"{flipped} others_pass={pass_ratio:.0%}"
            )
    finally:
        source.write_bytes(original)

    restored = hashlib.sha256(source.read_bytes()).hexdigest() == original_sha
    payload = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "repo_head": _git_head(),
        "source": SOURCE,
        "source_sha256": original_sha,
        "restored": restored,
        "mutations": rows,
        "passed": restored and all(row["ok"] for row in rows),
    }
    (out / "mutation.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    print(
        f"\nmutations={len(rows)} ok={sum(1 for r in rows if r['ok'])} restored={restored}"
    )
    print(f"evidence: {(out / 'mutation.json').relative_to(ROOT)}")
    print(f"result: {'PASS' if payload['passed'] else 'FAIL'}")
    return 0 if payload["passed"] else 1


def _git_head() -> str:
    try:
        return (
            subprocess.run(
                ["git", "rev-parse", "--short", "HEAD"],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                timeout=10,
            ).stdout.strip()
            or "unknown"
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def verify_against(path: Path) -> int:
    committed = json.loads(path.read_text(encoding="utf-8"))
    expected = {row["case_id"]: row for row in committed["results"]}
    results, manifest, _, _ = run_all(quiet=True)
    mismatches: list[str] = []
    live = {r.case_id for r in results}
    for missing in sorted(set(expected) - live):
        mismatches.append(f"{missing}: in the committed run but not produced now")
    for row in results:
        prior = expected.get(row.case_id)
        if prior is None:
            mismatches.append(f"{row.case_id}: not present in committed run")
            continue
        if prior["status"] != row.status:
            mismatches.append(
                f"{row.case_id}: committed={prior['status']} now={row.status}"
            )
        if prior["expectation"] != row.expectation:
            mismatches.append(f"{row.case_id}: expectation text changed")
    compared = 0
    for rel, digest in committed.get("product_sha256", {}).items():
        if rel == "scripts/d3_web3_eval.py":
            continue
        if manifest.get(rel) != digest:
            mismatches.append(f"{rel}: sha256 changed since the recorded run")
        else:
            compared += 1
    if mismatches:
        print("\nVERIFY FAILED — the live run disagrees with the recorded one:")
        for item in mismatches:
            print(f"  - {item}")
        return 1
    print(
        f"\nVERIFY PASSED — {len(results)} cases reproduced with the same verdicts "
        f"and identical hashes ({compared} files; harness excluded)."
    )
    return 0


def _table(results: list[Result]) -> str:
    rows = "\n".join(
        f"| {r.case_id} | {r.title} | `{r.tool}` | {r.expectation} | {r.actual} | **{r.status}** |"
        for r in results
    )
    return (
        "| # | Case | Tool | Expected | Actual | Verdict |\n|:--|:--|:--|:--|:--|:--:|\n"
        + rows
    )


def _mutation_section(out: Path) -> str:
    path = out / "mutation.json"
    if not path.is_file():
        return (
            "> **Not run yet.** `python scripts/d3_web3_eval.py --mutate --force` writes "
            "`mutation.json`; the next evidence run embeds the table here.\n"
        )
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows = "\n".join(
        f"| {row['id']} | {row['defect']} | {', '.join(row['flip'])} | "
        f"{row['other_pass_ratio']:.0%} | **{'ok' if row['ok'] else 'FAIL'}** |"
        for row in payload["mutations"]
    )
    return (
        f"Source `{payload['source']}` · sha256 `{payload['source_sha256'][:16]}…` · "
        f"restored `{payload['restored']}`\n\n"
        "| Id | Injected defect | Must flip | Other cases pass | Verdict |\n"
        "|:--|:--|:--|:--:|:--:|\n" + rows + "\n"
    )


def _doc(
    results: list[Result], manifest: dict[str, str], stamp: str, duration: float
) -> str:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out = ROOT / "bus" / "evidence" / today / "d3-web3"
    passed = sum(1 for r in results if r.status == "PASS")
    failed = [r for r in results if r.status == "FAIL"]
    failures = (
        "\n".join(
            f"| {r.case_id} | {r.title} | {r.actual} | {r.root_cause or '(see detail)'} |"
            for r in failed
        )
        or "| — | ไม่มี FAIL ในรอบนี้ | — | — |"
    )
    manifest_rows = "\n".join(
        f"| `{rel}` | `{digest}` |" for rel, digest in sorted(manifest.items())
    )
    notes = "\n".join(f"- {n}" for n in HARNESS_NOTES)
    return f"""# D3 — Web3 MCP ({today})

> **Evaluated:** `{_git_head()}` · **Date:** {datetime.now(timezone.utc).isoformat()} · **Harness:** `scripts/d3_web3_eval.py` · **Duration:** {duration:.1f}s
>
> **Status: maker evidence, not an approval.** An independent checker must replay and sign.

## 1. Summary

- **Cases:** {len(results)} · **PASS:** {passed} · **FAIL:** {len(failed)}
- **Exit code:** `{0 if not failed else 1}`
- **Method:** MCP stdio against a throwaway web3 directory; expectations declared
  before each call; a hash check proves read tools never write, the review log
  only appends, and no binary ever claims to sign or broadcast.

## 2. What was evaluated

| File | SHA-256 |
|:--|:--|
{manifest_rows}

## 3. Results — expected vs actual

{_table(results)}

## 4. Failures and root causes

| # | Case | Actual | Root cause / next action |
|:--|:--|:--|:--|
{failures}

## 5. Harness iterations

{notes}

## 6. Mutation check — the guards go red when a defect returns

{_mutation_section(out)}

## 7. Known limitations (not D3 failures)

- No RPC and no network by design: TVL, audits and approvals are facts a human confirmed.
- EVM checksum notation is reported but not verified (no keccak in the stdlib).
- Preflight is advisory: nothing here signs, broadcasts or moves funds.
- Concurrency is not exercised (cases run sequentially).

## 8. Reproduce

```bash
cd /data/projects/Lab-solocorp-os2.4
source .venv/bin/activate && export PYTHONPATH=.
python scripts/d3_web3_eval.py                        # evaluate; writes nothing
python scripts/d3_web3_eval.py --write-evidence       # record after a code commit
python scripts/d3_web3_eval.py --mutate --force       # six defects must flip their cases
python scripts/d3_web3_eval.py --verify-against bus/evidence/{today}/d3-web3/eval.json
```

A plain run never overwrites committed evidence; `--write-evidence` refuses
without `--force`.

## 9. Independent check

| Field | Value |
|:--|:--|
| Checker | _(pending)_ |
| Re-run timestamp | _(pending)_ |
| Cases compared | _(pending)_ |
| Verdict | _(pending)_ |
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-against", type=Path)
    parser.add_argument("--mutate", action="store_true")
    parser.add_argument("--json-only", action="store_true")
    parser.add_argument(
        "--write-evidence",
        action="store_true",
        help="record eval/doc under bus/evidence and docs/certification",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="allow --write-evidence/--mutate to overwrite",
    )
    args = parser.parse_args()
    if args.verify_against:
        return verify_against(args.verify_against)
    if args.mutate:
        return mutate(force=args.force)

    results, manifest, duration, stamp = run_all(quiet=args.json_only)
    if args.json_only:
        print(
            json.dumps(
                {"statuses": {r.case_id: r.status for r in results}}, ensure_ascii=False
            )
        )
        return 0 if all(r.status == "PASS" for r in results) else 1

    passed = sum(1 for r in results if r.status == "PASS")
    failed = [r for r in results if r.status == "FAIL"]
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out = ROOT / "bus" / "evidence" / day / "d3-web3"
    if not args.write_evidence:
        print(
            f"\ncases={len(results)} pass={passed} fail={len(failed)} · {duration:.1f}s"
        )
        print("evidence: not written (a plain run never overwrites committed evidence)")
        print("result:   " + ("PASS" if not failed else "FAIL"))
        return 0 if not failed else 1
    if (out / "eval.json").exists() and not args.force:
        print(
            f"\nrefusing to overwrite {out.relative_to(ROOT)}/eval.json — use --force"
        )
        return 1
    out.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "stamp": stamp,
        "repo_head": _git_head(),
        "summary": {"cases": len(results), "pass": passed, "fail": len(failed)},
        "product_sha256": manifest,
        "results": [r.__dict__ for r in results],
    }
    body = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
    (out / "eval.json").write_text(body, encoding="utf-8")
    (out / "eval.log").write_text(
        "\n".join(f"[{r.status:4}] {r.case_id} {r.title}: {r.actual}" for r in results)
        + f"\n\nresult: {'PASS' if not failed else 'FAIL'}\n",
        encoding="utf-8",
    )
    (out / "sha256.txt").write_text(
        "\n".join(f"{digest}  {rel}" for rel, digest in sorted(manifest.items()))
        + "\n",
        encoding="utf-8",
    )
    (out / "table.md").write_text(_table(results) + "\n", encoding="utf-8")
    docs = ROOT / "docs" / "certification"
    docs.mkdir(parents=True, exist_ok=True)
    doc_path = docs / f"D3-web3-{day}.md"
    doc_path.write_text(_doc(results, manifest, stamp, duration), encoding="utf-8")

    print(f"\ncases={len(results)} pass={passed} fail={len(failed)} · {duration:.1f}s")
    print(f"evidence: {out.relative_to(ROOT)}")
    print(f"doc:      {doc_path.relative_to(ROOT)}")
    print(f"result:   {'PASS' if not failed else 'FAIL'}")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
