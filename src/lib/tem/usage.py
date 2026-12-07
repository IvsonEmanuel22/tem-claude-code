"""Token accounting and API-equivalent cost."""

import json
from pathlib import Path

from . import paths

KEYS = ("input", "output", "cache_read", "cache_write_5m", "cache_write_1h")


def empty() -> dict:
    return {k: 0 for k in KEYS}


def from_api(u: dict, default_ttl: str = "1h") -> dict:
    """Normalize an API `usage` object. Cache writes are split by TTL when the breakdown
    exists; any part without a breakdown goes to `default_ttl` ("1h" unless pricing.json
    says otherwise: Claude Code writes 1-hour cache, D-020 item 10)."""
    total_write = int(u.get("cache_creation_input_tokens") or 0)
    split = u.get("cache_creation") or {}
    w1h = int(split.get("ephemeral_1h_input_tokens") or 0)
    w5m = int(split.get("ephemeral_5m_input_tokens") or 0)
    rest = total_write - w1h - w5m
    if rest < 0:  # inconsistent breakdown: trust the total
        w1h, w5m, rest = 0, 0, total_write
    if default_ttl == "5m":
        w5m += rest
    else:
        w1h += rest
    return {
        "input": int(u.get("input_tokens") or 0),
        "output": int(u.get("output_tokens") or 0),
        "cache_read": int(u.get("cache_read_input_tokens") or 0),
        "cache_write_5m": w5m,
        "cache_write_1h": w1h,
    }


def add(a: dict, b: dict) -> dict:
    return {k: a.get(k, 0) + b.get(k, 0) for k in KEYS}


def total(t: dict) -> int:
    return sum(t.get(k, 0) for k in KEYS)


def load_pricing() -> dict:
    for path in (paths.tem_home() / "pricing.json", paths.SKILL_DIR / "defaults" / "pricing.json"):
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("models"):
                return data
        except Exception:
            continue
    return {"models": {}}


def price_for(model: str, pricing: dict) -> dict | None:
    """Exact model id first, then the longest key that prefixes it."""
    models = pricing.get("models") or {}
    if not model:
        return None
    if model in models:
        return models[model]
    matches = [k for k in models if model.startswith(k)]
    return models[max(matches, key=len)] if matches else None


def cost_usd(model: str, tokens: dict, pricing: dict) -> float | None:
    """API-equivalent USD. None when the model has no known price (never a silent 0)."""
    p = price_for(model, pricing)
    if not p:
        return None
    per = 1_000_000
    usd = (
        tokens.get("input", 0) * p["input"]
        + tokens.get("output", 0) * p["output"]
        + tokens.get("cache_read", 0) * p["cache_read"]
        + tokens.get("cache_write_5m", 0) * p["cache_write_5m"]
        + tokens.get("cache_write_1h", 0) * p["cache_write_1h"]
    ) / per
    return round(usd, 6)
