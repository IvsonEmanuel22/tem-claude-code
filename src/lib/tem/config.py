"""Configuration: defaults < ~/.claude/tem/config.json < <project>/.claude/tem.json."""

import json
import os
from pathlib import Path

from . import paths

V1_MODULES = ("files", "commands", "delegation", "context", "docs")
HOOKS = ("session_start", "pre_compact", "stop_telemetry", "user_prompt_submit",
         "auto_note", "cold_guard", "subagent_model")


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _merge(base: dict, override: dict) -> dict:
    """Recursive merge: nested dicts (modules, hooks, faixa.avisos) keep the keys not overridden."""
    out = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def defaults() -> dict:
    return _read_json(paths.SKILL_DIR / "defaults" / "config.json")


def user_config_path() -> Path:
    return paths.tem_home() / "config.json"


def load(cwd: str | None = None) -> dict:
    cfg = _merge(defaults(), _read_json(user_config_path()))
    if cwd:
        cfg = _merge(cfg, _read_json(Path(cwd) / ".claude" / "tem.json"))
    return cfg


def env_off() -> bool:
    return os.environ.get("TEM_OFF", "").strip().lower() not in ("", "0", "false", "no")


def is_active(cfg: dict, hook: str | None = None) -> bool:
    """False when the whole system or this hook is switched off."""
    if env_off() or not cfg.get("enabled", True):
        return False
    if hook and not (cfg.get("hooks") or {}).get(hook, True):
        return False
    return True


def disabled_modules(cfg: dict) -> list:
    mods = cfg.get("modules") or {}
    return [m for m in V1_MODULES if not mods.get(m, True)]


def save_user(cfg_changes: dict) -> Path:
    """Write only the user's own overrides (never the merged defaults)."""
    path = user_config_path()
    current = _read_json(path)
    updated = _merge(current, cfg_changes)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(updated, indent=2) + "\n", encoding="utf-8")
    return path
