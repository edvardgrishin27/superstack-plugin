#!/usr/bin/env python3
"""Первая задача доходит до строителя: одна задача — план, пакеты из спеки, рантайм.

Программы и пакеты тест подкладывает сам: несуществующее имя программы,
папку node_modules с package.json. Модели нет; ответ — код возврата.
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
import said_kit  # noqa: E402
from unittest import mock  # noqa: E402

TOOLS = PKG / "tools"
sys.path.insert(0, str(TOOLS))
import env_check  # noqa: E402
import handoff as ho  # noqa: E402

PY = sys.executable
СПЕКА = "# Спека\n\n## Главная\n\nтекст\n\n## Зависимости\nРантайм: {рт}\n- vite\n- react\n"


def run(*a, cwd=None):
    return subprocess.run([PY, *map(str, a)], capture_output=True, text=True, timeout=60,
                          cwd=cwd, env={**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1",
                                        "PYTHONDONTWRITEBYTECODE": "1"})


def task(tid, **over):
    t = {"id": tid, "name": f"часть {tid}", "goal": "страница открывается",
         "requirements": ["R01"], "zone": ["src/"], "acceptance": ["открывается"]}
    t.update(over)
    return t


def согласие_на_план(тест) -> None:
    """Волна 5: передача ждёт «да» на план из журнала реплик человека."""
    патч = mock.patch.dict(os.environ, said_kit.среда({}))
    патч.start()
    тест.addCleanup(патч.stop)
    (тест.root / ".superstack").mkdir(exist_ok=True)
    said_kit.согласиться(тест.root, dict(os.environ))


class Проект(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / ".superstack").mkdir()

    def спека(self, рт="python"):
        текст = СПЕКА.format(рт=рт)
        (self.root / ".superstack" / "spec.md").write_text(текст, "utf-8")
        return текст


class RuntimeTest(Проект):
    def test_missing_program_is_1_and_named_without_commands(self):
        self.спека("несуществующая-программа")
        r = run(TOOLS / "env_check.py", "runtime", self.root)
        self.assertEqual(r.returncode, 1)
        self.assertIn("нет программы", r.stdout)
        self.assertNotIn("brew", r.stdout)
        self.assertNotIn("$", r.stdout)

    def test_present_program_is_0(self):
        self.спека("python")
        self.assertEqual(run(TOOLS / "env_check.py", "runtime", self.root).returncode, 0)

    def test_no_section_is_2(self):
        (self.root / ".superstack" / "spec.md").write_text("# Спека\n", "utf-8")
        self.assertEqual(run(TOOLS / "env_check.py", "runtime", self.root).returncode, 2)

    def test_section_is_parsed_once(self):
        з = env_check.зависимости(СПЕКА.format(рт="node, bun"))
        self.assertEqual(з, {"runtimes": ["node", "bun"], "packages": ["vite", "react"]})


class PackagesTest(Проект):
    def test_node_packages_missing_then_present(self):
        self.спека("node")
        r = run(TOOLS / "env_check.py", "packages", self.root)
        self.assertEqual(r.returncode, 1)
        self.assertIn("vite", r.stdout)
        for п in ("vite", "react"):
            d = self.root / "node_modules" / п
            d.mkdir(parents=True)
            (d / "package.json").write_text("{}", "utf-8")
        self.assertEqual(run(TOOLS / "env_check.py", "packages", self.root).returncode, 0)


class HandoffTest(Проект):
    def setUp(self):
        super().setUp()
        согласие_на_план(self)
        self.spec = self.спека("node")
        self.state = {"waves": {"1": [task("01"), task("02")]}}

    def test_first_task_may_install_the_listed_packages(self):
        p = ho.build(self.state, task("01"), "x", "", "npm test", None, None,
                     env_check.зависимости(self.spec))
        self.assertIn("Ставь пакеты только из раздела «Зависимости» спеки: vite, react", p)
        self.assertNotIn(ho.ЗАПРЕТ_ПАКЕТОВ, p)

    def test_second_task_keeps_the_ban(self):
        p = ho.build(self.state, task("02"), "x", "", "npm test", None, None,
                     env_check.зависимости(self.spec))
        self.assertIn(ho.ЗАПРЕТ_ПАКЕТОВ, p)

    def test_second_task_waits_until_the_packages_stand(self):
        b = ho.blockers(self.state, task("02"), "есть", self.spec, "npm test",
                        корень=self.root)
        self.assertTrue(any("ещё не стоят" in x for x in b), b)
        for п in ("vite", "react"):
            d = self.root / "node_modules" / п
            d.mkdir(parents=True)
            (d / "package.json").write_text("{}", "utf-8")
        self.assertEqual(ho.blockers(self.state, task("02"), "есть", self.spec,
                                     "npm test", корень=self.root), [])

    def test_task_without_goal_is_refused(self):
        b = ho.blockers(self.state, task("01", goal=""), "", self.spec, "npm test",
                        корень=self.root)
        self.assertTrue(any("что заработает" in x for x in b), b)


class SingleTaskPlanTest(Проект):
    def setUp(self):
        super().setUp()
        согласие_на_план(self)

    def test_landing_of_one_task_passes_crew_and_handoff(self):
        st = self.root / ".superstack" / "state.json"
        st.write_text(json.dumps({"schema": "superstack.progress.v1",
                                  "waves": {"1": [task("01")]}}, ensure_ascii=False), "utf-8")
        r = run(TOOLS / "crew.py", "check", st, "--declared", "T0")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        (self.root / "iface.md").write_text("", "utf-8")
        r = run(TOOLS / "handoff.py", st, "01", "--interfaces", self.root / "iface.md",
                "--test-cmd", "true", cwd=self.root)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_phase_3_checks_the_runtime_before_the_first_wave(self):
        t = (PKG / "skills" / "go" / "phases" / "3-план.md").read_text("utf-8")
        self.assertIn('env_check.py" runtime .', t)
        self.assertIn("лендинг — одна задача", t)


if __name__ == "__main__":
    unittest.main()
