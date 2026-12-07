"""UserPromptSubmit hook. First, hold a message that would resume a big conversation after a long
pause (cold.py). Otherwise, when the context crossed a warning threshold, add ONE short line
to the model's context so it can recommend /compact or /clear at the end of its answer
(semi-automatic model, D-027). The model knows the topic; the hook knows the size.

The size comes from the state the Stop hook already saved (no transcript read here).
Each threshold fires once and re-arms after a compaction. Never runs any command."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from tem import cold, config, hookio, telemetry  # noqa: E402

LINE = ("[TEM] context ~{ctx}k (limit {lim}k). For THIS answer only: end with ONE line, one command in backticks and why: "
        "`/clear` (done or new topic) or `/compact <keep/drop>` (continuing). "
        "Not mid-edit; never run it; later answers without a new [TEM] line recommend nothing.")


def main() -> None:
    event = hookio.read_event()
    cfg = config.load(event.get("cwd") or os.getcwd())
    held = cold.check(event, cfg)
    if held:
        hookio.emit({"decision": "block", "reason": held})
        return
    if not config.is_active(cfg, "user_prompt_submit") or "context" in config.disabled_modules(cfg):
        return
    session_id = event.get("session_id")
    if not session_id:
        return
    state = telemetry.load_state(session_id)
    ctx = int(state.get("context_tokens") or 0)
    warned = state.get("model_warned") or []
    crossed = [t for t in telemetry.warn_limits(cfg) if ctx >= t and t not in warned]
    if not crossed:
        return
    state["model_warned"] = sorted(set(warned) | set(crossed))
    telemetry.save_state(session_id, state)
    hookio.emit_context("UserPromptSubmit", LINE.format(ctx=ctx // 1000, lim=max(crossed) // 1000))


if __name__ == "__main__":
    hookio.run(main)
