#!/usr/bin/env python3
"""Волна 6, шаг 2: карта «поломка → тесты».

Полный прогон записывает, какой тест поймал поломку; дальше она гоняет только
его. Перед этим те же тесты без поломки обязаны пройти. Выжила на части —
решает весь набор. Сменился якорь или пропал тест — запись устарела, весь
набор. `--no-map` — весь набор без карты. Минуты пишутся в вердикт.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_gauntlet import FakePlugin, gt  # noqa: E402

ЖИВОЙ = "МЕХАНИЗМ = 'живой'"
ЛОВЕЦ = "tests/test_src.py::test_mechanism_is_alive"
ПУСТОЙ = "tests/test_other.py::test_something_else"


class Карта(FakePlugin):
    def setUp(self):
        super().setUp()
        self.write("src.py", ЖИВОЙ + "  # опорный комментарий\n")
        self.write("tests/test_src.py",
                   "from pathlib import Path\n\n\n"
                   "def test_mechanism_is_alive():\n"
                   "    text = (Path(__file__).resolve().parent.parent / 'src.py').read_text()\n"
                   "    assert \"МЕХАНИЗМ = 'живой'\" in text\n")
        self.write("tests/test_other.py", "def test_something_else():\n    assert True\n")
        self.m = {"id": "real.mechanism", "file": "src.py", "find": ЖИВОЙ,
                  "replace": "МЕХАНИЗМ = 'мёртвый'", "why": "удалён механизм"}
        self.write("tests/mutations.json", json.dumps({"mutations": [self.m]}, ensure_ascii=False))

    def карта(self) -> dict:
        return gt.карта_поломок(self.plug)

    def положить(self, тесты: list, якорь: "str | None" = None):
        self.write(str(gt.КАРТА_ПОЛОМОК), json.dumps({"mutations": {self.m["id"]: {
            "tests": тесты, "anchor": якорь or gt.якорь_поломки(self.m)}}}))

    def test_полный_прогон_пишет_карту_второй_идёт_по_ней(self):
        r = gt.gate_mutations()
        self.assertEqual(r["status"], "pass", r)
        self.assertEqual(r["map_runs"]["full"], 1)
        self.assertEqual(self.карта()["real.mechanism"]["tests"], [ЛОВЕЦ])
        self.assertIn("minutes", r)
        r = gt.gate_mutations()
        self.assertEqual(r["status"], "pass", r)
        self.assertEqual((r["map_runs"]["by_map"], r["map_runs"]["full"]), (1, 0))

    def test_выжила_на_части_решает_весь_набор(self):
        self.положить([ПУСТОЙ])
        r = gt.gate_mutations()
        self.assertEqual(r["status"], "pass", r)
        self.assertEqual(r["map_runs"]["fallback_full"], 1)
        self.assertEqual(self.карта()["real.mechanism"]["tests"], [ЛОВЕЦ],
                         "карта не исправлена ответом всего набора")

    def test_выжила_и_на_всём_наборе_выжила(self):
        self.write("tests/test_src.py", "def test_mechanism_is_alive():\n    assert True\n")
        self.положить([ЛОВЕЦ])
        r = gt.gate_mutations()
        self.assertEqual(r["status"], "fail", r)
        self.assertEqual([s["id"] for s in r["survived"]], ["real.mechanism"])

    def test_сменился_якорь_весь_набор(self):
        self.положить([ЛОВЕЦ], якорь="другая-поломка")
        r = gt.gate_mutations()
        self.assertEqual((r["map_runs"]["by_map"], r["map_runs"]["full"]), (0, 1))

    def test_пропал_тест_весь_набор(self):
        self.положить(["tests/test_src.py::test_которого_нет"])
        r = gt.gate_mutations()
        self.assertEqual((r["map_runs"]["by_map"], r["map_runs"]["full"]), (0, 1))
        # Запись отсеяна ещё до прогона карты: пропавший тест — не «красный».
        self.assertEqual(r["map_runs"]["stale"], 0)

    def test_тест_карты_красный_без_поломки_запись_снята(self):
        self.write("tests/test_flaky.py", "def test_red():\n    assert False\n")
        self.положить(["tests/test_flaky.py::test_red"])
        with mock.patch.object(gt, "_baseline", return_value=None), \
                mock.patch.object(gt, "_внутри_набора", return_value=False):
            r = gt.gate_mutations()
        self.assertEqual(r["map_runs"]["stale"], 1, r)
        self.assertEqual(r["map_runs"]["by_map"], 0)

    def test_без_карты_весь_набор(self):
        self.положить([ЛОВЕЦ])
        with mock.patch.object(gt, "ПО_КАРТЕ", False):
            r = gt.gate_mutations()
        self.assertEqual((r["map_runs"]["by_map"], r["map_runs"]["full"]), (0, 1))

    def test_карта_не_меняет_отпечаток_дерева(self):
        """Иначе каждый прогон менял бы отпечаток своего же дерева, и вердикт
        планки никогда не принимался бы как снятый с этого дерева."""
        до = gt.tree_fingerprint(self.plug)
        self.положить([ЛОВЕЦ])
        self.assertEqual(gt.tree_fingerprint(self.plug), до)
        self.write("data/other.json", "{}")
        self.assertNotEqual(gt.tree_fingerprint(self.plug), до)

    def test_запись_исчезнувшей_поломки_удаляется(self):
        self.write(str(gt.КАРТА_ПОЛОМОК), json.dumps({"mutations": {
            "gone.away": {"tests": [ЛОВЕЦ], "anchor": "x"}}}))
        gt.gate_mutations()
        self.assertNotIn("gone.away", self.карта())


if __name__ == "__main__":
    unittest.main()
