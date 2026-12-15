#!/usr/bin/env python3
"""Волна 7, шаг 4: планка «вес» считает путь лендинга целиком; потолок —
храповик; истории ушли из фаз в журнал решений."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_gauntlet import FakePlugin, gt  # noqa: E402
from paths import REPO  # noqa: E402


class Путь(FakePlugin):
    def собрать(self, байт_фазы: int):
        go = "plugins/su" "perstack/s" "kills/go/"
        self.write(go + "SKILL.md", "скилл\n")
        for p in gt.ПУТЬ_ЛЕНДИНГА[1:]:
            self.write(go + p, "ф" * байт_фазы)

    def test_под_потолком_зелено(self):
        self.собрать(10)
        v = gt.gate_weight()
        self.assertEqual(v["status"], "pass", v)
        self.assertEqual(v["landing_path"], len("скилл\n".encode()) + 10 * 2 * 10)

    def test_над_потолком_красно(self):
        self.собрать(gt.ПУТЬ_ПОТОЛОК // 15)
        v = gt.gate_weight()
        self.assertEqual(v["status"], "fail", v)
        self.assertIn("путь лендинга", v["detail"])

    def test_названный_файл_пропал(self):
        self.собрать(10)
        (self.plug / "plugins/superstack/skills/go/phases/direction.md").unlink()
        v = gt.gate_weight()
        self.assertEqual(v["status"], "fail")
        self.assertIn("файла нет", v["detail"])


class Настоящий(unittest.TestCase):
    def test_путь_настоящего_скилла_под_потолком(self):
        with mock.patch.object(gt, "PLUG", REPO):
            v = gt.gate_weight()
        self.assertEqual(v["status"], "pass", v.get("detail"))
        self.assertLessEqual(v["landing_path"], gt.ПУТЬ_ПОТОЛОК)

    def test_истории_живут_в_журнале_решений(self):
        фаза = (REPO / "plugins/superstack/skills/go/phases/0-завести.md").read_text("utf-8")
        self.assertNotIn("17.08 помощник уже писал страницу", фаза)
        журнал = REPO / "DECISIONS.md"
        if not журнал.is_file():
            # Журнал решений приватный и в публичное дерево не переносится
            # (sync_public.CARRY): там проверять, что история в нём, не на чем.
            self.skipTest("DECISIONS.md не в поставке: журнал решений приватный")
        self.assertIn("### История из фаз: фаза 0: этап «Пишем код» ставится сам",
                      журнал.read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
