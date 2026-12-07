"""Read Claude Code transcripts (JSONL). Only metadata is used: usage, model,
tool names and inputs, error flags. Message text is never copied out."""

import json
from pathlib import Path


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
