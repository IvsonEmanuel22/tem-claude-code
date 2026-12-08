import json
import os
import unittest

from helpers import IsolatedHome, run_cli

EXISTING = {
    "switchModelsOnFlag": True,
    "env": {"ANTHROPIC_API_KEY": "sk-ant-api03-FAKEFAKEFAKEFAKEFAKE1234567890"},
    "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo other-tool"}]}],
              "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "guard.sh"}]}]},
}


def settings(h):
    return json.loads((h.claude / "settings.json").read_text(encoding="utf-8"))


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.h = IsolatedHome().__enter__()
        (self.h.claude / "settings.json").write_text(json.dumps(EXISTING, indent=2), encoding="utf-8")

    def tearDown(self):
        self.h.__exit__(None, None, None)

    def test_dry_run_writes_nothing_and_hides_secrets(self):
        out_file = self.h.root / "plan.txt"
        r = run_cli("install", "--dry-run", "--output", str(out_file))
        self.assertEqual(r.returncode, 0, r.stderr)
        text = r.stdout.decode("utf-8")
        self.assertIn("SessionStart", text)
        self.assertNotIn("FAKEFAKE", text)
        self.assertNotIn("FAKEFAKE", out_file.read_text(encoding="utf-8"))
        self.assertEqual(settings(self.h), EXISTING)
        self.assertFalse((self.h.claude / "skills").exists())
        self.assertFalse((self.h.claude / "tem").exists())

    def test_install_turns_the_mod_on_and_uninstall_removes_only_it(self):
        mine = json.loads(json.dumps(EXISTING))
        mine["env"]["CLAUDE_CODE_PLUGIN_DIRS"] = "C:/outro-mod"
        (self.h.claude / "settings.json").write_text(json.dumps(mine), encoding="utf-8")
        r = run_cli("install", "--dry-run")
        self.assertIn("CLAUDE_CODE_PLUGIN_DIRS", r.stdout.decode("utf-8"))
        self.assertEqual(settings(self.h), mine)
        self.assertEqual(run_cli("install", "--yes").returncode, 0)
        mod = self.h.claude / "skills" / "tem" / "mod"
        self.assertTrue((mod / "hooks" / "register.tsx").exists())
        self.assertTrue((mod / "types" / "index.d.ts").exists())
        self.assertFalse((mod / "tests").exists())
        dirs = settings(self.h)["env"]["CLAUDE_CODE_PLUGIN_DIRS"].split(os.pathsep)
        self.assertEqual(dirs, ["C:/outro-mod", mod.as_posix()])
        self.assertEqual(run_cli("uninstall", "--yes").returncode, 0)
        self.assertEqual(settings(self.h), mine)

    def test_audit_reads_only_and_apply_changes_one_key_with_backup(self):
        (self.h.claude / ".claude.json").write_text(json.dumps(
            {"mcpServers": {"demo": {"env": {"TOKEN": "sk-ant-api03-FAKEFAKEFAKEFAKEFAKE1234567890"}}}}), encoding="utf-8")
        r = run_cli("audit", inside_claude=True)
        text = r.stdout.decode("utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("MCP demo", text)
        self.assertNotIn("FAKEFAKE", text)
        self.assertEqual(run_cli("apply", "model", "sonnet", "--yes", inside_claude=True).returncode, 2)
        self.assertEqual(run_cli("apply", "model", "sonnet").returncode, 1)  # no --yes
        self.assertEqual(run_cli("apply", "model", "sonnet; rm", "--yes").returncode, 2)
        self.assertEqual(settings(self.h), EXISTING)
        self.assertEqual(run_cli("apply", "subagent-model", "haiku", "--yes").returncode, 0)
        after = settings(self.h)
        self.assertEqual(after["env"].pop("CLAUDE_CODE_SUBAGENT_MODEL"), "haiku")
        self.assertEqual(after, EXISTING)
        self.assertTrue(list((self.h.claude / "tem" / "backups").glob("settings.json.*")))

    def test_install_requires_confirmation(self):
        r = run_cli("install")  # no --yes, stdin is not a TTY
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(settings(self.h), EXISTING)

    def test_install_reinstall_uninstall_roundtrip(self):
        self.assertEqual(run_cli("install", "--yes").returncode, 0)
        s = settings(self.h)
        self.assertEqual(s["switchModelsOnFlag"], True)
        env = dict(s["env"])
        self.assertTrue(env.pop("CLAUDE_CODE_PLUGIN_DIRS").endswith("skills/tem/mod"))
        self.assertEqual(env, EXISTING["env"])
        self.assertEqual(len(s["hooks"]["Stop"]), 2)  # other tool's hook kept
        self.assertEqual(s["hooks"]["PreToolUse"][:-1], EXISTING["hooks"]["PreToolUse"])
        self.assertEqual(s["hooks"]["PreToolUse"][-1]["matcher"], "Agent|Task")
        self.assertEqual(s["hooks"]["SessionEnd"][0]["matcher"], "clear")
        self.assertEqual(len(s["hooks"]["SessionStart"]), 1)
        self.assertTrue((self.h.claude / "skills" / "tem" / "SKILL.md").exists())
        self.assertTrue(list((self.h.claude / "tem" / "backups").glob("settings.json.*.bak")))

        # Reinstall: no duplicate entries.
        self.assertEqual(run_cli("install", "--yes").returncode, 0)
        s = settings(self.h)
        self.assertEqual(len(s["hooks"]["Stop"]), 2)
        self.assertEqual(len(s["hooks"]["SessionStart"]), 1)
        r = run_cli("doctor")
        self.assertEqual(r.returncode, 0, r.stdout.decode("utf-8"))

        # Uninstall: settings identical to the original, skill folder gone, data kept.
        self.assertEqual(run_cli("uninstall", "--yes").returncode, 0)
        self.assertEqual(settings(self.h), EXISTING)
        self.assertFalse((self.h.claude / "skills" / "tem").exists())
        self.assertTrue((self.h.claude / "tem" / "backups").exists())

    def test_uninstall_restores_absent_hooks_key(self):
        (self.h.claude / "settings.json").write_text(json.dumps({"a": 1}), encoding="utf-8")
        run_cli("install", "--yes")
        run_cli("uninstall", "--yes")
        self.assertEqual(settings(self.h), {"a": 1})

    def test_purge_keeps_backups(self):
        run_cli("install", "--yes")
        run_cli("uninstall", "--purge", "--yes")
        remaining = [p.name for p in (self.h.claude / "tem").iterdir()]
        self.assertEqual(remaining, ["backups"])

    def test_refuses_foreign_skill_folder(self):
        foreign = self.h.claude / "skills" / "tem"
        foreign.mkdir(parents=True)
        (foreign / "SKILL.md").write_text("someone else's", encoding="utf-8")
        r = run_cli("install", "--yes")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual((foreign / "SKILL.md").read_text(encoding="utf-8"), "someone else's")
        self.assertEqual(settings(self.h), EXISTING)

    def test_invalid_settings_json_is_never_overwritten(self):
        (self.h.claude / "settings.json").write_text("{ broken", encoding="utf-8")
        r = run_cli("install", "--yes")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual((self.h.claude / "settings.json").read_text(encoding="utf-8"), "{ broken")

    def test_off_hides_installed_skill_and_on_restores(self):
        run_cli("install", "--yes")
        skill_md = self.h.claude / "skills" / "tem" / "SKILL.md"
        original = skill_md.read_text(encoding="utf-8")
        run_cli("off")
        self.assertIn("disable-model-invocation: true", skill_md.read_text(encoding="utf-8"))
        self.assertFalse(json.loads((self.h.claude / "tem" / "config.json").read_text())["enabled"])
        self.assertEqual(run_cli("doctor").returncode, 0, "off must not look like drift")
        run_cli("on")
        self.assertEqual(skill_md.read_text(encoding="utf-8"), original)

    def test_destructive_commands_refused_inside_claude_code(self):
        run_cli("install", "--yes")
        before = settings(self.h)
        for cmd in (["uninstall", "--purge", "--yes"], ["install", "--yes"], ["hook", "stop_telemetry", "off"]):
            r = run_cli(*cmd, inside_claude=True)
            self.assertEqual(r.returncode, 2, cmd)
            self.assertIn("Recusado", r.stdout.decode("utf-8"))
        self.assertEqual(settings(self.h), before)
        self.assertTrue((self.h.claude / "skills" / "tem").exists())
        self.assertFalse((self.h.claude / "tem" / "config.json").exists())
        # The safe list still works from inside a session.
        for cmd in (["status"], ["report"], ["off"], ["on"], ["module", "docs", "off"], ["faixa", "tamanho", "normal"], ["install", "--dry-run"]):
            self.assertEqual(run_cli(*cmd, inside_claude=True).returncode, 0, cmd)

    def test_skill_router_allows_only_safe_commands(self):
        from tem import paths
        text = (paths.SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        section = text[text.index("## 3."):]
        self.assertNotIn("tem.py $ARGUMENTS", section)  # no pass-through of arbitrary arguments
        self.assertIn("python scripts/tem.py <those arguments>", section)
        allowed = section[:section.index("Anything else")]
        for word in ("uninstall", "install", "hook", "apply", "--yes", "--purge"):
            self.assertNotIn(word, allowed)

    def test_module_and_hook_toggles(self):
        self.assertEqual(run_cli("module", "delegation", "off").returncode, 0)
        self.assertEqual(run_cli("hook", "pre_compact", "off").returncode, 0)
        self.assertNotEqual(run_cli("module", "nope", "off").returncode, 0)
        cfg = json.loads((self.h.claude / "tem" / "config.json").read_text())
        self.assertEqual(cfg, {"modules": {"delegation": False}, "hooks": {"pre_compact": False}})
        self.assertIn("delegation=off", run_cli("status").stdout.decode("utf-8"))

    def test_band_options(self):
        self.assertEqual(run_cli("faixa", "animacoes", "off").returncode, 0)
        self.assertEqual(run_cli("faixa", "tamanho", "minima").returncode, 0)
        self.assertEqual(run_cli("faixa", "aviso", "opus", "off").returncode, 0)
        self.assertEqual(run_cli("faixa", "aviso", "week", "off").returncode, 0)
        self.assertEqual(run_cli("faixa", "aviso", "week", "on").returncode, 0)
        for bad in (["faixa", "aviso", "nope", "off"], ["faixa", "tamanho", "gigante"], ["faixa", "animacoes"]):
            self.assertEqual(run_cli(*bad).returncode, 2, bad)
        cfg = json.loads((self.h.claude / "tem" / "config.json").read_text())
        self.assertEqual(cfg, {"faixa": {"animacoes": False, "tamanho": "minima", "avisos": {"opus": False, "week": True}}})
        status = run_cli("status").stdout.decode("utf-8")
        self.assertIn("Faixa: animações off, abre minima, avisos silenciados: opus", status)
        # Mexer só na faixa vale de dentro de uma sessão (está na lista segura da skill).
        self.assertEqual(run_cli("faixa", "animacoes", "on", inside_claude=True).returncode, 0)


class ReportTests(unittest.TestCase):
    def test_report_splits_main_subagents_and_periods(self):
        with IsolatedHome() as h:
            metrics = h.claude / "tem" / "metrics"
            metrics.mkdir(parents=True)
            def row(enabled, main_out, sub_out):
                t = lambda o: {"input": 1, "output": o, "cache_read": 0, "cache_write_5m": 0, "cache_write_1h": 0,
                               "api_equiv_usd": 0.01, "price_unknown": False}
                return {"ts": "2099-01-01T00:00:00", "session": "s", "tem_enabled": enabled,
                        "totals": {"main": t(main_out), "subagents": t(sub_out)}, "tool_calls": {"Read": 1},
                        "modules_loaded": ["files"] if enabled else []}
            with (metrics / "2099-01.jsonl").open("w", encoding="utf-8") as fh:
                for r in (row(True, 100, 50), row(False, 300, 0)):
                    fh.write(json.dumps(r) + "\n")
            out = run_cli("report", "--days", "100000").stdout.decode("utf-8")
            self.assertIn("[sistema ligado]", out)
            self.assertIn("[sistema pausado]", out)
            self.assertIn("subagentes", out)
            self.assertIn("files×1", out)
            self.assertIn("ligado vs pausado", out)


class RedactTests(unittest.TestCase):
    def test_patterns(self):
        from tem.redact import redact
        samples = ["ANTHROPIC_API_KEY=sk-ant-api03-abcdefghijklmnop", '"token": "abc123secretvalue"',
                   "ghp_" + "a" * 36, "Authorization: Bearer abcdefghijklmnopqrstuvwxyz",
                   "AKIAABCDEFGHIJKLMNOP", "password = hunter2hunter2"]
        for s in samples:
            masked = redact(s)
            self.assertIn("«redacted»", masked, s)
        self.assertEqual(redact("python -m pytest -q"), "python -m pytest -q")


if __name__ == "__main__":
    unittest.main()
