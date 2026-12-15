#!/usr/bin/env python3
"""Этап вычисляется по следам на диске — и это проверяется на КАЖДОМ этапе.

Почему набор устроен как лестница.

Панель показывала этап, записанный отдельной командой. За один вечер её забыли
дважды: сначала помощник писал код, пока на экране висел дизайн; потом проверки
закончились, а экран час показывал «Проверяем». Оба раза человек смотрел на
панель и видел неправду — уверенную, без единого признака, что она устарела.

Первая починка двигала этап автоматически ровно в одну сторону — в «Пишем код».
Этого мало и это было видно сразу: остальные восемь переходов по-прежнему
держались на дисциплине того, кто ведёт прогон. Здесь проверяется, что ни один
этап не остался на честном слове: каталог наполняется следами по одному, и на
каждом шаге вывод обязан назвать правильный этап и правильного держателя хода.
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

TOOL = PKG / "tools" / "derive_phase.py"
PULL = PKG / "tools" / "design_pull.py"
_s = importlib.util.spec_from_file_location("ss_derive_phase", TOOL)
dp = importlib.util.module_from_spec(_s)
_s.loader.exec_module(dp)

_l = importlib.util.spec_from_file_location(
    "ss_live_panel_derive", PKG / "tools" / "live_panel.py")
lp = importlib.util.module_from_spec(_l)
_l.loader.exec_module(lp)

_p = importlib.util.spec_from_file_location(
    "ss_progress_derive", PKG / "tools" / "progress.py")
pr = importlib.util.module_from_spec(_p)
_p.loader.exec_module(pr)


def state(*tasks) -> dict:
    d = json.loads(json.dumps(pr.EMPTY))
    if tasks:
        d["waves"]["1"] = list(tasks)
    return d


def task(tid: str, status: str) -> dict:
    return {"id": tid, "name": f"часть {tid}", "status": status}


class Run:
    """Каталог прогона, который наполняется следами по одному."""

    def __init__(self, tmp: str):
        self.p = Path(tmp)

    def brief(self):
        (self.p / "2026-08-15-brief.md").write_text("хочу сайт", encoding="utf-8")
        return self

    def premortem(self):
        (self.p / "premortem.json").write_text("{}", encoding="utf-8")
        return self

    def spec(self):
        (self.p / "spec.md").write_text("# спека", encoding="utf-8")
        return self

    def design_prompt(self):
        (self.p / "design-brief.json").write_text("{}", encoding="utf-8")
        return self

    # Доски и токены пишутся руками: холст здесь не нужен, формат тот же,
    # что читает гейт. Отметку ставит сам `design_pull.py --record`.
    def design_system(self, принят=True):
        d = self.p / "design"
        d.mkdir(exist_ok=True)
        (d / "System.dc.html").write_text(
            "<div style=\"background:#0a0a0c;color:#f2f2f4\">система</div>", "utf-8")
        (d / "tokens.json").write_text(json.dumps(
            {"фон": "#0a0a0c", "текст": "#f2f2f4"}), encoding="utf-8")
        if принят:
            self.record()
        return self

    def record(self):
        r = subprocess.run([sys.executable, str(PULL), str(self.p / "design"),
                            "--record", "extract", "--canvas", "https://x/холст"],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        return self

    def design_screens(self):
        (self.p / "design").mkdir(exist_ok=True)
        (self.p / "design" / "Main.dc.html").write_text("<p>главная</p>", "utf-8")
        return self.record()

    def shots(self, годится=True):
        (self.p / "shots").mkdir(exist_ok=True)
        замер = {"text": "Салон" if годится else "", "media": 0, "errors": [],
                 "scrollWidth": 375, "viewport": 375}
        (self.p / "shots" / "index.json").write_text(json.dumps({"shots": [
            {"screen": "Главная", "width": 375, "file": "screen-01-375.png",
             "probe": замер}]}, ensure_ascii=False), encoding="utf-8")
        return self

    def tasks(self, *ts):
        (self.p / "state.json").write_text(json.dumps(state(*ts)), encoding="utf-8")
        return self

    def returned(self, tid="01"):
        (self.p / f"return-{tid}.txt").write_text("STATUS: DONE", encoding="utf-8")
        return self

    def blocking_finding(self):
        (self.p / "review-01.json").write_text(
            json.dumps({"findings": [{"axis": "manifest", "blocking": True}]}),
            encoding="utf-8")
        return self

    def report(self):
        (self.p / "report.html").write_text("<p>итог</p>", encoding="utf-8")
        return self

    def phase(self):
        return dp.derive(self.p)


class TestEveryPhaseIsDerivedFromTraces(unittest.TestCase):
    """Лестница: каждый след добавляется поверх прошлых, как в живом прогоне."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.r = Run(self.tmp.name)

    def test_an_empty_run_waits_for_the_human(self):
        got = self.r.phase()
        self.assertEqual(got["name"], "Записали просьбу")
        self.assertEqual(got["owner"], dp.HUMAN)

    def test_a_brief_alone_is_the_first_phase(self):
        self.assertEqual(self.r.brief().phase()["name"], "Записали просьбу")

    def test_the_premortem_moves_it_on(self):
        self.assertEqual(self.r.brief().premortem().phase()["name"],
                         "Разобрали задачу")

    def test_the_spec_moves_it_on(self):
        self.assertEqual(self.r.brief().premortem().spec().phase()["name"],
                         "Описали, что строим")

    def test_a_prompt_without_the_system_waits_for_the_human(self):
        """Промпт собран, системы нет — человек ушёл её делать. Ровно тот
        случай, где оба молчат и каждый ждёт другого."""
        got = self.r.brief().spec().design_prompt().phase()
        self.assertEqual(got["name"], "Дизайн-система")
        self.assertEqual(got["owner"], dp.HUMAN)

    def test_the_brought_system_returns_the_turn(self):
        got = self.r.brief().spec().design_prompt().design_system().phase()
        self.assertEqual(got["name"], "Дизайн-система")
        self.assertEqual(got["owner"], dp.SYSTEM)

    def test_boards_not_yet_accepted_are_the_humans_turn(self):
        got = self.r.brief().spec().design_system(принят=False).phase()
        self.assertEqual(got["name"], "Дизайн-система")
        self.assertEqual(got["owner"], dp.HUMAN)

    def test_board_edited_after_the_mark_is_not_accepted(self):
        import os
        self.r.brief().spec().design_system()
        доска = self.r.p / "design" / "System.dc.html"
        later = доска.stat().st_mtime + 10
        os.utime(доска, (later, later))
        got = self.r.phase()
        self.assertEqual(got["owner"], dp.HUMAN)

    def test_accepted_design_is_named(self):
        got = self.r.brief().spec().design_system().phase()
        self.assertIn("дизайн принят", got["why"])

    def test_shots_after_proven_work_mean_looked(self):
        got = self.r.brief().spec().tasks(task("01", "proven")).returned().shots().phase()
        self.assertEqual(got["name"], "Посмотрели")
        self.assertIn("годится", got["why"])
        got = self.r.shots(годится=False).phase()
        self.assertIn("не годится", got["why"])

    def test_system_md_alone_is_not_a_design(self):
        (self.r.p / "design").mkdir()
        (self.r.p / "design" / "SYSTEM.md").write_text("# система", "utf-8")
        got = self.r.brief().spec().phase()
        self.assertEqual(got["name"], "Описали, что строим")

    def test_the_screens_move_it_on(self):
        got = self.r.brief().spec().design_system().design_screens().phase()
        self.assertEqual(got["name"], "Дизайн экранов")

    def test_tasks_mean_the_plan_exists(self):
        got = self.r.brief().spec().design_system().tasks(task("01", "waiting")).phase()
        self.assertEqual(got["name"], "План работ")

    def test_a_running_task_means_code_is_being_written(self):
        got = self.r.brief().spec().tasks(task("01", "running")).phase()
        self.assertEqual(got["name"], "Пишем код")
        self.assertEqual(got["owner"], dp.EXECUTOR)

    def test_returns_without_running_mean_checking(self):
        got = self.r.brief().spec().tasks(task("01", "claimed")).returned().phase()
        self.assertEqual(got["name"], "Проверяем")
        self.assertEqual(got["owner"], dp.SYSTEM)

    def test_all_proven_means_acceptance(self):
        got = self.r.brief().spec().tasks(task("01", "proven")).returned().phase()
        self.assertEqual(got["name"], "Приёмка")

    def test_the_report_is_the_last_phase(self):
        got = self.r.brief().spec().tasks(task("01", "proven")).report().phase()
        self.assertEqual(got["name"], "Отчёт")

    def test_every_phase_of_the_panel_is_reachable(self):
        """Прямая проверка требования: ни один этап не остался без вывода.

        Этап, которого вывод не умеет назвать, на панели не загорится никогда —
        и узнать об этом можно было бы только не увидев его в живом прогоне.
        """
        seen = set()
        for build in (
            lambda r: r,
            lambda r: r.brief(),
            lambda r: r.brief().premortem(),
            lambda r: r.brief().premortem().spec(),
            lambda r: r.brief().spec().design_prompt(),
            lambda r: r.brief().spec().design_system().design_screens(),
            lambda r: r.brief().spec().tasks(task("01", "waiting")),
            lambda r: r.brief().spec().tasks(task("01", "running")),
            lambda r: r.brief().spec().tasks(task("01", "claimed")).returned(),
            lambda r: r.brief().spec().tasks(task("01", "proven")).returned(),
            lambda r: r.brief().spec().tasks(task("01", "proven")).returned().shots(),
            lambda r: r.brief().spec().tasks(task("01", "proven")).report(),
        ):
            with tempfile.TemporaryDirectory() as t:
                seen.add(build(Run(t))["name"] if isinstance(build(Run(t)), dict)
                         else build(Run(t)).phase()["name"])
        self.assertEqual(set(lp.PHASES) - seen, set(),
                         "эти этапы вывод не умеет назвать — на панели они не "
                         "загорятся никогда")


class TestTheTurnGoesToTheHumanWhenItMust(unittest.TestCase):
    """«Ход на человеке» — самое дорогое состояние панели: пока оно не названо,
    все ждут друг друга молча."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.r = Run(self.tmp.name)

    def test_a_blocking_finding_hands_the_turn_over(self):
        got = (self.r.brief().spec().tasks(task("01", "claimed"))
               .returned().blocking_finding().phase())
        self.assertEqual(got["owner"], dp.HUMAN)

    def test_without_findings_the_system_keeps_working(self):
        got = self.r.brief().spec().tasks(task("01", "claimed")).returned().phase()
        self.assertEqual(got["owner"], dp.SYSTEM)

    def test_the_holders_are_the_same_words_as_in_progress(self):
        """Разошлись бы молча, и панель показала бы роль, которой нет в словаре
        человеческих слов — то есть служебное слово."""
        for owner in (dp.HUMAN, dp.SYSTEM, dp.EXECUTOR):
            self.assertIn(owner, pr.OWNERS)


class TestTheAnswerCarriesItsGrounds(unittest.TestCase):
    """Вывод без оснований — оракул: угадал или нет, проверить нечем."""

    def test_the_reason_is_stated(self):
        with tempfile.TemporaryDirectory() as t:
            got = Run(t).brief().spec().tasks(task("01", "running")).phase()
            self.assertTrue(got["why"].strip())
            self.assertIn("в работе", got["facts"])

    def test_the_reason_speaks_plain_russian(self):
        import importlib.util as iu
        s = iu.spec_from_file_location(
            "ss_plain_derive", PKG / "tools" / "plain_ru.py")
        ru = iu.module_from_spec(s)
        s.loader.exec_module(ru)
        with tempfile.TemporaryDirectory() as t:
            for build in (lambda r: r.brief(),
                          lambda r: r.brief().spec().tasks(task("01", "running")),
                          lambda r: r.brief().spec().design_prompt()):
                got = build(Run(tempfile.mkdtemp()))
                self.assertEqual(ru.find_jargon(got.phase()["why"]), [],
                                 f"в основании жаргон: {got.phase()['why']}")


class TestThePanelServesTheDerivedPhase(unittest.TestCase):
    """Вычисление, которое никуда не приезжает, ничего не чинит: панель обязана
    брать этап отсюда, а не из записи, которую забывают сделать."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = Path(self.tmp.name)

    def test_the_served_state_carries_the_derived_phase(self):
        Run(self.tmp.name).brief().spec().tasks(task("01", "running"))
        got = lp.state_with_phase(self.d)
        self.assertEqual(got["phase"]["name"], "Пишем код")
        self.assertEqual(got["phase"]["owner"], dp.EXECUTOR)

    def test_a_stale_written_phase_does_not_win(self):
        """Ровно живой случай: в записи «Дизайн-система», а помощник уже пишет."""
        Run(self.tmp.name).brief().spec().tasks(task("01", "running"))
        d = json.loads((self.d / "state.json").read_text("utf-8"))
        d["phase"] = {"name": "Дизайн-система", "owner": "человек",
                      "detail": "ушёл собирать систему", "since": "2026-08-17T10:00:00+00:00"}
        (self.d / "state.json").write_text(json.dumps(d), encoding="utf-8")
        got = lp.state_with_phase(self.d)
        self.assertEqual(got["phase"]["name"], "Пишем код")

    def test_a_caption_from_another_phase_is_dropped(self):
        """Заголовок верный, объяснение под ним от прошлого часа — самая тихая
        форма вранья, заметить её нельзя."""
        Run(self.tmp.name).brief().spec().tasks(task("01", "running"))
        d = json.loads((self.d / "state.json").read_text("utf-8"))
        d["phase"] = {"name": "Дизайн-система", "owner": "человек",
                      "detail": "ушёл собирать систему"}
        (self.d / "state.json").write_text(json.dumps(d), encoding="utf-8")
        self.assertEqual(lp.state_with_phase(self.d)["phase"]["detail"], "")

    def test_the_caption_survives_when_the_phase_agrees(self):
        Run(self.tmp.name).brief().spec().tasks(task("01", "running"))
        d = json.loads((self.d / "state.json").read_text("utf-8"))
        d["phase"] = {"name": "Пишем код", "owner": "исполнитель",
                      "detail": "помощник пишет страницу", "since": "2026-08-17T10:00:00+00:00"}
        (self.d / "state.json").write_text(json.dumps(d), encoding="utf-8")
        got = lp.state_with_phase(self.d)["phase"]
        self.assertEqual(got["detail"], "помощник пишет страницу")
        self.assertEqual(got["since"], "2026-08-17T10:00:00+00:00",
                         "счётчик обнулился — застрявший этап выглядел бы свежим")


class TestCommandLine(unittest.TestCase):

    def _run(self, d, *args):
        return subprocess.run([sys.executable, str(TOOL), str(d), *args],
                              capture_output=True, text=True, timeout=60,
                              env={**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1"})

    def test_a_missing_directory_is_named(self):
        r = self._run(Path("/нет/такого/каталога"))
        self.assertEqual(r.returncode, 3)
        self.assertIn("НЕ УДАЛОСЬ", r.stderr)

    def test_name_only_prints_one_line(self):
        with tempfile.TemporaryDirectory() as t:
            Run(t).brief().spec().tasks(task("01", "running"))
            r = self._run(Path(t), "--name")
            self.assertEqual(r.returncode, 0, r.stderr[-200:])
            self.assertEqual(r.stdout.strip(), "Пишем код")


class TestOpenQuestionsPutTheTurnOnThePerson(unittest.TestCase):
    """Разбор с вопросами без ответа: ход на человеке, а не «работаю я»."""

    def _run(self, ответы):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        (d / "premortem.json").write_text("{}", "utf-8")
        узлы = [{"id": f"Q0{i}", "question": "?", "answer": a} for i, a in enumerate(ответы, 1)]
        (d / "interview.json").write_text(json.dumps(
            {"nodes": узлы, "round": {"ids": [u["id"] for u in узлы], "n": 1}}), "utf-8")
        return dp.derive(d)

    def test_unanswered_questions_wait_for_the_person(self):
        got = self._run(["", "", "да"])
        self.assertEqual(got["name"], "Разобрали задачу")
        self.assertEqual(got["owner"], dp.HUMAN)
        self.assertIn("2", got["why"])

    def test_answered_round_hands_the_turn_back(self):
        self.assertEqual(self._run(["a", "b"])["owner"], dp.SYSTEM)


class TestDesignByFilesOnHostsWithoutCanvas(unittest.TestCase):
    """Antigravity и DeepSeek Harness: дизайн файлами в design/, холста нет.
    Записанный этап дизайна панель не откатывает к «Описали, что строим»."""

    def _run(self, d, с_файлами):
        run = Run(d).brief().premortem().spec()
        (run.p / "state.json").write_text(json.dumps({"phase": {
            "name": "Дизайн-система", "owner": "человек",
            "detail": "жду выбор направления", "since": "2026-12-05T12:49:49+00:00"}},
            ensure_ascii=False), "utf-8")
        if с_файлами:
            (run.p / "design").mkdir()
            (run.p / "design" / "DESIGN.md").write_text("# швейцарский модернизм", "utf-8")
        return dp.этап(run.p)

    def test_recorded_design_stage_holds_with_design_files(self):
        with tempfile.TemporaryDirectory() as d:
            got = self._run(d, True)
            self.assertEqual((got["name"], got["owner"]), ("Дизайн-система", "человек"))
            self.assertEqual(got["detail"], "жду выбор направления")

    def test_without_design_files_the_facts_win(self):
        with tempfile.TemporaryDirectory() as d:
            got = self._run(d, False)
            self.assertEqual(got["name"], "Описали, что строим")


class TestWaitingForThePersonIsNotHidden(unittest.TestCase):
    """Записанное ожидание человека на том же этапе не превращается в «работаю я»."""

    def test_plan_waits_for_yes(self):
        with tempfile.TemporaryDirectory() as d:
            run = Run(d).brief().premortem().spec()
            st = state(task("T1", "waiting"))
            st["phase"] = {"name": "План работ", "owner": "человек", "detail": "жду «да» на план",
                           "since": "2026-12-05T13:00:00+00:00"}
            (run.p / "state.json").write_text(json.dumps(st, ensure_ascii=False), "utf-8")
            got = dp.этап(run.p)
            self.assertEqual((got["name"], got["owner"]), ("План работ", "человек"))


if __name__ == "__main__":
    unittest.main()


class TestClosedFindingsDoNotHoldTheTurn(unittest.TestCase):
    """Починенная находка не должна держать ход на человеке: «сейчас нужен ты»
    там, где от него ничего не нужно, — ложная тревога, а после пары таких
    панель перестают читать целиком."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_an_open_finding_hands_the_turn_over(self):
        r = (Run(self.tmp.name).brief().spec()
             .tasks(task("01", "claimed")).returned().blocking_finding())
        self.assertEqual(r.phase()["owner"], dp.HUMAN)

    def test_a_closed_finding_does_not(self):
        r = Run(self.tmp.name).brief().spec().tasks(task("01", "claimed")).returned()
        (Path(self.tmp.name) / "review-01.json").write_text(
            json.dumps({"findings": [{"axis": "manifest", "blocking": True,
                                      "closed": "часть 09: починено"}]}),
            encoding="utf-8")
        self.assertEqual(r.phase()["owner"], dp.SYSTEM)


class TestTheHandOverEndsTheRun(unittest.TestCase):
    """Этап «Отчёт» наступает по файлу итога сдачи и держится, пока нет новой
    работы. Без отметки конца этап по следам не наступал никогда."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p = Path(self.tmp.name)
        self.r = Run(self.tmp.name).brief().spec().tasks(task("01", "proven"))

    def _итог(self, at: str) -> None:
        (self.p / "result.json").write_text(json.dumps(
            {"schema": "superstack.result.v1", "verdict": "not_all",
             "at": at, "reasons": [], "notice": ["", ""]}), encoding="utf-8")

    def _обновлено(self, when: str) -> None:
        s = json.loads((self.p / "state.json").read_text("utf-8"))
        s["updated"] = when
        (self.p / "state.json").write_text(json.dumps(s), encoding="utf-8")

    def test_a_fresh_result_is_the_report_stage(self):
        self._обновлено("2030-01-01T00:00:00+00:00")
        self._итог("2030-01-01T00:00:05+00:00")
        self.assertEqual(self.r.phase()["name"], "Отчёт")

    def test_ready_hands_the_turn_to_the_person(self):
        """«Готово» в силе: ход у человека, подпись — что сделать сейчас, а не
        «работаю я · давно не менялось» на законченном прогоне."""
        self._обновлено("2030-01-01T00:00:00+00:00")
        (self.p / "result.json").write_text(json.dumps(
            {"schema": "superstack.result.v1", "verdict": "ready",
             "at": "2030-01-01T00:00:05+00:00", "reasons": [], "notice": ["", ""]}),
            encoding="utf-8")
        got = dp.этап(self.p)
        self.assertEqual((got["name"], got["owner"]), ("Отчёт", dp.HUMAN))
        self.assertEqual(got["detail"], dp.ОТКРОЙ)

    def test_not_all_keeps_the_system_on_the_report(self):
        self._обновлено("2030-01-01T00:00:00+00:00")
        self._итог("2030-01-01T00:00:05+00:00")
        self.assertEqual(dp.этап(self.p)["owner"], dp.SYSTEM)

    def test_new_work_after_the_hand_over_reopens_the_run(self):
        self._итог("2030-01-01T00:00:05+00:00")
        self._обновлено("2030-01-02T00:00:00+00:00")
        self.assertNotEqual(self.r.phase()["name"], "Отчёт")
        self.assertIsNone(dp.итог_в_силе(self.p))

    def test_a_result_without_a_time_is_not_in_force(self):
        self._итог("")
        self.assertIsNone(dp.итог_в_силе(self.p))

