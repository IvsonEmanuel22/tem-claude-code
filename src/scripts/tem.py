"""Token Efficiency Manager CLI.

    python tem.py status
    python tem.py on | off
    python tem.py module <files|commands|delegation|context|docs> on|off
    python tem.py hook <session_start|pre_compact|stop_telemetry|user_prompt_submit|auto_note|cold_guard|subagent_model> on|off
    python tem.py report-mode silent|threshold|always
    python tem.py report [--days N] [--session ID]
    python tem.py install --dry-run [--output FILE]
    python tem.py install --yes
    python tem.py uninstall [--purge] [--yes]
    python tem.py doctor
    python tem.py audit
    python tem.py apply <model|subagent-model> VALUE [--dry-run] [--yes]
"""

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from tem import audit, config, installer, paths, redact, usage, subagent  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def out(text: str) -> None:
    print(redact.redact(text))


def _confirm(args, question: str) -> bool:
    if args.yes:
        return True
    if not sys.stdin.isatty():
        out("Confirmação necessária: rode de novo com --yes.")
        return False
    return input(f"{question} [s/N] ").strip().lower() in ("s", "sim", "y", "yes")


# ---------------------------------------------------------------- toggles

def _set_skill_invocation(disabled: bool) -> str:
    """Hide/show the installed skill from automatic use (its own SKILL.md only)."""
    skill_md = paths.installed_skill_dir() / "SKILL.md"
    if not skill_md.exists():
        return ""
    text = skill_md.read_text(encoding="utf-8")
    line = "disable-model-invocation: true\n"
    head, sep, body = text.partition("\n---\n")
    if not sep:
        return ""
    head = head.replace("\n" + line.strip(), "")
    if disabled:
        head += "\n" + line.strip()
    skill_md.write_text(head + sep + body, encoding="utf-8")
    return " A skill fica " + ("oculta" if disabled else "visível") + " a partir da próxima sessão."


def cmd_on_off(args) -> int:
    enabled = args.command == "on"
    config.save_user({"enabled": enabled})
    note = _set_skill_invocation(not enabled)
    out(("Sistema LIGADO." if enabled else
         "Sistema PAUSADO: núcleo, roteador, PreCompact e avisos desligados; "
         "a telemetria continua registrando para comparação (desligue com: hook stop_telemetry off).") + note)
    return 0


def cmd_module(args) -> int:
    if args.name not in config.V1_MODULES:
        out(f"Módulo desconhecido. Disponíveis: {', '.join(config.V1_MODULES)}")
        return 2
    config.save_user({"modules": {args.name: args.state == "on"}})
    out(f"Módulo {args.name}: {args.state} (vale a partir da próxima sessão ou /clear).")
    return 0


def cmd_hook(args) -> int:
    if args.name not in config.HOOKS:
        out(f"Hook desconhecido. Disponíveis: {', '.join(config.HOOKS)}")
        return 2
    config.save_user({"hooks": {args.name: args.state == "on"}})
    out(f"Hook {args.name}: {args.state} (vale na próxima execução do hook).")
    return 0


def cmd_report_mode(args) -> int:
    config.save_user({"report_mode": args.mode})
    out(f"Modo de relatório: {args.mode}.")
    return 0


BAND_ALERTS = ("opus", "compact", "topic", "broken", "week", "cold")


def cmd_band(args) -> int:
    """Opções da faixa acima da caixa de mensagem (lidas pelo mod a cada 30 s)."""
    what, rest = args.what, args.rest
    if what == "animacoes" and rest in (["on"], ["off"]):
        config.save_user({"faixa": {"animacoes": rest[0] == "on"}})
        out(f"Animações da faixa: {rest[0]} (o \"reduzir movimento\" do sistema também as desliga).")
        return 0
    if what == "tamanho" and rest in (["minima"], ["normal"]):
        config.save_user({"faixa": {"tamanho": rest[0]}})
        out(f"A faixa abre {'mínima' if rest[0] == 'minima' else 'normal'} nas próximas sessões (o –/+ da faixa também lembra a escolha).")
        return 0
    if what == "aviso" and len(rest) == 2 and rest[0] in BAND_ALERTS and rest[1] in ("on", "off"):
        config.save_user({"faixa": {"avisos": {rest[0]: rest[1] == "on"}}})
        out(f"Aviso {rest[0]}: {rest[1]} (vale em até 30 s; os outros avisos continuam).")
        return 0
    out("Uso: faixa animacoes on|off · faixa tamanho minima|normal · "
        f"faixa aviso <{'|'.join(BAND_ALERTS)}> on|off")
    return 2


# ---------------------------------------------------------------- status / doctor

def _swaps() -> int:
    try:
        return len(subagent.log_path().read_text(encoding="utf-8").splitlines())
    except OSError:
        return 0


def cmd_status(args) -> int:
    cfg = config.load(str(Path.cwd()))
    try:
        hooks_installed = installer.count_ours(installer.load_settings(paths.settings_file()))
    except installer.InstallError as exc:
        hooks_installed = f"erro: {exc}"
    metrics = sorted((paths.tem_home() / "metrics").glob("*.jsonl"))
    mods = ", ".join(f"{m}={'on' if (cfg.get('modules') or {}).get(m, True) else 'off'}" for m in config.V1_MODULES)
    hooks = ", ".join(f"{h}={'on' if (cfg.get('hooks') or {}).get(h, True) else 'off'}" for h in config.HOOKS)
    out("\n".join([
        f"Sistema: {'LIGADO' if cfg.get('enabled', True) else 'PAUSADO'}" + ("  (TEM_OFF=1 ativo neste processo)" if config.env_off() else ""),
        f"Módulos: {mods}",
        f"Hooks (config): {hooks}",
        f"Relatório: {cfg.get('report_mode')}  | avisos de contexto: {cfg.get('context_warn_tokens')} tokens",
        _band_line(cfg),
        f"Skill instalada: {'sim' if paths.installed_skill_dir().exists() else 'não'} ({paths.installed_skill_dir()})",
        f"Hooks no settings.json: {hooks_installed} de {len(installer.HOOK_SPECS)}",
        f"Subagentes enviados a modelo mais barato: {_swaps()}",
        f"Métricas: {len(metrics)} arquivo(s) em {paths.tem_home() / 'metrics'}",
    ]))
    return 0


def _band_line(cfg: dict) -> str:
    band = cfg.get("faixa") or {}
    muted = [k for k, v in (band.get("avisos") or {}).items() if v is False]
    return (f"Faixa: animações {'on' if band.get('animacoes', True) else 'off'}, "
            f"abre {band.get('tamanho', 'normal')}, avisos silenciados: {', '.join(muted) or 'nenhum'}")


def cmd_doctor(args) -> int:
    problems, ok = [], []
    try:
        settings = installer.load_settings(paths.settings_file())
        ok.append("settings.json é um JSON válido")
    except installer.InstallError as exc:
        settings = {}
        problems.append(str(exc))
    manifest = installer.load_manifest()
    n = installer.count_ours(settings)
    if n == len(installer.HOOK_SPECS):
        ok.append(f"{n} hooks instalados, sem duplicatas")
    elif n:
        problems.append(f"{n} entradas de hook deste sistema (esperado {len(installer.HOOK_SPECS)}): reinstale")
    for entries in (settings.get("hooks") or {}).values():
        for e in entries or []:
            if isinstance(e, dict) and installer.is_ours(e):
                for h in e.get("hooks", []):
                    parts = [p for p in str(h.get("command", "")).split('"') if p.strip()]
                    for part in parts:
                        if not Path(part).exists():
                            problems.append(f"caminho do hook não existe: {part}")
    if manifest and not Path(manifest.get("python", "")).exists():
        problems.append(f"Python do manifest não existe: {manifest.get('python')}")
    if paths.installed_skill_dir().exists() and manifest:
        src = Path(manifest.get("source", ""))
        def same(rel: str) -> bool:
            a, b = src / rel, paths.installed_skill_dir() / rel
            if not b.exists():
                return False
            if rel == "SKILL.md":  # `tem.py off` adds one frontmatter line on purpose
                line = "\ndisable-model-invocation: true"
                return (a.read_text(encoding="utf-8").replace(line, "")
                        == b.read_text(encoding="utf-8").replace(line, ""))
            return a.read_bytes() == b.read_bytes()
        drift = [f for f in manifest.get("files", []) if (src / f).exists() and not same(f)]
        if drift:
            problems.append(f"{len(drift)} arquivo(s) da cópia instalada diferem do repositório (rode install de novo): "
                            + ", ".join(drift[:5]))
        else:
            ok.append("cópia instalada igual ao repositório")
    errors = paths.tem_home() / "errors.log"
    if errors.exists():
        lines = errors.read_text(encoding="utf-8", errors="replace").splitlines()
        if lines:
            problems.append(f"{len(lines)} erro(s) de hook registrados; último: {lines[-1][:160]}")
    out("\n".join([f"OK  {m}" for m in ok] + [f"ERRO {m}" for m in problems]) or "Nada instalado.")
    return 1 if problems else 0


# ---------------------------------------------------------------- report

def _load_metrics(days: int, session: str | None) -> list:
    since = datetime.now() - timedelta(days=days)
    rows = []
    for f in sorted((paths.tem_home() / "metrics").glob("*.jsonl")):
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                r = json.loads(line)
                if session and r.get("session") != session:
                    continue
                if datetime.fromisoformat(r["ts"]) >= since:
                    rows.append(r)
            except Exception:
                continue
    return rows


def _fmt(n: float) -> str:
    return f"{n / 1e6:.2f}M" if n >= 1e6 else f"{n / 1e3:.1f}k" if n >= 1e3 else f"{n:.0f}"


def cmd_report(args) -> int:
    rows = _load_metrics(args.days, args.session)
    if not rows:
        out("Sem métricas no período.")
        return 0
    groups = defaultdict(lambda: {"turns": 0, "sessions": set(), "main": usage.empty(), "sub": usage.empty(),
                                  "adv": usage.empty(), "usd": 0.0, "usd_unknown": False, "tools": 0,
                                  "modules": defaultdict(int)})
    for r in rows:
        g = groups["ligado" if r.get("tem_enabled", True) else "pausado"]
        g["turns"] += 1
        g["sessions"].add(r.get("session"))
        g["main"] = usage.add(g["main"], r["totals"]["main"])
        g["sub"] = usage.add(g["sub"], r["totals"]["subagents"])
        g["adv"] = usage.add(g["adv"], r["totals"].get("advisor") or {})
        for part in ("main", "subagents"):
            value = r["totals"][part].get("api_equiv_usd")
            g["usd"] += value or 0
            g["usd_unknown"] |= bool(r["totals"][part].get("price_unknown"))
        g["tools"] += sum((r.get("tool_calls") or {}).values())
        for m in r.get("modules_loaded") or []:
            g["modules"][m] += 1
    lines = [f"Relatório TEM: últimos {args.days} dia(s)" + (f", sessão {args.session}" if args.session else "")]
    for name, g in groups.items():
        t = usage.add(g["main"], g["sub"])
        lines += [
            "",
            f"[sistema {name}] {len(g['sessions'])} sessão(ões), {g['turns']} turno(s), {g['tools']} chamadas de ferramenta",
            f"  principal : in {_fmt(g['main']['input'])} | out {_fmt(g['main']['output'])} | cache lido {_fmt(g['main']['cache_read'])} | cache escrito {_fmt(g['main']['cache_write_5m'] + g['main']['cache_write_1h'])}",
            f"  subagentes: in {_fmt(g['sub']['input'])} | out {_fmt(g['sub']['output'])} | cache lido {_fmt(g['sub']['cache_read'])} | cache escrito {_fmt(g['sub']['cache_write_5m'] + g['sub']['cache_write_1h'])}",
            f"  total {_fmt(usage.total(t))} tokens | média por turno {_fmt(usage.total(t) / g['turns'])}"
            f" | equivalente de API ~US$ {g['usd']:.2f}" + (" (há modelos sem preço)" if g["usd_unknown"] else ""),
        ]
        if usage.total(g["adv"]):
            lines.append(f"  advisor (à parte, não somado ao total): {_fmt(usage.total(g['adv']))} tokens")
        if g["modules"]:
            lines.append("  módulos lidos: " + ", ".join(f"{m}×{n}" for m, n in sorted(g["modules"].items())))
    if len(groups) == 2:
        on, off = groups["ligado"], groups["pausado"]
        avg_on = usage.total(usage.add(on["main"], on["sub"])) / on["turns"]
        avg_off = usage.total(usage.add(off["main"], off["sub"])) / off["turns"]
        lines += ["", f"Média por turno, ligado vs pausado: {_fmt(avg_on)} vs {_fmt(avg_off)} "
                      "(tarefas diferentes em cada período: indicativo, não medição controlada)."]
    out("\n".join(lines))
    return 0


# ---------------------------------------------------------------- install / uninstall

def cmd_install(args) -> int:
    try:
        plan = installer.plan_install()
    except installer.InstallError as exc:
        out(f"ERRO: {exc}")
        return 1
    text = installer.describe_plan(plan)
    if args.dry_run:
        out(text)
        if args.output:
            Path(args.output).write_text(redact.redact(text) + "\n", encoding="utf-8")
            out(f"\nPlano salvo em {args.output}")
        return 0
    out(text.replace("(dry-run, nada foi gravado)", ""))
    if not _confirm(args, "Instalar agora?"):
        out("Cancelado. Nada foi alterado.")
        return 1
    manifest = installer.install(plan)
    out(f"Instalado. Backup do settings.json: {manifest['settings_backup'] or '(não havia settings.json)'}\n"
        "Reinicie o Claude Code (ou abra uma nova sessão) para carregar os hooks.")
    return 0


def cmd_uninstall(args) -> int:
    try:
        plan = installer.plan_uninstall(args.purge)
    except installer.InstallError as exc:
        out(f"ERRO: {exc}")
        return 1
    out(installer.describe_uninstall(plan))
    if not plan["hooks_removed"] and not plan["remove"]:
        out("Nada a remover.")
        return 0
    if not _confirm(args, "Desinstalar agora?"):
        out("Cancelado. Nada foi alterado.")
        return 1
    installer.uninstall(plan)
    out("Desinstalado. Reinicie o Claude Code para descarregar os hooks.")
    return 0


# ---------------------------------------------------------------- main

def cmd_audit(args) -> int:
    rows = audit.audit(Path.cwd())
    out("\n".join(f"- {item}: {value}  [{note}]" for item, value, note in rows))
    return 0


def cmd_apply(args) -> int:
    if not re.fullmatch(r"[A-Za-z0-9._\[\]-]{1,60}", args.value):
        out("Valor inválido: use um apelido ou id de modelo (ex.: sonnet).")
        return 2
    path = paths.settings_file()
    try:
        settings = installer.load_settings(path)
    except installer.InstallError as exc:
        out(str(exc))
        return 1
    after, before = audit.with_value(settings, args.item, args.value)
    out(f"{path}\n  {'.'.join(audit.APPLY_KEYS[args.item])}: {before or '(não definido)'} -> {args.value}")
    if args.dry_run:
        out("Dry-run: nada foi gravado.")
        return 0
    if not _confirm(args, "Aplicar?"):
        return 1
    backup = installer._backup(path)
    installer._write_settings(path, after)
    out(f"Aplicado. Backup: {backup or '(o arquivo não existia)'}. Vale na próxima sessão.")
    return 0


def _user_only(args) -> bool:
    """Commands that change ~/.claude or hooks: never from inside a Claude Code session,
    where the model (or a malicious file steering it) could invoke them. Claude Code sets
    CLAUDECODE=1 for every command it runs; the skill router also allows only a safe list."""
    if args.command in ("install", "apply"):
        return not args.dry_run
    return args.command in ("uninstall", "hook")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="tem.py", description="Token Efficiency Manager")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    sub.add_parser("on")
    sub.add_parser("off")
    sub.add_parser("doctor")
    sub.add_parser("audit")
    a = sub.add_parser("apply")
    a.add_argument("item", choices=sorted(audit.APPLY_KEYS))
    a.add_argument("value")
    a.add_argument("--dry-run", action="store_true")
    a.add_argument("--yes", action="store_true")
    m = sub.add_parser("module")
    m.add_argument("name")
    m.add_argument("state", choices=["on", "off"])
    h = sub.add_parser("hook")
    h.add_argument("name")
    h.add_argument("state", choices=["on", "off"])
    f = sub.add_parser("faixa")
    f.add_argument("what", choices=["animacoes", "tamanho", "aviso"])
    f.add_argument("rest", nargs="*")
    rm = sub.add_parser("report-mode")
    rm.add_argument("mode", choices=["silent", "threshold", "always"])
    r = sub.add_parser("report")
    r.add_argument("--days", type=int, default=7)
    r.add_argument("--session")
    i = sub.add_parser("install")
    i.add_argument("--dry-run", action="store_true")
    i.add_argument("--output")
    i.add_argument("--yes", action="store_true")
    u = sub.add_parser("uninstall")
    u.add_argument("--purge", action="store_true")
    u.add_argument("--yes", action="store_true")
    args = p.parse_args(argv)
    if _user_only(args) and os.environ.get("CLAUDECODE"):
        out(f"Recusado: `{args.command}` só pode ser rodado por você, num terminal fora do Claude Code.\n"
            f"Abra um terminal e rode: python \"{Path(__file__).resolve()}\" {' '.join(argv or sys.argv[1:])}")
        return 2
    handlers = {"status": cmd_status, "on": cmd_on_off, "off": cmd_on_off, "doctor": cmd_doctor,
                "module": cmd_module, "hook": cmd_hook, "faixa": cmd_band, "report-mode": cmd_report_mode,
                "report": cmd_report, "install": cmd_install, "uninstall": cmd_uninstall,
                "audit": cmd_audit, "apply": cmd_apply}
    return handlers[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
