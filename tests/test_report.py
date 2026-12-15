#!/usr/bin/env python3
"""Финальный отчёт — из файлов, а не по памяти.

К последней фазе контекст ведущего самый загрязнённый за прогон: в нём осели
восемь возвратов, три ревью и десяток починок. Отчёт по памяти получается
пересказом впечатлений, и первым из него выпадает то, что человеку нужнее
всего: чего НЕ сделали.

Здесь заперто два правила, оба из живого отчёта:

  · «готово» — только доказанное кодом возврата; «со слов помощника» идёт
    отдельной строкой и другим словом;
  · закрытые находки не смешиваются с открытыми. В первом же собранном отчёте
    из одиннадцати строк «найдено и не закрыто» шесть были уже починены —
    список, где половина неверна, теряет доверие целиком.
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

TOOL = PKG / "tools" / "report.py"
_s = importlib.util.spec_from_file_location("ss_report", TOOL)
rp = importlib.util.module_from_spec(_s)
_s.loader.exec_module(rp)

_r = importlib.util.spec_from_file_location(
    "ss_review_report", PKG / "tools" / "review.py")
rv = importlib.util.module_from_spec(_r)
_r.loader.exec_module(rv)

_m = importlib.util.spec_from_file_location(
    "ss_memory_file_report", PKG / "tools" / "memory_file.py")
mf = importlib.util.module_from_spec(_m)
_m.loader.exec_module(mf)


def run_dir(tmp: str, tasks: list, findings: list = None, reqs: list = None) -> Path:
    d = Path(tmp)
    (d / "state.json").write_text(json.dumps({
        "waves": {"1": tasks}, "debt": {}, "phase": {"name": "Отчёт"}}),
        encoding="utf-8")
    (d / "manifest.json").write_text(json.dumps({
        "requirements": reqs or [], "blind": {}}), encoding="utf-8")
    if findings is not None:
        (d / "review-01.json").write_text(
            json.dumps({"findings": findings}), encoding="utf-8")
    return d


class TestProofIsNotWords(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_claimed_work_is_named_differently(self):
        d = run_dir(self.tmp.name, [
            {"id": "01", "name": "каркас", "status": "proven"},
            {"id": "02", "name": "галерея", "status": "claimed"}])
        text = rp.human(rp.gather(d))
        self.assertIn("проверено машиной", text)
        self.assertIn("СО СЛОВ ПОМОЩНИКА", text)

    def test_nothing_proven_says_so_plainly(self):
        """Пустой раздел «готово» честнее умолчания: иначе отчёт выглядит
        успешным ровно потому, что хвалиться нечем."""
        d = run_dir(self.tmp.name, [{"id": "01", "name": "к", "status": "claimed"}])
        self.assertIn("ничего не доказано", rp.human(rp.gather(d)))


class TestClosedFindingsLeaveTheOpenList(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_a_closed_finding_moves_to_the_fixed_section(self):
        d = run_dir(self.tmp.name, [{"id": "01", "name": "к", "status": "proven"}],
                    findings=[{"axis": "craft", "what": "картинки битые",
                               "must": "картинки рисуются", "blocking": True,
                               "closed": "таск 08: SVG перевыпущен"}])
        text = rp.human(rp.gather(d))
        self.assertIn("НАЙДЕНО И ПОЧИНЕНО", text)
        self.assertNotIn("! картинки битые", text)

    def test_an_open_finding_stays_open(self):
        d = run_dir(self.tmp.name, [{"id": "01", "name": "к", "status": "proven"}],
                    findings=[{"axis": "craft", "what": "мест показывается неверно",
                               "must": "показывается остаток", "blocking": True}])
        self.assertIn("НАЙДЕНО И НЕ ЗАКРЫТО", rp.human(rp.gather(d)))

    def test_closing_requires_saying_what_closed_it(self):
        """Находка, снятая без основания, отличается от забытой только словом."""
        data = {"findings": [{"axis": "craft", "what": "x", "must": "y"}]}
        with self.assertRaises(ValueError):
            rv.close_finding(data, 0, "   ")

    def test_closing_a_missing_finding_is_refused(self):
        with self.assertRaises(ValueError):
            rv.close_finding({"findings": []}, 3, "чем-то")


class TestWhatTheHumanMustDoComesFirst(unittest.TestCase):

    def test_placeholders_are_listed_as_his_work(self):
        with tempfile.TemporaryDirectory() as t:
            d = run_dir(t, [{"id": "01", "name": "к", "status": "proven"}],
                        reqs=[{"id": "R01", "status": "placeholder",
                               "basis": "нужен телефон студии"}])
            self.assertIn("ЧТО ЖДЁТ ТЕБЯ", rp.human(rp.gather(d)))


class TestTheRunEndsWithAWayIn(unittest.TestCase):
    """Отчёт кончался текстом — и человек уходил, ни разу не открыв продукт.

    За весь прогон живьём его поднимали только помощники: ведущий для снимка и
    приёмщик для вердикта. Три ссылки, которые человек получал, вели в рабочую
    страницу, план и холст дизайна — ни одна в то, что построено.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.run = self.root / ".superstack"
        self.run.mkdir()
        run_dir(str(self.run), [{"id": "01", "name": "к", "status": "proven"}])

    def _команды(self, body: str) -> None:
        """Память проекта пишется ТЕМ ЖЕ инструментом, каким её читает отчёт:
        фикстура, собранная руками, доказывала бы разбор, а не стык."""
        p = self.root / mf.detect(self.root)["file"]
        mf.write_block(p, mf.apply_section("", "Команды", body))

    def test_the_recorded_launch_command_is_the_last_section(self):
        """Раздел «Как открыть» последний, но команду он больше не называет.

        Прежде тест требовал команду в тексте: отчёт был «единственным местом,
        где человеку дают команду». Решение владельца №13 (волна 3, W3.S1) это
        отменило: продукт поднимает и открывает `launch.py`, а команда без
        живого запуска стоит в памяти со слов, и так и сказано."""
        self._команды("| Команда | Что делает |\n|---|---|\n"
                      "| `npm run dev` | поднимает сайт |")
        text = rp.human(rp.gather(self.run))
        self.assertIn("КАК ОТКРЫТЬ", text)
        self.assertNotIn("npm run dev", text)
        self.assertIn("не проверена", text)
        self.assertLess(text.index("Частей работы"), text.index("КАК ОТКРЫТЬ"),
                        "раздел обязан быть последним — им человек уходит")

    def test_an_empty_section_never_becomes_a_command(self):
        """Живой прогон, а не фикстура: память заведена, команд в неё ещё не
        писали. Скелет держит в таблице прочерк — и он уехал в отчёт КАК
        команда, со стрелкой «эта строка поднимает построенное», указывающей
        на тире. Подтверждение без содержимого: человек уходит выполнять то,
        чего ему не дали."""
        случаи = {
            "скелет после init": mf.SKELETON.format(project="Живой", about=""),
            "раздел из одних тире": mf.apply_section("", "Команды", "— | –"),
            "раздела нет вовсе": "# Живой\n\nодна строка про проект\n",
        }
        p = self.root / mf.detect(self.root)["file"]
        for имя, блок in случаи.items():
            with self.subTest(случай=имя):
                mf.write_block(p, блок)
                text = rp.human(rp.gather(self.run))
                self.assertIn("не записан", text)
                self.assertNotIn("↑", text, "стрелка указывает на пустое место")

    def test_without_commands_it_says_so_and_hands_the_work_back(self):
        """«Не записаны» честнее выдуманной команды: выполнив не ту строку,
        человек ничего не увидит и решит, что не работает сам продукт."""
        text = rp.human(rp.gather(self.run))
        self.assertIn("КАК ОТКРЫТЬ", text)
        self.assertIn("команды запуска не записаны", text)
        self.assertIn("→ команды запуска не записаны", text)


def итог(d: Path, verdict: str, reasons: list = (), at: str = "2030-01-01T00:00:00+00:00") -> None:
    """Файл итога сдачи — так, как его пишет инструмент сдачи."""
    (d / "result.json").write_text(json.dumps({
        "schema": "superstack.result.v1", "verdict": verdict, "at": at,
        "reasons": list(reasons), "notice": ["", ""]}, ensure_ascii=False),
        encoding="utf-8")


class TestTheReportStartsWithTheVerdict(unittest.TestCase):
    """Первая строка отчёта — вердикт сдачи, а не похвала по своим отметкам."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = run_dir(self.tmp.name, [{"id": "01", "name": "каркас",
                                          "status": "proven"}])

    def first(self) -> str:
        return rp.human(rp.gather(self.d)).splitlines()[0]

    def test_without_a_hand_over_there_is_no_ready_word(self):
        self.assertTrue(self.first().startswith("Сдача не проводилась"),
                        self.first())
        self.assertNotIn("Готово", self.first())

    def test_not_all_names_the_first_reason(self):
        итог(self.d, "not_all", [{"code": "gate_red", "kind": "not_all",
                                  "text": "независимая приёмка: есть расхождение"}])
        self.assertEqual(self.first(),
                         "Сделано не всё: независимая приёмка: есть расхождение.")

    def test_ready_starts_with_ready(self):
        итог(self.d, "ready")
        self.assertEqual(self.first(), "Готово.")

    def test_a_stale_result_does_not_speak(self):
        """Итог старше записи состояния — новая работа началась после сдачи."""
        итог(self.d, "ready", at="2000-01-01T00:00:00+00:00")
        s = json.loads((self.d / "state.json").read_text("utf-8"))
        s["updated"] = "2001-01-01T00:00:00+00:00"
        (self.d / "state.json").write_text(json.dumps(s), encoding="utf-8")
        self.assertTrue(self.first().startswith("Сдача не проводилась"))


def с_долгом(d: Path, debt: dict, reviewed: dict = None) -> None:
    """Дописать долг в состояние прогона так, как его пишет progress.py."""
    s = json.loads((d / "state.json").read_text("utf-8"))
    s["debt"] = debt
    s["debt_reviewed"] = reviewed if reviewed is not None else {
        k: True for k in ("stub", "assumption", "env")}
    (d / "state.json").write_text(json.dumps(s, ensure_ascii=False),
                                  encoding="utf-8")


def раздел(text: str, head: str) -> str:
    """Строки раздела от его заголовка до пустой строки."""
    lines = text.splitlines()
    i = lines.index(head)
    out = []
    for ln in lines[i + 1:]:
        if not ln.strip():
            break
        out.append(ln)
    return "\n".join(out)


class TestTheReportNamesWhatWasNotDone(unittest.TestCase):
    """Снятое, отложенное, добавленное и решённое за человека читается с диска."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.reqs = [
            {"id": "R01", "kind": "explicit", "status": "dropped",
             "quote": "личный кабинет", "said": "кабинет не нужен, обойдёмся"},
            {"id": "R02", "kind": "explicit", "status": "deferred",
             "quote": "оплата картой", "reason": "нет ключа банка"},
            {"id": "R03", "kind": "addition", "status": "done",
             "basis": "тёмная тема", "parent": "R02"},
            {"id": "R04", "kind": "discovered", "status": "done",
             "basis": "код доказал: порт занят", "parent": "R02"},
        ]
        self.d = run_dir(self.tmp.name, [{"id": "01", "name": "к",
                                          "status": "proven"}], reqs=self.reqs)
        с_долгом(self.d, {"stub": [], "env": [], "assumption": [
            "хостинг бесплатный: быстро; скажи «возьми платный»",
            "язык интерфейса русский: ты писал по-русски"]})

    def text(self) -> str:
        return rp.human(rp.gather(self.d))

    def test_assumptions_are_a_numbered_section(self):
        блок = раздел(self.text(), "РЕШИЛ ЗА ТЕБЯ")
        self.assertIn("1. хостинг бесплатный", блок)
        self.assertIn("2. язык интерфейса русский", блок)

    def test_dropped_row_keeps_the_human_quote(self):
        блок = раздел(self.text(), "ЧТО НЕ ВОШЛО")
        self.assertIn("личный кабинет", блок)
        self.assertIn("кабинет не нужен, обойдёмся", блок)

    def test_deferred_row_is_in_the_report_with_its_reason(self):
        блок = раздел(self.text(), "ЧТО НЕ ВОШЛО")
        self.assertIn("оплата картой", блок)
        self.assertIn("нет ключа банка", блок)

    def test_additions_and_deviations_have_their_own_sections(self):
        text = self.text()
        self.assertIn("тёмная тема", раздел(text, "ЧТО ДОБАВИЛ СВЕРХ"))
        self.assertIn("код доказал: порт занят",
                      раздел(text, "ЧТО ПОШЛО НЕ ПО ПЛАНУ"))

    def test_an_addition_says_whether_it_reached_the_code(self):
        self.reqs[2]["status"] = "in-ticket"
        (self.d / "manifest.json").write_text(json.dumps(
            {"requirements": self.reqs, "blind": {}}), encoding="utf-8")
        self.assertIn("в код не дошла", раздел(self.text(), "ЧТО ДОБАВИЛ СВЕРХ"))

    def test_an_empty_section_is_not_printed(self):
        d = run_dir(tempfile.mkdtemp(), [{"id": "01", "name": "к",
                                          "status": "proven"}])
        с_долгом(d, {"stub": [], "assumption": [], "env": []})
        text = rp.human(rp.gather(d))
        for head in ("ЧТО НЕ ВОШЛО", "ЧТО ДОБАВИЛ СВЕРХ", "ЧТО ПОШЛО НЕ ПО ПЛАНУ",
                     "РЕШИЛ ЗА ТЕБЯ", "НЕ ПРОВЕРЕНО"):
            self.assertNotIn(head, text)

    def test_the_ask_list_keeps_kinds_apart(self):
        с_долгом(self.d, {"stub": ["оплата заглушена"], "env": ["STRIPE_KEY"],
                          "assumption": ["хостинг бесплатный"]})
        блок = раздел(self.text(), "ЧТО ЖДЁТ ТЕБЯ")
        self.assertIn("оплата заглушена", блок)
        self.assertIn("STRIPE_KEY", блок)
        self.assertNotIn("хостинг бесплатный", блок)
        self.assertNotEqual(
            [l for l in блок.splitlines() if "оплата заглушена" in l][0].split("оплата")[0],
            [l for l in блок.splitlines() if "STRIPE_KEY" in l][0].split("STRIPE")[0],
            "заглушка и переменная окружения подписаны по-разному")


class TestNotCheckedIsItsOwnSection(unittest.TestCase):
    """«Не нашли» и «никто не смотрел» — разные утверждения."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = run_dir(self.tmp.name, [{"id": "01", "name": "к",
                                          "status": "proven"}])

    def text(self) -> str:
        return rp.human(rp.gather(self.d))

    def test_a_debt_kind_nobody_reviewed_is_listed(self):
        с_долгом(self.d, {"stub": [], "assumption": [], "env": []},
                 reviewed={"stub": True})
        блок = раздел(self.text(), "НЕ ПРОВЕРЕНО")
        self.assertIn("никто не проверял", блок)
        self.assertIn("решения, принятые за тебя", блок)
        self.assertIn("настройки, которые даёшь только ты", блок)
        self.assertNotIn("заглушки", блок)

    def test_reviewed_and_clean_debt_is_not_listed(self):
        с_долгом(self.d, {"stub": [], "assumption": [], "env": []})
        self.assertNotIn("НЕ ПРОВЕРЕНО", self.text())

    def test_could_not_check_reasons_and_the_judges_gaps_are_listed(self):
        с_долгом(self.d, {"stub": [], "assumption": [], "env": []})
        итог(self.d, "unknown", [
            {"code": "bar_missing", "kind": "unknown", "text": "планки проекта нет"},
            {"code": "gate_red", "kind": "not_all", "text": "красное"}])
        m = json.loads((self.d / "manifest.json").read_text("utf-8"))
        m["blind"] = {"undisclosed": ["судья не смог проверить оплату"]}
        (self.d / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
        блок = раздел(self.text(), "НЕ ПРОВЕРЕНО")
        self.assertIn("планки проекта нет", блок)
        self.assertIn("судья не смог проверить оплату", блок)
        self.assertNotIn("красное", блок)


class TestAcceptedComesFromTheJudge(unittest.TestCase):
    """«Что принято приёмкой» — слова человека, которые судья признал."""

    def test_only_built_rows_are_accepted(self):
        with tempfile.TemporaryDirectory() as t:
            d = run_dir(t, [{"id": "01", "name": "каркас", "status": "proven"}],
                        reqs=[{"id": "R01", "kind": "explicit", "status": "done",
                               "quote": "принимает заявки"},
                              {"id": "R02", "kind": "explicit", "status": "done",
                               "quote": "шлёт письмо"}])
            m = json.loads((d / "manifest.json").read_text("utf-8"))
            m["blind"] = {"checked": [{"id": "R01", "verdict": "реализовано"},
                                      {"id": "R02", "verdict": "нет"}]}
            (d / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
            g = rp.gather(d)
            self.assertEqual(g["принято"], ["принимает заявки"])
            текст = rp.human(g)
            self.assertIn("ЧТО ПРИНЯТО ПРИЁМКОЙ", текст)
            self.assertIn("ЧТО ПРОВЕРЕНО МАШИНОЙ", текст)
            self.assertNotIn("ГОТОВО", текст)


class TestExitCodes(unittest.TestCase):

    def _run(self, path):
        return subprocess.run([sys.executable, str(TOOL), str(path)],
                              capture_output=True, text=True, timeout=60,
                              env={**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1"})

    def test_no_run_returns_two(self):
        """«Прогона нет» и «прогон пустой» — разные утверждения."""
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(self._run(t).returncode, 2)

    def test_a_real_run_returns_zero(self):
        with tempfile.TemporaryDirectory() as t:
            run_dir(t, [{"id": "01", "name": "к", "status": "proven"}])
            self.assertEqual(self._run(t).returncode, 0)


if __name__ == "__main__":
    unittest.main()
