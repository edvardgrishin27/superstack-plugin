#!/usr/bin/env python3
"""Волна 6, шаг 5: поломки на каждый push — только те, которых касается
правка, по карте; раз в неделю — весь набор без карты, и запись карты,
которую он опроверг, снимается. Минуты — строкой в итог задания."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import REPO  # noqa: E402
from test_gauntlet import FakePlugin, gt  # noqa: E402

sys.path.insert(0, str(REPO / "tools"))
import ci_minutes  # noqa: E402

ЖИВОЙ = "МЕХАНИЗМ = 'живой'"


def m(id_, file="src.py", find=ЖИВОЙ, replace="МЕХАНИЗМ = 'мёртвый'"):
    return {"id": id_, "file": file, "find": find, "replace": replace, "why": "w"}


class Выбор(unittest.TestCase):
    def test_поломки_правки(self):
        with tempfile.TemporaryDirectory() as t:
            r = Path(t)
            (r / "tests" / "mutations").mkdir(parents=True)
            (r / "tests" / "mutations" / "W9.S1.json").write_text(
                json.dumps({"mutations": [m("reg.new", file="b.py")]}), "utf-8")
            muts = [m("a.file", file="a.py"), m("reg.new", file="b.py"),
                    m("c.mapped", file="c.py"), m("d.unmapped", file="d.py"),
                    m("e.untouched", file="e.py")]
            карта = {"c.mapped": {"tests": ["tests/test_c.py::test_c"]},
                     "reg.new": {"tests": ["tests/test_b.py::test_b"]},
                     "e.untouched": {"tests": ["tests/test_e.py::test_e"]}}
            выбор = gt.по_изменениям(muts, {"a.py", "tests/mutations/W9.S1.json",
                                             "tests/test_c.py"}, карта, r)
            self.assertEqual([x["id"] for x in выбор], ["a.file", "reg.new", "c.mapped", "d.unmapped"])
            self.assertEqual(gt.по_изменениям(muts, {"README.md"}, карта, r), [])


class Правка(FakePlugin):
    def setUp(self):
        super().setUp()
        self.write("src.py", ЖИВОЙ + "  # опорный комментарий\n")
        self.write("other.py", "x = 1\n")
        self.write("tests/test_src.py",
                   "from pathlib import Path\n\n\n"
                   "def test_mechanism_is_alive():\n"
                   "    text = (Path(__file__).resolve().parent.parent / 'src.py').read_text()\n"
                   "    assert \"МЕХАНИЗМ = 'живой'\" in text\n")
        self.write("tests/mutations.json", json.dumps({"mutations": [
            m("real.mechanism"), m("other.decoy", file="other.py", find="x = 1", replace="x = 2")]},
            ensure_ascii=False))
        for a in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t",
                                                    "commit", "-qm", "база"]):
            subprocess.run(["git", "-C", str(self.plug), *a], check=True, capture_output=True)

    def test_гоняется_только_поломка_правки(self):
        self.write("src.py", ЖИВОЙ + "  # правка\n")
        subprocess.run(["git", "-C", str(self.plug), "-c", "user.name=t", "-c", "user.email=t@t",
                        "commit", "-qam", "правка"], check=True, capture_output=True)
        with mock.patch.object(gt, "CHANGED_BASE", "HEAD~1"):
            v = gt.gate_mutations()
        self.assertEqual((v["status"], v["executed"]), ("partial", 1), v)

    def test_правка_мимо_поломок(self):
        self.write("README.md", "о проекте\n")
        subprocess.run(["git", "-C", str(self.plug), "add", "-A"], check=True)
        subprocess.run(["git", "-C", str(self.plug), "-c", "user.name=t", "-c", "user.email=t@t",
                        "commit", "-qm", "текст"], check=True, capture_output=True)
        with mock.patch.object(gt, "CHANGED_BASE", "HEAD~1"):
            v = gt.gate_mutations()
        self.assertEqual((v["status"], v["executed"]), ("partial", 0))
        self.assertIn("не касается", v["detail"])

    def test_неделя_без_карты_снимает_опровергнутую_запись(self):
        self.write(str(gt.КАРТА_ПОЛОМОК), json.dumps({"mutations": {
            "other.decoy": {"tests": ["tests/test_src.py::test_mechanism_is_alive"],
                            "anchor": "x"},
            "real.mechanism": {"tests": ["tests/test_src.py::test_mechanism_is_alive"],
                               "anchor": "y"}}}))
        with mock.patch.object(gt, "ПО_КАРТЕ", False):
            v = gt.gate_mutations()
        self.assertEqual(v["status"], "fail")
        self.assertEqual(v["map_contradicted"], ["other.decoy"])
        self.assertIn("карта звала пойманными", v["detail"])
        self.assertNotIn("other.decoy", gt.карта_поломок(self.plug))


class Минуты(unittest.TestCase):
    def test_строка_из_вывода_с_пометками(self):
        вывод = ("::error::мутация выжила — x\n" + json.dumps(
            {"status": "fail", "minutes": 3.5, "executed": 10, "caught": 9,
             "map_runs": {"by_map": 7, "full": 2, "fallback_full": 1}}, indent=1))
        d = ci_minutes.отчёт(вывод)
        self.assertEqual(ci_minutes.строка(d),
                         "Поломки: выполнено 10, поймано 9, минут 3.5; по карте 7, целиком 2 (+1 после части)")
        d = {"gates": [{"gate": "мутации", "minutes": 1, "executed": 1, "caught": 1}]}
        self.assertTrue(ci_minutes.строка(d).startswith("Поломки: выполнено 1"))
        self.assertIsNone(ci_minutes.строка({"status": "pass"}))


class Сборка(unittest.TestCase):
    def test_задания_ci(self):
        y = (REPO / ".github" / "workflows" / "gates.yml").read_text("utf-8")
        self.assertIn("--changed \"$BASE\"", y)
        self.assertIn("if: (github.event_name == 'push' || github.event_name == 'pull_request')", y)
        # Выкладка в публичное хранилище уже прошла поломки правки локально.
        self.assertIn("!(github.event_name == 'push' && github.repository == "
                      "'edvardgrishin27/superstack-plugin')", y)
        self.assertIn("github.event_name == 'schedule' && '--no-map'", y)
        self.assertIn("name: mutation-map", y)
        self.assertIn("tools/ci_minutes.py", y)


if __name__ == "__main__":
    unittest.main()
