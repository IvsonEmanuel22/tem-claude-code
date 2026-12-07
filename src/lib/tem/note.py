"""Automatic "where you stopped" note (zero tokens): <project>/<docs_dir>/STATE-auto.md.

Built by script from the transcript tail and git. The user's own requests are copied, redacted
first and truncated after. Files that look like secrets are left out."""

import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from . import config, docs, redact, transcript

NAME = "STATE-auto.md"
PREVIOUS = "STATE-auto.anterior.md"
_SECRET_FILE = re.compile(r"(?i)(^|/)([^/]*\.env(\.[^/]*)?|\.envrc|\.npmrc|\.netrc|\.pypirc|id_(rsa|ed25519)[^/]*"
                          r"|[^/]*\.(pem|key|pfx|p12|kdbx|ppk|keystore|jks)"
                          r"|[^/]*(secret|credential|password|senha|token)[^/]*)(/|$)")
GIT_BUDGET_SECONDS = 6  # all git calls of one note together: the hooks have their own timeouts
_NEXT = re.compile(r"(?i)(?:pr[óo]ximos? passos?|next steps?)(?: é)?\s*[:\-–]\s*(\S[^\n]*)")
_PASTED = re.compile(r"(?s)<pasted_content\b[^>]*>.*?</pasted_content[^>]*>")
_INJECTED = re.compile(r"(?s)<(system-reminder|ide_[\w-]+)\b[^>]*>.*?</\1>")


def path_for(cwd: str, cfg: dict) -> Path:
    return docs.notes_dir(cwd, cfg) / NAME


def _clip(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def user_requests(records: list) -> list:
    """What the user typed, oldest first (injected blocks, commands and tool results left out)."""
    found = []
    for rec in records:
        if rec.get("type") != "user" or any(rec.get(k) for k in ("isSidechain", "isMeta", "isCompactSummary")):
            continue
        content = transcript.message(rec).get("content")
        if isinstance(content, list):
            content = "\n".join(str(c.get("text", "")) for c in content
                                if isinstance(c, dict) and c.get("type") == "text")
        if not isinstance(content, str):
            continue
        text = _INJECTED.sub("", _PASTED.sub("[texto colado]", content)).strip()
        if not text or text.startswith(transcript.AUTOMATIC):
            continue
        found.append(text[:20_000])
    # Redact only what can reach the note (before any truncation to its final size).
    return [redact.redact(t) for t in found[-20:]]


def next_step(requests: list) -> str:
    for text in reversed(requests):
        found = _NEXT.findall(text)
        if found:
            return _clip(found[-1], 200)
    return ""


def _git(cwd: str, deadline: float, *args: str) -> list:
    """Output lines of a read-only git command; [] without git, outside a repository or out of time.
    Output goes to a file, not a pipe: on Windows a killed git wrapper can leave a child holding the pipe."""
    left = min(3.0, deadline - time.monotonic())
    if left <= 0:
        return []
    try:
        with tempfile.TemporaryFile() as out:
            run = subprocess.run(["git", "--no-optional-locks", "-c", "core.quotepath=false",
                                  "-c", "core.fsmonitor=false", *args], cwd=cwd, stdin=subprocess.DEVNULL,
                                 stdout=out, stderr=subprocess.DEVNULL, timeout=left)
            out.seek(0)
            data = out.read()
    except (OSError, subprocess.SubprocessError):
        return []
    if run.returncode != 0:
        return []
    return [line for line in data.decode("utf-8", errors="replace").splitlines() if line.strip()]


def _changed_files(cwd: str, deadline: float) -> tuple[list, int]:
    shown, hidden = [], 0
    # "-- .": the project may sit inside a bigger repository (even the home folder).
    for line in _git(cwd, deadline, "status", "--porcelain", "--untracked-files=all", "--", "."):
        status, name = line[:2].strip(), line[3:].strip()
        parts = [p.strip('"') for p in name.split(" -> ")]
        if "STATE-auto" in name:
            continue
        if any(_SECRET_FILE.search(p) for p in parts):
            hidden += 1
            continue
        shown.append(redact.redact(f"{status} {' -> '.join(parts)}"))
    return shown, hidden


def _decisions(cwd: str, cfg: dict, deadline: float) -> tuple[str, list]:
    notes = (cfg.get("docs_dir") or "docs/tem").rstrip("/")
    files = [f for f in dict.fromkeys(["docs/DECISIONS.md", f"{notes}/DECISIONS.md"]) if (Path(cwd) / f).is_file()]
    if not files:
        return "", []
    added = [line[1:].lstrip("# ")
             for line in _git(cwd, deadline, "diff", "--no-ext-diff", "--no-textconv", "HEAD", "-U0", "--", *files)
             if line.startswith("+#")]
    if added:
        return "Decisões novas (ainda sem commit)", added[-5:]
    headings = []
    for f in files:
        text = (Path(cwd) / f).read_text(encoding="utf-8", errors="replace")
        headings += [m.lstrip("# ") for m in re.findall(r"^#{1,4}\s*D-\d{3,}.*$", text, re.MULTILINE)]
    return "Últimas decisões registradas", headings[-3:]


def render(cwd: str, cfg: dict, session_id: str, requests: list) -> str:
    limit = int((cfg.get("note") or {}).get("max_requests") or 5)
    lines = ["# Onde parou (nota automática do TEM)", "",
             f"Atualizada em {time.strftime('%Y-%m-%d %H:%M')} · sessão {session_id}",
             "Feita por script, sem modelo. Pode estar incompleta: confira no código."]

    def section(title: str, items: list) -> None:
        if items:
            lines.extend(["", f"## {title}", *[f"- {i}" for i in items]])

    step = next_step(requests)
    section("Próximo passo (escrito por você)", [step] if step else [])
    section("Últimos pedidos (do mais antigo ao mais novo)", [_clip(r, 200) for r in requests[-limit:]])
    deadline = time.monotonic() + GIT_BUDGET_SECONDS
    files, hidden = _changed_files(cwd, deadline)
    extra = [f"(+{len(files) - 20} arquivos)"] if len(files) > 20 else []
    if hidden:
        extra.append(f"({hidden} arquivo(s) sensível(is) omitido(s))")
    section("Arquivos alterados (git)", files[:20] + extra)
    stat = _git(cwd, deadline, "diff", "--no-ext-diff", "--no-textconv", "--shortstat", "HEAD", "--", ".")
    section("Tamanho das mudanças", [stat[-1].strip()] if stat else [])
    section("Commits recentes", [redact.redact(c) for c in _git(cwd, deadline, "log", "-5", "--format=%h %s", "--", ".")])
    title, decisions = _decisions(cwd, cfg, deadline)
    section(title, [redact.redact(_clip(d, 160)) for d in decisions])
    return "\n".join(lines) + "\n"


def _session_of(path: Path) -> str:
    try:
        found = re.search(r"· sessão (\S+)", path.read_text(encoding="utf-8", errors="replace")[:400])
    except OSError:
        return ""
    return found.group(1) if found else ""


def _keep_out_of_git(folder: Path) -> None:
    """The note holds the user's requests: make sure the folder's .gitignore covers it."""
    ignore = folder / ".gitignore"
    if not ignore.exists():
        ignore.write_text(".gitignore\nSTATE-auto*\n", encoding="utf-8")
        return
    current = ignore.read_bytes()
    if not any(line.strip() in (b"STATE-auto*", b"STATE-auto*.md") for line in current.splitlines()):
        gap = b"" if not current or current.endswith(b"\n") else b"\n"
        ignore.write_bytes(current + gap + b"STATE-auto*\n")


def write(event: dict, cfg: dict, force: bool = False) -> Path | None:
    """Write or refresh the note. Returns its path, or None when there is nothing to write.
    Without `force`, the same session writes at most once per min_interval_seconds."""
    cwd = event.get("cwd") or os.getcwd()
    source = event.get("transcript_path")
    session_id = str(event.get("session_id") or "unknown")
    if not config.is_active(cfg, "auto_note") or not source or Path(cwd).resolve() == Path.home().resolve():
        return None
    target = path_for(cwd, cfg)
    if not target.resolve().is_relative_to(Path(cwd).resolve()):  # a project's docs_dir must stay inside it
        return None
    previous_session = _session_of(target)
    if not force and previous_session == session_id:
        interval = int((cfg.get("note") or {}).get("min_interval_seconds", 180))
        if time.time() - target.stat().st_mtime < interval:
            return target
    requests = user_requests(transcript.read_tail(Path(source)))
    if not requests:
        return None
    text = render(cwd, cfg, session_id, requests)
    target.parent.mkdir(parents=True, exist_ok=True)
    _keep_out_of_git(target.parent)
    if previous_session and previous_session != session_id:
        shutil.copy2(target, target.with_name(PREVIOUS))
    tmp = target.with_name(NAME + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    tmp.replace(target)
    return target


def keep_previous(cwd: str, cfg: dict, max_age_hours: int = 24) -> Path | None:
    """At the start of a /clear'ed session: freeze the last note under its own name."""
    current = path_for(cwd, cfg)
    try:
        if time.time() - current.stat().st_mtime > max_age_hours * 3600:
            return None
        return Path(shutil.copy2(current, current.with_name(PREVIOUS)))
    except OSError:
        return None
