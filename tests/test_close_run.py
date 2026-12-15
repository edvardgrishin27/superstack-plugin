#!/usr/bin/env python3
"""Сдача прогона: слово «готово» решает код, а не модель.

До этого шага отчёт собирался при любом состоянии проверок, а раздел
«готово» строился из отметок частей работы. Запрет «не говорить готово, не
пройдя приёмку» стоял только словами. Здесь заперто: одна точка сдачи, которая
может отказать, и отчёт с уведомлением, которые начинаются с её вердикта.

Фикстуры собираются настоящими функциями инструментов: манифест, список для
судьи, ответ судьи и запись вердикта идут той же цепочкой, что в прогоне.
Проверка проекта подменена счётчиком вызовов: настоящая гоняла бы набор
тестов временной папки, а здесь важно, сколько раз её позвали.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blind_kit
import said_kit  # noqa: E402
from paths import PKG  # noqa: E402

TOOL = PKG / "tools" / "close_run.py"


def _модуль(имя: str, файл: str):
    spec = importlib.util.spec_from_file_location(имя, PKG / "tools" / файл)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cr = _модуль("ss_close_run", "close_run.py")
dp = _модуль("ss_close_derive", "derive_phase.py")
rp = _модуль("ss_close_report", "report.py")
nt = _модуль("ss_close_notify", "notify.py")
pr = _модуль("ss_close_progress", "progress.py")
mf = blind_kit.mf
ответы = blind_kit.ответы

ПОДМЕНА = """import pathlib, sys
here = pathlib.Path(__file__)
счёт = here.with_suffix(".count")
счёт.write_text(str(int(счёт.read_text()) + 1 if счёт.exists() else 1))
print('{"status": "stub"}')
sys.exit(int(here.with_suffix(".code").read_text()))
"""

#: Строки по умолчанию: слова человека из брифа и из ответа на вопрос.
СТРОКИ = [("R01", "explicit", "принимает заявки на ремонт техники", "done"),
          ("G01", "answer", "заявки приходят с сайта", "done")]


class Проект:
    """Временный проект с манифестом, ответом судьи, состоянием и планкой."""

    def __init__(self, tc: unittest.TestCase, строки=None, вердикты=None,
                 статус_части: str = "proven", код_проверки: int = 0):
        tmp = tempfile.TemporaryDirectory()
        tc.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.run = self.root / ".superstack"
        строки = строки or СТРОКИ
        путь = blind_kit.манифест(self.root, строки)
        data = mf.load(путь)
        data["coverage"] = {"found": 0, "fixed": 0, "deferred": 0}
        mf.save(путь, data)
        self.manifest = путь
        self._приёмка(вердикты)
        self.state = self.run / "state.json"
        состояние = json.loads(json.dumps(pr.EMPTY))
        часть = {"id": "T1", "name": "форма заявок", "status": статус_части,
                 "requirements": [s[0] for s in строки]}
        if статус_части == "proven":
            часть["exit_code"] = 0
        состояние["waves"] = {"1": [часть]}
        # Волна 3: G2 требует записанного признака интерфейса. Здесь продукт
        # без страниц — форма заявок через бота.
        состояние["has_ui"] = False
        pr.save(self.state, состояние, now="2000-01-01T00:00:00+00:00")
        (self.run / "bar.json").write_text(json.dumps({
            "schema": "superstack.bar.v1", "why": "проверка зелёная",
            "gates": [{"name": "проверка", "builtin": "verify"}]}),
            encoding="utf-8")
        self.fake = self.root / "fake_verify.py"
        self.fake.write_text(ПОДМЕНА, encoding="utf-8")
        self.fake.with_suffix(".code").write_text(str(код_проверки))
        tc.addCleanup(mock.patch.stopall)
        mock.patch.object(cr, "VERIFY", self.fake).start()
        # Если сдача отдаст проверку планке, планка обязана позвать ту же
        # подмену: так второй вызов виден счётчику, а не уходит в настоящую.
        mock.patch.dict(cr.bar.BUILTINS,
                        {"verify": (str(self.fake), "зелено ли сейчас")}).start()

    def _приёмка(self, вердикты) -> None:
        список = blind_kit.список(self.root)
        вердикты = вердикты or {}
        текст = "то самое\n\n" + "".join(
            f"№{w['n']} — {вердикты.get(w['n'], 'реализовано')}\n"
            "доказательство: видел сам\n" for w in список["words"])
        ответ = blind_kit.записать_ответ(self.root, текст)
        ответы.record(self.root, self.manifest, ответ)

    def вызовы(self) -> int:
        счёт = self.fake.with_suffix(".count")
        return int(счёт.read_text()) if счёт.exists() else 0

    def сдать(self) -> dict:
        return cr.сдать(self.root)


def коды(итог: dict) -> list:
    return [p["code"] for p in итог["reasons"]]


class СдачаОтказываетКрасному(unittest.TestCase):

    def test_красная_приёмка_это_отказ_с_названной_причиной(self):
        """а) судья сказал «нет» по готовой строке — G4 красный, код 1."""
        п = Проект(self, вердикты={1: "нет"})
        итог = п.сдать()
        self.assertEqual(итог["exit_code"], 1)
        self.assertEqual(итог["verdict"], cr.NOT_ALL)
        self.assertTrue(any(p["code"] == "gate_red" and p.get("gate") == "G4"
                            for p in итог["reasons"]), итог["reasons"])
        первая = rp.human(rp.gather(п.run)).splitlines()[0]
        self.assertFalse(первая.startswith("Готово"), первая)
        self.assertTrue(первая.startswith("Сделано не всё:"), первая)

    def test_пустая_приёмка_это_отказ(self):
        """б) приёмки не было вовсе — код 1, а не «нечего проверять»."""
        п = Проект(self)
        data = mf.load(п.manifest)
        data["blind"] = None
        mf.save(п.manifest, data)
        итог = п.сдать()
        self.assertEqual(итог["exit_code"], 1)
        self.assertIn("gate_red", коды(итог))

    def test_доказанная_часть_не_делает_принятым(self):
        """в) машина доказала часть работы, судья сказал «нет»."""
        п = Проект(self, вердикты={1: "нет", 2: "нет"})
        итог = п.сдать()
        self.assertEqual(итог["verdict"], cr.NOT_ALL)
        d = rp.gather(п.run)
        self.assertEqual(d["принято"], [])
        текст = rp.human(d)
        голова = rp.языки.t("report_accepted_head", "ru")
        раздел = текст.split(голова, 1)[1].split("\n\n", 1)[0]
        self.assertNotIn("форма заявок", раздел)
        self.assertNotIn("✓", раздел)

    def test_строки_не_в_конце_пути_это_отказ(self):
        """г) все строки в работе, судья сказал «нет» — сдавать нечего."""
        строки = [(rid, вид, текст, "in-ticket") for rid, вид, текст, _ in СТРОКИ]
        п = Проект(self, строки=строки, вердикты={1: "нет", 2: "нет"})
        итог = п.сдать()
        self.assertEqual(итог["exit_code"], 1)
        self.assertIn("row_open", коды(итог))

    def test_красная_проверка_проекта_это_отказ(self):
        п = Проект(self, код_проверки=1)
        итог = п.сдать()
        self.assertEqual(итог["exit_code"], 1)
        self.assertIn("verify_red", коды(итог))

    def test_часть_со_слов_это_отказ(self):
        п = Проект(self, статус_части="claimed")
        итог = п.сдать()
        self.assertEqual(итог["exit_code"], 1)
        self.assertIn("task_unproven", коды(итог))


class ЗелёноеСдаётся(unittest.TestCase):

    def test_всё_зелёное_это_готово(self):
        """д) всё зелёное — код 0, отчёт начинается «Готово.»."""
        п = Проект(self)
        итог = п.сдать()
        self.assertEqual(итог["reasons"], [])
        self.assertEqual(итог["exit_code"], 0)
        self.assertEqual(итог["verdict"], cr.READY)
        текст = rp.human(rp.gather(п.run))
        self.assertEqual(текст.splitlines()[0], "Готово.")
        self.assertIn("принимает заявки на ремонт техники", текст)

    def test_строки_без_слов_человека_вердикта_не_требуют(self):
        """к) подразумеваемое и добавка в done при полной приёмке — код 0."""
        строки = СТРОКИ + [
            ("R02i", "implied", "таблица заявок существует", "done"),
            ("A01", "addition", "письмо о новой заявке", "done")]
        п = Проект(self, строки=строки)
        итог = п.сдать()
        self.assertEqual(итог["reasons"], [])
        self.assertEqual(итог["exit_code"], 0)


class ИтогНаДиске(unittest.TestCase):

    def test_файл_итога_написан(self):
        п = Проект(self, вердикты={1: "нет"})
        итог = п.сдать()
        файл = п.run / "result.json"
        self.assertTrue(файл.is_file(), "сдача не оставила файла итога")
        с_диска = json.loads(файл.read_text("utf-8"))
        self.assertEqual(с_диска["verdict"], итог["verdict"])
        self.assertEqual(len(с_диска["notice"]), 2)
        self.assertEqual(с_диска["schema"], "superstack.result.v1")

    def test_итог_держит_этап_пока_состояние_не_новее(self):
        """е) после сдачи — «Отчёт»; новая запись состояния — уже нет."""
        п = Проект(self)
        п.сдать()
        self.assertEqual(dp.derive(п.run)["name"], "Отчёт")
        data = pr.load(п.state)
        pr.save(п.state, data, now="2999-01-01T00:00:00+00:00")
        self.assertNotEqual(dp.derive(п.run)["name"], "Отчёт")
        self.assertTrue(rp.human(rp.gather(п.run)).startswith("Сдача не проводилась"))

    def test_уведомление_повторяет_вердикт(self):
        п = Проект(self, вердикты={1: "нет"})
        п.сдать()
        текст, отказ = nt.текст_итога(п.root)
        self.assertEqual(отказ, "")
        self.assertTrue(текст.startswith("Сделано не всё:"), текст)
        self.assertEqual(текст.splitlines()[0],
                         rp.human(rp.gather(п.run)).splitlines()[0])


class ПроверкаОдинРаз(unittest.TestCase):

    def test_проверка_проекта_зовётся_ровно_один_раз(self):
        """и) планка берёт результат сдачи, а не гоняет проверку заново."""
        п = Проект(self)
        итог = п.сдать()
        self.assertEqual(п.вызовы(), 1)
        self.assertEqual(итог["checks"]["bar"]["status"], "pass")


class ОбходаНет(unittest.TestCase):

    def test_флагов_кроме_вывода_нет(self):
        """ж) красное не сдаётся никаким флагом. Волна 5: «--accept-quote»
        есть, но цитата сверяется с журналом реплик; выдуманная даёт 1 и
        итог не пишется, а зелёным «принято» не становится никогда."""
        self.assertEqual(cr.ФЛАГИ, ("--json", "--accept-quote"))
        env = said_kit.среда(dict(blind_kit.ENV))
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / ".superstack").mkdir()
            for флаг in ("--force", "--yes"):
                p = subprocess.run([sys.executable, str(TOOL), t, флаг, "да"],
                                   capture_output=True, text=True, timeout=60, env=env)
                self.assertEqual(p.returncode, 3, флаг)
            p = subprocess.run([sys.executable, str(TOOL), t, "--accept-quote", "да"],
                               capture_output=True, text=True, timeout=60, env=env)
            self.assertEqual(p.returncode, 1)
            self.assertFalse(any((Path(t) / ".superstack").rglob("result*.json")))
        self.assertEqual(cr.КОДЫ[cr.ACCEPTED], 1)

    def test_без_папки_прогона_измерить_нечего(self):
        with tempfile.TemporaryDirectory() as t:
            p = subprocess.run([sys.executable, str(TOOL), t, "--json"],
                               capture_output=True, text=True, timeout=60,
                               env=blind_kit.ENV)
            self.assertEqual(p.returncode, 2)
            self.assertFalse((Path(t) / ".superstack").exists())

    def test_без_требований_измерить_нечего(self):
        п = Проект(self)
        п.manifest.unlink()
        итог = п.сдать()
        self.assertEqual(итог["exit_code"], 2)
        self.assertEqual(итог["verdict"], cr.UNKNOWN)


class СвоиСлова(unittest.TestCase):

    def test_названия_и_тексты_свои(self):
        """л) ни в инструменте, ни в его надписях нет чужих слов."""
        текст = TOOL.read_text("utf-8").lower()
        словарь = json.loads((PKG / "data" / "plain-ru.json").read_text("utf-8"))
        надписи = {**словарь["tools"]["map"], **словарь["en"]["tools"]}
        свои = {k: v for k, v in надписи.items() if k.startswith("close_")}
        self.assertTrue(свои, "надписей сдачи нет в словаре")
        for чужое in ("finish", "оговорк"):
            self.assertNotIn(чужое, текст)
            for k, v in свои.items():
                self.assertNotIn(чужое, (k + " " + v).lower(), k)


if __name__ == "__main__":
    unittest.main()
