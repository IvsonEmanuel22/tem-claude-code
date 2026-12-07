"""Hook plumbing: read the event, emit output, never break the session."""

import json
import sys

from . import paths


def read_event() -> dict:
    """Parse the hook payload from stdin as UTF-8 (Windows defaults to the ANSI codepage)."""
    try:
        raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        data = json.loads(raw) if raw.strip() else {}
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def write(text: str) -> None:
    """Write UTF-8 bytes. On Windows a piped sys.stdout uses the ANSI codepage,
    which would garble accents and symbols for Claude Code (it reads UTF-8)."""
    sys.stdout.buffer.write(text.encode("utf-8"))
    sys.stdout.flush()


def emit(payload: dict) -> None:
    write(json.dumps(payload, ensure_ascii=False))


def emit_context(event_name: str, text: str) -> None:
    emit({"hookSpecificOutput": {"hookEventName": event_name, "additionalContext": text}})


def run(main) -> None:
    """Run a hook entry point. Any error is logged (no payload content) and swallowed."""
    try:
        main()
    except Exception:
        try:
            import time
            import traceback
            log = paths.tem_home() / "errors.log"
            log.parent.mkdir(parents=True, exist_ok=True)
            tb = traceback.format_exc().splitlines()[-3:]
            with log.open("a", encoding="utf-8") as fh:
                fh.write(time.strftime("%Y-%m-%d %H:%M:%S ") + " | ".join(tb) + "\n")
        except Exception:
            pass
    sys.exit(0)
