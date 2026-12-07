"""Stop hook: record this turn's usage (main + subagents) to disk. Silent unless
report_mode asks for a line or the context crosses a warning threshold."""

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from tem import config, hookio, note, telemetry, usage  # noqa: E402


def main() -> None:
    event = hookio.read_event()
    cwd = event.get("cwd") or os.getcwd()
    cfg = config.load(cwd)
    path = event.get("transcript_path")
    try:  # the automatic note never gets in the way of the telemetry
        note.write(event, cfg)
    except Exception:
        pass
    # Telemetry keeps running while the system is paused (`tem.py off`), so on/off
    # periods can be compared in real use. TEM_OFF=1 or the hook toggle stop it entirely.
    enabled = bool(cfg.get("enabled", True))
    if config.env_off() or not path or not (cfg.get("hooks") or {}).get("stop_telemetry", True):
        return
    if not enabled and not cfg.get("telemetry_when_off", True):
        return
    session_id = event.get("session_id", "unknown")
    state = telemetry.load_state(session_id)
    if state.get("turn", 0) == 0:
        telemetry.prune_old_state()

    turn = telemetry.collect_turn(Path(path), state, usage.load_pricing())
    if turn["compacted"]:
        state["model_warned"] = []  # re-arms the UserPromptSubmit line (D-027)
    if turn["context_tokens"]:
        state["context_tokens"] = turn["context_tokens"]  # read by user_prompt_submit.py
    totals = telemetry.turn_totals(turn)
    if usage.total(totals["main"]) or usage.total(totals["subagents"]):
        telemetry.write_metric({
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "session": session_id,
            "project": Path(cwd).name,
            "turn": state["turn"],
            "tem_enabled": enabled,
            "totals": totals,
            "main": turn["main"],
            "subagents": turn["subagents"],
            "advisor": turn["advisor"],
            "tool_calls": turn["tool_calls"],
            "context_tokens": turn["context_tokens"],
            "compacted": turn["compacted"],
            "modules_loaded": turn["modules_loaded"],
        })
    notice = telemetry.user_notice(cfg, state, turn, totals) if enabled else ""
    telemetry.save_state(session_id, state)
    if notice:
        hookio.emit({"systemMessage": notice})  # user only; never additionalContext (D-021)


if __name__ == "__main__":
    hookio.run(main)
