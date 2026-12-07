"""Install / uninstall into a Claude Code home (~/.claude by default).

Safety rules:
- settings.json: only the `hooks` entries whose command contains HOOK_MARKER are added
  or removed. Every other key and every other hook is left as is. A timestamped
  backup is written before any change.
- Nothing outside the skill folder, TEM_HOME and settings.json is touched.
- An existing skill folder that this installer did not create is never overwritten.
"""

import difflib
import json
import os
import shutil
import sys
import time
from pathlib import Path

from . import paths

RUNTIME_ITEMS = ("SKILL.md", "core.md", "modules", "templates", "hooks", "lib", "scripts", "defaults", "mod")
PLUGIN_VAR = "CLAUDE_CODE_PLUGIN_DIRS"
HOOK_SPECS = (
    # (event, matcher, script, timeout seconds)
    ("SessionStart", "startup|clear|compact", "session_start.py", 10),
    ("PreCompact", "manual|auto", "pre_compact.py", 15),
    ("Stop", None, "stop_telemetry.py", 15),
    ("UserPromptSubmit", None, "user_prompt_submit.py", 20),
    ("SessionEnd", "clear", "session_end.py", 20),
    ("PreToolUse", "Agent|Task", "subagent_model.py", 10),
)


class InstallError(Exception):
    pass


# ---------------------------------------------------------------- settings.json

def load_settings(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise InstallError(f"{path} não é um JSON válido ({exc}); nada foi alterado.")
    if not isinstance(data, dict):
        raise InstallError(f"{path} não contém um objeto JSON; nada foi alterado.")
    return data


def is_ours(entry: dict) -> bool:
    return any(paths.HOOK_MARKER in str(h.get("command", "")).replace("\\", "/")
               for h in (entry.get("hooks") or []) if isinstance(h, dict))


def our_entries(skill_dir: Path, python: str) -> dict:
    out = {}
    for event, matcher, script, timeout in HOOK_SPECS:
        hook_path = (skill_dir / "hooks" / script).as_posix()
        entry = {"hooks": [{"type": "command", "command": f'"{python}" "{hook_path}"', "timeout": timeout}]}
        if matcher:
            entry = {"matcher": matcher, **entry}
        out[event] = entry
    return out


def without_ours(hooks: dict) -> dict:
    cleaned = {}
    for event, entries in (hooks or {}).items():
        kept = [e for e in (entries or []) if not (isinstance(e, dict) and is_ours(e))]
        if kept:
            cleaned[event] = kept
    return cleaned


def with_ours(hooks: dict, entries: dict) -> dict:
    merged = without_ours(hooks)
    for event, entry in entries.items():
        merged.setdefault(event, []).append(entry)
    return merged


def count_ours(settings: dict) -> int:
    return sum(1 for entries in (settings.get("hooks") or {}).values()
               for e in (entries or []) if isinstance(e, dict) and is_ours(e))


def hooks_diff(before: dict, after: dict) -> str:
    def lines(settings: dict) -> list:
        if "hooks" not in settings:
            return ['(sem a chave "hooks")']
        return json.dumps({"hooks": settings["hooks"]}, indent=2, ensure_ascii=False).splitlines()
    return "\n".join(difflib.unified_diff(lines(before), lines(after), "settings.json (antes, só 'hooks')",
                                          "settings.json (depois, só 'hooks')", lineterm=""))


def _backup(path: Path) -> Path | None:
    if not path.exists():
        return None
    dest = paths.tem_home() / "backups" / f"settings.json.{time.strftime('%Y%m%d-%H%M%S')}.bak"
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, dest)
    return dest


def _write_settings(path: Path, settings: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tem-tmp")
    tmp.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


# ---------------------------------------------------------------- mod (env)

def plugin_dirs(settings: dict) -> list:
    env = settings.get("env") if isinstance(settings.get("env"), dict) else {}
    return [d for d in str(env.get(PLUGIN_VAR) or "").split(os.pathsep) if d]


def with_plugin_dir(settings: dict, mod_dir: Path, present: bool) -> dict:
    """Settings with our mod folder added to (or removed from) PLUGIN_VAR; other entries stay."""
    ours = mod_dir.as_posix()
    dirs = [d for d in plugin_dirs(settings) if d.replace("\\", "/") != ours]
    if present:
        dirs.append(ours)
    if dirs == plugin_dirs(settings):
        return settings
    after = dict(settings)
    env = dict(settings.get("env") or {})
    if dirs:
        env[PLUGIN_VAR] = os.pathsep.join(dirs)
    else:
        env.pop(PLUGIN_VAR, None)
    after["env"] = env
    if not env:
        after.pop("env")
    return after


# ---------------------------------------------------------------- manifest

def manifest_path() -> Path:
    return paths.tem_home() / "manifest.json"


def load_manifest() -> dict:
    try:
        return json.loads(manifest_path().read_text(encoding="utf-8"))
    except Exception:
        return {}


# ---------------------------------------------------------------- plan / install

def plan_install(source: Path | None = None, python: str | None = None) -> dict:
    """Compute everything install would do, without writing anything."""
    source = (source or paths.SKILL_DIR).resolve()
    target = paths.installed_skill_dir()
    python = python or Path(sys.executable).as_posix()
    settings_path = paths.settings_file()
    if source == target.resolve():
        raise InstallError("Rode o install a partir do repositório (src/), não da cópia instalada.")
    missing = [i for i in RUNTIME_ITEMS if not (source / i).exists()]
    if missing:
        raise InstallError(f"Arquivos ausentes em {source}: {', '.join(missing)}")
    manifest = load_manifest()
    if target.exists() and Path(manifest.get("skill_dir", "")).resolve() != target.resolve():
        raise InstallError(f"{target} já existe e não foi criado por este instalador; nada foi alterado.")

    before = load_settings(settings_path)
    after = dict(before)
    after["hooks"] = with_ours(before.get("hooks") or {}, our_entries(target, python))
    after = with_plugin_dir(after, target / "mod", True)
    files = sorted(str(p.relative_to(source)).replace("\\", "/")
                   for item in RUNTIME_ITEMS
                   for p in ([source / item] if (source / item).is_file() else (source / item).rglob("*"))
                   if p.is_file() and "__pycache__" not in p.parts
                   and not (item == "mod" and {"tests", "types"} & set(p.relative_to(source).parts[1:-1])
                            and p.name != "index.d.ts"))
    return {
        "source": source, "target": target, "python": python, "settings_path": settings_path,
        "mod_dir": target / "mod", "before": before, "after": after, "files": files, "update": target.exists(),
        "other_keys": sorted(k for k in before if k not in ("hooks", "env")),
        "existing_other_hooks": sum(len(v or []) for v in without_ours(before.get("hooks") or {}).values()),
    }


def describe_plan(plan: dict) -> str:
    lines = [
        "Token Efficiency Manager: plano de instalação (dry-run, nada foi gravado)",
        "",
        f"1. {'Atualizar' if plan['update'] else 'Criar'} a skill em: {plan['target']}",
        f"   {len(plan['files'])} arquivos copiados de {plan['source']}",
        f"2. Criar dados do usuário em: {paths.tem_home()} (manifest, backups, métricas, estado)",
        f"3. Backup de {plan['settings_path']} em {paths.tem_home() / 'backups'}",
        f"4. Adicionar {len(HOOK_SPECS)} hooks ao settings.json (Python: {plan['python']}):",
    ]
    for event, matcher, script, timeout in HOOK_SPECS:
        lines.append(f"   - {event}{' [' + matcher + ']' if matcher else ''} -> hooks/{script} (timeout {timeout}s)")
    lines += [
        f"   Hooks de outros sistemas preservados: {plan['existing_other_hooks']}",
        f"   Outras chaves do settings.json, inalteradas: {', '.join(plan['other_keys']) or '(nenhuma)'}",
        "",
        "Diferença no settings.json (só o bloco 'hooks'):",
        hooks_diff(plan["before"], plan["after"]) or "(sem diferença)",
        "",
        f"5. Ligar o indicador (mod) em settings.json, env.{PLUGIN_VAR}:",
        f"   antes:  {os.pathsep.join(plugin_dirs(plan['before'])) or '(não definido)'}",
        f"   depois: {os.pathsep.join(plugin_dirs(plan['after']))}",
        "   As outras variáveis de env ficam como estão.",
        "",
        "Não altera: outros plugins e skills, modelo, permissões, MCP, CLAUDE.md.",
        "Reverter: python <skill>/scripts/tem.py uninstall --yes",
    ]
    return "\n".join(lines)


def install(plan: dict) -> dict:
    target, source = plan["target"], plan["source"]
    staging = target.with_name(target.name + ".tem-new")
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    for rel in plan["files"]:
        dest = staging / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / rel, dest)
    if target.exists():
        shutil.rmtree(target)
    staging.replace(target)

    backup = _backup(plan["settings_path"])
    _write_settings(plan["settings_path"], plan["after"])
    manifest = {
        "installed_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "skill_dir": str(target), "source": str(source), "python": plan["python"],
        "settings_path": str(plan["settings_path"]), "settings_backup": str(backup) if backup else None,
        "had_hooks_key": "hooks" in plan["before"],
        "hooks": our_entries(target, plan["python"]), "files": plan["files"],
    }
    manifest_path().parent.mkdir(parents=True, exist_ok=True)
    manifest_path().write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest


# ---------------------------------------------------------------- uninstall

def plan_uninstall(purge: bool) -> dict:
    settings_path = paths.settings_file()
    before = load_settings(settings_path)
    manifest = load_manifest()
    after = dict(before)
    after = with_plugin_dir(after, paths.installed_skill_dir() / "mod", False)
    if "hooks" in before:
        hooks = without_ours(before.get("hooks") or {})
        if hooks or manifest.get("had_hooks_key", True):
            after["hooks"] = hooks
        else:
            after.pop("hooks")  # the key did not exist before install
    remove = []
    skill = paths.installed_skill_dir()
    if skill.exists():
        remove.append(skill)
    if purge and paths.tem_home().exists():
        remove += [p for p in paths.tem_home().iterdir() if p.name != "backups"]
    return {"settings_path": settings_path, "before": before, "after": after,
            "hooks_removed": count_ours(before), "changed": after != before, "remove": remove, "purge": purge}


def describe_uninstall(plan: dict) -> str:
    lines = ["Token Efficiency Manager: desinstalação",
             f"- Remover {plan['hooks_removed']} hook(s) deste sistema de {plan['settings_path']} (com backup)",
             f"- Desligar o indicador (mod) em env.{PLUGIN_VAR}"]
    lines += [f"- Apagar: {p}" for p in plan["remove"]]
    if not plan["purge"]:
        lines.append(f"- Manter dados (métricas, backups, config) em {paths.tem_home()}; use --purge para apagá-los")
    else:
        lines.append(f"- Manter os backups em {paths.tem_home() / 'backups'}")
    lines.append("- As notas dos projetos (docs/tem/ por padrão) não são tocadas")
    return "\n".join(lines)


def uninstall(plan: dict) -> None:
    if plan["changed"]:
        _backup(plan["settings_path"])
        _write_settings(plan["settings_path"], plan["after"])
    for p in plan["remove"]:
        if p.is_dir():
            shutil.rmtree(p)
        else:
            p.unlink(missing_ok=True)
