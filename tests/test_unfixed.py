#!/usr/bin/env python3
"""«Не починилось по ходу работы»: запись, закрытие и раздел отчёта (W2.S5).

Когда проверка на закрытии хода отпускает красное — на потолке попыток или
потому что дерево не менялось, — поломка не имеет права исчезнуть вместе с
ходом. Она ложится в состояние прогона (`unfixed`), показывается в отчёте
отдельным разделом и закрывается, когда проверка позже зелёная: и зелёным
прогоном на закрытии хода, и сдачей прогона после её зелёной проверки.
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402

TOOL = PKG / "tools" / "state_fields.py"


def _модуль(имя: str, файл: str):
    spec = importlib.util.spec_from_file_location(имя, PKG / "tools" / файл)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


pr = _модуль("ss_unfixed_progress", "progress.py")
rp = _модуль("ss_unfixed_report", "report.py")


class Запись(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run = Path(tmp.name) / ".superstack"
        self.run.mkdir()
        self.state = self.run / "state.json"
        pr.save(self.state, json.loads(json.dumps(pr.EMPTY)))

    def вызвать(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(TOOL), *args],
                              capture_output=True, text=True, timeout=60,
                              env={**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1"})

    def записи(self) -> list:
        return json.loads(self.state.read_text("utf-8"))["unfixed"]

    def test_пустое_состояние_знает_поле(self):
        self.assertEqual(pr.EMPTY["unfixed"], [])

    def test_запись_ложится_со_словами_попытками_и_временем(self):
        r = self.вызвать("unfixed", str(self.state), "не проходят тесты", "3")
        self.assertEqual(r.returncode, 0, r.stderr)
        [z] = self.записи()
        self.assertEqual(z["what"], "не проходят тесты")
        self.assertEqual(z["attempts"], 3)
        self.assertTrue(z["at"])
        self.assertIsNone(z["resolved"])

    def test_та_же_поломка_не_дублируется(self):
        self.вызвать("unfixed", str(self.state), "не проходят тесты", "3")
        self.вызвать("unfixed", str(self.state), "не проходят тесты", "4")
        self.вызвать("unfixed", str(self.state), "не собирается", "1")
        записи = self.записи()
        self.assertEqual([z["what"] for z in записи],
                         ["не проходят тесты", "не собирается"])
        self.assertEqual(записи[0]["attempts"], 4)

    def test_закрытие_ставит_время_у_открытых(self):
        self.вызвать("unfixed", str(self.state), "не проходят тесты", "3")
        r = self.вызвать("resolve", str(self.state))
        self.assertEqual(r.returncode, 0, r.stderr)
        [z] = self.записи()
        self.assertTrue(z["resolved"])
        # После закрытия та же поломка — новая запись, а не воскрешение старой.
        self.вызвать("unfixed", str(self.state), "не проходят тесты", "1")
        self.assertEqual(len(self.записи()), 2)

    def test_кривой_вызов_код_3(self):
        self.assertEqual(self.вызвать("unfixed", str(self.state), "слова").returncode, 3)
        self.assertEqual(self.вызвать("unfixed", str(self.state), "слова",
                                      "три").returncode, 3)

    def test_отчёт_показывает_только_незакрытое(self):
        self.вызвать("unfixed", str(self.state), "не проходят тесты", "3")
        self.вызвать("resolve", str(self.state))
        self.вызвать("unfixed", str(self.state), "не собирается страница", "2")
        текст = rp.human(rp.gather(self.run))
        self.assertIn("НЕ ПОЧИНИЛОСЬ ПО ХОДУ РАБОТЫ", текст)
        self.assertIn("не собирается страница", текст)
        self.assertNotIn("не проходят тесты", текст)

    def test_без_записей_раздела_нет(self):
        текст = rp.human(rp.gather(self.run))
        self.assertNotIn("НЕ ПОЧИНИЛОСЬ ПО ХОДУ РАБОТЫ", текст)


class СдачаЗакрываетЗапись(unittest.TestCase):

    def test_зелёная_проверка_сдачи_закрывает_незакрытое(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import test_close_run as tcr
        п = tcr.Проект(self, код_проверки=0)
        data = pr.load(п.state)
        data["unfixed"] = [{"what": "не проходят тесты", "attempts": 3,
                            "at": "2000-01-01T00:00:00+00:00", "resolved": None}]
        pr.save(п.state, data, now="2000-01-01T00:00:00+00:00")
        п.сдать()
        [z] = pr.load(п.state)["unfixed"]
        self.assertTrue(z["resolved"], "зелёная сдача оставила запись открытой")
        итог = tcr.dp.итог_в_силе(п.run)
        self.assertIsNotNone(итог, "закрытие записи сделало итог устаревшим")

    def test_красная_проверка_сдачи_запись_не_трогает(self):
        import test_close_run as tcr
        п = tcr.Проект(self, код_проверки=1)
        data = pr.load(п.state)
        data["unfixed"] = [{"what": "не проходят тесты", "attempts": 3,
                            "at": "2000-01-01T00:00:00+00:00", "resolved": None}]
        pr.save(п.state, data, now="2000-01-01T00:00:00+00:00")
        п.сдать()
        [z] = pr.load(п.state)["unfixed"]
        self.assertIsNone(z["resolved"])


if __name__ == "__main__":
    unittest.main()
