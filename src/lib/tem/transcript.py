"""Read Claude Code transcripts (JSONL). Telemetry uses only metadata: usage, model,
tool names and inputs, error flags. Only the automatic note (note.py) copies the user's
own requests, redacted and truncated, into the project."""

import json
from datetime import datetime
from pathlib import Path

# "User" records that nobody typed: notifications from the app, other sessions and hooks.
AUTOMATIC = ("<", "[Request interrupted", "[Cross-session", "Another Claude session sent", "Stop hook feedback:",
             "Caveat:")


def read_from(path: Path, offset: int = 0) -> tuple[list, int]:
    """Parse complete lines from byte `offset` on. Returns (records, new_offset).
    A trailing partial line is left for the next read. If the file shrank
    (rewritten), start over from 0."""
    try:
        size = path.stat().st_size
    except OSError:
        return [], offset
    if offset > size:
        offset = 0
    with path.open("rb") as fh:
        fh.seek(offset)
        chunk = fh.read()
    end = chunk.rfind(b"\n")
    if end < 0:
        return [], offset
    records = []
    for line in chunk[: end + 1].splitlines():
        if not line.strip():
            continue
        try:
            obj = json.loads(line.decode("utf-8", errors="replace"))
        except Exception:
            continue
        if isinstance(obj, dict):
            records.append(obj)
    return records, offset + end + 1


def read_tail(path: Path, max_bytes: int = 4_000_000) -> list:
    """Records in the last `max_bytes` of the file (the partial first line is dropped)."""
    if not path.is_file():  # also covers an empty path, which is the current folder
        return []
    records, _ = read_from(path, max(0, path.stat().st_size - max_bytes))
    return records


def last_request(path: Path) -> dict | None:
    """Model, time (epoch seconds) and context size of the latest main-thread answer.
    None when there is none, or when a compaction happened after it (the size is stale)."""
    for max_bytes in (256_000, 4_000_000):  # the answer is almost always near the end
        found, answer = _scan_back(read_tail(path, max_bytes))
        if found:
            return answer
    return None


def _scan_back(records: list) -> tuple[bool, dict | None]:
    """(True, answer or None) when `records` settles last_request; (False, None) to read more."""
    for rec in reversed(records):
        if rec.get("type") == "system" and rec.get("subtype") == "compact_boundary":
            return True, None
        if rec.get("type") != "assistant" or rec.get("isSidechain"):
            continue
        usage = message(rec).get("usage")
        if not isinstance(usage, dict):
            continue
        tokens = sum(int(usage.get(k) or 0) for k in
                     ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens"))
        if not tokens:
            continue
        try:
            at = datetime.fromisoformat(str(rec.get("timestamp")).replace("Z", "+00:00")).timestamp()
        except ValueError:
            return True, None
        return True, {"model": str(message(rec).get("model") or ""), "at": at, "tokens": tokens}
    return False, None


def message(rec: dict) -> dict:
    msg = rec.get("message")
    return msg if isinstance(msg, dict) else {}


def content_blocks(rec: dict) -> list:
    content = message(rec).get("content")
    return [c for c in content if isinstance(c, dict)] if isinstance(content, list) else []


def tool_uses(rec: dict) -> list:
    """tool_use blocks of an assistant record."""
    if rec.get("type") != "assistant":
        return []
    return [c for c in content_blocks(rec) if c.get("type") == "tool_use"]


def tool_results(rec: dict) -> list:
    """tool_result blocks of a user record."""
    if rec.get("type") != "user":
        return []
    return [c for c in content_blocks(rec) if c.get("type") == "tool_result"]


def subagent_dir(transcript_path: Path) -> Path:
    """<session>.jsonl -> <session>/subagents"""
    return transcript_path.with_suffix("") / "subagents"
