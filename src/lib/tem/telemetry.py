"""Per-turn usage accounting for the Stop hook: main session plus every subagent,
read incrementally so the cost does not grow with the session length."""

import json
import time
from datetime import datetime
from pathlib import Path

from . import paths, transcript, usage

MAX_SEEN_IDS = 3000
STATE_MAX_AGE_DAYS = 14


# ---------------------------------------------------------------- state

def _state_path(session_id: str) -> Path:
    safe = "".join(c for c in str(session_id) if c.isalnum() or c in "-_")[:80] or "unknown"
    return paths.tem_home() / "state" / f"{safe}.json"


def load_state(session_id: str) -> dict:
    state = {"main_offset": 0, "sub_offsets": {}, "seen": [], "turn": 0, "warned": []}
    try:
        state.update(json.loads(_state_path(session_id).read_text(encoding="utf-8")))
    except Exception:
        pass
    return state


def save_state(session_id: str, state: dict) -> None:
    path = _state_path(session_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    state["seen"] = state["seen"][-MAX_SEEN_IDS:]
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state), encoding="utf-8")
    tmp.replace(path)


def prune_old_state() -> None:
    cutoff = time.time() - STATE_MAX_AGE_DAYS * 86400
    for f in (paths.tem_home() / "state").glob("*.json"):
        try:
            if f.stat().st_mtime < cutoff:
                f.unlink()
        except OSError:
            pass


# ---------------------------------------------------------------- accounting

def _add_usage(records: list, seen: set, by_model: dict, main_only: bool, extra_by_model: dict,
               default_ttl: str = "1h") -> dict | None:
    """Add each new assistant message once (the same message.id repeats in transcripts).
    usage.iterations entries whose type is not "message" (e.g. an advisor call) go to
    extra_by_model, kept apart from the main figures (D-014).
    Returns the usage of the last message, used to estimate context size."""
    last = None
    for rec in records:
        if rec.get("type") != "assistant" or (main_only and rec.get("isSidechain")):
            continue
        msg = transcript.message(rec)
        api_usage, msg_id = msg.get("usage"), msg.get("id")
        if not isinstance(api_usage, dict):
            continue
        last = api_usage
        if not msg_id or msg_id in seen:
            continue
        seen.add(msg_id)
        model = msg.get("model") or "unknown"
        by_model[model] = usage.add(by_model.get(model, usage.empty()), usage.from_api(api_usage, default_ttl))
        for it in api_usage.get("iterations") or []:
            if isinstance(it, dict) and it.get("type") not in (None, "message"):
                key = it.get("model") or f"{it.get('type')}:unknown"
                extra_by_model[key] = usage.add(extra_by_model.get(key, usage.empty()), usage.from_api(it, default_ttl))
    return last


def _modules_loaded(records: list) -> list:
    found = []
    marker = f"{paths.SKILL_NAME}/modules/"
    for rec in records:
        for use in transcript.tool_uses(rec):
            args = use.get("input") or {}
            if use.get("name") == "Read":
                p = str(args.get("file_path", "")).replace("\\", "/")
                if marker in p:
                    found.append(Path(p).stem)
            elif use.get("name") == "Skill" and str(args.get("skill", "")).split(":")[-1] == paths.SKILL_NAME:
                found.append("router")
    return found


def _priced(by_model: dict, pricing: dict) -> list:
    rows = []
    for model, tokens in by_model.items():
        rows.append({"model": model, **tokens, "api_equiv_usd": usage.cost_usd(model, tokens, pricing)})
    return rows


def collect_turn(transcript_path: Path, state: dict, pricing: dict) -> dict:
    """Read what is new since the last Stop and return the turn's record (no message content)."""
    seen = set(state.get("seen", []))
    records, state["main_offset"] = transcript.read_from(transcript_path, int(state.get("main_offset", 0)))

    main_by_model: dict = {}
    extra_by_model: dict = {}
    ttl = str(pricing.get("default_cache_ttl") or "1h")
    last_usage = _add_usage(records, seen, main_by_model, main_only=True, extra_by_model=extra_by_model,
                            default_ttl=ttl)
    tool_calls: dict = {}
    for rec in records:
        if rec.get("isSidechain"):
            continue
        for use in transcript.tool_uses(rec):
            tool_calls[use.get("name", "?")] = tool_calls.get(use.get("name", "?"), 0) + 1
    compacted = any(r.get("type") == "system" and r.get("subtype") == "compact_boundary" for r in records)

    subagents = []
    sub_dir = transcript.subagent_dir(transcript_path)
    if sub_dir.is_dir():
        for f in sorted(sub_dir.glob("agent-*.jsonl")):
            sub_records, state["sub_offsets"][f.name] = transcript.read_from(f, int(state["sub_offsets"].get(f.name, 0)))
            by_model: dict = {}
            _add_usage(sub_records, seen, by_model, main_only=False, extra_by_model=extra_by_model, default_ttl=ttl)
            if not by_model:
                continue
            meta = {}
            try:
                meta = json.loads(f.with_name(f.stem + ".meta.json").read_text(encoding="utf-8"))
            except Exception:
                pass
            # The message's own model is authoritative; .meta.json fills in when it is missing.
            if "unknown" in by_model and meta.get("model"):
                by_model[meta["model"]] = usage.add(by_model.get(meta["model"], usage.empty()), by_model.pop("unknown"))
            for row in _priced(by_model, pricing):
                subagents.append({"agent": f.stem, "type": meta.get("agentType", "?"), **row})

    state["seen"] = list(seen)
    state["turn"] = int(state.get("turn", 0)) + 1
    context_tokens = 0
    if last_usage:
        context_tokens = (int(last_usage.get("input_tokens") or 0) + int(last_usage.get("cache_read_input_tokens") or 0)
                          + int(last_usage.get("cache_creation_input_tokens") or 0))
    return {
        "main": _priced(main_by_model, pricing),
        "subagents": subagents,
        "advisor": _priced(extra_by_model, pricing),
        "tool_calls": tool_calls,
        "context_tokens": context_tokens,
        "compacted": compacted,
        "modules_loaded": _modules_loaded(records),
    }


def turn_totals(turn: dict) -> dict:
    """Totals split into main and subagents (tokens by category + API-equivalent USD)."""
    out = {}
    for part in ("main", "subagents", "advisor"):
        tokens, usd, unknown = usage.empty(), 0.0, False
        for row in turn.get(part, []):
            tokens = usage.add(tokens, row)
            if row["api_equiv_usd"] is None:
                unknown = True
            else:
                usd += row["api_equiv_usd"]
        out[part] = {**tokens, "api_equiv_usd": None if unknown and usd == 0 else round(usd, 6),
                     "price_unknown": unknown}
    return out


def write_metric(record: dict) -> None:
    month = datetime.now().strftime("%Y-%m")
    path = paths.tem_home() / "metrics" / f"{month}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def warn_limits(cfg: dict) -> list:
    """Absolute context thresholds in tokens (D-013). Legacy context_warn_pct is honoured only when a
    window size is configured and no absolute list is set."""
    limits = cfg.get("context_warn_tokens")
    if not limits and cfg.get("context_warn_pct") and cfg.get("context_window_tokens"):
        window = int(cfg["context_window_tokens"])
        limits = [int(window * p / 100) for p in cfg["context_warn_pct"]]
    return sorted(int(x) for x in (limits or []))


def user_notice(cfg: dict, state: dict, turn: dict, totals: dict) -> str:
    """Line(s) shown to the USER via systemMessage; empty string = stay silent.
    The context warning fires once per threshold and re-arms after a compaction.
    Nothing is sent to the model: a Stop additionalContext makes the model keep working
    in the same turn (D-020 item 3, D-021)."""
    lines = []
    turn_tokens = usage.total(totals["main"]) + usage.total(totals["subagents"])
    mode = cfg.get("report_mode", "silent")
    if mode == "always" or (mode == "threshold" and turn_tokens >= int(cfg.get("report_threshold_tokens") or 0)):
        sub = usage.total(totals["subagents"])
        lines.append(f"TEM: turno com {turn_tokens:,} tokens (subagentes: {sub:,}), "
                     f"{sum(turn['tool_calls'].values())} chamadas de ferramenta.")
    if turn["compacted"]:
        state["warned"] = []
    ctx = turn["context_tokens"]
    if ctx:
        crossed = [t for t in warn_limits(cfg) if ctx >= t and t not in state["warned"]]
        if crossed:
            state["warned"] = sorted(set(state["warned"]) | set(crossed))
            lines.append(f"TEM: contexto em ~{ctx // 1000}k tokens; vale um `/compact <foco>` na próxima pausa.")
    return "\n".join(lines)
