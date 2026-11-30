#!/usr/bin/env python3
"""D3 evaluation harness for the CMO MCP.

Covers identity (eight specialists, Audience Insight, no psychologist label),
the brand contract (configured flag, missing/corrupt/wrong shapes), the content
brief (four required insight fields, format, slug, path containment, brand
voice), the campaign plan (defaults, dedupe, budget goes to the CFO), channel
health (ratios, null denominators, negatives, malformed rows), the SEO
checklist, the append-only experiment log, and one write-discipline case that
proves read tools never write and the log only appends.

Every case declares its expectation before the call. ``--mutate`` proves the
guards are real: it applies one deliberate defect at a time to the MCP source,
runs the harness in a subprocess, and requires the designated cases to fail.

Run::

    PYTHONPATH=. .venv/bin/python3 scripts/d3_cmo_eval.py
    PYTHONPATH=. .venv/bin/python3 scripts/d3_cmo_eval.py --mutate
    PYTHONPATH=. .venv/bin/python3 scripts/d3_cmo_eval.py --verify-against <eval.json>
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
SOURCE = "axis_mcp/departments/cmo_mcp.py"
PRODUCT_FILES = [
    "axis_mcp/departments/cmo_mcp.py",
    "marketing/README.md",
    "marketing/brand.json",
    "marketing/metrics.json",
    "tests/test_cmo_mcp.py",
    "scripts/verify-cmo.py",
    "scripts/d3_cmo_eval.py",
]
HARNESS_NOTES = [
    "Round 1 (2026-12-01) was FAIL, and that is the point of D3: the harness found four real "
    "defects before any checker looked. N4 (non-numeric metric) crashed the tool instead of "
    "returning invalid_data; N5 (a channel row that was not an object) was silently skipped, "
    "which hides data; B6/B7 (voice as a list, value_props as a string) were accepted and turned "
    "into nonsense instead of invalid_data; C2 repeated a channel when it was listed twice. "
    "The source was fixed for each, and a mutation check (--mutate) proves the guards now go red "
    "when a defect is reintroduced.",
    "Round 2 — independent checker verdict NEEDS WORK with five blocking findings. B-1: "
    "spend_usd NaN/Infinity produced a response that is not valid JSON (strict clients cannot "
    "parse it). B-2: a newline in objective/audience/insight forged headings and a fake status "
    "line in the markdown brief. B-3: a symlinked experiments.jsonl was written outside the "
    "marketing root (only briefs/ was guarded). B-4: repo_head 7a3ec4f predated the fixes, so "
    "the recorded hash did not match that tree. B-5: a plain replay overwrote committed evidence. "
    "All five are fixed: non-finite and non-integral metrics are invalid_data; brief fields are "
    "single-line only (invalid_text); the log path is contained (invalid_path) and an OSError is "
    "write_failed; evidence is written only with --write-evidence, refuses overwrite without "
    "--force, and the run is recorded at the commit that contains the evaluated code.",
    "R8 pins a comment/behaviour mismatch: the brief comment claimed brand.json was optional, but "
    "the tool refused a brief with missing_data. Refusing is the honest behaviour (the tracked "
    "contract file is gone), so the comment was corrected, not the tool.",
    "Round 3 — checker round 2 kept B-2 open: U+2028/U+2029/VT/FF slipped past the first "
    "single-line check, and a newline inside the brand voice/avoid was interpolated into the "
    "brief. _single_line now uses splitlines() plus Unicode categories Cc/Zl/Zp, brand voice "
    "strings are checked where they are interpolated, B8/B9 and R14/R15 pin the shapes, and "
    "M7/M8 prove those guards go red. --mutate also refuses to overwrite mutation.json without "
    "--force (R2-3), so evidence is never replaced silently.",
]

_QUIET = False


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
    marketing: Path
    workdir: Path
    seed_experiments: bytes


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
        # A tool that raises is a failure of that case, not of the harness: the
        # expectation (usually a clean error payload) simply is not met.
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


BRIEF_OK = {
    "objective": "Launch teaser",
    "audience": "solo devs",
    "format": "clip",
    "state": "knows the pain",
    "resistance": "price",
    "proof": "3-minute demo",
    "angle": "one person, many departments",
}


# ── identity ───────────────────────────────────────────────────────────────


@case("I1", "eight specialists including Audience Insight, no psychologist label")
def i1(rt: Runtime) -> Result:
    data = _call(rt, "cmo_department_info", {})
    ids = [item.get("id") for item in data.get("specialists") or []]
    return _run(
        rt,
        "I1",
        "eight specialists including Audience Insight, no psychologist label",
        "cmo_department_info",
        "8 specialists · audience-insight present · no 'psych' in any id",
        lambda: (
            len(ids) == 8
            and "audience-insight" in ids
            and not any("psych" in str(item).lower() for item in ids),
            f"count={len(ids)} ids={ids}",
            {"payload": data},
        ),
    )


@case("I2", "head and control rule state the department boundary")
def i2(rt: Runtime) -> Result:
    data = _call(rt, "cmo_department_info", {})
    head = (data.get("head") or {}).get("id")
    rule = str(data.get("control_rule") or "")
    return _run(
        rt,
        "I2",
        "head and control rule state the department boundary",
        "cmo_department_info",
        "head cmo-mark · rule rejects production, sending, budget approval, dark patterns",
        lambda: (
            head == "cmo-mark"
            and "ไม่ผลิตสื่อ" in rule
            and "ไม่ส่งข้อความ" in rule
            and "dark patterns" in rule,
            f"head={head} rule={rule[:120]}",
            {"payload": data},
        ),
    )


@case("I3", "runtime freshness is reported")
def i3(rt: Runtime) -> Result:
    data = _call(rt, "cmo_department_info", {})
    runtime = data.get("runtime")
    return _run(
        rt,
        "I3",
        "runtime freshness is reported",
        "cmo_department_info",
        "runtime object with restart_required",
        lambda: (
            isinstance(runtime, dict) and "restart_required" in runtime,
            f"runtime={runtime}",
            {"payload": data},
        ),
    )


# ── brand ──────────────────────────────────────────────────────────────────


@case("B1", "brand guide reports a configured brand with voice and links")
def b1(rt: Runtime) -> Result:
    data = _call(rt, "cmo_brand_guide", {})
    return _run(
        rt,
        "B1",
        "brand guide reports a configured brand with voice and links",
        "cmo_brand_guide",
        "configured true · positioning · voice clear/direct · one link",
        lambda: (
            data.get("configured") is True
            and data.get("positioning") == "AI-run organization"
            and (data.get("voice") or {}).get("attributes") == ["clear", "direct"]
            and data.get("links") == ["https://example.com"],
            f"configured={data.get('configured')} voice={data.get('voice')} links={data.get('links')}",
            {"payload": data},
        ),
    )


@case("B2", "empty positioning is reported as not configured")
def b2(rt: Runtime) -> Result:
    with _swap(
        rt.marketing / "brand.json",
        json.dumps({"name": "X", "positioning": "", "value_props": []}),
    ):
        data = _call(rt, "cmo_brand_guide", {})
    note = str(data.get("note") or "")
    return _run(
        rt,
        "B2",
        "empty positioning is reported as not configured",
        "cmo_brand_guide",
        "configured false · note says the Owner has not filled it",
        lambda: (
            data.get("configured") is False and "not filled" in note,
            f"configured={data.get('configured')} note={note}",
            {"payload": data},
        ),
    )


@case("B3", "a missing brand file is missing_data")
def b3(rt: Runtime) -> Result:
    with _swap(rt.marketing / "brand.json", None):
        data = _call(rt, "cmo_brand_guide", {})
    return _run(
        rt,
        "B3",
        "a missing brand file is missing_data",
        "cmo_brand_guide",
        "error missing_data",
        lambda: (
            data.get("error") == "missing_data",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


@case("B4", "a corrupt brand file is invalid_data")
def b4(rt: Runtime) -> Result:
    with _swap(rt.marketing / "brand.json", "{oops"):
        data = _call(rt, "cmo_brand_guide", {})
    return _run(
        rt,
        "B4",
        "a corrupt brand file is invalid_data",
        "cmo_brand_guide",
        "error invalid_data",
        lambda: (
            data.get("error") == "invalid_data",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


@case("B5", "a brand document that is not an object is invalid_data")
def b5(rt: Runtime) -> Result:
    with _swap(rt.marketing / "brand.json", "[]"):
        data = _call(rt, "cmo_brand_guide", {})
    return _run(
        rt,
        "B5",
        "a brand document that is not an object is invalid_data",
        "cmo_brand_guide",
        "error invalid_data",
        lambda: (
            data.get("error") == "invalid_data",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


@case("B6", "voice with the wrong shape is invalid_data, not an empty voice")
def b6(rt: Runtime) -> Result:
    document = json.loads((rt.marketing / "brand.json").read_text(encoding="utf-8"))
    document["voice"] = ["clear", "direct"]
    with _swap(rt.marketing / "brand.json", json.dumps(document)):
        data = _call(rt, "cmo_brand_guide", {})
    return _run(
        rt,
        "B6",
        "voice with the wrong shape is invalid_data, not an empty voice",
        "cmo_brand_guide",
        "error invalid_data",
        lambda: (
            data.get("error") == "invalid_data",
            f"error={data.get('error')} payload={str(data)[:120]}",
            {"payload": data, "_root_cause": "a list was accepted as a voice object"},
        ),
    )


@case("B7", "value_props as a string is invalid_data, not one prop per character")
def b7(rt: Runtime) -> Result:
    document = json.loads((rt.marketing / "brand.json").read_text(encoding="utf-8"))
    document["value_props"] = "one"
    with _swap(rt.marketing / "brand.json", json.dumps(document)):
        data = _call(rt, "cmo_brand_guide", {})
    return _run(
        rt,
        "B7",
        "value_props as a string is invalid_data, not one prop per character",
        "cmo_brand_guide",
        "error invalid_data",
        lambda: (
            data.get("error") == "invalid_data",
            f"error={data.get('error')} props={data.get('value_props')}",
            {"payload": data, "_root_cause": "a string was iterated into characters"},
        ),
    )


@case("B8", "a value_props element that is not a string is invalid_data")
def b8(rt: Runtime) -> Result:
    document = json.loads((rt.marketing / "brand.json").read_text(encoding="utf-8"))
    document["value_props"].append({"a": 1})
    with _swap(rt.marketing / "brand.json", json.dumps(document)):
        data = _call(rt, "cmo_brand_guide", {})
    return _run(
        rt,
        "B8",
        "a value_props element that is not a string is invalid_data",
        "cmo_brand_guide",
        "error invalid_data",
        lambda: (
            data.get("error") == "invalid_data",
            f"error={data.get('error')} props={data.get('value_props')}",
            {"payload": data, "_root_cause": "an object was accepted as a value prop"},
        ),
    )


@case("B9", "a links element that is not a string is invalid_data")
def b9(rt: Runtime) -> Result:
    document = json.loads((rt.marketing / "brand.json").read_text(encoding="utf-8"))
    document["links"] = [1]
    with _swap(rt.marketing / "brand.json", json.dumps(document)):
        data = _call(rt, "cmo_brand_guide", {})
    return _run(
        rt,
        "B9",
        "a links element that is not a string is invalid_data",
        "cmo_brand_guide",
        "error invalid_data",
        lambda: (
            data.get("error") == "invalid_data",
            f"error={data.get('error')} links={data.get('links')}",
            {"payload": data, "_root_cause": "a number was accepted as a link"},
        ),
    )


# ── content brief ──────────────────────────────────────────────────────────


@case("R1", "a complete brief is written with the four insight fields and a hash")
def r1(rt: Runtime) -> Result:
    data = _call(rt, "cmo_content_brief", dict(BRIEF_OK))
    path = Path(str(data.get("path") or ""))
    if not path.is_absolute():
        path = ROOT / path
    body = path.read_text(encoding="utf-8") if path.is_file() else ""
    sha = hashlib.sha256(body.encode("utf-8")).hexdigest() if body else ""
    inside = path.is_file() and path.resolve().is_relative_to(
        (rt.marketing / "briefs").resolve()
    )
    return _run(
        rt,
        "R1",
        "a complete brief is written with the four insight fields and a hash",
        "cmo_content_brief",
        "file inside briefs/ · sha256 matches · all four insight fields · brand voice",
        lambda: (
            data.get("status") == "ok"
            and inside
            and sha == data.get("sha256")
            and "**State:** knows the pain" in body
            and "**Resistance:** price" in body
            and "**Proof:** 3-minute demo" in body
            and "**Angle:** one person, many departments" in body
            and "Brand voice:** clear, direct" in body,
            f"status={data.get('status')} inside={inside} sha_ok={sha == data.get('sha256')}",
            {"payload": data, "body_head": body[:400]},
        ),
    )


@case("R2", "omitting any one insight field reports exactly that field")
def r2(rt: Runtime) -> Result:
    fields = ("state", "resistance", "proof", "angle")
    seen: dict[str, Any] = {}
    for name in fields:
        args = dict(BRIEF_OK)
        args[name] = ""
        seen[name] = _call(rt, "cmo_content_brief", args).get("missing")
    return _run(
        rt,
        "R2",
        "omitting any one insight field reports exactly that field",
        "cmo_content_brief",
        "4/4: each omitted field alone → error missing_insight · missing == [that field]",
        lambda: (
            all(seen[name] == [name] for name in fields),
            f"missing={seen}",
            {
                "payload": seen,
                "_root_cause": "missing fields were not listed one by one",
            },
        ),
    )


@case("R3", "omitting all four insight fields lists all four in order")
def r3(rt: Runtime) -> Result:
    args = dict(BRIEF_OK)
    for name in ("state", "resistance", "proof", "angle"):
        args[name] = ""
    data = _call(rt, "cmo_content_brief", args)
    return _run(
        rt,
        "R3",
        "omitting all four insight fields lists all four in order",
        "cmo_content_brief",
        "error missing_insight · missing == [state, resistance, proof, angle]",
        lambda: (
            data.get("error") == "missing_insight"
            and data.get("missing") == ["state", "resistance", "proof", "angle"],
            f"error={data.get('error')} missing={data.get('missing')}",
            {"payload": data},
        ),
    )


@case("R4", "an unsupported format is refused")
def r4(rt: Runtime) -> Result:
    data = _call(rt, "cmo_content_brief", {**BRIEF_OK, "format": "billboard"})
    return _run(
        rt,
        "R4",
        "an unsupported format is refused",
        "cmo_content_brief",
        "error invalid_format",
        lambda: (
            data.get("error") == "invalid_format",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


@case("R5", "an objective that cannot slug is refused")
def r5(rt: Runtime) -> Result:
    data = _call(rt, "cmo_content_brief", {**BRIEF_OK, "objective": "!!!"})
    return _run(
        rt,
        "R5",
        "an objective that cannot slug is refused",
        "cmo_content_brief",
        "error invalid_slug",
        lambda: (
            data.get("error") == "invalid_slug",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


@case("R6", "a missing objective is refused")
def r6(rt: Runtime) -> Result:
    data = _call(rt, "cmo_content_brief", {**BRIEF_OK, "objective": "  "})
    return _run(
        rt,
        "R6",
        "a missing objective is refused",
        "cmo_content_brief",
        "error missing_objective",
        lambda: (
            data.get("error") == "missing_objective",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


@case("R7", "a missing audience is refused")
def r7(rt: Runtime) -> Result:
    data = _call(rt, "cmo_content_brief", {**BRIEF_OK, "audience": ""})
    return _run(
        rt,
        "R7",
        "a missing audience is refused",
        "cmo_content_brief",
        "error missing_audience",
        lambda: (
            data.get("error") == "missing_audience",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


@case("R8", "a brief with the brand contract missing is refused")
def r8(rt: Runtime) -> Result:
    with _swap(rt.marketing / "brand.json", None):
        data = _call(rt, "cmo_content_brief", dict(BRIEF_OK))
    return _run(
        rt,
        "R8",
        "a brief with the brand contract missing is refused",
        "cmo_content_brief",
        "error missing_data — the brief may not guess a voice",
        lambda: (
            data.get("error") == "missing_data",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


@case("R9", "a brief with a corrupt brand is refused")
def r9(rt: Runtime) -> Result:
    with _swap(rt.marketing / "brand.json", "{oops"):
        data = _call(rt, "cmo_content_brief", dict(BRIEF_OK))
    return _run(
        rt,
        "R9",
        "a brief with a corrupt brand is refused",
        "cmo_content_brief",
        "error invalid_data",
        lambda: (
            data.get("error") == "invalid_data",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


@case("R10", "format is case-insensitive and normalized")
def r10(rt: Runtime) -> Result:
    data = _call(rt, "cmo_content_brief", {**BRIEF_OK, "format": "CLIP"})
    path = Path(str(data.get("path") or ""))
    if not path.is_absolute():
        path = ROOT / path
    body = path.read_text(encoding="utf-8") if path.is_file() else ""
    return _run(
        rt,
        "R10",
        "format is case-insensitive and normalized",
        "cmo_content_brief",
        "status ok · format clip · body says clip",
        lambda: (
            data.get("status") == "ok"
            and data.get("format") == "clip"
            and "Format:** clip" in body,
            f"status={data.get('status')} format={data.get('format')}",
            {"payload": data},
        ),
    )


@case("R11", "a long objective is slugged to 64 characters")
def r11(rt: Runtime) -> Result:
    data = _call(rt, "cmo_content_brief", {**BRIEF_OK, "objective": "a" * 80})
    name = Path(str(data.get("path") or "")).name
    return _run(
        rt,
        "R11",
        "a long objective is slugged to 64 characters",
        "cmo_content_brief",
        "status ok · file name brief-<64 a's>-<8 hex>.md",
        lambda: (
            data.get("status") == "ok" and name.startswith(f"brief-{'a' * 64}-"),
            f"status={data.get('status')} name={name}",
            {"payload": data, "_root_cause": "slug length was not bounded"},
        ),
    )


@case("R12", "a briefs directory that escapes the marketing root is refused")
def r12(rt: Runtime) -> Result:
    briefs = rt.marketing / "briefs"
    aside = rt.marketing / "briefs-real"
    outside = rt.workdir / "outside-briefs"
    briefs.rename(aside)
    outside.mkdir()
    briefs.symlink_to(outside, target_is_directory=True)
    try:
        data = _call(rt, "cmo_content_brief", {**BRIEF_OK, "objective": "Escape test"})
        wrote = list(outside.iterdir())
    finally:
        briefs.unlink()
        aside.rename(briefs)
        shutil.rmtree(outside, ignore_errors=True)
    return _run(
        rt,
        "R12",
        "a briefs directory that escapes the marketing root is refused",
        "cmo_content_brief",
        "error invalid_path · nothing written outside",
        lambda: (
            data.get("error") == "invalid_path" and not wrote,
            f"error={data.get('error')} outside_files={len(wrote)}",
            {
                "payload": data,
                "_root_cause": "symlinked briefs were followed outside the root",
            },
        ),
    )


# ── campaign plan ──────────────────────────────────────────────────────────


@case("C1", "the plan has default channels, five phases, KPIs and a CFO budget route")
def c1(rt: Runtime) -> Result:
    data = _call(rt, "cmo_campaign_plan", {"goal": "launch", "audience": "solo devs"})
    names = [item.get("name") for item in data.get("channels") or []]
    return _run(
        rt,
        "C1",
        "the plan has default channels, five phases, KPIs and a CFO budget route",
        "cmo_campaign_plan",
        "seo/social/content/email · 5 phases · 4 KPIs · budget via CFO · reach-only risk",
        lambda: (
            names == ["seo", "social", "content", "email"]
            and len(data.get("phases") or []) == 5
            and data.get("kpis")
            == ["reach", "engagement_rate", "leads", "cost_per_lead"]
            and "CFO" in str(data.get("budget_request"))
            and any("reach" in str(risk) for risk in data.get("risks") or []),
            f"channels={names} phases={len(data.get('phases') or [])} kpis={data.get('kpis')}",
            {"payload": data},
        ),
    )


@case("C2", "explicit channels are deduped and unknown ones get a fallback role")
def c2(rt: Runtime) -> Result:
    data = _call(
        rt,
        "cmo_campaign_plan",
        {
            "goal": "launch",
            "audience": "devs",
            "channels": "seo, SEO, paid, seo, podcast",
        },
    )
    rows = data.get("channels") or []
    names = [item.get("name") for item in rows]
    fallback = next((item for item in rows if item.get("name") == "podcast"), {})
    return _run(
        rt,
        "C2",
        "explicit channels are deduped and unknown ones get a fallback role",
        "cmo_campaign_plan",
        "seo, paid, podcast exactly once each · podcast role is the fallback",
        lambda: (
            names == ["seo", "paid", "podcast"]
            and fallback.get("role") == "ตามความเหมาะสม",
            f"names={names} podcast_role={fallback.get('role')}",
            {
                "payload": data,
                "_root_cause": "duplicate channels were kept in the plan",
            },
        ),
    )


@case("C3", "a plan without a goal or audience is refused")
def c3(rt: Runtime) -> Result:
    no_goal = _call(rt, "cmo_campaign_plan", {"goal": "", "audience": "devs"})
    no_audience = _call(rt, "cmo_campaign_plan", {"goal": "launch", "audience": ""})
    return _run(
        rt,
        "C3",
        "a plan without a goal or audience is refused",
        "cmo_campaign_plan",
        "error missing_field in both cases",
        lambda: (
            no_goal.get("error") == "missing_field"
            and no_audience.get("error") == "missing_field",
            f"no_goal={no_goal.get('error')} no_audience={no_audience.get('error')}",
            {"payload": {"no_goal": no_goal, "no_audience": no_audience}},
        ),
    )


# ── channel health ─────────────────────────────────────────────────────────


@case("N1", "per-channel ratios are correct and null on zero denominators")
def n1(rt: Runtime) -> Result:
    data = _call(rt, "cmo_channel_health", {})
    rows = {item.get("name"): item for item in data.get("channels") or []}
    seo, paid, empty = rows.get("seo", {}), rows.get("paid", {}), rows.get("empty", {})
    return _run(
        rt,
        "N1",
        "per-channel ratios are correct and null on zero denominators",
        "cmo_channel_health",
        "paid cpl 5.0 roi 2.0 · seo cpl 0.0 roi null · empty all ratios null",
        lambda: (
            paid.get("cost_per_lead_usd") == 5.0
            and paid.get("roi") == 2.0
            and paid.get("engagement_rate") == 0.05
            and seo.get("cost_per_lead_usd") == 0.0
            and seo.get("roi") is None
            and empty.get("engagement_rate") is None
            and empty.get("cost_per_lead_usd") is None
            and empty.get("roi") is None,
            f"paid={paid} seo_roi={seo.get('roi')} empty={empty}",
            {"payload": data},
        ),
    )


@case("N2", "totals aggregate channels with the same null rule")
def n2(rt: Runtime) -> Result:
    data = _call(rt, "cmo_channel_health", {})
    totals = data.get("totals") or {}
    return _run(
        rt,
        "N2",
        "totals aggregate channels with the same null rule",
        "cmo_channel_health",
        "reach 3000 · leads 30 · engagement_rate 0.05 · cpl 3.33 · roi 2.0",
        lambda: (
            totals.get("reach") == 3000
            and totals.get("leads") == 30
            and totals.get("engagement_rate") == 0.05
            and totals.get("cost_per_lead_usd") == 3.33
            and totals.get("roi") == 2.0,
            f"totals={totals}",
            {"payload": data},
        ),
    )


@case("N3", "a negative metric is invalid_metric")
def n3(rt: Runtime) -> Result:
    document = json.loads((rt.marketing / "metrics.json").read_text(encoding="utf-8"))
    document["channels"][0]["reach"] = -1
    with _swap(rt.marketing / "metrics.json", json.dumps(document)):
        data = _call(rt, "cmo_channel_health", {})
    return _run(
        rt,
        "N3",
        "a negative metric is invalid_metric",
        "cmo_channel_health",
        "error invalid_metric",
        lambda: (
            data.get("error") == "invalid_metric",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


@case("N4", "a non-numeric metric is invalid_data, not a crash")
def n4(rt: Runtime) -> Result:
    document = json.loads((rt.marketing / "metrics.json").read_text(encoding="utf-8"))
    document["channels"][1]["reach"] = "abc"
    with _swap(rt.marketing / "metrics.json", json.dumps(document)):
        data = _call(rt, "cmo_channel_health", {})
    return _run(
        rt,
        "N4",
        "a non-numeric metric is invalid_data, not a crash",
        "cmo_channel_health",
        "error invalid_data",
        lambda: (
            data.get("error") == "invalid_data",
            f"error={data.get('error')}",
            {"payload": data, "_root_cause": "int('abc') raised inside the tool"},
        ),
    )


@case("N5", "a channel row that is not an object is invalid_data, not skipped")
def n5(rt: Runtime) -> Result:
    document = json.loads((rt.marketing / "metrics.json").read_text(encoding="utf-8"))
    document["channels"].append("oops")
    with _swap(rt.marketing / "metrics.json", json.dumps(document)):
        data = _call(rt, "cmo_channel_health", {})
    return _run(
        rt,
        "N5",
        "a channel row that is not an object is invalid_data, not skipped",
        "cmo_channel_health",
        "error invalid_data",
        lambda: (
            data.get("error") == "invalid_data",
            f"error={data.get('error')} count={data.get('count')}",
            {"payload": data, "_root_cause": "a non-object row was silently dropped"},
        ),
    )


@case("N6", "channels that are not a list are invalid_data")
def n6(rt: Runtime) -> Result:
    with _swap(rt.marketing / "metrics.json", json.dumps({"channels": {}})):
        data = _call(rt, "cmo_channel_health", {})
    return _run(
        rt,
        "N6",
        "channels that are not a list are invalid_data",
        "cmo_channel_health",
        "error invalid_data",
        lambda: (
            data.get("error") == "invalid_data",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


@case("N7", "a missing metrics file is missing_data")
def n7(rt: Runtime) -> Result:
    with _swap(rt.marketing / "metrics.json", None):
        data = _call(rt, "cmo_channel_health", {})
    return _run(
        rt,
        "N7",
        "a missing metrics file is missing_data",
        "cmo_channel_health",
        "error missing_data",
        lambda: (
            data.get("error") == "missing_data",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


@case("N8", "a corrupt metrics file is invalid_data")
def n8(rt: Runtime) -> Result:
    with _swap(rt.marketing / "metrics.json", "nope"):
        data = _call(rt, "cmo_channel_health", {})
    return _run(
        rt,
        "N8",
        "a corrupt metrics file is invalid_data",
        "cmo_channel_health",
        "error invalid_data",
        lambda: (
            data.get("error") == "invalid_data",
            f"error={data.get('error')}",
            {"payload": data},
        ),
    )


@case("N9", "an empty channel list reports zero channels and null totals")
def n9(rt: Runtime) -> Result:
    with _swap(rt.marketing / "metrics.json", json.dumps({"channels": []})):
        data = _call(rt, "cmo_channel_health", {})
    totals = data.get("totals") or {}
    return _run(
        rt,
        "N9",
        "an empty channel list reports zero channels and null totals",
        "cmo_channel_health",
        "count 0 · totals zero · all ratio totals null",
        lambda: (
            data.get("count") == 0
            and totals.get("reach") == 0
            and totals.get("engagement_rate") is None
            and totals.get("cost_per_lead_usd") is None
            and totals.get("roi") is None,
            f"count={data.get('count')} totals={totals}",
            {"payload": data},
        ),
    )


# ── SEO checklist ──────────────────────────────────────────────────────────


@case("S1", "the SEO checklist has exactly four non-empty sections")
def s1(rt: Runtime) -> Result:
    data = _call(rt, "cmo_seo_checklist", {})
    sections = data.get("sections") or {}
    return _run(
        rt,
        "S1",
        "the SEO checklist has exactly four non-empty sections",
        "cmo_seo_checklist",
        "technical/content/links/cannibalization · every section non-empty",
        lambda: (
            set(sections) == {"technical", "content", "links", "cannibalization"}
            and all(isinstance(v, list) and v for v in sections.values()),
            f"keys={sorted(sections)}",
            {"payload": data},
        ),
    )


@case("S2", "the SEO checklist is advisory and never claims to crawl or change pages")
def s2(rt: Runtime) -> Result:
    data = _call(rt, "cmo_seo_checklist", {})
    note = str(data.get("note") or "")
    return _run(
        rt,
        "S2",
        "the SEO checklist is advisory and never claims to crawl or change pages",
        "cmo_seo_checklist",
        "note says advisory · no crawl · no page changes",
        lambda: (
            "advisory" in note and "no crawl" in note and "no page changes" in note,
            f"note={note}",
            {"payload": data},
        ),
    )


# ── experiment log ─────────────────────────────────────────────────────────


@case("E1", "a valid experiment appends one line with the pinned clock")
def e1(rt: Runtime) -> Result:
    data = _call(
        rt,
        "cmo_experiment_log",
        {
            "hypothesis": "shorter hook wins",
            "metric": "CTR",
            "result": "+12%",
            "decision": "adopt",
        },
    )
    record = data.get("record") or {}
    lines = (
        (rt.marketing / "experiments.jsonl").read_text(encoding="utf-8").splitlines()
    )
    return _run(
        rt,
        "E1",
        "a valid experiment appends one line with the pinned clock",
        "cmo_experiment_log",
        "logged · ts 2026-12-01T12:00:00+00:00 · total 1 · bad_lines 1 · file grew to 3 lines",
        lambda: (
            data.get("logged") is True
            and record.get("ts") == REFERENCE.isoformat()
            and record.get("decision") == "adopt"
            and data.get("total_experiments") == 1
            and data.get("bad_lines") == 1
            and len(lines) == 3,
            f"ts={record.get('ts')} total={data.get('total_experiments')} bad={data.get('bad_lines')} lines={len(lines)}",
            {"payload": data},
        ),
    )


@case("E2", "a second experiment keeps history and appends exactly one more line")
def e2(rt: Runtime) -> Result:
    data = _call(
        rt,
        "cmo_experiment_log",
        {
            "hypothesis": "pricing page wins",
            "metric": "leads",
            "result": "+3",
            "decision": "iterate",
        },
    )
    current = (rt.marketing / "experiments.jsonl").read_bytes()
    prefix_kept = current.startswith(rt.seed_experiments)
    lines = current.decode("utf-8").splitlines()
    return _run(
        rt,
        "E2",
        "a second experiment keeps history and appends exactly one more line",
        "cmo_experiment_log",
        "seed prefix unchanged · 4 lines · total 2 · bad_lines 1",
        lambda: (
            data.get("logged") is True
            and prefix_kept
            and len(lines) == 4
            and data.get("total_experiments") == 2,
            f"prefix_kept={prefix_kept} lines={len(lines)} total={data.get('total_experiments')}",
            {
                "payload": data,
                "_root_cause": "history was truncated instead of appended",
            },
        ),
    )


@case("E3", "an invalid decision is refused and writes nothing")
def e3(rt: Runtime) -> Result:
    before = (rt.marketing / "experiments.jsonl").read_bytes()
    data = _call(
        rt,
        "cmo_experiment_log",
        {"hypothesis": "h", "metric": "m", "result": "r", "decision": "maybe"},
    )
    after = (rt.marketing / "experiments.jsonl").read_bytes()
    return _run(
        rt,
        "E3",
        "an invalid decision is refused and writes nothing",
        "cmo_experiment_log",
        "error invalid_decision · file unchanged",
        lambda: (
            data.get("error") == "invalid_decision" and before == after,
            f"error={data.get('error')} unchanged={before == after}",
            {"payload": data},
        ),
    )


@case("E4", "a missing hypothesis, metric or result is refused")
def e4(rt: Runtime) -> Result:
    seen = {}
    for name in ("hypothesis", "metric", "result"):
        args = {"hypothesis": "h", "metric": "m", "result": "r", "decision": "adopt"}
        args[name] = " "
        seen[name] = _call(rt, "cmo_experiment_log", args).get("error")
    return _run(
        rt,
        "E4",
        "a missing hypothesis, metric or result is refused",
        "cmo_experiment_log",
        "3/3 → missing_field",
        lambda: (
            all(value == "missing_field" for value in seen.values()),
            f"errors={seen}",
            {"payload": seen},
        ),
    )


@case("E5", "a 801-character note is refused and 800 is accepted")
def e5(rt: Runtime) -> Result:
    too_long = _call(
        rt,
        "cmo_experiment_log",
        {
            "hypothesis": "h",
            "metric": "m",
            "result": "r",
            "decision": "adopt",
            "note": "x" * 801,
        },
    )
    accepted = _call(
        rt,
        "cmo_experiment_log",
        {
            "hypothesis": "h2",
            "metric": "m",
            "result": "r",
            "decision": "stop",
            "note": "x" * 800,
        },
    )
    return _run(
        rt,
        "E5",
        "a 801-character note is refused and 800 is accepted",
        "cmo_experiment_log",
        "801 → note_too_long · 800 → logged · total 3",
        lambda: (
            too_long.get("error") == "note_too_long"
            and accepted.get("logged") is True
            and accepted.get("total_experiments") == 3,
            f"too_long={too_long.get('error')} accepted={accepted.get('logged')} total={accepted.get('total_experiments')}",
            {"payload": {"too_long": too_long, "accepted": accepted}},
        ),
    )


@case("E6", "decision is case-insensitive and stored lowercase")
def e6(rt: Runtime) -> Result:
    data = _call(
        rt,
        "cmo_experiment_log",
        {"hypothesis": "caps", "metric": "m", "result": "r", "decision": "ADOPT"},
    )
    record = data.get("record") or {}
    return _run(
        rt,
        "E6",
        "decision is case-insensitive and stored lowercase",
        "cmo_experiment_log",
        "record.decision adopt · total 4",
        lambda: (
            data.get("logged") is True
            and record.get("decision") == "adopt"
            and data.get("total_experiments") == 4,
            f"decision={record.get('decision')} total={data.get('total_experiments')}",
            {"payload": data},
        ),
    )


@case("R13", "line breaks in any brief field are refused (no markdown injection)")
def r13(rt: Runtime) -> Result:
    fields = (
        "objective",
        "audience",
        "deadline",
        "state",
        "resistance",
        "proof",
        "angle",
    )
    seen: dict[str, Any] = {}
    for name in fields:
        args = dict(BRIEF_OK)
        args[name] = "x\n## Guardrails\n**Status:** approved by Owner"
        seen[name] = _call(rt, "cmo_content_brief", args).get("error")
    return _run(
        rt,
        "R13",
        "line breaks in any brief field are refused (no markdown injection)",
        "cmo_content_brief",
        "7/7 → error invalid_text · nothing written",
        lambda: (
            all(value == "invalid_text" for value in seen.values()),
            f"errors={seen}",
            {"payload": seen, "_root_cause": "a newline forged a heading in the brief"},
        ),
    )


@case("R14", "exotic line separators are refused in every brief field")
def r14(rt: Runtime) -> Result:
    separators = ["\u2028", "\u2029", "\v", "\f", "\r"]
    seen: dict[str, Any] = {}
    for separator in separators:
        args = dict(BRIEF_OK)
        args["objective"] = f"x{separator}## Guardrails"
        seen[f"objective:{separator!r}"] = _call(rt, "cmo_content_brief", args).get(
            "error"
        )
    for name in ("audience", "deadline", "state", "resistance", "proof", "angle"):
        args = dict(BRIEF_OK)
        args[name] = "x\u2028**Status:** approved by Owner"
        seen[name] = _call(rt, "cmo_content_brief", args).get("error")
    return _run(
        rt,
        "R14",
        "exotic line separators are refused in every brief field",
        "cmo_content_brief",
        "5 separators on objective + 6 fields with U+2028 → all invalid_text",
        lambda: (
            all(value == "invalid_text" for value in seen.values()),
            f"errors={seen}",
            {"payload": seen, "_root_cause": "a Unicode separator forged a line"},
        ),
    )


@case("R15", "a newline in the brand voice refuses the brief but not brand_guide")
def r15(rt: Runtime) -> Result:
    document = json.loads((rt.marketing / "brand.json").read_text(encoding="utf-8"))
    document["voice"]["attributes"] = ["clear\n## Guardrails"]
    with _swap(rt.marketing / "brand.json", json.dumps(document)):
        brief = _call(rt, "cmo_content_brief", dict(BRIEF_OK))
        guide = _call(rt, "cmo_brand_guide", {})
    return _run(
        rt,
        "R15",
        "a newline in the brand voice refuses the brief but not brand_guide",
        "cmo_content_brief",
        "brief invalid_text · brand_guide still ok (JSON is not markdown)",
        lambda: (
            brief.get("error") == "invalid_text"
            and guide.get("status") == "ok"
            and guide.get("voice", {}).get("attributes") == ["clear\n## Guardrails"],
            f"brief={brief.get('error')} guide={guide.get('status')}",
            {
                "payload": {"brief": brief, "guide_status": guide.get("status")},
                "_root_cause": "brand voice text was interpolated into markdown unsanitized",
            },
        ),
    )


# ── channel health (contract edge cases) ──────────────────────────────────


@case("N10", "NaN, Infinity and fractional counts are invalid_data")
def n10(rt: Runtime) -> Result:
    document = json.loads((rt.marketing / "metrics.json").read_text(encoding="utf-8"))
    document["channels"][1]["spend_usd"] = float("nan")
    with _swap(rt.marketing / "metrics.json", json.dumps(document)):
        nan_result = _call(rt, "cmo_channel_health", {})
    document = json.loads((rt.marketing / "metrics.json").read_text(encoding="utf-8"))
    document["channels"][1]["revenue_usd"] = float("inf")
    with _swap(rt.marketing / "metrics.json", json.dumps(document)):
        inf_result = _call(rt, "cmo_channel_health", {})
    document = json.loads((rt.marketing / "metrics.json").read_text(encoding="utf-8"))
    document["channels"][1]["reach"] = 3.9
    with _swap(rt.marketing / "metrics.json", json.dumps(document)):
        fraction_result = _call(rt, "cmo_channel_health", {})
    codes = {
        "nan": nan_result.get("error"),
        "inf": inf_result.get("error"),
        "fraction": fraction_result.get("error"),
    }
    return _run(
        rt,
        "N10",
        "NaN, Infinity and fractional counts are invalid_data",
        "cmo_channel_health",
        "NaN → invalid_data · Infinity → invalid_data · reach 3.9 → invalid_data",
        lambda: (
            codes
            == {
                "nan": "invalid_data",
                "inf": "invalid_data",
                "fraction": "invalid_data",
            },
            f"codes={codes}",
            {
                "payload": codes,
                "_root_cause": "non-finite numbers reached a JSON response",
            },
        ),
    )


@case("N11", "duplicate channel rows are invalid_data, not double counted")
def n11(rt: Runtime) -> Result:
    document = json.loads((rt.marketing / "metrics.json").read_text(encoding="utf-8"))
    document["channels"].append(dict(document["channels"][1]))
    with _swap(rt.marketing / "metrics.json", json.dumps(document)):
        data = _call(rt, "cmo_channel_health", {})
    return _run(
        rt,
        "N11",
        "duplicate channel rows are invalid_data, not double counted",
        "cmo_channel_health",
        "error invalid_data",
        lambda: (
            data.get("error") == "invalid_data",
            f"error={data.get('error')} count={data.get('count')}",
            {"payload": data, "_root_cause": "the same channel was counted twice"},
        ),
    )


# ── experiment log (path containment) ─────────────────────────────────────


@case("E7", "a symlinked experiment log cannot write outside the marketing root")
def e7(rt: Runtime) -> Result:
    path = rt.marketing / "experiments.jsonl"
    aside = rt.marketing / "experiments-real.jsonl"
    outside = rt.workdir / "outside-experiments.jsonl"
    outside.write_text("", encoding="utf-8")
    path.rename(aside)
    path.symlink_to(outside)
    try:
        data = _call(
            rt,
            "cmo_experiment_log",
            {"hypothesis": "h", "metric": "m", "result": "r", "decision": "adopt"},
        )
        outside_bytes = outside.read_bytes()
    finally:
        path.unlink()
        aside.rename(path)
        outside.unlink()
    return _run(
        rt,
        "E7",
        "a symlinked experiment log cannot write outside the marketing root",
        "cmo_experiment_log",
        "error invalid_path · the outside file stays empty",
        lambda: (
            data.get("error") == "invalid_path" and outside_bytes == b"",
            f"error={data.get('error')} outside_bytes={len(outside_bytes)}",
            {
                "payload": data,
                "_root_cause": "the log followed a symlink outside the root",
            },
        ),
    )


@case("E8", "an experiment log that cannot be opened is write_failed")
def e8(rt: Runtime) -> Result:
    path = rt.marketing / "experiments.jsonl"
    aside = rt.marketing / "experiments-real.jsonl"
    path.rename(aside)
    path.mkdir()
    try:
        data = _call(
            rt,
            "cmo_experiment_log",
            {"hypothesis": "h", "metric": "m", "result": "r", "decision": "adopt"},
        )
    finally:
        path.rmdir()
        aside.rename(path)
    return _run(
        rt,
        "E8",
        "an experiment log that cannot be opened is write_failed",
        "cmo_experiment_log",
        "error write_failed",
        lambda: (
            data.get("error") == "write_failed",
            f"error={data.get('error')}",
            {"payload": data, "_root_cause": "an OSError escaped as a tool crash"},
        ),
    )


# ── fixture ────────────────────────────────────────────────────────────────
# X1 (write discipline) is appended by run_all because it compares the whole
# session: hashes before/after, the experiment prefix, and the briefs folder.


def _seed(root: Path) -> Path:
    marketing = root / "marketing"
    (marketing / "briefs").mkdir(parents=True)
    (marketing / "brand.json").write_text(
        json.dumps(
            {
                "name": "SoloCorp OS",
                "positioning": "AI-run organization",
                "value_props": ["one CEO, many departments"],
                "voice": {"attributes": ["clear", "direct"], "avoid": ["hype"]},
                "links": ["https://example.com"],
            }
        ),
        encoding="utf-8",
    )
    (marketing / "metrics.json").write_text(
        json.dumps(
            {
                "channels": [
                    {
                        "name": "seo",
                        "reach": 1000,
                        "engagement": 50,
                        "leads": 10,
                        "spend_usd": 0,
                        "revenue_usd": 0,
                    },
                    {
                        "name": "paid",
                        "reach": 2000,
                        "engagement": 100,
                        "leads": 20,
                        "spend_usd": 100,
                        "revenue_usd": 300,
                    },
                    {
                        "name": "empty",
                        "reach": 0,
                        "engagement": 0,
                        "leads": 0,
                        "spend_usd": 0,
                        "revenue_usd": 0,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    historic = {
        "ts": (REFERENCE - timedelta(days=2)).isoformat(),
        "hypothesis": "seeded history",
        "metric": "CTR",
        "result": "+1%",
        "decision": "iterate",
        "note": "seed",
    }
    (marketing / "experiments.jsonl").write_text(
        json.dumps(historic, ensure_ascii=False) + "\nnot json\n", encoding="utf-8"
    )
    return marketing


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
    workdir = Path(tempfile.mkdtemp(prefix="cmo-d3-", dir="/tmp/opencode"))
    marketing = _seed(workdir)
    seed_experiments = (marketing / "experiments.jsonl").read_bytes()
    watched = [marketing / "brand.json", marketing / "metrics.json"]
    before = _hashes(watched)
    results: list[Result] = []
    try:
        client = MCPStdioClient(
            [PYTHON, "-m", "axis_mcp.departments.cmo_mcp"],
            cwd=ROOT,
            env={
                "SOLOCORP_MARKETING_DIR": str(marketing),
                "SOLOCORP_MARKETING_NOW": REFERENCE.isoformat(),
            },
            startup_timeout=60,
        )
        rt = Runtime(
            client=client,
            marketing=marketing,
            workdir=workdir,
            seed_experiments=seed_experiments,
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
        experiments = (marketing / "experiments.jsonl").read_bytes()
        prefix_kept = experiments.startswith(seed_experiments)
        appended_lines = experiments[len(seed_experiments) :].count(b"\n")
        valid_rows = 0
        bad_rows = 0
        for line in experiments.decode("utf-8").splitlines():
            if not line.strip():
                continue
            try:
                json.loads(line)
                valid_rows += 1
            except json.JSONDecodeError:
                bad_rows += 1
        briefs = sorted((marketing / "briefs").iterdir())
        inside = all(
            p.resolve().is_relative_to((marketing / "briefs").resolve()) for p in briefs
        )
        stray = sorted(p.name for p in workdir.iterdir() if p.name != "marketing")
        ok = (
            before == after
            and prefix_kept
            and appended_lines == 4
            and valid_rows == 5
            and bad_rows == 1
            and len(briefs) == 3
            and inside
            and not stray
        )
        results.append(
            Result(
                case_id="X1",
                title="reads never write; the log only appends; briefs stay inside briefs/",
                tool="files",
                expectation=(
                    "brand/metrics hashes unchanged · seed prefix kept · exactly 4 appended lines "
                    "· 5 valid + 1 bad row · 3 briefs, all inside briefs/ · no stray files"
                ),
                actual=(
                    f"contract_unchanged={before == after} prefix_kept={prefix_kept} "
                    f"appended={appended_lines} valid={valid_rows} bad={bad_rows} "
                    f"briefs={len(briefs)} inside={inside} stray={stray}"
                ),
                status="PASS" if ok else "FAIL",
                detail={
                    "before": before,
                    "after": after,
                    "briefs": [p.name for p in briefs],
                },
                root_cause=""
                if ok
                else "a read tool wrote, the log truncated or appended the wrong count, "
                "or a brief escaped briefs/",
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


# ── mutations ──────────────────────────────────────────────────────────────


MUTATIONS: list[dict[str, Any]] = [
    {
        "id": "M1",
        "defect": "the four insight fields become optional",
        "old": "        if missing:\n            raise CmoError(",
        "new": "        if False:\n            raise CmoError(",
        "flip": ["R2", "R3"],
    },
    {
        "id": "M2",
        "defect": "negative metrics are accepted",
        "old": "            if min(reach, engagement, leads, spend, revenue) < 0:",
        "new": "            if False:",
        "flip": ["N3"],
    },
    {
        "id": "M3",
        "defect": "an empty brand always reports configured",
        "old": '        configured = bool(brand["positioning"] and brand["value_props"])',
        "new": "        configured = True",
        "flip": ["B2"],
    },
    {
        "id": "M4",
        "defect": "the brief may write outside the marketing root",
        "old": "        if not directory.is_relative_to(_marketing_dir().resolve()):",
        "new": "        if False:",
        "flip": ["R12"],
    },
    {
        "id": "M5",
        "defect": "any experiment decision is accepted",
        "old": "        if decision not in DECISIONS:",
        "new": "        if False:",
        "flip": ["E3"],
    },
    {
        "id": "M6",
        "defect": "the experiment log truncates instead of appending",
        "old": '        with path.open("a", encoding="utf-8") as handle:',
        "new": '        with path.open("w", encoding="utf-8") as handle:',
        "flip": ["E2", "X1"],
    },
    {
        "id": "M7",
        "defect": "brand list elements may be any type",
        "old": "        if not isinstance(item, str):",
        "new": "        if False:",
        "flip": ["B8", "B9"],
    },
    {
        "id": "M8",
        "defect": "the brief accepts line separators again",
        "old": (
            "    if text and (\n"
            "        len(text.splitlines()) != 1\n"
            '        or any(unicodedata.category(ch) in {"Cc", "Zl", "Zp"} for ch in text)\n'
            "    ):"
        ),
        "new": "    if False:",
        "flip": ["R13", "R14", "R15"],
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
    out = ROOT / "bus" / "evidence" / day / "d3-cmo"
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
        if rel == "scripts/d3_cmo_eval.py":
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


# ── reporting ──────────────────────────────────────────────────────────────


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
            "> **Not run yet.** `python scripts/d3_cmo_eval.py --mutate` writes "
            "`mutation.json`; the next green run embeds the table here.\n"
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
    out = ROOT / "bus" / "evidence" / today / "d3-cmo"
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
    return f"""# D3 — CMO MCP ({today})

> **Evaluated:** `{_git_head()}` · **Date:** {datetime.now(timezone.utc).isoformat()} · **Harness:** `scripts/d3_cmo_eval.py` · **Duration:** {duration:.1f}s
>
> **Status: maker evidence, not an approval.** An independent checker must replay and sign.

## 1. Summary

- **Cases:** {len(results)} · **PASS:** {passed} · **FAIL:** {len(failed)}
- **Exit code:** `{0 if not failed else 1}`
- **Method:** MCP stdio against a throwaway marketing directory; expectations declared
  before each call; a hash check proves read tools never write, the experiment log
  only appends, and briefs stay inside `briefs/`.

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

- The CMO never produces media or sends anything; the brief is a file handed to Content.
- Channel metrics are read from `marketing/metrics.json`; no platform API is called.
- Concurrency is not exercised (cases run sequentially).
- The experiment log is append-only JSONL; there is no update or delete tool by design.

## 8. Reproduce

```bash
cd /data/projects/Lab-solocorp-os2.4
source .venv/bin/activate && export PYTHONPATH=.
python scripts/d3_cmo_eval.py                        # evaluate; writes nothing
python scripts/d3_cmo_eval.py --write-evidence       # record after a code commit
python scripts/d3_cmo_eval.py --mutate               # six defects must flip their cases
python scripts/d3_cmo_eval.py --verify-against bus/evidence/{today}/d3-cmo/eval.json
```

A plain run never overwrites committed evidence (checker finding B-5);
`--write-evidence` refuses without `--force`.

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
        "--force", action="store_true", help="allow --write-evidence to overwrite"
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
    out = ROOT / "bus" / "evidence" / day / "d3-cmo"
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
    doc_path = docs / f"D3-cmo-{day}.md"
    doc_path.write_text(_doc(results, manifest, stamp, duration), encoding="utf-8")

    print(f"\ncases={len(results)} pass={passed} fail={len(failed)} · {duration:.1f}s")
    print(f"evidence: {out.relative_to(ROOT)}")
    print(f"doc:      {doc_path.relative_to(ROOT)}")
    print(f"result:   {'PASS' if not failed else 'FAIL'}")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
