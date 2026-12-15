#!/usr/bin/env python3
"""Волна 7, шаг 7: бюджет прогона и цена человеку. Цена до «да» — по прошлым
замерам яруса или честное «первая стройка такого размера»; потолок в
состоянии; на потолке — вопрос человеку одной фразой."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402
from test_measure_helpers import запись  # noqa: E402

sys.path.insert(0, str(PKG / "tools"))
import budget  # noqa: E402
import measure_run as mr  # noqa: E402

TOOL = PKG / "tools" / "budget.py"
PHASES = PKG / "skills" / "go" / "phases"


class Бюджет(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        база = Path(self.tmp.name)
        self.root = база / "проект"
        (self.root / ".superstack").mkdir(parents=True)
        self.st = self.root / ".superstack" / "state.json"
        self.st.write_text(json.dumps({"schema": "superstack.progress.v1",
                                       "waves": {"1": [{"id": "01"}, {"id": "02"}]}}), "utf-8")
        self.env = {"HOME": str(база / "home"), "SUPERSTACK_STATE_DIR": str(база / "state"),
                    "SUPERSTACK_IGNORE_PAUSE": "1"}
        патч = mock.patch.dict(os.environ, self.env)
        патч.start()
        self.addCleanup(патч.stop)

    def прошлые(self, *цены):
        f = Path(self.env["SUPERSTACK_STATE_DIR"]) / "runs.jsonl"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("".join(json.dumps({"tier": budget.ярус(self.root)[0], "cost": c,
                                         "minutes": 90}) + "\n" for c in цены), "utf-8")

    def журнал(self, out: int):
        d = mr.logs_dir(self.root)
        d.mkdir(parents=True, exist_ok=True)
        (d / "s.jsonl").write_text(запись("m", out, datetime.now(timezone.utc)), "utf-8")

    def test_чужой_ярус_не_в_счёт(self):
        f = Path(self.env["SUPERSTACK_STATE_DIR"]) / "runs.jsonl"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"tier": "T3", "cost": 99999, "minutes": 600}) + "\n", "utf-8")
        self.assertEqual(budget.оценка(self.root)["line"], budget.ПЕРВАЯ)

    def test_первая_стройка_без_выдуманной_цены(self):
        v = budget.оценка(self.root)
        self.assertEqual(v["line"], budget.ПЕРВАЯ)
        self.assertNotIn("budget", json.loads(self.st.read_text("utf-8")))

    def test_оценка_по_прошлым_и_потолок(self):
        self.прошлые(100, 300, 200)
        v = budget.оценка(self.root)
        self.assertTrue(v["known"])
        self.assertEqual(json.loads(self.st.read_text("utf-8"))["budget"], 300)
        self.assertIn("около 1 ч 30 мин", v["line"])
        self.assertNotRegex(v["line"], r"\d+ единиц|\$")

    def test_на_потолке_вопрос_человеку(self):
        self.прошлые(100)
        budget.оценка(self.root)
        self.журнал(100)  # 500 единиц при потолке 150
        r = subprocess.run([sys.executable, str(TOOL), "check", str(self.root)],
                           capture_output=True, text=True, env={**os.environ}, timeout=60)
        self.assertEqual((r.returncode, r.stdout.strip()), (1, budget.НА_ПОТОЛКЕ))

    def test_в_пределах_и_без_потолка(self):
        self.assertEqual(budget.проверка(self.root)["status"], "none")
        self.прошлые(10_000)
        budget.оценка(self.root)
        self.журнал(10)
        self.assertEqual(budget.проверка(self.root)["status"], "ok")

    def test_замер_записан_для_следующих(self):
        self.журнал(10)
        v = budget.записать(self.root)
        self.assertTrue(v["written"])
        self.assertEqual(len(budget.прошлые(v["tier"])), 1)


class Проводка(unittest.TestCase):
    def test_фазы_зовут_бюджет(self):
        self.assertIn('budget.py" estimate .', (PHASES / "3-план.md").read_text("utf-8"))
        self.assertIn("budget.py check .", (PHASES / "4-работа.md").read_text("utf-8"))
        self.assertIn("budget.py record .", (PHASES / "8-отчёт.md").read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
