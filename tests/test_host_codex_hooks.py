"""W8.S3: те же хуки на Codex.

Объявление хуков одно (hooks/hooks.json): Codex читает его из корня плагина и
ставит CLAUDE_PLUGIN_ROOT для совместимости (data/hosts/codex.json,
plugin-root-variable). Формат входа и выхода у событий совпадает с Claude
Code по документации хоста. Здесь это проверяется не чтением, а запуском:
каждый хук получает вход в форме Codex и окружение Codex (PLUGIN_ROOT,
PLUGIN_DATA, без CLAUDECODE и без CLAUDE_PROJECT_DIR) и обязан ответить так,
как Codex его поймет.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402

HOOKS = PKG / "hooks"
CODEX = json.loads((PKG / "data" / "hosts" / "codex.json").read_text("utf-8"))


def возможность(cid: str) -> dict:
    return next(c for c in CODEX["capabilities"] if c["id"] == cid)


class TestOneDeclarationServesBothHosts(unittest.TestCase):

    def test_every_declared_event_exists_on_codex(self):
        события = возможность("hook-events")["value"]
        объявлено = json.loads((HOOKS / "hooks.json").read_text("utf-8"))["hooks"]
        for имя in объявлено:
            self.assertIn(имя, события, f"событие {имя} на Codex не описано")

    def test_commands_use_the_root_variable_codex_also_sets(self):
        self.assertIn("CLAUDE_PLUGIN_ROOT", возможность("plugin-root-variable")["value"])
        объявлено = json.loads((HOOKS / "hooks.json").read_text("utf-8"))["hooks"]
        for имя, группы in объявлено.items():
            for г in группы:
                for h in г["hooks"]:
                    self.assertIn("${CLAUDE_PLUGIN_ROOT}", h["command"], имя)

    def test_the_stop_guard_is_declared_on_codex(self):
        self.assertEqual(возможность("stop-guard")["status"], "проверено")


class CodexRun(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        база = Path(self.tmp.name).resolve()
        self.data = база / "plugin-data"
        self.site = база / "site"
        (self.site / "tests").mkdir(parents=True)
        self.data.mkdir()
        (self.site / "tests" / "test_x.py").write_text(
            "def test_x():\n    assert False\n", encoding="utf-8")
        self.transcript = база / "rollout.jsonl"
        self.transcript.write_text('{"type":"message"}\n', encoding="utf-8")
        (self.data / "projects").write_text(f"{self.site}\n", encoding="utf-8")

    def env(self):
        e = {k: v for k, v in os.environ.items()
             if k not in ("CLAUDECODE", "CLAUDE_PROJECT_DIR", "SUPERSTACK_STATE_DIR",
                          "SUPERSTACK_HOST", "SUPERSTACK_DISABLE", "SUPERSTACK_IGNORE_PAUSE",
                          "SUPERSTACK_PROJECT_DIR")}
        e.update({"PLUGIN_ROOT": str(PKG), "CLAUDE_PLUGIN_ROOT": str(PKG),
                  "PLUGIN_DATA": str(self.data), "CLAUDE_PLUGIN_DATA": str(self.data),
                  "HOME": str(Path(self.tmp.name))})
        return e

    def run_hook(self, имя: str, событие: str, **поля):
        вход = {"session_id": "s1", "transcript_path": str(self.transcript),
                "cwd": str(self.site), "hook_event_name": событие, "model": "gpt", **поля}
        return subprocess.run([sys.executable, str(HOOKS / имя)], capture_output=True,
                              text=True, timeout=180, env=self.env(), cwd=str(self.site),
                              input=json.dumps(вход))


class TestTheHooksSpeakCodex(CodexRun):

    def test_red_project_holds_the_turn_with_json_codex_reads(self):
        p = self.run_hook("verify-gate.py", "Stop", turn_id="t1",
                          stop_hook_active=False, last_assistant_message="готово")
        self.assertEqual(p.returncode, 0, p.stderr[-300:])
        ответ = json.loads(p.stdout)
        self.assertEqual(ответ.get("decision"), "block", p.stdout[-300:])
        self.assertTrue(ответ.get("reason"))

    def test_marks_are_read_from_plugin_data_not_from_claude(self):
        (self.data / "projects").write_text("", encoding="utf-8")
        p = self.run_hook("verify-gate.py", "Stop", turn_id="t1",
                          stop_hook_active=False, last_assistant_message="готово")
        self.assertEqual((p.stdout.strip(), p.returncode), ("", 0),
                         "хук держит ход в папке, где SUPERSTACK не звали")

    def test_pause_in_plugin_data_releases_the_turn(self):
        (self.data / "PAUSE").write_text("x", encoding="utf-8")
        p = self.run_hook("verify-gate.py", "Stop", turn_id="t1",
                          stop_hook_active=False, last_assistant_message="готово")
        self.assertEqual((p.stdout.strip(), p.returncode), ("", 0))

    def test_session_start_answers_with_context_json(self):
        p = self.run_hook("first-run.py", "SessionStart", source="startup")
        self.assertEqual(p.returncode, 0, p.stderr[-300:])
        if p.stdout.strip():
            ответ = json.loads(p.stdout)
            self.assertEqual(ответ["hookSpecificOutput"]["hookEventName"], "SessionStart")

    def test_precompact_and_prompt_hooks_stay_quiet_and_succeed(self):
        for имя, событие, поля in (("precompact.py", "PreCompact", {"trigger": "auto", "turn_id": "t1"}),
                                   ("said-record.py", "UserPromptSubmit", {"prompt": "да", "turn_id": "t1"})):
            p = self.run_hook(имя, событие, **поля)
            self.assertEqual(p.returncode, 0, f"{имя}: {p.stderr[-300:]}")
            if p.stdout.strip():
                json.loads(p.stdout)


class TestTheGuardIsNamed(unittest.TestCase):

    def test_host_reports_the_stop_guard_from_the_file(self):
        sys.path.insert(0, str(PKG / "tools"))
        import host
        from unittest import mock
        with mock.patch.dict(os.environ, {"SUPERSTACK_HOST": "codex"}):
            self.assertTrue(host.сторож_хода())
        with mock.patch.dict(os.environ, {"SUPERSTACK_HOST": "codex"}), \
                mock.patch.object(host, "возможности", return_value={"capabilities": []}):
            self.assertFalse(host.сторож_хода(), "сторож назван, хотя хост его не подтвердил")


if __name__ == "__main__":
    unittest.main()
