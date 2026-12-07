"""Test helpers: isolated homes and synthetic transcripts (no real ~/.claude is touched)."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SRC = REPO / "src"
sys.path.insert(0, str(SRC / "lib"))


class IsolatedHome:
    """Points TEM_CLAUDE_HOME and TEM_HOME at a temp folder for the duration of a test."""

    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.claude = self.root / "claude"
        self.claude.mkdir()
        self.saved = {k: os.environ.get(k) for k in ("TEM_CLAUDE_HOME", "TEM_HOME", "TEM_OFF", "CLAUDE_CONFIG_DIR")}
        os.environ["TEM_CLAUDE_HOME"] = str(self.claude)
        os.environ["TEM_HOME"] = str(self.claude / "tem")
        os.environ.pop("TEM_OFF", None)
        os.environ.pop("CLAUDE_CONFIG_DIR", None)
        return self

    def __exit__(self, *exc):
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()


def run_hook(script: str, event: dict, env_extra: dict | None = None) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.update(env_extra or {})
    return subprocess.run([sys.executable, str(SRC / "hooks" / script)], input=json.dumps(event).encode("utf-8"),
                          capture_output=True, env=env, timeout=60)


def run_cli(*args: str, stdin: str = "", inside_claude: bool = False) -> subprocess.CompletedProcess:
    """Run tem.py as the user would from a terminal (CLAUDECODE unset), or as the model would."""
    env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
    if inside_claude:
        env["CLAUDECODE"] = "1"
    return subprocess.run([sys.executable, str(SRC / "scripts" / "tem.py"), *args], input=stdin.encode("utf-8"),
                          capture_output=True, env=env, timeout=60)


# ---------------------------------------------------------------- transcript builders

def assistant(msg_id, model="claude-opus-5-5", inp=10, out=100, read=1000, write=0, write_1h=None,
              tools=(), sidechain=False, ts="2026-12-07T10:00:00Z"):
    usage = {"input_tokens": inp, "output_tokens": out, "cache_read_input_tokens": read,
             "cache_creation_input_tokens": write}
    if write_1h is not None:
        usage["cache_creation"] = {"ephemeral_1h_input_tokens": write_1h, "ephemeral_5m_input_tokens": write - write_1h}
    content = [{"type": "text", "text": "SECRET-CONTENT-SHOULD-NOT-LEAK"}]
    for tool_id, name, args in tools:
        content.append({"type": "tool_use", "id": tool_id, "name": name, "input": args})
    return {"type": "assistant", "isSidechain": sidechain, "timestamp": ts,
            "message": {"id": msg_id, "model": model, "usage": usage, "content": content}}


def tool_result(tool_id, is_error=False, ts="2026-12-07T10:00:01Z"):
    return {"type": "user", "timestamp": ts, "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": tool_id, "is_error": is_error, "content": "output"}]}}


def write_jsonl(path: Path, records: list, mode: str = "w") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open(mode, encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r) + "\n")


def metrics_rows(home: "IsolatedHome") -> list:
    rows = []
    for f in (home.claude / "tem" / "metrics").glob("*.jsonl"):
        rows += [json.loads(line) for line in f.read_text(encoding="utf-8").splitlines()]
    return rows
