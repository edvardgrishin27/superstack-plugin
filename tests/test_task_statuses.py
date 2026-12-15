#!/usr/bin/env python3
"""Пять статусов возврата, ремонт кодом и долг заглушек.

Тот же настоящий git-проект, что у сдачи задачи. Ожидания — запись задачи,
файл промпта, долг в состоянии и строки отчёта.
"""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402
from test_task_return import ВОЗВРАТ, Проект  # noqa: E402

PY = sys.executable
ПЕРЕДАЧА = """STATUS: HANDOFF
FILES: src/form.py
TESTS: pytest → 1 passed
HANDOFF: форма есть, осталась отправка
REQUIREMENTS: R01 done
"""


class Статусы(Проект):
    def setUp(self):
        super().setUp()
        self.begin()
        (self.root / ".superstack" / "spec.md").write_text(
            "## Форма\n\nтекст\n\n## Зависимости\nРантайм: python\n- requests\n", "utf-8")
        self.tool("progress", "task", self.state, "T1", "форма", "--status", "running",
                  "--goal", "форма работает",
                  "--acceptance", "форма отправляется", "--spec-sections", "Форма")

    def вернуть(self, текст):
        self.ret.write_text(текст, "utf-8")
        return self.сдать()


class HandoffTest(Статусы):
    def test_handoff_is_not_delivered_counter_grows_prompt_is_built(self):
        (self.root / "src" / "form.py").write_text("форма = 1\n", "utf-8")
        r = self.вернуть(ПЕРЕДАЧА)
        self.assertNotEqual(r.returncode, 0)
        t = self.задача()
        self.assertEqual(t["status"], "running")
        self.assertEqual(t["handoffs"], 1)
        промпт = (self.root / ".superstack" / "prompt-T1.txt").read_text("utf-8")
        self.assertIn("## Продолжение", промпт)
        self.assertIn("осталась отправка", промпт)
        self.assertIn("# Таск T1", промпт)

    def test_third_handoff_goes_to_the_human(self):
        (self.root / "src" / "form.py").write_text("форма = 1\n", "utf-8")
        self.вернуть(ПЕРЕДАЧА)
        self.вернуть(ПЕРЕДАЧА)
        r = self.вернуть(ПЕРЕДАЧА)
        self.assertEqual(r.returncode, 1)
        self.assertIn("notify.py", r.stderr)
        self.assertEqual(self.задача()["handoffs"], 2)

    def test_counter_survives_a_status_rewrite(self):
        (self.root / "src" / "form.py").write_text("форма = 1\n", "utf-8")
        self.вернуть(ПЕРЕДАЧА)
        self.tool("progress", "task", self.state, "T1", "форма", "--status", "running")
        self.assertEqual(self.задача()["handoffs"], 1)


class OtherStatusesTest(Статусы):
    def test_needs_context_goes_back_to_the_plan(self):
        r = self.вернуть("STATUS: NEEDS_CONTEXT\nBLOCKERS: не сказано, куда слать заявки\n")
        self.assertEqual(r.returncode, 1)
        t = self.задача()
        self.assertEqual(t["status"], "waiting")
        self.assertEqual(t["blockers"], ["не сказано, куда слать заявки"])

    def test_blocked_on_a_listed_package_builds_a_follow_up(self):
        r = self.вернуть("STATUS: BLOCKED\nBLOCKERS: нужен пакет requests\n")
        self.assertEqual(r.returncode, 1)
        промпт = (self.root / ".superstack" / "prompt-T1.txt").read_text("utf-8")
        self.assertIn("поставь пакет из раздела «Зависимости» спеки: requests", промпт)
        self.assertIn("STATUS:", промпт)

    def test_blocked_on_an_unlisted_package_asks_about_the_spec(self):
        r = self.вернуть("STATUS: BLOCKED\nBLOCKERS: нужен пакет pandas\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("нет в спеке", r.stderr)
        self.assertFalse((self.root / ".superstack" / "prompt-T1.txt").exists())

    def test_blocked_for_another_reason_points_to_the_repair_ladder(self):
        r = self.вернуть("STATUS: BLOCKED\nBLOCKERS: нет ключа доступа к почте\n")
        self.assertIn("--kind отказ", r.stderr)

    def test_concerns_are_kept_and_reported(self):
        (self.root / "src" / "form.py").write_text("форма = 1\n", "utf-8")
        r = self.вернуть(ВОЗВРАТ.format(st="DONE_WITH_CONCERNS")
                         + "CONCERNS: письмо уходит без вложения\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.задача()["concerns"], "письмо уходит без вложения")
        sys.path.insert(0, str(PKG / "tools"))
        import report
        текст = report.human(report.gather(self.root / ".superstack"))
        self.assertIn("письмо уходит без вложения", текст)


class StubDebtTest(Статусы):
    def test_placeholder_in_a_bot_file_lands_in_debt_and_report(self):
        (self.root / "src" / "bot.py").write_text('ЦЕНА = "[ВПИШИ: цена подписки]"\n', "utf-8")
        r = self.вернуть(ВОЗВРАТ.format(st="DONE").replace("src/form.py", "src/bot.py"))
        self.assertEqual(r.returncode, 0, r.stderr)
        долг = json.loads(self.state.read_text("utf-8"))["debt"]["stub"]
        self.assertEqual(долг, ["src/bot.py:1: [ВПИШИ: цена подписки]\""])
        sys.path.insert(0, str(PKG / "tools"))
        import report
        self.assertIn("цена подписки", report.human(report.gather(self.root / ".superstack")))

    def test_clean_files_mark_the_stub_debt_as_looked_at(self):
        (self.root / "src" / "form.py").write_text("форма = 1\n", "utf-8")
        self.вернуть(ВОЗВРАТ.format(st="DONE"))
        d = json.loads(self.state.read_text("utf-8"))
        self.assertTrue(d["debt_reviewed"]["stub"])
        self.assertEqual(d["debt"]["stub"], [])

    def test_report_names_debt_nobody_looked_at(self):
        sys.path.insert(0, str(PKG / "tools"))
        import report
        текст = report.human(report.gather(self.root / ".superstack"))
        self.assertIn("никто не", текст.lower())

    def test_placeholder_claimed_for_a_done_requirement_is_1(self):
        m = self.root / ".superstack" / "manifest.json"
        (self.root / ".superstack" / "brief.md").write_text("форма заявок\n", "utf-8")
        self.tool("manifest", "init", m, self.root / ".superstack" / "brief.md")
        self.tool("manifest", "add", m, "R01", "--quote", "форма заявок")
        self.tool("manifest", "set", m, "R01", "done", "--where", "src/form.py")
        (self.root / "src" / "form.py").write_text("форма = 1\n", "utf-8")
        r = self.вернуть(ВОЗВРАТ.format(st="DONE").replace("R01 done", "R01 placeholder — нет цены"))
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("одно из двух неправда", r.stderr)


class RepairPromptTest(unittest.TestCase):
    def test_repair_kinds_and_reason_required(self):
        sys.path.insert(0, str(PKG / "tools"))
        import handoff_repair
        t = {"id": "01", "name": "форма", "zone": ["src/"]}
        д = handoff_repair.собрать("дозапрос", "кнопка не видна", "ПОЛНЫЙ", t, "pytest", "STATUS:")
        self.assertIn("кнопка не видна", д)
        self.assertIn("Верни контракт заново", д)
        self.assertNotIn("ПОЛНЫЙ", д)
        self.assertIn("ПОЛНЫЙ", handoff_repair.собрать("повтор", "x", "ПОЛНЫЙ", t, "p", "S"))
        self.assertIn("Прошлый путь не сработал",
                      handoff_repair.собрать("смена подхода", "x", "ПОЛНЫЙ", t, "p", "S"))
        with self.assertRaises(ValueError):
            handoff_repair.собрать("повтор", " ", "ПОЛНЫЙ", t, "p", "S")

    def test_phase_4_has_no_steps_without_an_executor(self):
        t = (PKG / "skills" / "go" / "phases" / "4-работа.md").read_text("utf-8")
        self.assertNotIn("commit_plan.py", t)
        self.assertNotIn("review.py\" find", t)
        self.assertIn("review.py\" repair", t)

    def test_second_opinion_promises_no_check_before_done(self):
        t = (PKG / "agents" / "second-opinion.md").read_text("utf-8")
        self.assertNotIn("ОБЯЗАТЕЛЬНО один раз", t)
        self.assertNotIn("перед словом «готово»", t)


if __name__ == "__main__":
    unittest.main()
