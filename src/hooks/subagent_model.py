"""PreToolUse hook (Agent|Task): simple search/read subagents run on a cheaper model."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from tem import config, hookio, subagent  # noqa: E402


def main() -> None:
    event = hookio.read_event()
    out = subagent.decide(event, config.load(event.get("cwd") or os.getcwd()))
    if out:
        hookio.emit(out)


if __name__ == "__main__":
    hookio.run(main)
