#!/usr/bin/env python3
"""Волна 7, шаг 2: цены моделей с датой, деньги в замере только по таблице,
модели ролей одной таблицей из подписей помощников и в отчёте."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402

sys.path.insert(0, str(PKG / "tools"))
import measure_run as mr  # noqa: E402
import prices  # noqa: E402
import report  # noqa: E402
from test_measure_helpers import запись  # noqa: E402


class Цены(unittest.TestCase):
    def test_таблица_датирована_и_с_оговоркой(self):
        т = prices.загрузить()
        self.assertRegex(т["date"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertIn("проверить перед использованием", т["check"])
        self.assertTrue(т["source"].startswith("https://platform.claude.com/"))

    def test_таблица_без_даты_не_действует(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "p.json"
            f.write_text(json.dumps({"models": {"opus-5-5": {"out": 1}}}), "utf-8")
            self.assertEqual(prices.загрузить(f), {})

    def test_сбор_отчёта_берёт_роли(self):
        with tempfile.TemporaryDirectory() as t:
            run = Path(t) / ".superstack"
            run.mkdir()
            self.assertEqual(report.gather(run)["роли"], prices.роли())

    def test_самое_длинное_имя_модели(self):
        т = prices.загрузить()
        self.assertEqual(prices.ключ("claude-opus-5-5", т), "opus-5-5")
        self.assertEqual(prices.ключ("claude-opus-5", т), "opus-5")
        self.assertIsNone(prices.ключ("какая-то-модель", т))

    def test_цена_и_её_отсутствие(self):
        т = prices.загрузить()
        self.assertEqual(prices.цена({"out": 1_000_000}, "claude-opus-5-5", т),
                         т["models"]["opus-5-5"]["out"])
        self.assertIsNone(prices.цена({"out": 10}, None, т))
        self.assertIsNone(prices.цена({"out": 10}, "claude-opus-5-5", {}))

    def test_роли_из_подписей(self):
        роли = {r["role"]: r["model"] for r in prices.роли()}
        for f in (PKG / "agents").glob("*.md"):
            шапка = f.read_text("utf-8").split("---")[1]
            имя = [l.split(":", 1)[1].strip() for l in шапка.splitlines() if l.startswith("name:")][0]
            модель = [l.split(":", 1)[1].strip() for l in шапка.splitlines() if l.startswith("model:")]
            self.assertEqual(роли[имя], модель[0] if модель else "как у ведущего")

    def test_отчёт_называет_модели_ролей(self):
        d = {"проверено": [], "со_слов": [], "не_закрыто": [], "требования": [], "долг": {},
             "приёмка": {}, "находки": [], "роли": prices.роли()}
        текст = report.human(d)
        self.assertIn("Кто на какой модели работал: ", текст)
        self.assertIn("builder — sonnet", текст)


class ЗамерВДеньгах(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.проект = Path(self.tmp.name) / "p"
        self.проект.mkdir()
        патч = mock.patch.dict(os.environ, {"HOME": str(Path(self.tmp.name) / "h")})
        патч.start()
        self.addCleanup(патч.stop)
        self.d = mr.logs_dir(self.проект)
        self.d.mkdir(parents=True)
        self.t = datetime.now(timezone.utc)

    def test_деньги_когда_все_модели_известны(self):
        (self.d / "s.jsonl").write_text(запись("a", 1_000_000, self.t, "claude-sonnet-5-5"), "utf-8")
        v = mr.measure(self.проект)
        self.assertEqual(v["total"]["cost_usd"], prices.загрузить()["models"]["sonnet-5-5"]["out"])
        self.assertIn("В деньгах по ценам на", mr.human(v))

    def test_без_цены_у_одного_итога_в_деньгах_нет(self):
        (self.d / "s.jsonl").write_text(запись("a", 100, self.t, "claude-sonnet-5-5")
                                        + запись("b", 100, self.t), "utf-8")
        (self.d / "s2.jsonl").write_text(запись("c", 100, self.t), "utf-8")
        v = mr.measure(self.проект)
        self.assertIsNone(v["total"]["cost_usd"])
        self.assertEqual(v["prices"]["unpriced"], ["s2.jsonl"])
        self.assertIn("В деньгах не посчитано", mr.human(v))


if __name__ == "__main__":
    unittest.main()
