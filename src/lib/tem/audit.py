"""`/tem setup`: read-only audit of what makes every session cost more, and the one-key
changes the user may apply. Reads names and sizes only; never prints values of secrets."""

import json
import re
import time
from collections import Counter
from pathlib import Path

from . import paths

APPLY_KEYS = {"model": ("model",), "subagent-model": ("env", "CLAUDE_CODE_SUBAGENT_MODEL")}
MCP_USE = re.compile(r'"name"\s*:\s*"mcp__([^"]+?)__')


def _json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def global_config() -> Path:
    """~/.claude.json sits beside the Claude home, or inside it when the home is redirected."""
    inside = paths.claude_home() / ".claude.json"
    return inside if inside.exists() else paths.claude_home().parent / ".claude.json"


def mcp_names(cwd: Path) -> list:
    cfg = _json(global_config())
    names = set(cfg.get("mcpServers") or {})
    for key, project in (cfg.get("projects") or {}).items():
        if Path(key) == cwd and isinstance(project, dict):
            names |= set(project.get("mcpServers") or {})
    names |= set(_json(cwd / ".mcp.json").get("mcpServers") or {})
    return sorted(names)


def mcp_calls(days: int = 14) -> Counter:
    calls, since = Counter(), time.time() - days * 86400
    for f in (paths.claude_home() / "projects").rglob("*.jsonl"):
        try:
            if f.stat().st_mtime >= since:
                with f.open(encoding="utf-8", errors="replace") as fh:
                    for line in fh:
                        calls.update(MCP_USE.findall(line))
        except OSError:
            continue
    return calls


def audit(cwd: Path) -> list:
    """Facts as (item, current value, note) rows."""
    settings = _json(paths.settings_file())
    env = settings.get("env") if isinstance(settings.get("env"), dict) else {}
    rows = [
        ("modelo padrão", settings.get("model") or "(não definido)", "apply model <alias>"),
        ("modelo dos subagentes", env.get("CLAUDE_CODE_SUBAGENT_MODEL") or "(não definido: herdam o da sessão)",
         "apply subagent-model <alias>"),
        ("compact automático", ", ".join(f"{k}={settings[k]}" for k in ("autoCompactEnabled", "autoCompactWindow")
                                         if k in settings) or "(padrão)", "ajuste com /config ou /autocompact"),
    ]
    calls = mcp_calls()
    for name in mcp_names(cwd):
        key = re.sub(r"[^A-Za-z0-9_-]", "_", name)
        rows.append((f"MCP {name}", f"{calls.get(key, 0)} chamada(s) em 14 dias", "remover: claude mcp remove"))
    for label, f in (("CLAUDE.md do usuário", paths.claude_home() / "CLAUDE.md"), ("CLAUDE.md do projeto", cwd / "CLAUDE.md")):
        if f.is_file():
            chars = len(f.read_text(encoding="utf-8", errors="replace"))
            rows.append((label, f"~{chars // 4} tokens (estimativa: caracteres/4)", "editar à mão"))
    return rows


def with_value(settings: dict, item: str, value: str) -> tuple:
    """(new settings, previous value) with exactly one key changed."""
    after = dict(settings)
    keys = APPLY_KEYS[item]
    if len(keys) == 1:
        after[keys[0]] = value
        return after, settings.get(keys[0])
    parent = dict(after.get(keys[0]) or {})
    before = parent.get(keys[1])
    parent[keys[1]] = value
    after[keys[0]] = parent
    return after, before
