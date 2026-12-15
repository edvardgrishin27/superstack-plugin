#!/usr/bin/env python3
"""Волна 5, шаг 4: вопросов меньше.

Интервью идёт раундами: не больше четырёх вопросов, у каждого готовый ответ,
одно «ок» человека принимает их все. «Ок» сверяется с журналом его реплик.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402

PY = sys.executable
TOOL = PKG / "tools" / "interview.py"
PHASES = PKG / "skills" / "go" / "phases"


class Раунд(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "проект"
        (self.root / ".superstack").mkdir(parents=True)
        self.env = {**os.environ, "SUPERSTACK_STATE_DIR": str(Path(self.tmp.name) / "state"),
                    "SUPERSTACK_IGNORE_PAUSE": "1", "PYTHONDONTWRITEBYTECODE": "1"}
        self.run_(PKG / "tools" / "enable.py", self.root)

    def run_(self, script, *a, stdin=None):
        return subprocess.run([PY, str(script), *map(str, a)], input=stdin,
                              capture_output=True, text=True, env=self.env, timeout=60)

    def iv(self, *a):
        return self.run_(TOOL, self.root, *a)

    def узлы(self, n: int, recommend: bool = True):
        for i in range(1, n + 1):
            a = ["add", f"Q{i}", "--question", f"вопрос {i}"]
            if recommend:
                a += ["--recommend", f"ответ {i}"]
            self.assertEqual(self.iv(*a).returncode, 0)

    def сказал(self, текст: str):
        r = self.run_(PKG / "hooks" / "said-record.py", stdin=json.dumps(
            {"hook_event_name": "UserPromptSubmit", "prompt": текст, "cwd": str(self.root)},
            ensure_ascii=False))
        self.assertEqual(r.returncode, 0)

    def дерево(self) -> dict:
        return json.loads((self.root / ".superstack" / "interview.json").read_text("utf-8"))

    def test_а_четыре_вопроса_с_ответами_выдаются(self):
        self.узлы(4)
        r = self.iv("round", "Q1,Q2,Q3,Q4")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("предлагаю: ответ 4", r.stdout)
        self.assertIn("«ок»", r.stdout)

    def test_а_пять_вопросов_отклоняются(self):
        self.узлы(5)
        до = self.дерево()
        r = self.iv("round", "Q1,Q2,Q3,Q4,Q5")
        self.assertEqual(r.returncode, 1)
        self.assertIn("не больше 4", r.stderr)
        self.assertEqual(self.дерево(), до)

    def test_а_вопрос_без_готового_ответа_отклоняется(self):
        self.узлы(1)
        self.assertEqual(self.iv("add", "Q9", "--question", "где хостим?").returncode, 0)
        r = self.iv("round", "Q1,Q9")
        self.assertEqual(r.returncode, 1)
        self.assertIn("нет готового ответа", r.stderr)

    def test_а_третий_раунд_только_с_причиной(self):
        self.узлы(3)
        for q in ("Q1", "Q2"):
            self.iv("round", q)
            self.сказал("ок")
            self.assertEqual(self.iv("ok", "--said", "ок").returncode, 0)
        self.assertEqual(self.iv("round", "Q3").returncode, 1)
        r = self.iv("round", "Q3", "--why", "человек сам попросил уточнить оплату")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_б_одно_ок_закрывает_четыре_узла(self):
        self.узлы(4)
        self.iv("round", "Q1,Q2,Q3,Q4")
        self.сказал("ок")
        r = self.iv("ok", "--said", "ок", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        улажено = {у["id"]: у["answer"] for у in json.loads(r.stdout)["улажено"]}
        self.assertEqual(улажено, {f"Q{i}": f"ответ {i}" for i in range(1, 5)})

    def test_в_ок_без_раунда_не_принимается(self):
        self.узлы(2)
        self.сказал("ок")
        r = self.iv("ok", "--said", "ок")
        self.assertEqual(r.returncode, 1)

    def test_в_ок_до_показа_раунда_или_выдуманное_не_принимается(self):
        self.узлы(2)
        self.сказал("ок")
        self.iv("round", "Q1,Q2")
        r = self.iv("ok", "--said", "ок")
        self.assertEqual(r.returncode, 1)
        self.assertTrue(all(not у["answer"] for у in self.дерево()["nodes"]))


class Проводка(unittest.TestCase):
    def test_г_фаза_1_заводит_узлы_с_ответом_и_зовёт_раунд(self):
        t = (PHASES / "1-понять.md").read_text("utf-8")
        self.assertIn('interview.py" . add Q01 --question', t)
        self.assertIn("--recommend", t)
        self.assertIn('interview.py" . round', t)
        self.assertIn('interview.py" . ok --said', t)

    def test_д_старт_не_спрашивает_ни_режим_ни_канал(self):
        t = (PHASES / "0-завести.md").read_text("utf-8")
        self.assertNotIn("notify.py", t)
        self.assertNotIn("спросишь в раунде 1", t)
        фаза1 = (PHASES / "1-понять.md").read_text("utf-8")
        self.assertNotIn("сколько подтверждений он хочет", фаза1)

    def test_д_канал_спрашивается_вместе_с_планом(self):
        t = (PHASES / "3-план.md").read_text("utf-8")
        self.assertIn('notify.py" . --set', t)


if __name__ == "__main__":
    unittest.main()


class ВопросыВЛенте(unittest.TestCase):
    """Когда система спросила человека и когда он ответил — в ленте панели.

    Как ask/answered у соседнего автопилота: время ставит код, а не пересказ.
    """
    setUp, run_, iv, узлы, сказал = (Раунд.setUp, Раунд.run_, Раунд.iv,
                                    Раунд.узлы, Раунд.сказал)

    def лента(self) -> list:
        import importlib.util
        sys.path.insert(0, str(PKG / "tools"))
        spec = importlib.util.spec_from_file_location("ss_pf_q", PKG / "tools" / "panel_facts.py")
        pf = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pf)
        # Через то же, что зовет панель: чтение журнала и сборка фактов.
        return pf.панель_факты({}, self.root / ".superstack", ("Записали",))["events"]

    def test_раунд_и_ок_попадают_в_ленту_со_временем(self):
        self.узлы(2)
        self.assertEqual(self.iv("round", "Q1,Q2").returncode, 0)
        self.сказал("ок")
        self.assertEqual(self.iv("ok", "--said", "ок").returncode, 0)
        события = self.лента()
        self.assertEqual(sorted(e["key"] for e in события), ["answered", "asked"])
        self.assertTrue(all(e["at"] and e["code"] == 2 for e in события), события)

    def test_ответ_по_одному_вопросу_тоже_в_ленте(self):
        self.узлы(1)
        self.assertEqual(self.iv("answer", "Q1", "--with", "да").returncode, 0)
        self.assertEqual([(e["key"], e["code"]) for e in self.лента()], [("answered", 1)])

    def test_лента_умеет_сказать_это_словами(self):
        слова = json.loads((PKG / "data" / "plain-ru.json").read_text("utf-8"))
        for ключ in ("event_asked", "event_answered"):
            self.assertIn("{code}", слова["copy"]["map"][ключ])
            self.assertIn("{code}", слова["en"]["copy"][ключ])
