"""Hold ONE message when resuming a big conversation after a long pause (S4, zero tokens).
Sending the same message again releases the pause; commands and automatic notifications are never held."""

import time
from pathlib import Path

from . import config, paths, telemetry, transcript


def _duration(minutes: int) -> str:
    if minutes < 60:
        return f"{minutes} min"
    hours, rest = divmod(minutes, 60)
    return f"{hours}h{rest:02d}" if rest else f"{hours}h"


def check(event: dict, cfg: dict, now: float | None = None) -> str:
    """The reason to show when the prompt must be held; empty string lets it through."""
    prompt = str(event.get("prompt") or "").strip()
    session_id, path = event.get("session_id"), event.get("transcript_path")
    if not config.is_active(cfg, "cold_guard") or not (prompt and session_id and path):
        return ""
    if prompt.startswith(("/", *transcript.AUTOMATIC)):  # commands and automatic notifications
        return ""
    last = transcript.last_request(Path(path))
    if not last:
        return ""
    opts = cfg.get("cold_guard") or {}
    minutes = int(((now or time.time()) - last["at"]) // 60)
    if minutes < int(opts.get("idle_minutes", 55)) or last["tokens"] < int(opts.get("min_tokens", 150_000)):
        return ""
    # Imported only when a message may be held: every other prompt skips this cost.
    import hashlib
    from . import note
    state = telemetry.load_state(session_id)
    held = state.get("cold_held") or {}
    digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    if held.get("at") == last["at"] and (held.get("released") or held.get("prompt") == digest):
        state["cold_held"] = {**held, "released": True}
        telemetry.save_state(session_id, state)
        return ""
    state["cold_held"] = {"at": last["at"], "prompt": digest}
    telemetry.save_state(session_id, state)  # saved first: if this fails, nothing is held
    try:
        saved = note.write(event, cfg, force=True)
    except Exception:
        saved = None
    memory = "já expirou" if minutes >= 60 else "está para expirar"
    clear = "Começar leve: digite /clear e peça o que precisa."
    if saved:
        where = f"{cfg.get('docs_dir') or 'docs/tem'}/{note.PREVIOUS}"
        clear = (f"Começar leve: digite /clear e peça \"continue de onde paramos\". "
                 f"Onde você parou já está anotado (depois do /clear: {where}).")
    return "\n".join([
        f"TEM segurou sua mensagem. Você ficou {_duration(minutes)} parado e a conversa está grande "
        f"(~{round(last['tokens'] / 1000)} mil tokens).",
        f"A memória rápida {memory}: continuar relê a conversa inteira e gasta bem mais do seu limite.",
        "",
        "Você escolhe:",
        "• Continuar assim mesmo: envie a mesma mensagem de novo.",
        f"• {clear}",
        "",
        "Para desligar este aviso, num terminal fora do Claude Code:",
        f'python "{(paths.SKILL_DIR / "scripts" / "tem.py").as_posix()}" hook cold_guard off',
    ])
