#!/usr/bin/env python3
"""Волна 8, шаг 1: сверка второго хоста по документации.

Файл возможностей Codex: у каждой строки источник и дата; «проверено» только
со ссылкой на документацию хоста; восемь обязательных строк плана на месте."""
from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402

ФАЙЛ = PKG / "data" / "hosts" / "codex.json"
СТАТУСЫ = {"проверено", "не проверено", "расходится"}
ОБЯЗАТЕЛЬНЫЕ = {"hook-events", "hook-input", "plugin-root-variable", "subagent-declaration",
                "subagent-model", "session-journals", "plugin-manifest", "hook-trust"}
#: Документация хоста или его собственный открытый код: формы вопросов в
#: документации не описаны (30.12.2026), а код — первоисточник, не пересказ.
ДОКУМЕНТАЦИЯ = re.compile(r"^https://(learn\.chatgpt\.com/|developers\.openai\.com/|"
                          r"github\.com/openai/codex(?![\w-]))")


class Возможности(unittest.TestCase):
    def setUp(self):
        self.d = json.loads(ФАЙЛ.read_text("utf-8"))

    def test_строки_с_источником_датой_и_статусом(self):
        ids = [c["id"] for c in self.d["capabilities"]]
        self.assertEqual(len(ids), len(set(ids)), "id повторяется")
        for c in self.d["capabilities"]:
            with self.subTest(c["id"]):
                self.assertIn(c["status"], СТАТУСЫ)
                self.assertTrue(c["value"].strip() and c["source"].strip())
                self.assertRegex(c["date"], r"^\d{4}-\d{2}-\d{2}$")

    def test_проверено_только_по_документации_хоста(self):
        for c in self.d["capabilities"]:
            if c["status"] == "проверено":
                with self.subTest(c["id"]):
                    for s in c["source"].split("; "):
                        self.assertRegex(s, ДОКУМЕНТАЦИЯ)

    def test_обязательные_строки_плана(self):
        self.assertTrue(ОБЯЗАТЕЛЬНЫЕ <= {c["id"] for c in self.d["capabilities"]})
        self.assertEqual(set(self.d["surfaces"]), {"терминал (CLI)", "настольное приложение"})


if __name__ == "__main__":
    unittest.main()
