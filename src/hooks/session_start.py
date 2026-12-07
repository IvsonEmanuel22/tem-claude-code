"""SessionStart hook (startup | clear | compact): inject the small core contract.
On `compact` it also points to the project's progress notes, and on `clear` to the automatic note."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from tem import config, docs, hookio, paths  # noqa: E402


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
    if source == "clear" and config.is_active(cfg, "auto_note"):
        from tem import note
        previous = note.keep_previous(cwd, cfg)
        if previous:
            core += (f"\nWhere the previous conversation stopped: {previous.as_posix()} "
                     "(read it only if the user continues that work).")
    hookio.emit_context("SessionStart", core)


if __name__ == "__main__":
    hookio.run(main)
