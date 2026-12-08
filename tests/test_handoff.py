"""Handoff line: SessionStart points to the continuity note (stat only, never its content)."""

import os
import time
import unittest
from unittest import mock

from helpers import IsolatedHome, run_hook
from test_delivery2 import context_of

from tem import handoff

TAIL = "If the user's request continues prior work, read it before acting; for unrelated questions, don't."


class HandoffHookTests(unittest.TestCase):
    def setUp(self):
        home = IsolatedHome()
        self.h = home.__enter__()
        self.addCleanup(home.__exit__, None, None, None)
        self.project = self.h.root / "proj"
        self.project.mkdir()
        self.auto = self.project / "docs" / "tem" / "STATE-auto.md"

    def start(self, source="startup", cwd=None):
        r = run_hook("session_start.py", {"source": source, "cwd": str(cwd or self.project), "session_id": "s2"})
        self.assertEqual(r.returncode, 0)
        return context_of(r)

    def handoff_lines(self, context):
        return [line for line in context.splitlines() if line.startswith("Handoff")]

    def test_state_md_present(self):
        (self.project / "STATE.md").write_text("SEGREDO-DO-CONTEUDO", encoding="utf-8")
        ctx = self.start()
        self.assertEqual(self.handoff_lines(ctx), [f"Handoff note: STATE.md (updated 0 min ago). {TAIL}"])
        self.assertNotIn("SEGREDO", ctx)  # the hook never reads the note
        self.assertNotIn("stale", ctx)

    def test_no_note_injects_nothing(self):
        ctx = self.start()
        self.assertNotIn("Handoff", ctx)
        self.assertTrue(ctx.rstrip().endswith("</tem-core>"))

    def test_only_the_automatic_note(self):
        self.auto.parent.mkdir(parents=True)
        self.auto.write_text("x", encoding="utf-8")
        self.assertEqual(self.handoff_lines(self.start()),
                         [f"Handoff note: docs/tem/STATE-auto.md (updated 0 min ago). {TAIL}"])

    def test_after_clear_points_to_the_frozen_copy_after_state_md(self):
        (self.project / "STATE.md").write_text("x", encoding="utf-8")
        self.auto.parent.mkdir(parents=True)
        self.auto.write_text("x", encoding="utf-8")
        [line] = self.handoff_lines(self.start("clear"))
        self.assertTrue(line.startswith("Handoff notes: STATE.md (updated 0 min ago); "
                                        "docs/tem/STATE-auto.anterior.md (updated 0 min ago)."), line)
        self.assertTrue(self.auto.with_name("STATE-auto.anterior.md").exists())

    def test_old_note_is_flagged_as_stale(self):
        state = self.project / "STATE.md"
        state.write_text("x", encoding="utf-8")
        old = time.time() - 9 * 86400
        os.utime(state, (old, old))
        [line] = self.handoff_lines(self.start())
        self.assertIn("STATE.md (updated 9d ago, may be stale, confirm with user).", line)

    def test_automatic_note_off_keeps_state_md_only(self):
        (self.h.claude / "tem").mkdir()
        (self.h.claude / "tem" / "config.json").write_text('{"hooks": {"auto_note": false}}', encoding="utf-8")
        self.auto.parent.mkdir(parents=True)
        self.auto.write_text("x", encoding="utf-8")
        self.assertNotIn("Handoff", self.start())
        (self.project / "STATE.md").write_text("x", encoding="utf-8")
        self.assertEqual(len(self.handoff_lines(self.start())), 1)

    def test_resume_and_compact_have_no_handoff(self):
        (self.project / "STATE.md").write_text("x", encoding="utf-8")
        self.assertNotIn("Handoff", self.start("compact"))
        self.assertEqual(run_hook("session_start.py", {"source": "resume", "cwd": str(self.project)}).stdout, b"")

    def test_missing_cwd_never_breaks(self):
        for source in ("startup", "clear"):
            ctx = self.start(source, cwd=self.h.root / "não existe")
            self.assertIn("<tem-core", ctx)
            self.assertNotIn("Handoff", ctx)

    def test_stat_errors_still_inject_the_core(self):
        (self.project / "STATE.md").write_text("x", encoding="utf-8")
        with mock.patch("pathlib.Path.is_file", side_effect=PermissionError("negado")):
            self.assertEqual(handoff.line(str(self.project), self.auto), "")


class AgeTests(unittest.TestCase):
    def test_units(self):
        self.assertEqual(handoff.age(-5), "0 min")
        self.assertEqual(handoff.age(59 * 60), "59 min")
        self.assertEqual(handoff.age(3 * 3600 + 5), "3h")
        self.assertEqual(handoff.age(47 * 3600), "47h")
        self.assertEqual(handoff.age(3 * 86400), "3d")


if __name__ == "__main__":
    unittest.main()
