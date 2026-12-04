"""Web3 MCP — offline review from the web3 contract, never a wallet."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from axis_mcp.departments import web3_mcp

EVM_LOWER = "0x" + "ab" * 20
EVM_OTHER = "0x" + "cd" * 20
SOLANA_SYSTEM = "11111111111111111111111111111111"


@pytest.fixture
def web3(tmp_path, monkeypatch):
    directory = tmp_path / "web3"
    directory.mkdir()
    (directory / "config.json").write_text(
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
    (directory / "approvals.json").write_text(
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
    (directory / "protocols.json").write_text(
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
    (directory / "reviews.jsonl").write_text("", encoding="utf-8")
    monkeypatch.setenv("SOLOCORP_WEB3_DIR", str(directory))
    monkeypatch.setenv("SOLOCORP_WEB3_NOW", "2026-12-01T12:00:00+00:00")
    return directory


def _payload(text: str) -> dict:
    return json.loads(text)


def test_department_info_has_four_specialists_and_hard_stops(web3) -> None:
    data = _payload(web3_mcp.web3_department_info())
    assert data["head"]["id"] == "web3-aywa"
    assert len(data["specialists"]) == 4
    assert any("signing" in item for item in data["hard_stops"])
    assert any("RPC" in item for item in data["hard_stops"])


def test_evm_address_valid_and_unchecksummed(web3) -> None:
    data = _payload(web3_mcp.web3_address_check(EVM_LOWER, "ethereum"))
    assert data["status"] == "ok" and data["valid"] is True
    assert "unchecksummed" in data["note"]
    assert data["requires_human_review"] is True


def test_evm_address_wrong_length_is_invalid(web3) -> None:
    data = _payload(web3_mcp.web3_address_check("0x1234", "ethereum"))
    assert data["status"] == "ok" and data["valid"] is False


def test_solana_address_validates_32_bytes(web3) -> None:
    assert (
        _payload(web3_mcp.web3_address_check(SOLANA_SYSTEM, "solana"))["valid"] is True
    )
    assert _payload(web3_mcp.web3_address_check("0OIl", "solana"))["valid"] is False


def test_private_key_is_refused_without_echo(web3) -> None:
    secret = "ab" * 32
    data = _payload(web3_mcp.web3_address_check(secret, "ethereum"))
    assert data["error"] == "secret_refused"
    assert secret not in json.dumps(data)


def test_mnemonic_is_refused(web3) -> None:
    words = " ".join(["abandon"] * 12)
    data = _payload(web3_mcp.web3_address_check(words, "ethereum"))
    assert data["error"] == "secret_refused"


def test_unknown_chain_is_refused(web3) -> None:
    data = _payload(web3_mcp.web3_address_check(EVM_LOWER, "polygon"))
    assert data["error"] == "unknown_chain"


def test_approval_review_flags_and_totals(web3) -> None:
    data = _payload(web3_mcp.web3_approval_review())
    assert data["totals"] == {
        "approvals": 1,
        "unlimited": 1,
        "unknown_spender": 0,
        "stale": 0,
        "zero": 0,
    }
    assert data["approvals"][0]["flags"] == ["unlimited_allowance"]


def test_approval_unknown_spender_and_stale(web3) -> None:
    document = json.loads((web3 / "approvals.json").read_text(encoding="utf-8"))
    document["approvals"][0]["spender"] = EVM_LOWER
    document["approvals"][0]["updated_at"] = "2026-01-01T00:00:00+00:00"
    (web3 / "approvals.json").write_text(json.dumps(document), encoding="utf-8")
    data = _payload(web3_mcp.web3_approval_review())
    assert set(data["approvals"][0]["flags"]) == {
        "unlimited_allowance",
        "unknown_spender",
        "stale",
    }
    assert data["totals"]["stale"] == 1


def test_approval_duplicate_is_invalid(web3) -> None:
    document = json.loads((web3 / "approvals.json").read_text(encoding="utf-8"))
    document["approvals"].append(dict(document["approvals"][0]))
    (web3 / "approvals.json").write_text(json.dumps(document), encoding="utf-8")
    assert _payload(web3_mcp.web3_approval_review())["error"] == "invalid_data"


def test_approval_negative_allowance_is_invalid(web3) -> None:
    document = json.loads((web3 / "approvals.json").read_text(encoding="utf-8"))
    document["approvals"][0]["allowance"] = -5
    (web3 / "approvals.json").write_text(json.dumps(document), encoding="utf-8")
    assert _payload(web3_mcp.web3_approval_review())["error"] == "invalid_data"


def test_approval_missing_file_is_missing_data(web3) -> None:
    (web3 / "approvals.json").unlink()
    assert _payload(web3_mcp.web3_approval_review())["error"] == "missing_data"


def test_preflight_allows_a_small_known_call(web3) -> None:
    data = _payload(
        web3_mcp.web3_transaction_preflight(
            "ethereum", EVM_OTHER, "10", "0x095ea7b3", EVM_OTHER
        )
    )
    assert data["decision"] == "allow"
    assert data["signed"] is False and data["broadcast"] is False
    assert data["requires_human_review"] is True


def test_preflight_blocks_over_cap(web3) -> None:
    data = _payload(web3_mcp.web3_transaction_preflight("ethereum", EVM_OTHER, "101"))
    assert data["decision"] == "block"
    assert any("cap" in reason for reason in data["reasons"])


def test_preflight_blocks_blocked_selector(web3) -> None:
    data = _payload(
        web3_mcp.web3_transaction_preflight("ethereum", EVM_OTHER, "1", "0xa22cb465")
    )
    assert data["decision"] == "block"


def test_preflight_warns_on_unknown_selector_and_spender(web3) -> None:
    data = _payload(
        web3_mcp.web3_transaction_preflight(
            "ethereum", EVM_OTHER, "1", "0xdeadbeef", EVM_LOWER
        )
    )
    assert data["decision"] == "warn"
    assert len(data["reasons"]) == 2


def test_preflight_rejects_an_invalid_address_and_value(web3) -> None:
    assert (
        _payload(web3_mcp.web3_transaction_preflight("ethereum", "0x12", "1"))["error"]
        == "invalid_address"
    )
    assert (
        _payload(web3_mcp.web3_transaction_preflight("ethereum", EVM_OTHER, "nan"))[
            "error"
        ]
        == "invalid_value"
    )


def test_contract_checklist_is_preparation_not_an_audit(web3) -> None:
    data = _payload(web3_mcp.web3_contract_checklist())
    assert set(data["sections"]) == {"immutability", "access", "upgrade", "audit"}
    assert "not an audit" in data["note"]


def test_protocol_risk_flags_and_levels(web3) -> None:
    data = _payload(web3_mcp.web3_protocol_risk())
    risky = next(item for item in data["protocols"] if item["name"] == "Risky")
    clean = next(item for item in data["protocols"] if item["name"] == "Clean")
    assert risky["risk_level"] == "high"
    assert set(risky["risk_flags"]) == {
        "no_audit",
        "single_admin_key",
        "upgradeable",
        "low_liquidity",
        "liquidity_unlocked",
    }
    assert clean["risk_level"] == "low" and clean["risk_flags"] == []


def test_protocol_negative_tvl_is_invalid(web3) -> None:
    document = json.loads((web3 / "protocols.json").read_text(encoding="utf-8"))
    document["protocols"][0]["tvl_usd"] = -1
    (web3 / "protocols.json").write_text(json.dumps(document), encoding="utf-8")
    assert _payload(web3_mcp.web3_protocol_risk())["error"] == "invalid_data"


def test_review_log_appends_one_line(web3) -> None:
    data = _payload(web3_mcp.web3_review_log("warn", "proposal", "check spender"))
    assert data["logged"] is True
    assert data["record"]["ts"] == "2026-12-01T12:00:00+00:00"
    lines = (web3 / "reviews.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1


def test_review_log_validates(web3) -> None:
    assert (
        _payload(web3_mcp.web3_review_log("maybe", "x"))["error"] == "invalid_decision"
    )
    assert _payload(web3_mcp.web3_review_log("allow", ""))["error"] == "missing_subject"
    assert (
        _payload(web3_mcp.web3_review_log("allow", "x", "n" * 501))["error"]
        == "note_too_long"
    )


def test_missing_config_is_missing_data(web3) -> None:
    (web3 / "config.json").unlink()
    assert _payload(web3_mcp.web3_address_check(EVM_LOWER))["error"] == "missing_data"
    assert _payload(web3_mcp.web3_approval_review())["error"] == "missing_data"


def test_review_log_refuses_a_secret_in_the_subject(web3) -> None:
    for secret in ("ab" * 32, "0x" + "ab" * 32):
        data = _payload(web3_mcp.web3_review_log("allow", secret))
        assert data["error"] == "secret_refused"
        assert secret not in json.dumps(data)
    assert (web3 / "reviews.jsonl").read_bytes() == b""


def test_review_log_refuses_a_mnemonic_in_the_note(web3) -> None:
    words = " ".join(["abandon"] * 24)
    data = _payload(web3_mcp.web3_review_log("warn", "tx", words))
    assert data["error"] == "secret_refused"
    assert words not in json.dumps(data)
    assert (web3 / "reviews.jsonl").read_bytes() == b""


def test_address_check_refuses_0x_and_base58_private_keys(web3) -> None:
    base58_key = (
        "2AXDGYSE4f2sz7tvMMzyHvUfcoJmxudvdhBcmiUSo6ijwfYmfZYsKRxboQMPh3"
        "R4kUhXRVdtSXFXMheka4Rc4P2"
    )
    for secret in ("0x" + "ab" * 32, base58_key):
        data = _payload(web3_mcp.web3_address_check(secret))
        assert data["error"] == "secret_refused"
        assert secret not in json.dumps(data)


def test_formatting_cannot_hide_a_secret_from_the_review_log(web3) -> None:
    key = "ab" * 32
    base58_key = (
        "2AXDGYSE4f2sz7tvMMzyHvUfcoJmxudvdhBcmiUSo6ijwfYmfZYsKRxboQMPh3"
        "R4kUhXRVdtSXFXMheka4Rc4P2"
    )
    words24 = " ".join(["abandon"] * 24)
    variants = [
        "0X" + key,
        "\u200b" + key,
        key[:32] + "\u200b" + key[32:],
        "\ufeff" + key,
        "key=" + key,
        base58_key[:40] + "\u200b" + base58_key[40:],
        "\u200b" + words24,
        words24 + ".",
        '"' + " ".join(["abandon"] * 12) + '"',
        "[" + ",".join(str(i) for i in range(64)) + "]",
    ]
    for value in variants:
        data = _payload(web3_mcp.web3_review_log("allow", value))
        assert data["error"] == "secret_refused", value
        assert value not in json.dumps(data), value
    assert (web3 / "reviews.jsonl").read_bytes() == b""


def test_wrappers_cannot_hide_a_base58_or_hex_key(web3) -> None:
    key = "ab" * 32
    b58 = (
        "2AXDGYSE4f2sz7tvMMzyHvUfcoJmxudvdhBcmiUSo6ijwfYmfZYsKRxboQMPh3"
        "R4kUhXRVdtSXFXMheka4Rc4P2"
    )
    variants = [
        "key=" + b58,
        "solana-key: " + b58,
        "(" + b58 + ")",
        b58 + ".",
        b58 + ":",
        "0x" + b58,
        b58[:40] + "_" + b58[40:],
        b58[:40] + "-" + b58[40:],
        b58[:40] + "\ufe0f" + b58[40:],
        b58[:40] + "\u0301" + b58[40:],
        key[:32] + "g" + key[32:],
        key[:32] + "ก" + key[32:],
        key[:32] + "д" + key[32:],
    ]
    for value in variants:
        data = _payload(web3_mcp.web3_review_log("allow", value))
        assert data["error"] == "secret_refused", value
        assert value not in json.dumps(data), value
    spaced = "[\n  " + ",\n  ".join(str(i) for i in range(64)) + "\n]"
    data = _payload(web3_mcp.web3_review_log("allow", "tx", spaced))
    assert data["error"] == "secret_refused"
    assert (web3 / "reviews.jsonl").read_bytes() == b""


def test_every_read_tool_requires_human_review(web3) -> None:
    calls = [
        ("web3_department_info", {}),
        ("web3_approval_review", {}),
        ("web3_contract_checklist", {}),
        ("web3_protocol_risk", {}),
    ]
    for tool, args in calls:
        assert _payload(getattr(web3_mcp, tool)(**args))["requires_human_review"] is True


def test_whitespace_cannot_split_a_key_past_the_detector(web3) -> None:
    b58 = (
        "2AXDGYSE4f2sz7tvMMzyHvUfcoJmxudvdhBcmiUSo6ijwfYmfZYsKRxboQMPh3"
        "R4kUhXRVdtSXFXMheka4Rc4P2"
    )
    key = "ab" * 32
    variants = [
        b58[:40] + " " + b58[40:],
        b58[:40] + "\u00a0" + b58[40:],
        b58[:40] + "\u2009" + b58[40:],
        b58[:40] + "\u2028" + b58[40:],
        " ".join(key[i : i + 8] for i in range(0, 64, 8)),
        "\u00a0".join(key[i : i + 8] for i in range(0, 64, 8)),
    ]
    for value in variants:
        data = _payload(web3_mcp.web3_review_log("allow", value))
        assert data["error"] == "secret_refused", value
        assert value not in json.dumps(data), value
    assert (web3 / "reviews.jsonl").read_bytes() == b""


def test_fullwidth_hex_is_normalized_before_detection(web3) -> None:
    value = ("ａｂ" * 16) + ("ab" * 16)
    data = _payload(web3_mcp.web3_review_log("allow", value))
    assert data["error"] == "secret_refused"


def test_subject_length_cap(web3) -> None:
    too_long = _payload(web3_mcp.web3_review_log("allow", "x" * 201))
    assert too_long["error"] == "subject_too_long"
    accepted = _payload(web3_mcp.web3_review_log("allow", " ".join(["word"] * 40)))
    assert accepted["logged"] is True


def test_mixed_separators_cannot_hide_a_key(web3) -> None:
    b58 = (
        "2AXDGYSE4f2sz7tvMMzyHvUfcoJmxudvdhBcmiUSo6ijwfYmfZYsKRxboQMPh3"
        "R4kUhXRVdtSXFXMheka4Rc4P2"
    )
    key = "ab" * 32
    a, b, c = b58[:30], b58[30:60], b58[60:]
    variants = [
        f"{a} - {b} - {c}",
        f"{a} : {b} : {c}",
        f"{a} | {b} | {c}",
        f"{a} / {b} / {c}",
        f"{b58[:40]} 0x {b58[40:]}",
        f"{key[:32]} : {key[32:]}",
        f"{key[:32]} | {key[32:]}",
        f"{key[:32]} / {key[32:]}",
        f"{key[:32]} . {key[32:]}",
        f"{key[:32]} 0x {key[32:]}",
        f"{key[:32]} g {key[32:]}",
        f"key = {key[:32]} {key[32:]}",
        f"key = {b58[:40]} {b58[40:]}",
        ",".join(key[i : i + 4] for i in range(0, 64, 4)),
        "_".join(key[i : i + 4] for i in range(0, 64, 4)),
        "-".join(key[i : i + 4] for i in range(0, 64, 4)),
    ]
    for value in variants:
        data = _payload(web3_mcp.web3_review_log("allow", value))
        assert data["error"] == "secret_refused", value
        assert value not in json.dumps(data), value
    assert (web3 / "reviews.jsonl").read_bytes() == b""
