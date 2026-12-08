"""SessionStart hook (startup | clear | compact): inject the small core contract.
On `compact` it also points to the project's progress notes; on `startup` and `clear`, to the continuity
note (STATE.md, then the automatic one), which the model reads only if the request continues that work."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from tem import config, docs, hookio, paths  # noqa: E402


def _handoff(cwd: str, cfg: dict, source: str) -> str:
    """Point to the continuity note (STATE.md, then the automatic one) without reading it."""
    try:
        from tem import handoff
        auto = None
        if config.is_active(cfg, "auto_note"):
            # After /clear the note was just refreshed: point to a frozen copy.
            auto = handoff.keep_previous(cwd, cfg) if source == "clear" else handoff.auto_note(cwd, cfg)
        text = handoff.line(cwd, auto)
        return "\n" + text if text else ""
    except Exception:  # a broken project folder never costs the core contract
        return ""


def main() -> None:
    event = hookio.read_event()
    cwd = event.get("cwd") or os.getcwd()
    cfg = config.load(cwd)
    source = event.get("source", "startup")
    if not config.is_active(cfg, "session_start") or source == "resume":
        return
    core = (paths.SKILL_DIR / "core.md").read_text(encoding="utf-8").strip()
    core = core.replace("{disabled}", ", ".join(config.disabled_modules(cfg)) or "none")
    if source == "compact":
        progress = docs.notes_dir(cwd, cfg) / "PROGRESS.md"
        if progress.exists():
            core += f"\nProject state: {progress.as_posix()} (read it only if the next step needs it)."
    if source in ("startup", "clear"):
        core += _handoff(cwd, cfg, source)
    hookio.emit_context("SessionStart", core)


if __name__ == "__main__":
    hookio.run(main)
