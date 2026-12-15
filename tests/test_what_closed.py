#!/usr/bin/env python3
"""/what после сдачи прогона: ответ по файлу итога, а не по записанному этапу.

Этап «Отчёт» пишется на входе последней фазы и остаётся в состоянии навсегда.
Ответ «Остановились на этапе «Отчёт»… скажи «продолжи»» над законченной стройкой
— неправда в обе стороны: стоять не на чем, продолжать нечего. Слово «готово»
берётся только из действующего итога сдачи.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


what = _load("ss_what_closed", PKG / "tools" / "what.py")
mf = _load("ss_memory" "_file_wha" "t_closed", PKG / "tools" / "memory_file.py")

СТАРОЕ, НОВОЕ = "2030-01-01T00:00:00+00:00", "2031-01-01T00:00:00+00:00"


class Closed(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "home"
        self.root = Path(self.tmp.name) / "project"
        self.run = self.root / ".superstack"
        self.run.mkdir(parents=True)
        self._orig = (what.HOME, what.CLAUDE, what.STATE)
        what.HOME = self.home
        what.CLAUDE = self.home / ".claude"
        what.STATE = what.CLAUDE / "superstack"
        self.addCleanup(self._restore)
        self.state({"phase": {"name": "Отчёт", "owner": "система"},
                    "updated": СТАРОЕ})

    def _restore(self):
        what.HOME, what.CLAUDE, what.STATE = self._orig

    def state(self, data: dict) -> None:
        (self.run / "state.json").write_text(json.dumps(data, ensure_ascii=False),
                                             encoding="utf-8")

    def итог(self, verdict: str, reasons: list = (), at: str = НОВОЕ) -> None:
        (self.run / "result.json").write_text(json.dumps({
            "schema": "superstack.result.v1", "verdict": verdict, "at": at,
            "reasons": list(reasons), "notice": ["", ""]}, ensure_ascii=False),
            encoding="utf-8")

    def запуск(self, команда: str) -> None:
        p = self.root / mf.detect(self.root)["file"]
        mf.write_block(p, mf.apply_section("", "Команды", f"`{команда}`"))


class TestClosedRun(Closed):
    def test_ready_result_says_done_and_names_the_address(self):
        self.запуск("npm run dev -- --port 5173")
        self.итог("ready")
        r = what.evaluate(self.root)
        self.assertEqual(r["reason"], "closed")
        self.assertIn("Готово", r["line"])
        self.assertNotIn("Остановились", r["line"])
        self.assertIn("http://localhost:5173", r["next"])
        self.assertNotIn("продолжи", r["next"])

    def test_ready_without_a_recorded_launch_says_how_it_is_missing(self):
        self.итог("ready")
        r = what.evaluate(self.root)
        self.assertEqual(r["reason"], "closed")
        self.assertIn("команды запуска не записаны", r["next"])

    def test_ready_names_one_thing_that_waits_for_the_human(self):
        self.запуск("npm run dev -- --port 5173")
        self.state({"phase": {"name": "Отчёт"}, "updated": СТАРОЕ,
                    "debt": {"stub": ["оплата заглушена", "почта заглушена"],
                             "assumption": [], "env": []}})
        self.итог("ready")
        r = what.evaluate(self.root)
        self.assertIn("оплата заглушена", r["next"])
        self.assertNotIn("почта заглушена", r["next"])

    def test_not_all_names_the_first_reason(self):
        self.итог("not_all", [{"code": "gate_red", "kind": "not_all",
                               "text": "независимая приёмка: есть расхождение"},
                              {"code": "x", "kind": "not_all", "text": "вторая"}])
        r = what.evaluate(self.root)
        self.assertEqual(r["reason"], "closed-not-all")
        self.assertIn("независимая приёмка: есть расхождение", r["line"])
        self.assertNotIn("вторая", r["line"])
        self.assertNotIn("Остановились", r["line"])
        self.assertNotIn("Готово", r["line"])

    def test_accepted_verdict_names_the_first_reason(self):
        self.итог("accepted", [{"code": "c", "kind": "not_all", "text": "причина"}])
        r = what.evaluate(self.root)
        self.assertEqual(r["reason"], "closed-accepted")
        self.assertIn("причина", r["line"])

    def test_unknown_result_is_not_called_done(self):
        self.итог("unknown", [{"code": "c", "kind": "unknown", "text": "нет планки"}])
        r = what.evaluate(self.root)
        self.assertEqual(r["reason"], "closed-unknown")
        self.assertNotIn("Готово", r["line"])

    def test_a_stale_result_falls_back_to_the_stage_branch(self):
        self.итог("ready", at=СТАРОЕ)
        self.state({"phase": {"name": "Отчёт", "owner": "система"},
                    "updated": НОВОЕ})
        r = what.evaluate(self.root)
        self.assertEqual(r["reason"], "go-phase")

    def test_pause_still_comes_first(self):
        self.итог("ready")
        what.STATE.mkdir(parents=True, exist_ok=True)
        (what.STATE / "PAUSE").write_text("2026-01-01", encoding="utf-8")
        self.assertEqual(what.evaluate(self.root)["reason"], "paused")


if __name__ == "__main__":
    unittest.main()
