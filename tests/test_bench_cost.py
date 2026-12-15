#!/usr/bin/env python3
"""Волна 7, шаг 3: шестой показатель замера — цена прогона по числу хоста,
цена рабочего прогона и цена принятого требования."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_bench import КРАСНЫЙ, bench, прогон  # noqa: E402


def с_ценой(p: Path, *цены) -> None:
    строки = [json.dumps({"type": "result", "result": "Готово.", "session_id": "s",
                          **({"total_cost_usd": c} if c is not None else {})}) for c in цены]
    (p / "log.jsonl").write_text("\n".join(строки) + "\n", "utf-8")
    meta = json.loads((p / "meta.json").read_text("utf-8"))
    meta["hashes"] = {"tree": bench.хеш_дерева(p / "project"),
                      "log": bench.хеш_файла(p / "log.jsonl")}
    (p / "meta.json").write_text(json.dumps(meta), "utf-8")


class Цена(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runs = Path(self.tmp.name)

    def test_цена_по_числу_хоста_и_рабочий_прогон(self):
        p = прогон(self.runs, "bot-superstack-1", "superstack",
                   файлы={".superstack/manifest.json": json.dumps({"requirements": [
                       {"id": "R01", "status": "done"}, {"id": "R02", "status": "done"},
                       {"id": "R03", "status": "open"}]})})
        с_ценой(p, 1.25, 0.75, None)
        m = bench.показатели(p)
        self.assertEqual(m["cost"]["value"], 2.0)
        self.assertEqual(m["cost"]["working_run"], 2.0)
        self.assertEqual(m["cost"]["per_requirement"], 1.0)

    def test_красный_прогон_не_рабочий(self):
        p = прогон(self.runs, "bot-bare-1", "bare", тест=КРАСНЫЙ)
        с_ценой(p, 0.5)
        m = bench.показатели(p)
        self.assertEqual(m["cost"]["value"], 0.5)
        self.assertEqual(m["cost"]["working_run"], bench.НЕ_ПРИМЕНИМО)
        self.assertEqual(m["cost"]["per_requirement"], bench.НЕ_ПРИМЕНИМО)

    def test_без_числа_нет_данных(self):
        p = прогон(self.runs, "bot-bare-1", "bare")
        m = bench.показатели(p)
        self.assertEqual(m["cost"]["value"], bench.НЕТ_ДАННЫХ)
        self.assertIn("цена прогона, $ |", bench.публично({"table": bench.таблица([
            {"system": "bare", "metrics": m}])}))


if __name__ == "__main__":
    unittest.main()
