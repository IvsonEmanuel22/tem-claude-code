"""SessionEnd hook (clear): refresh the automatic note right before the conversation is gone."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from tem import config, hookio, note  # noqa: E402


def main() -> None:
    event = hookio.read_event()
    if event.get("reason") == "clear":
        note.write(event, config.load(event.get("cwd") or os.getcwd()), force=True)


if __name__ == "__main__":
    hookio.run(main)
