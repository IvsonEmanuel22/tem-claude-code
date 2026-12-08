"""Handoff line for a new conversation: points to the project's continuity note, never reads it.

Order: STATE.md at the project root (written by the user or the model), then the automatic note
(STATE-auto.md; after /clear, its frozen copy STATE-auto.anterior.md). Only stat() is used, so the
SessionStart hook stays fast and the model decides whether the note is worth reading."""

import os
import time
from pathlib import Path

from . import docs

STALE_DAYS = 7
AUTO_NAME = "STATE-auto.md"  # written by note.py (kept here so this hook path skips its heavy imports)
PREVIOUS_NAME = "STATE-auto.anterior.md"


def auto_note(cwd: str, cfg: dict) -> Path:
    return docs.notes_dir(cwd, cfg) / AUTO_NAME


def keep_previous(cwd: str, cfg: dict, max_age_hours: int = 24) -> Path | None:
    """At the start of a /clear'ed session: freeze the last note under its own name
    (the new session will overwrite the original)."""
    import shutil
    current = auto_note(cwd, cfg)
    try:
        if time.time() - current.stat().st_mtime > max_age_hours * 3600:
            return None
        return Path(shutil.copy2(current, current.with_name(PREVIOUS_NAME)))
    except OSError:
        return None


def age(seconds: float) -> str:
    seconds = max(0.0, seconds)
    if seconds < 3600:
        return f"{int(seconds // 60)} min"
    if seconds < 48 * 3600:
        return f"{int(seconds // 3600)}h"
    return f"{int(seconds // 86400)}d"


def _label(path: Path, cwd: str) -> str:
    try:
        rel = os.path.relpath(path, cwd)
    except ValueError:  # another drive on Windows
        return path.as_posix()
    return Path(rel).as_posix() if not rel.startswith("..") else path.as_posix()


def _entry(path: Path, cwd: str, now: float) -> str | None:
    try:
        if not path.is_file():
            return None
        seconds = now - path.stat().st_mtime
    except OSError:  # missing folder, no permission
        return None
    text = f"{_label(path, cwd)} (updated {age(seconds)} ago"
    if seconds > STALE_DAYS * 86400:
        text += ", may be stale, confirm with user"
    return text + ")"


def line(cwd: str, auto_note: Path | None) -> str:
    """One short line for the model, or "" when there is no note."""
    now = time.time()
    candidates = [Path(cwd) / "STATE.md"]
    if auto_note is not None:
        candidates.append(auto_note)
    found = [e for e in (_entry(p, cwd, now) for p in candidates) if e]
    if not found:
        return ""
    head = "Handoff note: " if len(found) == 1 else "Handoff notes: "
    return (head + "; ".join(found) + ". If the user's request continues prior work, read it before acting;"
            " for unrelated questions, don't.")
