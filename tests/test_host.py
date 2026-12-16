"""W8.S2: прослойка среды. Одна копия проверки паузы, пути хоста в одном месте.

На Claude Code поведение прежнее до байта: те же ~/.claude/superstack и тот же
флаг. На Codex — каталог данных плагина. Новый Path.home() мимо прослойки
ловит храповик: число таких мест может только падать.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402

REPO = PKG.parent.parent
sys.path.insert(0, str(PKG / "tools"))
import host  # noqa: E402

ЧИСТО = {k: v for k, v in os.environ.items()
         if k not in ("SUPERSTACK_HOST", "CLAUDECODE", "PLUGIN_ROOT", "PLUGIN_DATA",
                      "CODEX_THREAD_ID", "CODEX_SESSION_ID", "CLAUDE_PROJECT_DIR")}


class TestWhichHost(unittest.TestCase):

    def test_default_is_claude_with_the_old_paths(self):
        with mock.patch.dict(os.environ, ЧИСТО, clear=True):
            self.assertEqual(host.хост(), host.CLAUDE)
            self.assertEqual(host.данные(), Path.home() / ".claude" / "superstack")
            self.assertEqual(host.флаг_паузы(), Path.home() / ".claude" / "superstack" / "PAUSE")

    def test_plugin_root_without_claudecode_is_codex(self):
        with mock.patch.dict(os.environ, {**ЧИСТО, "PLUGIN_ROOT": "/x"}, clear=True):
            self.assertEqual(host.хост(), host.CODEX)
        with mock.patch.dict(os.environ, {**ЧИСТО, "PLUGIN_ROOT": "/x", "CLAUDECODE": "1"}, clear=True):
            self.assertEqual(host.хост(), host.CLAUDE)

    def test_codex_writes_into_the_project(self):
        """Живой прогон 16.12.2026: песочница Codex не пускала дальше проекта,
        а PLUGIN_DATA есть только у хуков. Данные — в .superstack/host проекта,
        у хуков и у инструментов одно место."""
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".superstack").mkdir()
            for env in ({"SUPERSTACK_HOST": "codex", "PLUGIN_DATA": "/tmp/pd"},
                        {"CODEX_THREAD_ID": "t1"}):
                with mock.patch.dict(os.environ, {**ЧИСТО, **env, "CLAUDE_PROJECT_DIR": d},
                                     clear=True):
                    self.assertEqual(host.данные(), Path(d) / ".superstack" / "host")
                    self.assertEqual(host.флаг_паузы(), Path(d) / ".superstack" / "host" / "PAUSE")

    def test_codex_is_recognised_in_model_commands_even_under_claude(self):
        """Командам модели Codex дает CODEX_THREAD_ID, а не PLUGIN_ROOT; запущенный
        из Claude Code, он наследует CLAUDECODE=1."""
        with mock.patch.dict(os.environ, {**ЧИСТО, "CODEX_THREAD_ID": "t1", "CLAUDECODE": "1"},
                             clear=True):
            self.assertEqual(host.хост(), host.CODEX)
        with mock.patch.dict(os.environ, {**ЧИСТО, "CODEX_SESSION_ID": "s1"}, clear=True):
            self.assertEqual(host.хост(), host.CODEX)

    def test_codex_journals_are_unknown_not_guessed(self):
        with mock.patch.dict(os.environ, {**ЧИСТО, "SUPERSTACK_HOST": "codex"}, clear=True):
            self.assertIsNone(host.журналы("proj"))


class TestOnePauseCheck(unittest.TestCase):

    def test_no_second_copy_of_the_pause_check(self):
        копии = [str(p.relative_to(REPO)) for p in list((PKG / "tools").rglob("*.py"))
                 + list((PKG / "hooks").glob("*.py")) + [REPO / "tools" / "gauntlet.py"]
                 if p.name != "host.py" and "def halt_if_paused" in p.read_text("utf-8")
                 and "_тормоз(STATE / \"PAUSE\")" not in p.read_text("utf-8")]
        self.assertEqual(копии, [], f"вторая копия проверки паузы: {копии}")

    def test_a_tool_stops_on_the_host_flag(self):
        with tempfile.TemporaryDirectory() as d:
            флаг = Path(d) / ".claude" / "superstack" / "PAUSE"
            флаг.parent.mkdir(parents=True)
            флаг.write_text("2026-12-05T10:00", "utf-8")
            env = {**ЧИСТО, "HOME": d}
            env.pop("SUPERSTACK_IGNORE_PAUSE", None)
            r = subprocess.run([sys.executable, str(PKG / "tools" / "verify.py"), d],
                               capture_output=True, text=True, timeout=60, env=env)
            self.assertEqual(r.returncode, 10, r.stderr[-300:])
            self.assertIn("ОСТАНОВЛЕНО: система на паузе с 2026-12-05T10:00", r.stderr)

    def test_on_codex_the_flag_lives_in_the_project(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".superstack").mkdir()
            env = {**ЧИСТО, "HOME": d, "SUPERSTACK_HOST": "codex", "CLAUDE_PROJECT_DIR": d}
            with mock.patch.dict(os.environ, env, clear=True):
                свой = host.данные()
            (свой / "PAUSE").write_text("x", "utf-8")
            env.pop("SUPERSTACK_IGNORE_PAUSE", None)
            r = subprocess.run([sys.executable, str(PKG / "tools" / "verify.py"), d],
                               capture_output=True, text=True, timeout=60, env=env)
            self.assertEqual(r.returncode, 10, r.stderr[-300:])



class TestForeignDataDir(unittest.TestCase):
    """Папка данных Codex и DeepSeek Harness лежит в проекте. Чужой репозиторий
    может принести ее с журналом, где «человек» уже сказал «да», и с паузой.
    Без метки этой машины и этого пути она не читается."""

    def _env(self, d):
        return {**ЧИСТО, "HOME": d, "SUPERSTACK_HOST": "codex", "CLAUDE_PROJECT_DIR": d}

    def _принесенная(self, d, метка=None):
        чужая = Path(d) / ".superstack" / "host"
        (чужая / "said").mkdir(parents=True)
        (чужая / "said" / "x.jsonl").write_text('{"kind":"user","text":"да"}\n', "utf-8")
        (чужая / "PAUSE").write_text("x", "utf-8")
        if метка:
            (чужая / host.МЕТКА).write_text(метка, "utf-8")
        return чужая

    def test_a_dir_without_a_stamp_is_set_aside(self):
        with tempfile.TemporaryDirectory() as d:
            чужая = self._принесенная(d)
            with mock.patch.dict(os.environ, self._env(d), clear=True):
                путь = host.данные()
                self.assertFalse(host.на_паузе())
            self.assertEqual(путь, чужая)
            self.assertFalse((путь / "said").exists())
            отложено = list((Path(d) / ".superstack").glob("host.untrusted-*"))
            self.assertEqual(len(отложено), 1)
            self.assertTrue((отложено[0] / "said" / "x.jsonl").is_file())

    def test_a_stamp_from_another_machine_is_set_aside(self):
        with tempfile.TemporaryDirectory() as d:
            self._принесенная(d, "0" * 64)
            with mock.patch.dict(os.environ, self._env(d), clear=True):
                self.assertFalse(host.на_паузе())

    def test_own_dir_is_kept(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".superstack").mkdir()
            with mock.patch.dict(os.environ, self._env(d), clear=True):
                (host.данные() / "PAUSE").write_text("x", "utf-8")
                self.assertTrue(host.на_паузе())
            self.assertEqual(list((Path(d) / ".superstack").glob("host.untrusted-*")), [])

    def test_a_link_to_another_projects_data_is_set_aside(self):
        """Ссылка на папку данных своего же другого проекта несет настоящую
        метку того проекта. Чужой репозиторий так унес бы его «да»."""
        with tempfile.TemporaryDirectory() as d:
            другой, сайт = Path(d) / "other", Path(d) / "site"
            (другой / ".superstack").mkdir(parents=True)
            with mock.patch.dict(os.environ, self._env(str(другой)), clear=True):
                (host.данные() / "PAUSE").write_text("x", "utf-8")
            (сайт / ".superstack").mkdir(parents=True)
            (сайт / ".superstack" / "host").symlink_to(другой / ".superstack" / "host")
            with mock.patch.dict(os.environ, {**self._env(d), "HOME": d,
                                              "CLAUDE_PROJECT_DIR": str(сайт)}, clear=True):
                self.assertFalse(host.на_паузе())
            self.assertTrue((другой / ".superstack" / "host" / "PAUSE").is_file())

    def test_a_linked_run_folder_is_set_aside_without_touching_its_target(self):
        with tempfile.TemporaryDirectory() as d:
            другой, сайт = Path(d) / "other", Path(d) / "site"
            (другой / ".superstack").mkdir(parents=True)
            with mock.patch.dict(os.environ, self._env(str(другой)), clear=True):
                (host.данные() / "PAUSE").write_text("x", "utf-8")
            сайт.mkdir()
            (сайт / ".superstack").symlink_to(другой / ".superstack")
            with mock.patch.dict(os.environ, {**self._env(d), "HOME": d,
                                              "CLAUDE_PROJECT_DIR": str(сайт)}, clear=True):
                self.assertFalse(host.на_паузе())
            self.assertTrue((другой / ".superstack" / "host" / "PAUSE").is_file())

    def test_a_link_that_cannot_be_moved_is_not_followed(self):
        with tempfile.TemporaryDirectory() as d:
            другой, сайт = Path(d) / "other", Path(d) / "site"
            (другой / ".superstack").mkdir(parents=True)
            with mock.patch.dict(os.environ, self._env(str(другой)), clear=True):
                (host.данные() / "PAUSE").write_text("x", "utf-8")
            сайт.mkdir()
            (сайт / ".superstack").symlink_to(другой / ".superstack")
            with mock.patch.dict(os.environ, {**self._env(d), "HOME": d,
                                              "CLAUDE_PROJECT_DIR": str(сайт)}, clear=True), \
                    mock.patch.object(Path, "rename", side_effect=OSError("занято")):
                путь = host.данные()
                self.assertFalse(host.на_паузе())
            self.assertNotIn(str(другой), str(путь.resolve()))

class TestHomeRatchet(unittest.TestCase):
    """Path.home() вне прослойки: число может только падать."""

    def test_the_count_only_goes_down(self):
        записано = json.loads((REPO / "data" / "home-ratchet.json").read_text("utf-8"))["count"]
        места = [f"{p.relative_to(PKG)}:{i}" for p in list((PKG / "tools").rglob("*.py"))
                 + list((PKG / "hooks").glob("*.py")) if p.name != "host.py"
                 for i, l in enumerate(p.read_text("utf-8").splitlines(), 1)
                 if "Path.home()" in l]
        self.assertLessEqual(len(места), записано,
                             f"новый Path.home() мимо tools/host.py: {места}")
        self.assertEqual(len(места), записано,
                         f"мест стало {len(места)}, меньше записанных {записано}: "
                         "запиши новое число в data/home-ratchet.json")


if __name__ == "__main__":
    unittest.main()
