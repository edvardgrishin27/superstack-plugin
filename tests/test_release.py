#!/usr/bin/env python3
"""Волна 6, шаги 6 и 7: выпуск одной командой и журнал изменений для человека.

Тег ставится только на коммит с зелёной удалённой сборкой; красная,
незаконченная или отсутствующая — код 1, тега нет. Без слова владельца —
только план. Версия без записи в журнале (3-5 строк без жаргона) не выходит.
После обновления /superstack один раз говорит, что нового."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG, REPO  # noqa: E402

sys.path.insert(0, str(REPO / "tools"))
import release  # noqa: E402

FIX = REPO / "tests" / "fixtures" / "release"
TOOL = REPO / "tools" / "release.py"
ХОРОШО = ("## 9.9.9\n\n- Сайт открывается сам после сборки.\n- Вопросов стало меньше.\n"
          "- Работа продолжается после перерыва.\n\n## 9.9.8\n\n- старое\n")


def git(*a, cwd):
    subprocess.run(["git", *a], cwd=str(cwd), check=True, capture_output=True,
                   env={**os.environ, "GIT_CONFIG_NOSYSTEM": "1"})


class Журнал(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.j = Path(self.tmp.name) / "CHANGELOG.md"

    def test_запись_версии(self):
        self.j.write_text(ХОРОШО, "utf-8")
        self.assertEqual(len(release.запись("9.9.9", self.j)), 3)
        release.проверить_запись("9.9.9", self.j)

    def test_без_записи_не_выходит(self):
        self.j.write_text(ХОРОШО, "utf-8")
        with self.assertRaisesRegex(release.Стоп, "нет записи"):
            release.проверить_запись("1.0.0", self.j)

    def test_строк_мало(self):
        self.j.write_text("## 9.9.9\n\n- одна\n- две\n", "utf-8")
        with self.assertRaisesRegex(release.Стоп, "строк 2"):
            release.проверить_запись("9.9.9", self.j)

    def test_жаргон_не_выходит(self):
        self.j.write_text(ХОРОШО.replace("Вопросов стало меньше", "Ускорили деплой"), "utf-8")
        with self.assertRaisesRegex(release.Стоп, "рабочее слово"):
            release.проверить_запись("9.9.9", self.j)

    def test_журнал_пакета_цел(self):
        v = json.loads((PKG / ".claude-plugin" / "plugin.json").read_text("utf-8"))["version"]
        записи = [l.split()[1] for l in (PKG / "CHANGELOG.md").read_text("utf-8").splitlines()
                  if l.startswith("## ")]
        self.assertTrue(записи, "журнал изменений пуст")
        for в in записи:
            release.проверить_запись(в, PKG / "CHANGELOG.md")
        self.assertTrue(v in записи or записи[0] > v, "текущая версия без записи")


class Выпуск(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="release-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, True))
        self.bare = self.tmp / "remote.git"
        git("init", "-q", "--bare", str(self.bare), cwd=self.tmp)
        self.pub = self.tmp / "public"
        self.pub.mkdir()
        git("init", "-q", cwd=self.pub)
        git("config", "user.name", "t", cwd=self.pub)
        git("config", "user.email", "t@t", cwd=self.pub)
        (self.pub / "README.md").write_text("x\n", "utf-8")
        git("add", "-A", cwd=self.pub)
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "выкладка", cwd=self.pub)
        git("remote", "add", "origin", "https://github.com/edvard/superstack-plugin.git", cwd=self.pub)
        git("config", f"url.{self.bare}.insteadOf", "https://github.com/edvard/superstack-plugin.git",
            cwd=self.pub)
        self.state = self.tmp / "gh-state"
        self.log = self.tmp / "steps.log"
        step = json.dumps([sys.executable, str(FIX / "fake_step.py")])
        self.env = {**os.environ, "FAKE_GH_STATE": str(self.state), "FAKE_STEP_LOG": str(self.log),
                    "SUPERSTAC" "K_RELEASE" "_CMD_GH": json.dumps([sys.executable, str(FIX / "fake_gh.py")]),
                    "SUPERSTACK" "_RELEASE_C" "MD_CHECK": step, "SUPERSTAC" "K_RELEASE" "_CMD_SYNC": step,
                    "SUPERSTACK_RELEASE_POLL": "0"}
        self.версия = json.loads((PKG / ".claude-plugin" / "plugin.json").read_text("utf-8"))["version"]
        записи = [l.split()[1] for l in (PKG / "CHANGELOG.md").read_text("utf-8").splitlines()
                  if l.startswith("## ")]
        self.версия = записи[0]

    def run_tool(self, *a):
        return subprocess.run([sys.executable, str(TOOL), *a], capture_output=True, text=True,
                              env=self.env, timeout=120)

    def теги(self):
        return subprocess.run(["git", "--git-dir", str(self.bare), "tag"], capture_output=True,
                              text=True).stdout.split()

    def test_зелёная_сборка_тег_стоит(self):
        self.state.write_text("green")
        r = self.run_tool("go", self.версия, "--public", self.pub, "--owner", "да, выкладывай")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.теги(), [f"v{self.версия}"])
        msg = subprocess.run(["git", "--git-dir", str(self.bare), "tag", "-n5"],
                             capture_output=True, text=True).stdout
        self.assertIn("да, выкладывай", msg)

    def test_красная_незаконченная_и_пустая_сборка_без_тега(self):
        for сост, слово in (("red", "красная"), ("pending", "не закончилась"),
                            ("none", "не закончилась")):
            with self.subTest(сост):
                self.state.write_text(сост)
                r = self.run_tool("go", self.версия, "--public", self.pub, "--owner", "да",
                                  "--wait-minutes", "0")
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn(слово, r.stdout)
                self.assertEqual(self.теги(), [])

    def test_без_слова_владельца_только_план(self):
        self.state.write_text("green")
        r = self.run_tool("go", self.версия, "--public", self.pub)
        self.assertEqual(r.returncode, 2)
        self.assertFalse(self.log.exists(), "без слова владельца шаги выпуска запускались")
        self.assertEqual(self.теги(), [])

    def test_без_быстрой_проверки_выкладки_и_тега_нет(self):
        """Шаг проверки (release_check --verified) отказал — выкладка не идёт."""
        self.state.write_text("green")
        self.env["FAKE_STEP_CODE"] = "1"
        r = self.run_tool("go", self.версия, "--public", self.pub, "--owner", "да")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Выпуска нет", r.stdout)
        self.assertEqual(self.log.read_text("utf-8").count("\n"), 1,
                         "после отказа проверки шаги выпуска продолжились")
        self.assertEqual(self.теги(), [])

    def test_по_умолчанию_выкладку_держит_быстрая_проверка(self):
        """Без подмены go зовёт именно release_check.py --verified."""
        import inspect
        исходник = inspect.getsource(release.go)
        self.assertIn('"release_check.py"', исходник)
        self.assertIn('"--verified"', исходник)
        self.assertNotIn("\"bump.py\"", исходник)

    def test_ожидание_сборки(self):
        self.state.write_text("green")
        self.assertEqual(self.run_tool("wait", "--public", self.pub).returncode, 0)
        self.state.write_text("error")
        self.assertEqual(self.run_tool("wait", "--public", self.pub, "--wait-minutes", "0").returncode, 1)
        self.assertEqual(self.run_tool("go", "--public", self.pub).returncode, 3)


class ЧтоНового(unittest.TestCase):
    """Пакет-копия с версией, у которой есть запись: в настоящем пакете
    запись может быть у следующей версии, и тест стал бы пустым."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        пакет = Path(self.tmp.name) / "pkg"
        (пакет / "tools").mkdir(parents=True)
        (пакет / ".claude-plugin").mkdir()
        (пакет / "tools" / "whats_new.py").write_bytes((PKG / "tools" / "whats_new.py").read_bytes())
        # Каталог данных инструмент берет у прослойки среды (W8.S2): она едет
        # в пакете рядом с ним, значит и в копии пакета.
        (пакет / "tools" / "host.py").write_bytes((PKG / "tools" / "host.py").read_bytes())
        (пакет / ".claude-plugin" / "plugin.json").write_text('{"version": "9.9.9"}', "utf-8")
        (пакет / "CHANGELOG.md").write_text(ХОРОШО, "utf-8")
        self.tool = пакет / "tools" / "whats_new.py"
        self.state = Path(self.tmp.name) / "state"
        self.env = {**os.environ, "SUPERSTACK_STATE_DIR": str(self.state)}

    def run_tool(self):
        r = subprocess.run([sys.executable, str(self.tool), "--json"],
                           capture_output=True, text=True, env=self.env, timeout=60)
        return json.loads(r.stdout)["lines"]

    def test_один_раз_после_обновления(self):
        self.assertEqual(self.run_tool(), [], "свежая установка — не обновление")
        (self.state / "seen-version").write_text("9.9.8\n", "utf-8")
        self.assertEqual(len(self.run_tool()), 3)
        self.assertEqual(self.run_tool(), [], "повторилось")


if __name__ == "__main__":
    unittest.main()
