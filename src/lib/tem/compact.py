"""Build the PreCompact instructions: what the compaction summary must keep,
without restating what the project notes already hold."""

import re
from datetime import datetime
from pathlib import Path

from . import docs, redact, transcript

WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
# A check is a shell segment that STARTS with a test/build/lint runner
# (optionally after env assignments or `timeout N`).
TEST_START = re.compile(
    r"^(?:\w+=\S*\s+)*(?:timeout\s+\d+\s+)?"
    r"(?:pytest|py\.test|(?:\S*/)?python3?(?:\.exe)?\s+-m\s+(?:unittest|pytest)|npx\s+(?:jest|vitest|tsc|eslint)|"
    r"jest|vitest|mocha|npm\s+(?:run\s+)?test|npm\s+run\s+(?:build|lint|typecheck)|pnpm\s+(?:test|build|lint)|"
    r"yarn\s+(?:test|build|lint)|go\s+(?:test|vet|build)|cargo\s+(?:test|build|check|clippy)|"
    r"dotnet\s+(?:test|build)|mvn\s+\S*test|\.?/?gradlew?\s+\S*test|tsc|eslint|ruff|mypy)\b",
    re.IGNORECASE,
)
SEGMENT_SPLIT = re.compile(r"&&|\|\||;|\||\n")


def check_segment(cmd: str) -> str | None:
    """The first shell segment that runs a test/build/lint tool, else None.
    Commands with a heredoc are skipped: their body is file content, not commands."""
    if "<<" in str(cmd):
        return None
    for segment in SEGMENT_SPLIT.split(str(cmd)):
        segment = segment.strip().strip("()").strip()
        if TEST_START.match(segment):
            return segment
    return None


def _ts(rec: dict) -> datetime | None:
    try:
        return datetime.fromisoformat(str(rec.get("timestamp")).replace("Z", "+00:00"))
    except Exception:
        return None


def _rel(path: str, cwd: str) -> str:
    """Project-relative path; files outside the project keep only their last two parts."""
    p = str(path).replace("\\", "/")
    base = str(cwd).replace("\\", "/").rstrip("/") + "/"
    if base != "/" and p.lower().startswith(base.lower()):
        return p[len(base):]
    parts = [x for x in p.split("/") if x]
    return p if len(parts) <= 2 else "(outside project) …/" + "/".join(parts[-2:])


def _short(cmd: str, limit: int = 70) -> str:
    cmd = " ".join(str(cmd).split())
    return cmd if len(cmd) <= limit else cmd[: limit - 1] + "…"


def since_last_compaction(records: list) -> list:
    last = 0
    for i, rec in enumerate(records):
        if rec.get("type") == "system" and rec.get("subtype") == "compact_boundary":
            last = i + 1
    return records[last:]


def extract_facts(records: list, cwd: str, notes_updated: datetime | None) -> dict:
    """Files edited, test runs and the latest task list, from tool metadata only."""
    uses = {}
    edited, earlier_edits, tests, todos = [], set(), {}, []
    for rec in records:
        for use in transcript.tool_uses(rec):
            uses[use.get("id")] = (use, rec)
            name, args = use.get("name"), use.get("input") or {}
            if name in WRITE_TOOLS:
                path = _rel(args.get("file_path") or args.get("notebook_path") or "", cwd)
                if not path:
                    continue
                ts = _ts(rec)
                if notes_updated and ts and ts <= notes_updated:
                    earlier_edits.add(path)
                elif path not in edited:
                    edited.append(path)
            elif name == "TodoWrite" and isinstance(args.get("todos"), list):
                todos = [(t.get("status", "?"), str(t.get("content", ""))[:100]) for t in args["todos"] if isinstance(t, dict)]
        for res in transcript.tool_results(rec):
            use, _ = uses.get(res.get("tool_use_id"), (None, None))
            if not use or use.get("name") != "Bash":
                continue
            cmd = (use.get("input") or {}).get("command", "")
            segment = check_segment(cmd)
            if segment:
                key = _short(segment)
                tests.setdefault(key, []).append("FAIL" if res.get("is_error") else "PASS")
    earlier_edits -= set(edited)
    return {"edited": edited, "earlier_edits": sorted(earlier_edits), "tests": tests, "todos": todos}


def build_instructions(transcript_path: Path, cwd: str, cfg: dict, focus: str = "") -> str:
    records, _ = transcript.read_from(transcript_path, 0)
    records = since_last_compaction(records)
    notes = docs.notes_dir(cwd, cfg)
    progress, decisions = notes / "PROGRESS.md", notes / "DECISIONS.md"
    progress_time = docs.mtime_utc(progress)
    facts = extract_facts(records, cwd, progress_time)

    head = ["Token Efficiency Manager: the compaction summary must keep:",
            "- The current goal, the current state, and the next concrete steps."]
    focus = " ".join(str(focus or "").split())[:400]
    if focus:
        head.insert(1, f"- First priority, the user's own /compact focus (it wins over the lines below): {focus}")
    ids = docs.decision_ids(decisions)
    if ids:
        when = docs.mtime_utc(decisions).strftime("%Y-%m-%d %H:%M UTC")
        head.append(f"- Decisions {docs.id_range(ids)} are recorded in {_rel(str(decisions), cwd)}: cite IDs only, "
                    f"do not restate them. Keep in full any decision made after {when}.")
    else:
        head.append("- Every decision made and why (no decisions file exists).")
    if progress_time:
        head.append(f"- {_rel(str(progress), cwd)} holds the state as of {progress_time.strftime('%Y-%m-%d %H:%M UTC')}; "
                    "summarize only what changed after that.")
    tail = ["- The exact text of any error that is still unresolved.",
            "- Leave out any `[TEM] context` line and any /compact or /clear recommendation: they are spent (D-032)."]

    # Optional facts, each as a list so it can shrink to fit the budget.
    files = facts["edited"]
    checks = [f"`{cmd}`: {' then '.join(runs[-3:])} (latest {runs[-1]})" for cmd, runs in facts["tests"].items()]
    todos = [f"[{st}] {c}" for st, c in facts["todos"] if st != "completed"]
    limit = int(cfg.get("precompact_max_chars") or 1500)
    n_files, n_checks, n_todos = min(len(files), 12), min(len(checks), 6), min(len(todos), 8)

    def render() -> str:
        body = list(head)
        if files:
            extra = len(files) - n_files
            body.append("- Files changed" + (" since that update" if progress_time else "") + ": "
                        + (", ".join(files[:n_files]) or "(list omitted)") + (f" (+{extra} more)" if extra > 0 else ""))
        if facts["earlier_edits"]:
            body.append(f"- {len(facts['earlier_edits'])} file(s) edited earlier are already covered by the progress notes.")
        if checks and n_checks:
            body.append("- Checks run (status inferred from tool errors): " + "; ".join(checks[-n_checks:]))
        if todos and n_todos:
            body.append("- Open task list: " + " | ".join(todos[:n_todos]))
        return redact.redact("\n".join(body + tail))

    text = render()
    while len(text) > limit and (n_files or n_checks or n_todos):
        if n_files >= max(n_checks, n_todos) and n_files:
            n_files -= 1
        elif n_checks >= n_todos and n_checks:
            n_checks -= 1
        else:
            n_todos -= 1
        text = render()
    return text if len(text) <= limit else text[: limit - 1] + "…"
