#!/usr/bin/env python3
"""D2 harness for the Web3 MCP — real stdio, temp web3 files, real exit code.

No services and no network: the MCP answers from the web3 contract, so the
harness seeds a throwaway directory (config, approvals, protocols, reviews),
pins the clock, and checks the safe behaviours including the refusal cases
(secret-like input, over-cap value, blocked selector).

Exit 0 only when every check passes. Evidence: bus/evidence/<date>/d2-web3/.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from axis_mcp.departments.mcp_stdio import MCPStdioClient, MCPStdioError  # noqa: E402

PYTHON = sys.executable
REFERENCE = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
EVM_LOWER = "0x" + "ab" * 20
EVM_OTHER = "0x" + "cd" * 20
SOLANA_SYSTEM = "11111111111111111111111111111111"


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
                        "updated_at": "2026-11-30T00:00:00+00:00",
                    }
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
                        "audits": [{"auditor": "X"}],
                        "admin_key_type": "multisig",
                        "upgradeable": False,
                        "liquidity_locked": True,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    (web3 / "reviews.jsonl").write_text("", encoding="utf-8")
    return web3


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep", action="store_true")
    args = parser.parse_args()

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    workdir = Path(tempfile.mkdtemp(prefix="web3-d2-", dir="/tmp/opencode"))
    web3 = _seed(workdir)
    checks: list[dict[str, Any]] = []

    def check(name: str, ok: bool, detail: Any = None) -> None:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    env = {
        "SOLOCORP_WEB3_DIR": str(web3),
        "SOLOCORP_WEB3_NOW": REFERENCE.isoformat(),
    }

    try:
        with MCPStdioClient(
            [PYTHON, "-m", "axis_mcp.departments.web3_mcp"],
            cwd=ROOT,
            env=env,
            startup_timeout=60,
        ) as client:
            tools = client.request("tools/list", {})
            names = sorted(
                item.get("name", "")
                for item in tools.get("tools", [])
                if isinstance(item, dict)
            )
            check(
                "tools_advertised",
                {
                    "web3_department_info",
                    "web3_address_check",
                    "web3_approval_review",
                    "web3_transaction_preflight",
                    "web3_contract_checklist",
                    "web3_protocol_risk",
                    "web3_review_log",
                }
                <= set(names),
                names,
            )

            info = _decode(client.call_tool("web3_department_info", {}))
            check(
                "four_specialists",
                len(info.get("specialists") or []) == 4
                and info.get("head", {}).get("id") == "web3-aywa",
                len(info.get("specialists") or []),
            )

            evm = _decode(
                client.call_tool("web3_address_check", {"address": EVM_LOWER})
            )
            check(
                "evm_valid",
                evm.get("valid") is True and "unchecksummed" in str(evm.get("note")),
                evm.get("note"),
            )

            sol = _decode(
                client.call_tool(
                    "web3_address_check", {"address": SOLANA_SYSTEM, "chain": "solana"}
                )
            )
            sol_bad = _decode(
                client.call_tool(
                    "web3_address_check", {"address": "0OIl", "chain": "solana"}
                )
            )
            check(
                "solana_valid_and_invalid",
                sol.get("valid") is True and sol_bad.get("valid") is False,
                {"valid": sol.get("valid"), "invalid": sol_bad.get("valid")},
            )

            secret = "ab" * 32
            refused = _decode(
                client.call_tool("web3_address_check", {"address": secret})
            )
            check(
                "secret_refused_without_echo",
                refused.get("error") == "secret_refused"
                and secret not in json.dumps(refused),
                refused.get("error"),
            )

            approvals = _decode(client.call_tool("web3_approval_review", {}))
            check(
                "approval_flags",
                approvals.get("totals", {}).get("unlimited") == 1
                and approvals.get("approvals", [{}])[0].get("flags")
                == ["unlimited_allowance"],
                approvals.get("totals"),
            )

            allowed = _decode(
                client.call_tool(
                    "web3_transaction_preflight",
                    {
                        "chain": "ethereum",
                        "to": EVM_OTHER,
                        "value_usd": "10",
                        "selector": "0x095ea7b3",
                        "spender": EVM_OTHER,
                    },
                )
            )
            over_cap = _decode(
                client.call_tool(
                    "web3_transaction_preflight",
                    {"chain": "ethereum", "to": EVM_OTHER, "value_usd": "101"},
                )
            )
            blocked = _decode(
                client.call_tool(
                    "web3_transaction_preflight",
                    {
                        "chain": "ethereum",
                        "to": EVM_OTHER,
                        "value_usd": "1",
                        "selector": "0xa22cb465",
                    },
                )
            )
            check(
                "preflight_decisions",
                allowed.get("decision") == "allow"
                and over_cap.get("decision") == "block"
                and blocked.get("decision") == "block"
                and allowed.get("signed") is False
                and allowed.get("broadcast") is False,
                {
                    "allow": allowed.get("decision"),
                    "cap": over_cap.get("decision"),
                    "selector": blocked.get("decision"),
                },
            )

            checklist = _decode(client.call_tool("web3_contract_checklist", {}))
            check(
                "checklist_sections",
                set((checklist.get("sections") or {}).keys())
                == {"immutability", "access", "upgrade", "audit"}
                and "not an audit" in str(checklist.get("note")),
                list((checklist.get("sections") or {}).keys()),
            )

            risk = _decode(client.call_tool("web3_protocol_risk", {}))
            by_name = {item.get("name"): item for item in risk.get("protocols") or []}
            check(
                "protocol_risk_levels",
                by_name.get("Risky", {}).get("risk_level") == "high"
                and by_name.get("Clean", {}).get("risk_level") == "low",
                {name: item.get("risk_level") for name, item in by_name.items()},
            )

            logged = _decode(
                client.call_tool(
                    "web3_review_log",
                    {
                        "decision": "warn",
                        "subject": "proposal",
                        "note": "check spender",
                    },
                )
            )
            lines = (
                (web3 / "reviews.jsonl")
                .read_text(encoding="utf-8")
                .strip()
                .splitlines()
            )
            check(
                "review_appended",
                logged.get("logged") is True and len(lines) == 1,
                len(lines),
            )

            bad_decision = _decode(
                client.call_tool(
                    "web3_review_log", {"decision": "maybe", "subject": "x"}
                )
            )
            check(
                "invalid_decision_refused",
                bad_decision.get("error") == "invalid_decision",
                bad_decision.get("error"),
            )

            original = (web3 / "config.json").read_bytes()
            (web3 / "config.json").unlink()
            try:
                missing = _decode(
                    client.call_tool("web3_address_check", {"address": EVM_LOWER})
                )
            finally:
                (web3 / "config.json").write_bytes(original)
            check(
                "missing_config_reported",
                missing.get("error") == "missing_data",
                missing.get("error"),
            )

    except (MCPStdioError, OSError) as exc:
        check("harness_completed", False, f"{type(exc).__name__}: {exc}")

    failed = [item for item in checks if not item["ok"]]
    report = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "stamp": stamp,
        "repo_head": _git_head(),
        "workdir": str(workdir),
        "checks": checks,
        "check_count": len(checks),
        "failed": failed,
        "passed": not failed,
    }
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out = ROOT / "bus" / "evidence" / day / "d2-web3"
    out.mkdir(parents=True, exist_ok=True)
    body = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True)
    (out / "eval.json").write_text(body, encoding="utf-8")
    (out / "eval.log").write_text(
        "\n".join(
            f"[{'ok' if c['ok'] else 'FAIL':4}] {c['check']}: {c['detail']}"
            for c in checks
        )
        + f"\n\nresult: {'PASS' if not failed else 'FAIL'}\n",
        encoding="utf-8",
    )

    for item in checks:
        print(f"[{'ok' if item['ok'] else 'FAIL':4}] {item['check']}")
    print(
        f"\n{len(checks) - len(failed)}/{len(checks)} checks passed · workdir={workdir}"
    )
    print(f"evidence: {out.relative_to(ROOT)}")
    print(f"result: {'PASS' if not failed else 'FAIL'}")

    if not failed and not args.keep:
        shutil.rmtree(workdir, ignore_errors=True)
    return 0 if not failed else 1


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


if __name__ == "__main__":
    raise SystemExit(main())
