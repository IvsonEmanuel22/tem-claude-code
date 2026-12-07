"""Where things live. Every location can be redirected by an environment variable,
so tests and the benchmark never touch the real ~/.claude."""

import os
from pathlib import Path

# src/ when running from the repo, or the installed skill folder.
SKILL_DIR = Path(__file__).resolve().parents[2]
SKILL_NAME = "tem"
HOOK_MARKER = f"skills/{SKILL_NAME}/hooks/"


def claude_home() -> Path:
    """~/.claude, unless TEM_CLAUDE_HOME or CLAUDE_CONFIG_DIR points elsewhere."""
    for var in ("TEM_CLAUDE_HOME", "CLAUDE_CONFIG_DIR"):
        value = os.environ.get(var, "").strip()
        if value:
            return Path(value)
    return Path.home() / ".claude"


def tem_home() -> Path:
    """User data: config, metrics, state, backups, manifest."""
    value = os.environ.get("TEM_HOME", "").strip()
    return Path(value) if value else claude_home() / "tem"


def installed_skill_dir() -> Path:
    return claude_home() / "skills" / SKILL_NAME


def settings_file() -> Path:
    return claude_home() / "settings.json"
