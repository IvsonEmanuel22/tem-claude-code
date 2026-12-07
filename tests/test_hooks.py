import json
import os
import time
import unittest
from pathlib import Path

from helpers import (SRC, IsolatedHome, assistant, metrics_rows, run_hook, tool_result, write_jsonl)




class SessionStartTests(unittest.TestCase):
    def test_injects_core_on_startup(self):
        with IsolatedHome() as h:
            r = run_hook("session_start.py", {"source": "startup", "cwd": str(h.root)})
            self.assertEqual(r.returncode, 0)
            payload = json.loads(r.stdout)
            text = payload["hookSpecificOutput"]["additionalContext"]
            self.assertIn("<tem-core v1>", text)
            self.assertIn("Disabled modules: none", text)
            self.assertLess(len(text), 800, "core must stay small (~180 tokens)")

    def test_resume_injects_nothing(self):
        with IsolatedHome() as h:
            r = run_hook("session_start.py", {"source": "resume", "cwd": str(h.root)})
            self.assertEqual(r.stdout, b"")

    def test_compact_points_to_progress_only_if_it_exists(self):
        with IsolatedHome() as h:
            r = run_hook("session_start.py", {"source": "compact", "cwd": str(h.root)})
            self.assertNotIn("Project state", json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"])
            notes = h.root / "docs" / "tem"
            notes.mkdir(parents=True)
            (notes / "PROGRESS.md").write_text("# Progress", encoding="utf-8")
            r = run_hook("session_start.py", {"source": "compact", "cwd": str(h.root)})
            self.assertIn("PROGRESS.md", json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"])

    def test_disabled_modules_listed(self):
        with IsolatedHome() as h:
            (h.claude / "tem").mkdir()
            (h.claude / "tem" / "config.json").write_text(json.dumps({"modules": {"delegation": False}}))
            r = run_hook("session_start.py", {"source": "startup", "cwd": str(h.root)})
            self.assertIn("Disabled modules: delegation", r.stdout.decode())

    def test_project_override(self):
        with IsolatedHome() as h:
            (h.root / ".claude").mkdir()
            (h.root / ".claude" / "tem.json").write_text(json.dumps({"enabled": False}))
            r = run_hook("session_start.py", {"source": "startup", "cwd": str(h.root)})
            self.assertEqual(r.stdout, b"")


class KillSwitchTests(unittest.TestCase):
    def test_env_off_silences_every_hook(self):
        with IsolatedHome() as h:
            t = h.root / "s.jsonl"
            write_jsonl(t, [assistant("m1")])
            ev = {"source": "startup", "cwd": str(h.root), "transcript_path": str(t), "session_id": "s"}
            for script in ("session_start.py", "pre_compact.py", "stop_telemetry.py"):
                r = run_hook(script, ev, {"TEM_OFF": "1"})
                self.assertEqual((r.returncode, r.stdout), (0, b""), script)
            self.assertFalse((h.claude / "tem" / "metrics").exists())

    def test_paused_keeps_telemetry_but_no_injection(self):
        with IsolatedHome() as h:
            (h.claude / "tem").mkdir()
            (h.claude / "tem" / "config.json").write_text(json.dumps({"enabled": False, "report_mode": "always"}))
            t = h.root / "s.jsonl"
            write_jsonl(t, [assistant("m1")])
            ev = {"source": "startup", "cwd": str(h.root), "transcript_path": str(t), "session_id": "s"}
            self.assertEqual(run_hook("session_start.py", ev).stdout, b"")
            self.assertEqual(run_hook("pre_compact.py", ev).stdout, b"")
            self.assertEqual(run_hook("stop_telemetry.py", ev).stdout, b"")  # no notice while paused
            rows = metrics_rows(h)
            self.assertEqual(len(rows), 1)
            self.assertFalse(rows[0]["tem_enabled"])


class RobustnessTests(unittest.TestCase):
    def test_bad_input_never_breaks(self):
        with IsolatedHome() as h:
            import subprocess, sys
            for script in ("session_start.py", "pre_compact.py", "stop_telemetry.py"):
                for raw in (b"", b"not json", b"[1,2]", json.dumps({"transcript_path": str(h.root / "missing.jsonl"),
                                                                     "cwd": str(h.root)}).encode()):
                    r = subprocess.run([sys.executable, str(SRC / "hooks" / script)], input=raw,
                                       capture_output=True, env=dict(os.environ), timeout=60)
                    self.assertEqual(r.returncode, 0, (script, raw))

    def test_paths_with_spaces_and_accents(self):
        with IsolatedHome() as h:
            folder = h.root / "pasta com espaço ção"
            folder.mkdir()
            t = folder / "sessão.jsonl"
            write_jsonl(t, [assistant("m1")])
            r = run_hook("stop_telemetry.py", {"cwd": str(folder), "transcript_path": str(t), "session_id": "s"})
            self.assertEqual(r.returncode, 0)
            self.assertEqual(len(metrics_rows(h)), 1)


class TelemetryTests(unittest.TestCase):
    def test_dedup_subagents_and_incremental(self):
        with IsolatedHome() as h:
            t = h.root / "abc.jsonl"
            # m1 appears 3 times (streaming repeats): must count once.
            write_jsonl(t, [assistant("m1", inp=5, out=50, read=500, write=100, write_1h=100)] * 3
                        + [assistant("m2", inp=1, out=10, read=600, tools=[("t1", "Agent", {"prompt": "x"})])])
            sub = h.root / "abc" / "subagents"
            write_jsonl(sub / "agent-a1.jsonl", [assistant("s1", model="claude-haiku-5-5", inp=2, out=20, read=300,
                                                           write=50, sidechain=True)] * 2)
            (sub / "agent-a1.meta.json").write_text(json.dumps({"agentType": "Explore", "model": "claude-haiku-5-5"}))
            ev = {"cwd": str(h.root), "transcript_path": str(t), "session_id": "abc"}
            self.assertEqual(run_hook("stop_telemetry.py", ev).returncode, 0)
            rows = metrics_rows(h)
            self.assertEqual(len(rows), 1)
            main, subs = rows[0]["totals"]["main"], rows[0]["totals"]["subagents"]
            self.assertEqual((main["input"], main["output"], main["cache_read"]), (6, 60, 1100))
            self.assertEqual((main["cache_write_1h"], main["cache_write_5m"]), (100, 0))
            # No TTL breakdown on the subagent: counted as 1-hour writes (D-020 item 10).
            self.assertEqual((subs["input"], subs["output"], subs["cache_read"], subs["cache_write_1h"]), (2, 20, 300, 50))
            self.assertEqual(rows[0]["subagents"][0]["type"], "Explore")
            self.assertEqual(rows[0]["tool_calls"], {"Agent": 1})
            # cost: opus main = (6*4 + 60*20 + 1100*0.2 + 100*8)/1e6
            self.assertAlmostEqual(main["api_equiv_usd"], (6 * 4 + 60 * 20 + 1100 * 0.2 + 100 * 8) / 1e6, places=9)
            self.assertNotIn("SECRET-CONTENT", json.dumps(rows))

            # Second Stop with nothing new: no new row. Then append m3 (and a repeat of m2): only m3 counts.
            run_hook("stop_telemetry.py", ev)
            self.assertEqual(len(metrics_rows(h)), 1)
            write_jsonl(t, [assistant("m2", inp=1, out=10, read=600), assistant("m3", inp=7, out=70, read=0)], mode="a")
            run_hook("stop_telemetry.py", ev)
            rows = metrics_rows(h)
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[1]["totals"]["main"]["output"], 70)
            self.assertEqual(rows[1]["totals"]["subagents"]["output"], 0)

    def test_unknown_model_price_is_not_zero(self):
        with IsolatedHome() as h:
            t = h.root / "u.jsonl"
            write_jsonl(t, [assistant("m1", model="claude-future-9")])
            run_hook("stop_telemetry.py", {"cwd": str(h.root), "transcript_path": str(t), "session_id": "u"})
            row = metrics_rows(h)[0]
            self.assertIsNone(row["main"][0]["api_equiv_usd"])
            self.assertTrue(row["totals"]["main"]["price_unknown"])

    def test_context_warning_once_per_threshold(self):
        with IsolatedHome() as h:
            (h.claude / "tem").mkdir()
            (h.claude / "tem" / "config.json").write_text(json.dumps({"context_warn_tokens": [700, 850]}))
            t = h.root / "c.jsonl"
            ev = {"cwd": str(h.root), "transcript_path": str(t), "session_id": "c"}

            def stop():
                out = run_hook("stop_telemetry.py", ev).stdout
                return json.loads(out) if out else {}

            write_jsonl(t, [assistant("m1", inp=0, read=750)])
            first = stop()
            self.assertIn("/compact", first["systemMessage"])
            self.assertEqual(set(first), {"systemMessage"})  # never hookSpecificOutput/additionalContext (D-021)
            write_jsonl(t, [assistant("m2", inp=0, read=760)], mode="a")
            self.assertEqual(stop(), {})  # same threshold: silent
            write_jsonl(t, [assistant("m3", inp=0, read=900)], mode="a")
            self.assertEqual(set(stop()), {"systemMessage"})  # next threshold
            # After a compaction the warning re-arms.
            write_jsonl(t, [{"type": "system", "subtype": "compact_boundary"}, assistant("m4", inp=0, read=100)], mode="a")
            self.assertEqual(stop(), {})
            write_jsonl(t, [assistant("m5", inp=0, read=760)], mode="a")
            self.assertEqual(set(stop()), {"systemMessage"})

    def test_stop_never_sends_context_to_the_model(self):
        with IsolatedHome() as h:
            (h.claude / "tem").mkdir()
            (h.claude / "tem" / "config.json").write_text(json.dumps({"context_warn_tokens": [10], "report_mode": "always"}))
            t = h.root / "n.jsonl"
            write_jsonl(t, [assistant("m1", read=5000)])
            out = run_hook("stop_telemetry.py", {"cwd": str(h.root), "transcript_path": str(t), "session_id": "n"}).stdout
            self.assertTrue(out)
            self.assertNotIn(b"hookSpecificOutput", out)
            self.assertNotIn(b"additionalContext", out)

    def test_default_thresholds_are_absolute(self):
        from tem import paths, telemetry
        defaults = json.loads((paths.SKILL_DIR / "defaults" / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(telemetry.warn_limits(defaults), [250000, 450000])
        legacy = {"context_warn_pct": [50], "context_window_tokens": 1000, "context_warn_tokens": None}
        self.assertEqual(telemetry.warn_limits(legacy), [500])

    def test_silent_by_default(self):
        with IsolatedHome() as h:
            t = h.root / "q.jsonl"
            write_jsonl(t, [assistant("m1")])
            r = run_hook("stop_telemetry.py", {"cwd": str(h.root), "transcript_path": str(t), "session_id": "q"})
            self.assertEqual(r.stdout, b"")

    def test_modules_loaded_detected(self):
        with IsolatedHome() as h:
            t = h.root / "m.jsonl"
            write_jsonl(t, [assistant("m1", tools=[
                ("t1", "Skill", {"skill": "tem"}),
                ("t2", "Read", {"file_path": "C:\\Users\\x\\.claude\\skills\\tem\\modules\\files.md"})])])
            run_hook("stop_telemetry.py", {"cwd": str(h.root), "transcript_path": str(t), "session_id": "m"})
            self.assertEqual(metrics_rows(h)[0]["modules_loaded"], ["router", "files"])

    def test_performance_large_transcript(self):
        with IsolatedHome() as h:
            t = h.root / "big.jsonl"
            filler = {"type": "user", "message": {"content": "x" * 2000}}
            write_jsonl(t, [filler] * 2500 + [assistant(f"m{i}") for i in range(500)])
            self.assertGreater(t.stat().st_size, 5_000_000)
            ev = {"cwd": str(h.root), "transcript_path": str(t), "session_id": "big"}
            start = time.perf_counter()
            run_hook("stop_telemetry.py", ev)  # first read: whole file
            write_jsonl(t, [assistant("new")], mode="a")
            start2 = time.perf_counter()
            run_hook("stop_telemetry.py", ev)  # incremental
            incremental = time.perf_counter() - start2
            self.assertLess(incremental, 1.5, "incremental Stop should only read new bytes")
            self.assertLess(start2 - start, 5.0)


class CacheTtlTests(unittest.TestCase):
    def test_unsplit_cache_write_defaults_to_1h_and_is_configurable(self):
        from tem import usage
        self.assertEqual(usage.from_api({"cache_creation_input_tokens": 100})["cache_write_1h"], 100)
        five = usage.from_api({"cache_creation_input_tokens": 100}, default_ttl="5m")
        self.assertEqual((five["cache_write_5m"], five["cache_write_1h"]), (100, 0))
        # Partial breakdown: the remainder goes to the default TTL.
        part = usage.from_api({"cache_creation_input_tokens": 100,
                               "cache_creation": {"ephemeral_5m_input_tokens": 30, "ephemeral_1h_input_tokens": 0}})
        self.assertEqual((part["cache_write_5m"], part["cache_write_1h"]), (30, 70))
        # Inconsistent breakdown (parts larger than the total): trust the total.
        bad = usage.from_api({"cache_creation_input_tokens": 10,
                              "cache_creation": {"ephemeral_1h_input_tokens": 50}})
        self.assertEqual((bad["cache_write_5m"], bad["cache_write_1h"]), (0, 10))

    def test_pricing_sets_the_default_ttl(self):
        with IsolatedHome() as h:
            pricing = json.loads((SRC / "defaults" / "pricing.json").read_text(encoding="utf-8"))
            self.assertEqual(pricing["default_cache_ttl"], "1h")
            pricing["default_cache_ttl"] = "5m"
            (h.claude / "tem").mkdir()
            (h.claude / "tem" / "pricing.json").write_text(json.dumps(pricing))
            t = h.root / "ttl.jsonl"
            write_jsonl(t, [assistant("m1", write=40)])
            run_hook("stop_telemetry.py", {"cwd": str(h.root), "transcript_path": str(t), "session_id": "ttl"})
            main = metrics_rows(h)[0]["totals"]["main"]
            self.assertEqual((main["cache_write_5m"], main["cache_write_1h"]), (40, 0))


class PreCompactTests(unittest.TestCase):
    def _transcript(self, h):
        t = h.root / "p.jsonl"
        cwd = str(h.root)
        write_jsonl(t, [
            assistant("m0", tools=[("e0", "Edit", {"file_path": cwd + "/old.py"})], ts="2020-01-01T00:00:00Z"),
            {"type": "system", "subtype": "compact_boundary", "timestamp": "2020-01-01T00:00:01Z"},
            assistant("m1", tools=[("e1", "Edit", {"file_path": cwd + "\\app\\main.py"}),
                                   ("w1", "Write", {"file_path": cwd + "/app/new_module.py"}),
                                   ("b1", "Bash", {"command": "python -m pytest -q tests/"})]),
            tool_result("b1", is_error=True),
            assistant("m2", tools=[("b2", "Bash", {"command": "python -m pytest -q tests/"}),
                                   ("b3", "Bash", {"command": "ls -la"}),
                                   ("td", "TodoWrite", {"todos": [{"status": "completed", "content": "a"},
                                                                  {"status": "in_progress", "content": "fix parser"}]})]),
            tool_result("b2", is_error=False), tool_result("b3"),
        ])
        return t

    def test_facts_since_last_compaction(self):
        with IsolatedHome() as h:
            t = self._transcript(h)
            r = run_hook("pre_compact.py", {"cwd": str(h.root), "transcript_path": str(t), "trigger": "auto"})
            text = r.stdout.decode("utf-8")
            self.assertIn("app/main.py", text)
            self.assertIn("app/new_module.py", text)
            self.assertNotIn("old.py", text)  # before the previous compaction
            self.assertIn("FAIL then PASS (latest PASS)", text)
            self.assertNotIn("ls -la", text)
            self.assertIn("[in_progress] fix parser", text)
            self.assertNotIn("SECRET-CONTENT", text)
            self.assertIn("no decisions file exists", text)

    def test_recorded_decisions_are_referenced_not_repeated(self):
        with IsolatedHome() as h:
            t = self._transcript(h)
            notes = h.root / "docs" / "tem"
            notes.mkdir(parents=True)
            (notes / "DECISIONS.md").write_text("# Decisions\n\n## D-001 Use X\nwhy\n\n## D-002 Use Y\nwhy\n", encoding="utf-8")
            (notes / "PROGRESS.md").write_text("# Progress", encoding="utf-8")
            os.utime(notes / "PROGRESS.md", (0, 0))  # notes older than every edit
            text = run_hook("pre_compact.py", {"cwd": str(h.root), "transcript_path": str(t)}).stdout.decode("utf-8")
            self.assertIn("D-001..D-002", text)
            self.assertIn("cite IDs only", text)
            self.assertNotIn("Use X", text)
            self.assertIn("since that update", text)

    def test_edits_before_progress_update_are_not_repeated(self):
        with IsolatedHome() as h:
            t = self._transcript(h)
            notes = h.root / "docs" / "tem"
            notes.mkdir(parents=True)
            (notes / "PROGRESS.md").write_text("# Progress", encoding="utf-8")
            os.utime(notes / "PROGRESS.md", (4102444800, 4102444800))  # year 2100: newer than every edit
            text = run_hook("pre_compact.py", {"cwd": str(h.root), "transcript_path": str(t)}).stdout.decode("utf-8")
            self.assertNotIn("app/main.py", text)
            self.assertIn("already covered by the progress notes", text)

    def test_output_is_utf8(self):
        with IsolatedHome() as h:
            t = h.root / "u.jsonl"
            write_jsonl(t, [assistant("m1", tools=[("e1", "Edit", {"file_path": "/proj/configuração/ação.py"})])])
            raw = run_hook("pre_compact.py", {"cwd": "/proj", "transcript_path": str(t)}).stdout
            self.assertIn("configuração/ação.py", raw.decode("utf-8"))

    def test_length_cap(self):
        with IsolatedHome() as h:
            t = h.root / "long.jsonl"
            tools = [(f"e{i}", "Edit", {"file_path": f"/x/very/long/path/number/{i}/file_with_long_name.py"}) for i in range(200)]
            write_jsonl(t, [assistant("m1", tools=tools)])
            (h.claude / "tem").mkdir()
            text = run_hook("pre_compact.py", {"cwd": "/y", "transcript_path": str(t)}).stdout.decode("utf-8")
            self.assertLessEqual(len(text), 1500)
            self.assertIn("more)", text)
            # Required lines survive the cap; only the optional lists shrink.
            self.assertIn("next concrete steps", text)
            self.assertIn("unresolved", text)
            self.assertFalse(text.endswith("…"))


if __name__ == "__main__":
    unittest.main()
