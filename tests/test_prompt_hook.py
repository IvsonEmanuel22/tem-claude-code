"""UserPromptSubmit hook (D-027): one short line to the model when a context threshold is crossed."""
import json
import unittest

from helpers import SRC, IsolatedHome, assistant, run_hook, write_jsonl


class PromptHookTests(unittest.TestCase):
    def _setup(self, h, cfg=None):
        (h.claude / "tem").mkdir()
        (h.claude / "tem" / "config.json").write_text(json.dumps(dict({"context_warn_tokens": [700, 850]}, **(cfg or {}))))
        t = h.root / "p.jsonl"
        ev = {"cwd": str(h.root), "transcript_path": str(t), "session_id": "p"}
        return t, ev

    def _prompt(self, ev, env=None):
        r = run_hook("user_prompt_submit.py", dict(ev, prompt="next step"), env)
        self.assertEqual(r.returncode, 0)
        return json.loads(r.stdout) if r.stdout else None

    def test_below_threshold_is_silent_and_above_fires_once(self):
        with IsolatedHome() as h:
            t, ev = self._setup(h)
            self.assertIsNone(self._prompt(ev))  # no state yet
            write_jsonl(t, [assistant("m1", inp=0, read=500)])
            run_hook("stop_telemetry.py", ev)
            self.assertIsNone(self._prompt(ev))  # 500 < 700
            write_jsonl(t, [assistant("m2", inp=0, read=760)], mode="a")
            run_hook("stop_telemetry.py", ev)
            out = self._prompt(ev)
            self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
            line = out["hookSpecificOutput"]["additionalContext"]
            self.assertIn("/compact", line)
            self.assertIn("/clear", line)
            self.assertNotIn("\n", line)
            self.assertLess(len(line), 300, "one short line (~65 tokens, once per threshold)")
            self.assertIsNone(self._prompt(ev))  # same threshold: not repeated
            write_jsonl(t, [assistant("m3", inp=0, read=900)], mode="a")
            run_hook("stop_telemetry.py", ev)
            self.assertIsNotNone(self._prompt(ev))  # next threshold

    def test_rearms_after_compaction_without_firing_on_stale_size(self):
        with IsolatedHome() as h:
            t, ev = self._setup(h)
            write_jsonl(t, [assistant("m1", inp=0, read=760)])
            run_hook("stop_telemetry.py", ev)
            self.assertIsNotNone(self._prompt(ev))
            run_hook("pre_compact.py", dict(ev, trigger="manual"))
            self.assertIsNone(self._prompt(ev))  # stale 760 cleared by PreCompact
            write_jsonl(t, [{"type": "system", "subtype": "compact_boundary"}, assistant("m2", inp=0, read=100)], mode="a")
            run_hook("stop_telemetry.py", ev)
            self.assertIsNone(self._prompt(ev))
            write_jsonl(t, [assistant("m3", inp=0, read=760)], mode="a")
            run_hook("stop_telemetry.py", ev)
            self.assertIsNotNone(self._prompt(ev))  # re-armed

    def test_off_switches(self):
        for cfg, env in (({"enabled": False}, None), ({"modules": {"context": False}}, None),
                         ({"hooks": {"user_prompt_submit": False}}, None), ({}, {"TEM_OFF": "1"})):
            with self.subTest(cfg=cfg, env=env), IsolatedHome() as h:
                t, ev = self._setup(h, cfg)
                write_jsonl(t, [assistant("m1", inp=0, read=760)])
                run_hook("stop_telemetry.py", ev)
                self.assertIsNone(self._prompt(ev, env))

    def test_r2_old_warning_is_spent(self):
        """Lote 3, t9 B r2 (D-032): after one warning the model recommended /compact at every later step.
        The hook sends nothing new, the line says it is one-shot, the module says an old line is spent,
        and the PreCompact instructions keep [TEM] lines out of the summary."""
        with IsolatedHome() as h:
            t, ev = self._setup(h)
            write_jsonl(t, [assistant("m1", inp=0, read=760)])
            run_hook("stop_telemetry.py", ev)
            line = self._prompt(ev)["hookSpecificOutput"]["additionalContext"]
            self.assertIn("THIS answer only", line)
            self.assertIn("without a new [TEM] line recommend nothing", line)
            for i in range(2, 6):  # later steps below the next threshold: silent
                write_jsonl(t, [assistant(f"m{i}", inp=0, read=780)], mode="a")
                run_hook("stop_telemetry.py", ev)
                self.assertIsNone(self._prompt(ev))
            pre = run_hook("pre_compact.py", dict(ev, trigger="manual")).stdout.decode("utf-8")
            self.assertIn("Leave out any `[TEM] context` line", pre)
        module = (SRC / "modules" / "context.md").read_text(encoding="utf-8")
        self.assertIn("an older `[TEM]` line in the history or in a summary is spent", module)

    def test_precompact_puts_the_user_focus_first(self):
        with IsolatedHome() as h:
            t, ev = self._setup(h)
            write_jsonl(t, [assistant("m1", inp=0, read=760)])
            event = dict(ev, trigger="manual", custom_instructions="manter: bug Y aberto")
            out = run_hook("pre_compact.py", event).stdout.decode("utf-8")
            self.assertIn("manter: bug Y aberto", out)
            self.assertLess(out.index("manter: bug Y"), out.index("The current goal") + 200)

    def test_stop_still_never_sends_context_to_the_model(self):
        with IsolatedHome() as h:
            t, ev = self._setup(h)
            write_jsonl(t, [assistant("m1", inp=0, read=760)])
            out = run_hook("stop_telemetry.py", ev).stdout
            self.assertEqual(set(json.loads(out)), {"systemMessage"})  # D-021 intact


if __name__ == "__main__":
    unittest.main()
