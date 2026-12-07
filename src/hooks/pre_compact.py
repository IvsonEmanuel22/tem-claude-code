"""PreCompact hook (manual | auto): print instructions for the compaction summary.
Never blocks compaction."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from tem import compact, config, hookio, note, telemetry  # noqa: E402


def main() -> None:
    event = hookio.read_event()
    cwd = event.get("cwd") or os.getcwd()
    cfg = config.load(cwd)
    path = event.get("transcript_path")
    sid = event.get("session_id")
    if sid and not config.env_off():
        # The size the Stop hook saved is stale once compaction runs: clear it so the
        # UserPromptSubmit line does not fire on the old size, and re-arm it (D-027).
        state = telemetry.load_state(sid)
        state["context_tokens"], state["model_warned"] = 0, []
        telemetry.save_state(sid, state)
    try:
        note.write(event, cfg, force=True)
    except Exception:
        pass
    if not config.is_active(cfg, "pre_compact") or not path:
        return
    text = compact.build_instructions(Path(path), cwd, cfg, event.get("custom_instructions") or "")
    if text:
        hookio.write(text)


if __name__ == "__main__":
    hookio.run(main)
