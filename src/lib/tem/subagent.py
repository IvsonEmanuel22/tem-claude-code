"""Send simple search/read subagents to a cheaper model (S3). Conservative: any doubt keeps
the original call. Never upgrades, never overrides a model the caller chose."""

import json
import os
import re
import time
from pathlib import Path

from . import config, paths, transcript

TOOLS = ("Agent", "Task")
GENERIC = (None, "", "general-purpose", "claude")
_RANK = {"haiku": 1, "sonnet": 2, "opus": 3, "fable": 4}
_LOCATE = re.compile(r"(?i)\b(find|search|locate|list|grep|where|look for|procur\w*|busc\w*|list[ae]\w*|ach[ae]r?"
                     r"|localiz\w*|encontr\w*|onde)\b")
_READ = re.compile(r"(?i)\b(read|summari[sz]e|count|leia|ler|resum\w*|cont[ae]r?)\b")
_HARD = re.compile(r"(?i)\b(implement\w*|fix\w*|refactor\w*|design\w*|architect\w*|review\w*|audit\w*|debug\w*"
                   r"|analy[sz]\w*|write|edit|modify|create|build|migrat\w*|plan\w*|secur\w*|vulnerab\w*|why"
                   r"|root cause|test|run|compare|evaluate|decide|recommend\w*|corrij\w*|corrig\w*|refator\w*"
                   r"|projet[ae]r|arquitet\w*|revis\w*|depur\w*|analis\w*|escrev\w*|edit[ae]\w*|cri[ae]r?|migr\w*"
                   r"|planej\w*|seguran\w*|por que|causa|test[ae]r?|rod[ae]r?|compar\w*|avali\w*|decid\w*"
                   r"|recomend\w*)\b")


def _rank(model: str) -> int:
    return next((r for name, r in _RANK.items() if name in model.lower()), 0)


def choose(tool_input: dict, cfg: dict) -> str:
    """The cheaper model for this call, or "" to leave it alone."""
    if tool_input.get("model") or tool_input.get("resume"):
        return ""
    kind = tool_input.get("subagent_type")
    if kind != "Explore" and kind not in GENERIC:  # custom agents and forks have their own model
        return ""
    prompt = str(tool_input.get("prompt") or "")
    text = f"{tool_input.get('description') or ''}\n{prompt}"
    if not prompt or len(prompt) > 1500 or _HARD.search(text):
        return ""
    models = cfg.get("subagent_model") or {}
    if kind == "Explore":
        if _LOCATE.search(text) and not _READ.search(text) and len(prompt) <= 600:
            return str(models.get("explore") or "haiku")
        return str(models.get("other") or "sonnet")
    if _LOCATE.search(text) or _READ.search(text):
        return str(models.get("other") or "sonnet")
    return ""


def _user_defined(name: str, cwd: str) -> bool:
    """An agent file of the user's with this name replaces the built-in one: its model is their choice."""
    wanted = re.compile(rf"(?im)^name:\s*[\"']?{re.escape(name)}[\"']?\s*$")
    for folder in (paths.claude_home() / "agents", Path(cwd) / ".claude" / "agents"):
        for f in folder.rglob("*.md"):
            try:
                if wanted.search(f.read_text(encoding="utf-8", errors="replace")[:2000]):
                    return True
            except OSError:
                continue
    return False


def decide(event: dict, cfg: dict) -> dict | None:
    """Hook output that swaps the model, or None. `updatedInput` replaces the whole input,
    and no permissionDecision is sent: the normal permission flow stays."""
    tool_input = event.get("tool_input")
    if (event.get("tool_name") not in TOOLS or not isinstance(tool_input, dict)
            or not config.is_active(cfg, "subagent_model") or os.environ.get("CLAUDE_CODE_SUBAGENT_MODEL")):
        return None
    model = choose(tool_input, cfg)
    if model and _user_defined(tool_input.get("subagent_type") or "general-purpose", event.get("cwd") or os.getcwd()):
        return None
    last = transcript.last_request(Path(event.get("transcript_path") or ""))
    if not model or not last or not 0 < _rank(model) < _rank(last["model"]):
        return None
    _record({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "session": event.get("session_id"),
             "type": tool_input.get("subagent_type") or "general-purpose", "from": last["model"], "to": model})
    return {
        "hookSpecificOutput": {"hookEventName": "PreToolUse", "updatedInput": {**tool_input, "model": model}},
        "systemMessage": f"TEM: busca simples enviada a um subagente no {model.capitalize()} "
                         "(desligar: tem.py hook subagent_model off).",
    }


def log_path() -> Path:
    return paths.tem_home() / "subagent-models.jsonl"


def _record(row: dict) -> None:
    try:
        log_path().parent.mkdir(parents=True, exist_ok=True)
        with log_path().open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")
    except OSError:
        pass
