"""Entrega 2: automatic note, cold-pause guard, cheaper subagents. No model calls."""

import json
import os
import subprocess
import sys
import time
import unittest
from datetime import datetime, timezone

from helpers import SRC, IsolatedHome, assistant, run_hook, write_jsonl

from tem import config, note, redact, subagent, transcript

FAKE_KEY = "sk-ant-" + "FAKEFAKE" * 4


def iso(seconds_ago: float = 0) -> str:
    return datetime.fromtimestamp(time.time() - seconds_ago, tz=timezone.utc).isoformat().replace("+00:00", "Z")


def user(text, **extra):
    return {"type": "user", "message": {"role": "user", "content": text}, **extra}


def big(seconds_ago, tokens=180_000, model="claude-opus-5-5", msg_id="m1"):
    return assistant(msg_id, model=model, read=tokens, ts=iso(seconds_ago))


def git(cwd, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, check=True,
                   capture_output=True)


def context_of(result) -> str:
    return json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]


class Base(unittest.TestCase):
    def setUp(self):
        home = IsolatedHome()
        self.h = home.__enter__()
        self.addCleanup(home.__exit__, None, None, None)
        self.project = self.h.root / "proj"
        self.project.mkdir()
        self.t = self.h.root / "s.jsonl"
        self.saved_env = os.environ.pop("CLAUDE_CODE_SUBAGENT_MODEL", None)
        if self.saved_env is not None:
            self.addCleanup(os.environ.__setitem__, "CLAUDE_CODE_SUBAGENT_MODEL", self.saved_env)
        self.note = self.project / "docs" / "tem" / "STATE-auto.md"

    def event(self, **extra):
        return {"cwd": str(self.project), "transcript_path": str(self.t), "session_id": "s1", **extra}

    def user_config(self, data):
        (self.h.claude / "tem").mkdir(exist_ok=True)
        (self.h.claude / "tem" / "config.json").write_text(json.dumps(data), encoding="utf-8")


class NoteTests(Base):
    def test_content_and_no_secrets(self):
        git(self.project, "init", "-q")
        (self.project / "docs").mkdir()
        (self.project / "docs" / "DECISIONS.md").write_text("# D\n## D-001 — antiga\n", encoding="utf-8")
        (self.project / "app.py").write_text("a\n", encoding="utf-8")
        git(self.project, "add", "-A")
        git(self.project, "commit", "-qm", "primeiro commit")
        (self.project / "app.py").write_text("b\n", encoding="utf-8")
        (self.project / ".env").write_text("X=1", encoding="utf-8")
        with (self.project / "docs" / "DECISIONS.md").open("a", encoding="utf-8") as fh:
            fh.write("## D-002 — nova decisão\n")
        write_jsonl(self.t, [user("pedido um"), user("<command-name>/clear</command-name>"),
                             user("meta", isMeta=True), user(f"use a chave {FAKE_KEY} e a senha: abc12345"),
                             user("<system-reminder>não é meu</system-reminder>pedido " + "longo " * 100),
                             user("Próximo passo: ligar o painel"), big(1)])
        self.assertEqual(note.write(self.event(), config.load(str(self.project))), self.note)
        text = self.note.read_text(encoding="utf-8")
        for expected in ("pedido um", "M app.py", "primeiro commit", "D-002 — nova decisão",
                         "- ligar o painel", "1 arquivo(s) sensível(is)"):
            self.assertIn(expected, text)
        for banned in ("FAKEFAKE", "abc12345", ".env", "não é meu", "command-name", "meta\n", "STATE-auto"):
            self.assertNotIn(banned, text)
        self.assertTrue(all(len(line) < 260 for line in text.splitlines()))
        status = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=self.project,
                                capture_output=True, text=True).stdout
        self.assertNotIn("docs/tem", status)

    def test_stop_is_rate_limited_but_precompact_and_clear_force(self):
        write_jsonl(self.t, [user("um"), big(1)])
        run_hook("stop_telemetry.py", self.event())
        write_jsonl(self.t, [user("dois")], mode="a")
        run_hook("stop_telemetry.py", self.event())
        self.assertNotIn("dois", self.note.read_text(encoding="utf-8"))
        old = time.time() - 600
        os.utime(self.note, (old, old))
        run_hook("stop_telemetry.py", self.event())
        self.assertIn("dois", self.note.read_text(encoding="utf-8"))
        for script, word, extra in (("pre_compact.py", "três", {}), ("session_end.py", "quatro", {"reason": "clear"})):
            write_jsonl(self.t, [user(word)], mode="a")
            run_hook(script, self.event(**extra))
            self.assertIn(word, self.note.read_text(encoding="utf-8"))

    def test_clear_points_to_a_frozen_copy_that_the_new_session_keeps(self):
        write_jsonl(self.t, [user("trabalho antigo"), big(1)])
        run_hook("session_end.py", self.event(reason="clear"))
        r = run_hook("session_start.py", {"source": "clear", "cwd": str(self.project), "session_id": "s2"})
        self.assertIn("STATE-auto.anterior.md", context_of(r))
        self.assertLess(len(context_of(r)), 1000)
        write_jsonl(self.t, [user("assunto novo"), big(1)])
        run_hook("stop_telemetry.py", self.event(session_id="s2"))
        previous = self.note.with_name("STATE-auto.anterior.md").read_text(encoding="utf-8")
        self.assertIn("trabalho antigo", previous)
        self.assertIn("assunto novo", self.note.read_text(encoding="utf-8"))
        # A plain new conversation points to the live note (the newest work), not to the frozen copy.
        start = context_of(run_hook("session_start.py", {"source": "startup", "cwd": str(self.project)}))
        self.assertIn("docs/tem/STATE-auto.md (updated", start)
        self.assertNotIn("anterior", start)

    def test_toggle_and_other_end_reasons_write_nothing(self):
        write_jsonl(self.t, [user("um"), big(1)])
        run_hook("session_end.py", self.event(reason="logout"))
        self.user_config({"hooks": {"auto_note": False}})
        run_hook("stop_telemetry.py", self.event())
        run_hook("session_end.py", self.event(reason="clear"))
        self.assertFalse(self.note.exists())

    def test_redact_extra_shapes(self):
        text = redact.redact("postgres://ana:hunter2@db/x AIza" + "A" * 35 + "\n-----BEGIN PRIVATE KEY-----\nabc")
        for banned in ("hunter2", "AAAA", "abc"):
            self.assertNotIn(banned, text)


class ReviewRegressionTests(Base):
    def write_note(self, cwd=None):
        write_jsonl(self.t, [user("um"), big(1)])
        return note.write({**self.event(), "cwd": str(cwd or self.project)}, config.load(str(cwd or self.project)),
                          force=True)

    def test_redact_leaks_found_in_review(self):
        for text, secret in (
                ("Authorization: Bearer abcdefghijklmnop1234", "abcdefghijklmnop"),
                ("Authorization: Basic dXNlcjpodW50ZXIy", "dXNlcjpodW50ZXIy"),
                ('password="minha frase secreta"', "frase"),
                ("redis://:hunter2pass@host", "hunter2pass"),
                ("chave sk_live_" + "a1" * 12, "a1a1"),
                ("PRIVATE_KEY=abc123def456", "abc123"),
                ("pwd: hunter22", "hunter22"),
                ("a senha é Xk9#mm2p", "Xk9#"),
                ("npm_" + "b" * 36, "bbbb"),
                ("glpat-" + "c" * 20, "cccc")):
            self.assertNotIn(secret, redact.redact(text), text)
        self.assertEqual(redact.redact("a senha é obrigatória"), "a senha é obrigatória")

    def test_existing_gitignore_gets_the_rule(self):
        git(self.project, "init", "-q")
        self.note.parent.mkdir(parents=True)
        (self.note.parent / ".gitignore").write_text("*.log", encoding="utf-8")
        self.assertIsNotNone(self.write_note())
        self.write_note()
        self.assertEqual((self.note.parent / ".gitignore").read_text(encoding="utf-8"), "*.log\nSTATE-auto*\n")
        status = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=self.project,
                                capture_output=True, text=True).stdout
        self.assertNotIn("STATE-auto", status)

    def test_parent_repository_files_stay_out(self):
        git(self.h.root, "init", "-q")
        (self.h.root / "diario-pessoal.txt").write_text("x", encoding="utf-8")
        for name in ("app.py", "prod.env", "tokens.json", "meu arquivo.pem"):
            (self.project / name).write_text("x", encoding="utf-8")
        text = self.write_note().read_text(encoding="utf-8")
        self.assertIn("app.py", text)
        for banned in ("diario-pessoal", "prod.env", "tokens.json", "arquivo.pem"):
            self.assertNotIn(banned, text)

    def test_without_git_the_note_is_still_written(self):
        saved = os.environ["PATH"]
        os.environ["PATH"] = ""
        try:
            text = self.write_note().read_text(encoding="utf-8")
        finally:
            os.environ["PATH"] = saved
        self.assertIn("- um", text)
        self.assertNotIn("Arquivos alterados", text)

    def test_docs_dir_cannot_leave_the_project(self):
        (self.project / ".claude").mkdir()
        (self.project / ".claude" / "tem.json").write_text('{"docs_dir": "../fora"}', encoding="utf-8")
        self.assertIsNone(self.write_note())
        self.assertFalse((self.h.root / "fora").exists())

    def test_automatic_messages_are_not_requests_and_are_never_held(self):
        peer = "Another Claude session sent a message:\nfaça X"
        self.assertEqual(note.user_requests([user(peer), user("[Cross-session idle notice] x"), user("meu")]), ["meu"])
        write_jsonl(self.t, [big(90 * 60)])
        r = run_hook("user_prompt_submit.py", self.event(prompt=peer))
        self.assertNotIn(b'"block"', r.stdout)

    def test_user_agent_with_a_builtin_name_keeps_its_model(self):
        (self.project / ".claude" / "agents").mkdir(parents=True)
        (self.project / ".claude" / "agents" / "e.md").write_text("---\nname: Explore\nmodel: opus\n---\n",
                                                                encoding="utf-8")
        write_jsonl(self.t, [assistant("m1", model="claude-opus-5-5", ts=iso(1))])
        event = self.event(tool_name="Agent", tool_input={"subagent_type": "Explore", "prompt": "Find the config"})
        self.assertIsNone(subagent.decide(event, config.load()))

    def test_empty_transcript_path(self):
        self.assertIsNone(transcript.last_request(transcript.Path("")))


class ColdGuardTests(Base):
    def submit(self, prompt="continue", **extra):
        r = run_hook("user_prompt_submit.py", self.event(prompt=prompt, **extra))
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout else None

    def test_holds_once_then_lets_the_same_message_through(self):
        write_jsonl(self.t, [user("um"), big(72 * 60)])
        out = self.submit()
        self.assertEqual(out["decision"], "block")
        for expected in ("1h12", "180 mil", "/clear", "mesma mensagem", "STATE-auto.anterior.md"):
            self.assertIn(expected, out["reason"])
        self.assertTrue(self.note.exists())
        self.assertIsNone(self.submit())
        self.assertIsNone(self.submit("outra"))  # already released for this pause

    def test_a_different_message_is_held_again_until_resent(self):
        write_jsonl(self.t, [user("um"), big(56 * 60)])
        self.assertIn("para expirar", self.submit()["reason"])
        self.assertEqual(self.submit("outra")["decision"], "block")
        self.assertIsNone(self.submit("outra"))

    def test_lets_through(self):
        for records in ([big(10 * 60)], [big(90 * 60, tokens=100_000)], [],
                        [big(90 * 60), {"type": "system", "subtype": "compact_boundary"}]):
            write_jsonl(self.t, records)
            self.assertIsNone(self.submit(), records)
        write_jsonl(self.t, [big(90 * 60)])
        self.assertIsNone(self.submit("/tem"))
        self.assertIsNone(self.submit("<task-notification>x</task-notification>"))

    def test_configurable_and_can_be_turned_off(self):
        write_jsonl(self.t, [big(20 * 60, tokens=60_000)])
        self.user_config({"cold_guard": {"idle_minutes": 15, "min_tokens": 50_000}})
        self.assertEqual(self.submit()["decision"], "block")
        self.user_config({"hooks": {"cold_guard": False}, "cold_guard": {"idle_minutes": 15, "min_tokens": 1}})
        self.assertIsNone(self.submit("nova"))


class SubagentTests(Base):
    def call(self, tool_input, main="claude-opus-5-5", tool="Agent"):
        write_jsonl(self.t, [assistant("m1", model=main, ts=iso(1))])
        r = run_hook("subagent_model.py", self.event(tool_name=tool, tool_input=tool_input))
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout else None

    def test_swaps_keeping_every_other_field_and_no_permission_decision(self):
        asked = {"subagent_type": "Explore", "description": "Find hooks", "prompt": "Find where hooks are listed.",
                 "run_in_background": False}
        out = self.call(asked)
        self.assertEqual(out["hookSpecificOutput"]["updatedInput"], {**asked, "model": "haiku"})
        self.assertNotIn("permissionDecision", out["hookSpecificOutput"])
        self.assertIn("Haiku", out["systemMessage"])
        self.assertEqual(json.loads(subagent.log_path().read_text(encoding="utf-8"))["to"], "haiku")

    def test_which_model(self):
        cfg = config.load()
        pick = lambda kind, prompt: subagent.choose({"subagent_type": kind, "prompt": prompt}, cfg)
        self.assertEqual(pick("Explore", "Procure onde fica o instalador"), "haiku")
        self.assertEqual(pick("Explore", "Leia o README e resuma"), "sonnet")
        self.assertEqual(pick("general-purpose", "List the markdown files"), "sonnet")
        self.assertEqual(pick(None, "Search for TODO markers"), "sonnet")
        for kind, prompt in (("general-purpose", "Find the bug and fix it"), ("Explore", "Analise a arquitetura"),
                             ("general-purpose", "Do the thing"), ("Plan", "Find files"),
                             ("fork", "Find files"), ("my-agent", "Find files"), ("Explore", "find " + "x" * 2000)):
            self.assertEqual(pick(kind, prompt), "", (kind, prompt[:40]))

    def test_leaves_alone(self):
        simple = {"subagent_type": "Explore", "prompt": "Find the config file"}
        self.assertIsNone(self.call({**simple, "model": "opus"}))
        self.assertIsNone(self.call(simple, main="claude-haiku-5-5"))  # never upgrades
        self.assertIsNone(self.call(simple, tool="Bash"))
        os.environ["CLAUDE_CODE_SUBAGENT_MODEL"] = "opus"
        try:
            self.assertIsNone(self.call(simple))
        finally:
            del os.environ["CLAUDE_CODE_SUBAGENT_MODEL"]
        self.user_config({"hooks": {"subagent_model": False}})
        self.assertIsNone(self.call(simple))

    def test_last_request_ignores_sidechains(self):
        write_jsonl(self.t, [assistant("m1", model="claude-opus-5-5", ts=iso(5)),
                             assistant("m2", model="claude-haiku-5-5", sidechain=True, ts=iso(1))])
        self.assertEqual(transcript.last_request(self.t)["model"], "claude-opus-5-5")


class SpeedTests(Base):
    def test_last_request_reads_further_back_when_the_end_has_no_answer(self):
        write_jsonl(self.t, [assistant("m1", ts=iso(5))] + [user("x" * 100_000)] * 5)
        self.assertEqual(transcript.last_request(self.t)["model"], "claude-opus-5-5")

    def test_a_normal_prompt_does_not_load_the_note_code(self):
        write_jsonl(self.t, [assistant("m1", ts=iso(5))])
        code = ("import sys; sys.path.insert(0, sys.argv[1]); from tem import cold; "
                "cold.check({'prompt': 'oi', 'session_id': 's', 'transcript_path': sys.argv[2]}, {}); "
                "print('tem.note' in sys.modules, 'subprocess' in sys.modules)")
        r = subprocess.run([sys.executable, "-c", code, str(SRC / "lib"), str(self.t)], capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "False False", r.stderr)


if __name__ == "__main__":
    unittest.main()
