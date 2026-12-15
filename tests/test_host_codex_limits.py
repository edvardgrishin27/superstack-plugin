"""W8.S6: что на Codex работает иначе — сказано вслух, а не выясняется по тишине.

  · замер расхода на Codex отвечает «не измерено» (код 2), а не ноль;
  · проверка платформы называет хост и поименно, что на нем иначе;
  · фаза дизайна знает, что холста на Codex нет.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG, at  # noqa: E402


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mr = _load("ss_measure_codex", at("tools", "measure_run.py"))
pc = _load("ss_platform_codex", at("tools", "platform_check.py"))
import host  # noqa: E402  (platform_check положил tools в путь)

CODEX = {"SUPERSTACK_HOST": "codex"}
CLAUDE = {"SUPERSTACK_HOST": "claude"}


def _env(extra: dict) -> dict:
    env = {k: v for k, v in os.environ.items()
           if k not in ("CLAUDECODE", "PLUGIN_ROOT", "SUPERSTACK_HOST")}
    return {**env, "SUPERSTACK_IGNORE_PAUSE": "1", **extra}


class TestMeasureOnCodexIsNotMeasured(unittest.TestCase):

    def test_no_journals_dir_on_codex(self):
        with mock.patch.dict(os.environ, CODEX):
            self.assertIsNone(mr.logs_dir(Path(tempfile.gettempdir())))
            v = mr.measure(Path(tempfile.gettempdir()))
        self.assertEqual(v["status"], "unknown")
        self.assertIn("не измерен", v["detail"])

    def test_claude_still_reads_its_own_journals(self):
        with mock.patch.dict(os.environ, CLAUDE):
            d = mr.logs_dir(Path(tempfile.gettempdir()))
        self.assertEqual(d.parent, Path.home() / ".claude" / "projects")

    def test_cli_exits_2_on_codex(self):
        with tempfile.TemporaryDirectory() as d:
            p = subprocess.run([sys.executable, str(at("tools", "measure_run.py")), d],
                               capture_output=True, text=True, timeout=60, env=_env(CODEX))
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)


class TestPlatformCheckNamesTheHost(unittest.TestCase):

    def run_check(self, extra: dict):
        # Без --json: человеку слова идут в stderr, JSON — в stdout всегда.
        return subprocess.run([sys.executable, str(at("tools", "platform_check.py"))],
                              capture_output=True, text=True, timeout=60, env=_env(extra))

    def test_codex_is_not_called_checked(self):
        p = self.run_check(CODEX)
        self.assertEqual(p.returncode, 2, p.stderr)
        v = json.loads(p.stdout)
        self.assertEqual(v["host"], "codex")
        self.assertIn("хост codex", p.stderr)

    def test_every_codex_difference_is_named(self):
        p = self.run_check(CODEX)
        for имя in ("модель помощника по тиру", "замер расхода", "холст дизайна",
                    "проверка в конце хода"):
            self.assertIn(имя, p.stderr)

    def test_claude_on_a_checked_platform_stays_green(self):
        if pc.platform.system() not in pc.ПРОВЕРЕНЫ:
            self.skipTest("платформа не из проверенных")
        self.assertEqual(self.run_check(CLAUDE).returncode, 0)

    def test_unconfirmed_stop_guard_is_said(self):
        with mock.patch.dict(os.environ, CODEX), \
                mock.patch.object(host, "сторож_хода", lambda: False):
            имена = [x["что"] for x in pc.хост_иначе()]
        self.assertIn("сторож хода", имена)

    def test_confirmed_stop_guard_is_not_listed(self):
        with mock.patch.dict(os.environ, CODEX):
            имена = [x["что"] for x in pc.хост_иначе()]
        self.assertNotIn("сторож хода", имена)


class TestDesignPhaseKnowsThereIsNoCanvas(unittest.TestCase):

    def test_codex_goes_straight_to_pictures(self):
        t = (PKG / "skills" / "go" / "phases" / "direction.md").read_text("utf-8")
        self.assertIn("На Codex холста нет вовсе", t)
        self.assertIn("режим `картинками`", t)


if __name__ == "__main__":
    unittest.main()
