#!/usr/bin/env python3
"""W15: меньше ходов основной модели — тот же учёт, меньше вызовов.

Что заперто. Пакет записей (`--next`) и одна команда на смену этапа
(`progress.py phase --snap --field`) дают на диске РОВНО то же, что прежняя
цепочка одиночных вызовов. Проверки записей те же; отказ любой записи
оставляет файл нетронутым и называет виноватую. Одиночные вызовы работают.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from paths import at

PY = sys.executable
MANIFEST, PREMORTEM = at("tools", "manifest.py"), at("tools", "premortem.py")
PROGRESS, CHECKPOINT = at("tools", "progress.py"), at("tools", "checkpoint.py")

BRIEF = ("Хочу сайт-визитку студии.\nНужно расписание занятий и цены.\n"
         "Кнопка «Записаться» ведёт в Telegram.\n")


def run(tool, *args, cwd=None):
    return subprocess.run([PY, str(tool), *map(str, args)], cwd=cwd,
                          capture_output=True, text=True, timeout=120)


def без_времени(d):
    """Файл состояния без отметок времени: они у двух прогонов разные."""
    if isinstance(d, dict):
        return {k: без_времени(v) for k, v in d.items()
                if k not in ("since", "updated", "at")}
    if isinstance(d, list):
        return [без_времени(x) for x in d]
    return d


class Папка(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)


class ПакетМанифеста(Папка):
    def _новый(self, имя):
        p = self.dir / имя
        p.mkdir()
        (p / "brief.md").write_text(BRIEF, encoding="utf-8")
        m = p / "m.json"
        self.assertEqual(run(MANIFEST, "init", m, p / "brief.md").returncode, 0)
        return m

    def _читать(self, m):
        return json.loads(m.read_text("utf-8"))["requirements"]

    def test_пакет_add_и_set_даёт_то_же_что_цепочка(self):
        одна, пакет = self._новый("a"), self._новый("b")
        for rid, fl in (("R01", ["--quote", "сайт-визитку студии"]),
                        ("R02", ["--quote", "расписание занятий"]),
                        ("R03i", ["--implied", "смотрят с телефона"])):
            self.assertEqual(run(MANIFEST, "add", одна, rid, *fl).returncode, 0)
        r = run(MANIFEST, "add", пакет, "R01", "--quote", "сайт-визитку студии",
                "--next", "R02", "--quote", "расписание занятий",
                "--next", "R03i", "--implied", "смотрят с телефона")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self._читать(одна), self._читать(пакет))
        for rid, st, w in (("R01", "in-spec", "spec §1"), ("R02", "done", "")):
            run(MANIFEST, "set", одна, rid, st, *(["--where", w] if w else []))
        r = run(MANIFEST, "set", пакет, "R01", "in-spec", "--where", "spec §1",
                "--next", "R02", "done")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self._читать(одна), self._читать(пакет))

    def test_плохая_цитата_в_пакете_называется_и_ничего_не_пишется(self):
        m = self._новый("c")
        r = run(MANIFEST, "add", m, "R01", "--quote", "сайт-визитку студии",
                "--next", "R02", "--quote", "выдуманная фраза которой нет",
                "--next", "R03", "--quote", "цены")
        self.assertEqual(r.returncode, 3)
        self.assertIn("запись 2 из 3 (R02)", r.stderr)
        self.assertIn("ничего не записано", r.stderr)
        self.assertEqual(self._читать(m), [], "годная запись прошла мимо отказа")

    def test_пакет_set_с_чужим_id_не_меняет_годные(self):
        m = self._новый("d")
        run(MANIFEST, "add", m, "R01", "--quote", "цены")
        r = run(MANIFEST, "set", m, "R01", "done", "--next", "R09", "done")
        self.assertEqual(r.returncode, 3)
        self.assertIn("R09", r.stderr)
        self.assertEqual(self._читать(m)[0]["status"], "open")

    def test_снять_требование_пакетом_set_нельзя(self):
        m = self._новый("e")
        run(MANIFEST, "add", m, "R01", "--quote", "цены")
        r = run(MANIFEST, "set", m, "R01", "done", "--next", "R01", "dropped")
        self.assertEqual(r.returncode, 3)
        self.assertEqual(self._читать(m)[0]["status"], "open")

    def test_пустая_запись_между_next_это_ошибка_вызова(self):
        m = self._новый("f")
        r = run(MANIFEST, "add", m, "R01", "--quote", "цены", "--next")
        self.assertEqual(r.returncode, 3)
        self.assertEqual(self._читать(m), [])


class ПакетРазбораРисков(Папка):
    НАХОДКИ = (("провал", "никто не открыл сайт", "добавить ссылку в соцсети"),
               ("цена", "хостинг платный", "взять бесплатный"),
               ("условие", "нет текстов", "заглушки"))

    def test_пакет_даёт_то_же_что_цепочка(self):
        одна, пакет = self.dir / "a.json", self.dir / "b.json"
        for q, w, t in self.НАХОДКИ:
            self.assertEqual(run(PREMORTEM, "add", одна, "--q", q, "--what", w,
                                 "--then", t).returncode, 0)
        args = []
        for i, (q, w, t) in enumerate(self.НАХОДКИ):
            args += (["--next"] if i else []) + ["--q", q, "--what", w, "--then", t]
        r = run(PREMORTEM, "add", пакет, *args)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(без_времени(json.loads(одна.read_text("utf-8"))),
                         без_времени(json.loads(пакет.read_text("utf-8"))))

    def test_плохая_находка_называется_и_ничего_не_пишется(self):
        p = self.dir / "c.json"
        r = run(PREMORTEM, "add", p, "--q", "провал", "--what", "х", "--then", "у",
                "--next", "--q", "цена", "--what", "ты уверен, что это нужно",
                "--then", "убрать")
        self.assertEqual(r.returncode, 3)
        self.assertIn("находка 2 из 2", r.stderr)
        self.assertFalse(p.exists(), "первая находка записана при отказе второй")


class ПакетДолгов(Папка):
    def _состояние(self, имя):
        p = self.dir / имя
        self.assertEqual(run(PROGRESS, "init", p, "Сайт").returncode, 0)
        return p

    def _долг(self, p):
        d = json.loads(p.read_text("utf-8"))
        return d["debt"], d["debt_reviewed"]

    def test_пакет_даёт_то_же_что_цепочка(self):
        a, b = self._состояние("a.json"), self._состояние("b.json")
        run(PROGRESS, "debt", a, "stub", "название — заглушка")
        run(PROGRESS, "debt", a, "assumption", "одна страница")
        run(PROGRESS, "debt", a, "env", "--none")
        r = run(PROGRESS, "debt", b, "stub", "название — заглушка",
                "--next", "assumption", "одна страница", "--next", "env", "--none")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self._долг(a), self._долг(b))

    def test_неверный_вид_в_пакете_не_пишет_ничего(self):
        p = self._состояние("c.json")
        before = self._долг(p)
        r = run(PROGRESS, "debt", p, "stub", "годная", "--next", "выдумка", "текст")
        self.assertEqual(r.returncode, 3)
        self.assertIn("запись 2 из 2", r.stderr)
        self.assertEqual(self._долг(p), before)


class СменаЭтапа(Папка):
    def _проект(self, имя):
        корень = self.dir / имя
        (корень / ".superstack").mkdir(parents=True)
        (корень / "файл.txt").write_text("текст\n", encoding="utf-8")
        self.assertEqual(run(CHECKPOINT, корень, "init").returncode, 0)
        st = корень / ".superstack" / "state.json"
        self.assertEqual(run(PROGRESS, "init", st, "Сайт").returncode, 0)
        return корень, st

    def _снимки(self, корень):
        out = run(CHECKPOINT, корень, "list", "--json")
        return [s["этап"] for s in json.loads(out.stdout)["снимки"]]

    def test_одна_команда_даёт_то_же_что_прежняя_цепочка(self):
        к1, s1 = self._проект("цепочка")
        к2, s2 = self._проект("одна")
        self.assertEqual(run(PROGRESS, "phase", s1, "Описали, что строим", "система",
                             "--detail", "пишу описание").returncode, 0)
        self.assertEqual(run(CHECKPOINT, к1, "snap", "Описали, что строим").returncode, 0)
        self.assertEqual(run(at("tools", "state_fields.py"),
                             "set", s1, "has_ui", "true").returncode, 0)
        r = run(PROGRESS, "phase", s2, "Описали, что строим", "система",
                "--detail", "пишу описание", "--snap", "--field", "has_ui=true")
        self.assertEqual(r.returncode, 0, r.stderr)
        d1, d2 = (json.loads(s.read_text("utf-8")) for s in (s1, s2))
        self.assertEqual(без_времени(d1), без_времени(d2))
        self.assertIs(d2["has_ui"], True)
        self.assertEqual(self._снимки(к1), self._снимки(к2))
        self.assertIn("Описали, что строим", self._снимки(к2))

    def test_без_флагов_phase_работает_как_раньше(self):
        к, s = self._проект("старый")
        r = run(PROGRESS, "phase", s, "Записали просьбу", "система")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(s.read_text("utf-8"))["phase"]["name"],
                         "Записали просьбу")
        self.assertNotIn("Записали просьбу", self._снимки(к))

    def test_неверное_поле_не_меняет_этап_и_не_снимает(self):
        к, s = self._проект("плохое")
        до = без_времени(json.loads(s.read_text("utf-8")))
        r = run(PROGRESS, "phase", s, "Разобрали задачу", "система",
                "--snap", "--field", "has_ui=не-json")
        self.assertEqual(r.returncode, 3)
        self.assertEqual(без_времени(json.loads(s.read_text("utf-8"))), до)
        self.assertNotIn("Разобрали задачу", self._снимки(к))

    def test_поле_вне_списка_отказ(self):
        к, s = self._проект("вне")
        r = run(PROGRESS, "phase", s, "Разобрали задачу", "система",
                "--field", "опечатка=1")
        self.assertEqual(r.returncode, 3)

    def test_снимок_не_сделан_код_отказа_виден(self):
        """Папка не под снимками: этап записан, но код не 0 — как у checkpoint."""
        корень = self.dir / "без-снимков"
        (корень / ".superstack").mkdir(parents=True)
        st = корень / ".superstack" / "state.json"
        run(PROGRESS, "init", st, "Сайт")
        r = run(PROGRESS, "phase", st, "Разобрали задачу", "система", "--snap")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(json.loads(st.read_text("utf-8"))["phase"]["name"],
                         "Разобрали задачу")


class ФазыЗовутПакет(unittest.TestCase):
    """Фазы учат модель одному вызову вместо цепочки; без этого инструмент
    есть, а ходов не меньше."""
    ФАЗЫ = at("skills", "go", "phases")

    def _текст(self, имя):
        return (self.ФАЗЫ / имя).read_text("utf-8")

    def test_смена_этапа_одной_командой(self):
        t = self._текст("0-завести.md")
        self.assertIn('--detail "ушёл собирать правила внешнего вида" --snap', t)
        self.assertNotIn('checkpoint.py" . snap "Дизайн-система"', t)

    def test_записи_пакетом(self):
        self.assertIn("--next R06i --implied", self._текст("1-понять.md"))
        self.assertIn("--next --q цена", self._текст("1-понять.md"))
        self.assertIn("--next R02 in-spec", self._текст("2-спека.md"))
        self.assertIn("--next env", self._текст("4-работа.md"))


if __name__ == "__main__":
    unittest.main()
