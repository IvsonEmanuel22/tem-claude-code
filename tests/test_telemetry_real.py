"""Telemetry against an anonymized slice of a real transcript (usage fields only, IDs replaced).
Built from a session with two web-fetch subagents on Haiku."""
import json
import shutil
import unittest
from pathlib import Path

from helpers import IsolatedHome, assistant, metrics_rows, run_hook, write_jsonl

FIXTURE = Path(__file__).parent / "fixtures" / "real_session"


def _copy(h) -> Path:
    shutil.copy(FIXTURE / "s1.jsonl", h.root / "s1.jsonl")
    shutil.copytree(FIXTURE / "s1", h.root / "s1")
    return h.root / "s1.jsonl"


class RealTranscriptTests(unittest.TestCase):
    def run_stop(self, h, t):
        r = run_hook("stop_telemetry.py", {"cwd": str(h.root), "transcript_path": str(t), "session_id": "s1"})
        self.assertEqual(r.returncode, 0)
        return metrics_rows(h)[-1]

    def test_main_is_deduplicated_by_message_id(self):
        with IsolatedHome() as h:
            row = self.run_stop(h, _copy(h))
            main = row["totals"]["main"]
            # 7 assistant records, 2 distinct message ids (5 repeats).
            self.assertEqual((main["input"], main["output"], main["cache_read"]), (4, 2824, 273267))
            self.assertEqual(main["cache_write_5m"] + main["cache_write_1h"], 9894)

    def test_subagents_summed_from_files_not_agent_result(self):
        with IsolatedHome() as h:
            row = self.run_stop(h, _copy(h))
            subs = row["totals"]["subagents"]
            self.assertEqual(subs["output"], 7202 + 4188)
            self.assertEqual(subs["cache_read"], 83694 + 80632)
            # The Agent tool results report only each subagent's last call (2793 + 2805 output).
            self.assertNotEqual(subs["output"], 2793 + 2805)
            self.assertEqual({(s["type"], s["model"]) for s in row["subagents"]}, {("web-fetch", "claude-haiku-5-5")})
            self.assertEqual(row["totals"]["advisor"]["output"], 0)

    def test_subagent_model_falls_back_to_meta(self):
        with IsolatedHome() as h:
            t = h.root / "m.jsonl"
            write_jsonl(t, [assistant("m1")])
            sub = h.root / "m" / "subagents"
            rec = assistant("s1", out=40, sidechain=True)
            del rec["message"]["model"]
            write_jsonl(sub / "agent-x.jsonl", [rec])
            (sub / "agent-x.meta.json").write_text(json.dumps({"agentType": "Explore", "model": "claude-sonnet-5-5"}))
            r = run_hook("stop_telemetry.py", {"cwd": str(h.root), "transcript_path": str(t), "session_id": "m"})
            self.assertEqual(r.returncode, 0)
            self.assertEqual(metrics_rows(h)[-1]["subagents"][0]["model"], "claude-sonnet-5-5")

    def test_advisor_iterations_counted_apart(self):
        # Synthetic: no advisor record exists in the real transcripts yet (D-014).
        with IsolatedHome() as h:
            t = h.root / "a.jsonl"
            rec = assistant("m1", inp=10, out=100, read=1000)
            rec["message"]["usage"]["iterations"] = [
                {"type": "message", "input_tokens": 10, "output_tokens": 100},
                {"type": "advisor_message", "model": "claude-opus-5-5", "input_tokens": 500, "output_tokens": 60}]
            write_jsonl(t, [rec, rec])
            r = run_hook("stop_telemetry.py", {"cwd": str(h.root), "transcript_path": str(t), "session_id": "a"})
            self.assertEqual(r.returncode, 0)
            row = metrics_rows(h)[-1]
            self.assertEqual((row["totals"]["advisor"]["input"], row["totals"]["advisor"]["output"]), (500, 60))
            self.assertEqual(row["totals"]["main"]["output"], 100)  # not mixed into the main figures
            self.assertEqual(row["advisor"][0]["model"], "claude-opus-5-5")


if __name__ == "__main__":
    unittest.main()
