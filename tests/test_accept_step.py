#!/usr/bin/env python3
"""Волна 6, шаг 4: приёмка шага одной строкой — набор, поломки шага по карте,
быстрая планка. Те же подставные команды, что у приёмки волны."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import REPO  # noqa: E402
from test_accept_wave import fake  # noqa: E402

TOOL = REPO / "tools" / "accept_step.py"
WAVES = {"W6.S4": {"mutations": ["a.one", "a.two"], "tests": ["tests/test_accept_step.py"]},
         "W6.S9": {"mutations": [], "tests": []}}


class AcceptStepTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="accept-step-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, True))
        waves = self.tmp / "waves.json"
        waves.write_text(json.dumps(WAVES), "utf-8")
        self.env = {**os.environ,
                    "SUPERSTACK_ACCEPT_WAVES": str(waves),
                    "SUPERSTACK_ACCEPT_DIR": str(self.tmp / "g"),
                    "SUPERSTACK_ACCEPT_LOCK": str(self.tmp / "lock"),
                    "SUPERSTACK" "_ACCEPT_CM" "D_PYTEST": fake("exit", 0),
                    "SUPERSTACK_" "ACCEPT_CMD_" "MUTATIONS": fake("gate", "мутации", "partial", 0, 2),
                    "SUPERSTAC" "K_ACCEPT_" "CMD_QUICK": fake("gate", "набор", "pass", 0, 0)}

    def run_tool(self, *args, **over):
        return subprocess.run([sys.executable, str(TOOL), *args], env={**self.env, **over},
                              capture_output=True, text=True, timeout=120)

    def assertLine(self, r, code, start):
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        self.assertEqual(len(r.stdout.strip().splitlines()), 1, r.stdout)
        self.assertTrue(r.stdout.startswith(start), r.stdout)

    def test_всё_зелёное_шаг_принят(self):
        self.assertLine(self.run_tool("W6.S4"), 0, "Шаг W6.S4 принят")

    def test_красный_набор_не_принят(self):
        r = self.run_tool("W6.S4", SUPERSTACK_ACCEPT_CMD_PYTEST=fake("exit", 1))
        self.assertLine(r, 1, "Шаг W6.S4 не принят: тесты красные")

    def test_выжившая_поломка_не_принят(self):
        r = self.run_tool("W6.S4", SUPERSTACK_ACCEPT_CMD_MUTATIONS=fake(
            "gate", "мутации", "partial", 1, 2))
        self.assertLine(r, 1, "Шаг W6.S4 не принят: поломка выжила")

    def test_красная_быстрая_планка_не_принят(self):
        r = self.run_tool("W6.S4", SUPERSTACK_ACCEPT_CMD_QUICK=fake("gate", "набор", "fail", 0, 0))
        self.assertLine(r, 1, "Шаг W6.S4 не принят: быстрая планка")

    def test_нет_шага_не_измерен(self):
        self.assertLine(self.run_tool("W6.S7"), 2, "Шаг W6.S7 не измерен")

    def test_шаг_без_поломок_не_принят(self):
        self.assertLine(self.run_tool("W6.S9"), 1, "Шаг W6.S9 не принят: у шага W6.S9 нет ни одной поломки")

    def test_json_и_ошибка_вызова(self):
        r = self.run_tool("W6.S4", "--json")
        self.assertEqual(json.loads(r.stdout)["line"], "Шаг W6.S4 принят")
        self.assertEqual(self.run_tool("волна").returncode, 3)
        self.assertEqual(self.run_tool("W6.S4", "--full").returncode, 3)


if __name__ == "__main__":
    unittest.main()
