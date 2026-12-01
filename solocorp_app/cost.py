"""Pre-run cost estimate — one formula, no network, no guessing.

Rung 1 E7: the app could run a paid provider turn without telling the operator
what it might cost. This module answers "about how much will this brief cost?"
*before* anything is sent:

* prices come from a tracked table (``config/model-prices.json``), per
  1,000,000 tokens, in USD;
* a provider/model that is **not** in the table returns ``unknown`` with no
  number — inventing a price would be worse than saying "I don't know";
* no provider configuration (or no credential) returns ``unconfigured``;
* tokens are a declared heuristic: ``ceil(chars / 4)`` for input and the
  configured output budget for output. Both numbers are labelled as estimates
  in the UI/CLI — they are not a billing projection.

Estimating never performs I/O beyond reading the price table and the provider
config: no HTTP request is made (tested with a stub that counts requests).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Mapping

from axis_mcp import paths

from .provider import ProviderStore

#: Declared heuristic. A token is roughly 4 characters for mixed EN/TH text;
#: this is a planning estimate, never an invoice.
CHARS_PER_TOKEN = 4.0

DEFAULT_OUTPUT_TOKENS = 800

STATE_KNOWN = "known"
STATE_UNKNOWN = "unknown"
STATE_UNCONFIGURED = "unconfigured"

PRICES_ASSET = "config/model-prices.json"


def prices_path() -> Path:
    """Repo table in a checkout, bundled copy in an installed package."""

    return paths.asset_path(PRICES_ASSET)


def load_prices(path: Path | None = None) -> dict[str, Any]:
    """Read the price table; an unreadable table means "nothing is priced".

    Returning an empty table is deliberate: the caller then reports
    ``unknown`` for every model instead of falling back to invented numbers.
    """

    target = Path(path) if path is not None else prices_path()
    try:
        document = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {"models": {}, "output_tokens_default": DEFAULT_OUTPUT_TOKENS}

    if not isinstance(document, dict) or not isinstance(document.get("models"), dict):
        return {"models": {}, "output_tokens_default": DEFAULT_OUTPUT_TOKENS}
    return document


def _price_for(
    provider: str, model: str, table: Mapping[str, Any]
) -> Mapping[str, Any] | None:
    models = table.get("models")
    if not isinstance(models, Mapping):
        return None

    candidates = [
        f"{provider}/{model}",
        model,
        f"{provider.lower()}/{model.lower()}",
    ]
    for key in candidates:
        entry = models.get(key)
        if isinstance(entry, Mapping):
            return entry
    return None


def _as_float(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        return number if math.isfinite(number) and number >= 0 else None
    return None


def estimate_tokens(text: str) -> int:
    """Declared heuristic: characters / 4, rounded up, never negative."""

    return max(0, math.ceil(len(text or "") / CHARS_PER_TOKEN))


def _format_tokens(count: int) -> str:
    if count >= 1000:
        return f"{count / 1000:.1f}k"
    return str(count)


def _format_usd(amount: float) -> str:
    if amount == 0:
        return "$0"
    if amount < 0.01:
        return f"${amount:.6f}"
    if amount < 1:
        return f"${amount:.4f}"
    return f"${amount:.2f}"


def estimate(
    provider: str,
    model: str,
    text: str,
    *,
    table: Mapping[str, Any] | None = None,
    output_tokens: int | None = None,
) -> dict[str, Any]:
    """Estimate one completion. Pure computation (no network, no disk unless asked)."""

    table = load_prices() if table is None else table
    default_output = table.get("output_tokens_default", DEFAULT_OUTPUT_TOKENS)
    if not isinstance(default_output, int) or isinstance(default_output, bool):
        default_output = DEFAULT_OUTPUT_TOKENS
    planned_output = int(output_tokens if output_tokens is not None else default_output)
    planned_output = max(0, planned_output)

    input_tokens = estimate_tokens(text)
    base: dict[str, Any] = {
        "provider": provider,
        "model": model,
        "currency": None,
        "input_tokens_estimate": input_tokens,
        "output_tokens_estimate": planned_output,
        "estimated_usd": None,
        "heuristic": {
            "chars_per_token": CHARS_PER_TOKEN,
            "input_chars": len(text or ""),
            "output_tokens_default": planned_output,
        },
    }

    entry = _price_for(provider, model, table) if provider and model else None
    if entry is None:
        return {
            **base,
            "state": STATE_UNKNOWN,
            "formatted": (
                f"≈ unknown (model not priced: {provider or '?'}/{model or '?'})"
            ),
            "note": "Model ไม่อยู่ในตารางราคา — ประเมินไม่ได้ (ไม่เดา)",
        }

    price_in = _as_float(entry.get("input_per_mtok"))
    price_out = _as_float(entry.get("output_per_mtok"))
    currency = (
        table.get("currency") if isinstance(table.get("currency"), str) else "USD"
    )
    if price_in is None or price_out is None:
        return {
            **base,
            "state": STATE_UNKNOWN,
            "formatted": f"≈ unknown (invalid price entry for {provider}/{model})",
            "note": "ตารางราคาไม่สมบูรณ์ — ประเมินไม่ได้",
        }

    total = (input_tokens / 1_000_000) * price_in + (
        planned_output / 1_000_000
    ) * price_out
    return {
        **base,
        "state": STATE_KNOWN,
        "currency": currency,
        "estimated_usd": round(total, 6),
        "input_per_mtok": price_in,
        "output_per_mtok": price_out,
        "formatted": (
            f"≈ {_format_usd(total)} "
            f"(in ~{_format_tokens(input_tokens)} / out ~{_format_tokens(planned_output)} tokens)"
            f" · {provider}/{model}"
        ),
        "note": "ประมาณการจากราคา list price — ราคาจริงขึ้นกับ provider",
    }


def estimate_unconfigured(reason: str) -> dict[str, Any]:
    return {
        "state": STATE_UNCONFIGURED,
        "provider": None,
        "model": None,
        "currency": None,
        "input_tokens_estimate": None,
        "output_tokens_estimate": None,
        "estimated_usd": None,
        "formatted": f"≈ unconfigured ({reason})",
        "note": "ตั้ง provider/model ที่ /settings เพื่อดูราคาประมาณ",
    }


def estimate_from_store(
    store: ProviderStore,
    text: str,
    *,
    table: Mapping[str, Any] | None = None,
    output_tokens: int | None = None,
) -> dict[str, Any]:
    """Estimate for the operator's configured provider (read-only, no HTTP)."""

    settings, errors = store.read()
    if errors:
        return estimate_unconfigured("provider config invalid")
    if settings is None:
        return estimate_unconfigured("no provider configured")
    if store.credential(settings) is None:
        return estimate_unconfigured("no credential for the configured provider")
    return estimate(
        settings.provider,
        settings.model,
        text,
        table=table,
        output_tokens=output_tokens,
    )


__all__ = [
    "CHARS_PER_TOKEN",
    "DEFAULT_OUTPUT_TOKENS",
    "PRICES_ASSET",
    "STATE_KNOWN",
    "STATE_UNCONFIGURED",
    "STATE_UNKNOWN",
    "estimate",
    "estimate_from_store",
    "estimate_tokens",
    "estimate_unconfigured",
    "load_prices",
    "prices_path",
]
