"""Project notes kept by the `docs` module: <project>/<docs_dir>/PROGRESS.md and DECISIONS.md."""

import re
from datetime import datetime, timezone
from pathlib import Path

_DECISION = re.compile(r"^#{1,4}\s*(D-\d{3,})\b", re.MULTILINE)


def notes_dir(cwd: str, cfg: dict) -> Path:
    return Path(cwd) / (cfg.get("docs_dir") or "docs/tem")


def decision_ids(path: Path) -> list:
    try:
        return _DECISION.findall(path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return []


def mtime_utc(path: Path) -> datetime | None:
    try:
        return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    except OSError:
        return None


def id_range(ids: list) -> str:
    if not ids:
        return ""
    return ids[0] if len(ids) == 1 else f"{ids[0]}..{ids[-1]}"
