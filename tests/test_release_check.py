#!/usr/bin/env python3
"""Быстрая проверка выпуска (release_check.py) и то, на чём она быстрая.

Выпуск держит не полная планка, а: журнал и пакеты, быстрая планка целиком,
поломки правки в копиях. Здесь проверено, что итог годится только для того
дерева, с которого снят; что параллельный набор включается только явно; что
базовый прогон пропускается только при совпавшем отпечатке."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import REPO  # noqa: E402

sys.path.insert(0, str(REPO / "tools"))
import gauntlet  # noqa: E402
import release_check  # noqa: E402

TOOL = REPO / "tools" / "release_check.py"


class ИтогТолькоДляСвоегоДерева(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.f = Path(self.tmp.name) / "release-9.9.9.json"
        p = mock.patch.object(release_check, "итог_файл", lambda v: self.f)
        p.start()
        self.addCleanup(p.stop)
        t = mock.patch.object(gauntlet, "tree_fingerprint", lambda root=None: "дерево-А")
        t.start()
        self.addCleanup(t.stop)

    def запись(self, **kw):
        self.f.write_text(json.dumps({"version": "9.9.9", **kw}), "utf-8")

    def test_нет_проверки(self):
        self.assertIn("нет", release_check.проверен("9.9.9"))

    def test_проверка_не_прошла(self):
        self.запись(done=False, why="поломка выжила: x")
        self.assertIn("поломка выжила: x", release_check.проверен("9.9.9"))

    def test_снята_с_другого_дерева(self):
        self.запись(done=True, tree="дерево-Б")
        self.assertIn("другого дерева", release_check.проверен("9.9.9"))

    def test_своё_дерево_и_зелёная(self):
        self.запись(done=True, tree="дерево-А")
        self.assertIsNone(release_check.проверен("9.9.9"))


class Вызов(unittest.TestCase):
    def run_tool(self, *a):
        return subprocess.run([sys.executable, str(TOOL), *a], capture_output=True,
                              text=True, timeout=60)

    def test_без_версии_ошибка_вызова(self):
        self.assertEqual(self.run_tool().returncode, 3)

    def test_битое_число_копий(self):
        self.assertEqual(self.run_tool("9.9.9", "--copies", "много").returncode, 3)

    def test_версия_не_та_что_в_пакете(self):
        """Проверка чужой версии не годится выкладке: версия поднимается до неё."""
        with self.assertRaisesRegex(release_check.Стоп, "сначала tools/bump.py"):
            release_check.журнал_и_пакеты("0.0.1")


class БыстраяПланка(unittest.TestCase):
    def test_пропущенная_герметичность_не_засчитывается(self):
        """Быстрый режим пропускает герметичность: «skipped» — не «pass»."""
        def ворота(workers, *args):
            if "--quick" in args:
                return [{"gate": n, "status": "pass"} for n, _ in gauntlet.GATES
                        if n not in ("мутации", "герметичность")]
            return []
        with mock.patch.object(release_check, "_ворота", ворота):
            with self.assertRaisesRegex(release_check.Стоп, "герметичность"):
                release_check.быстрая_планка("auto")

    def test_все_ворота_зелёные(self):
        def ворота(workers, *args):
            return [{"gate": n, "status": "pass"} for n, _ in gauntlet.GATES]
        with mock.patch.object(release_check, "_ворота", ворота):
            got = release_check.быстрая_планка("auto")
        self.assertEqual(sorted(g["gate"] for g in got),
                         sorted(n for n, _ in gauntlet.GATES if n != "мутации"))


class ВыпускГоняетВсеПоломки(unittest.TestCase):
    """Выборка «поломки правки» давала витрине «поймано 239 из 1153», и на
    GitHub это читалось как 914 выживших (0.17.0). С полной картой весь набор
    идёт минуты, поэтому выпуск гоняет все поломки, и в вердикте выполнено
    столько, сколько записано."""

    def test_вердикт_выпуска_по_всему_набору(self):
        взято = {}
        with mock.patch.object(release_check, "журнал_и_пакеты", lambda v: None), \
                mock.patch.object(release_check.accept_wave, "foreign_run", lambda: None), \
                mock.patch.object(release_check, "база_по_умолчанию", lambda: "v0"), \
                mock.patch.object(release_check, "быстрая_планка", lambda w: [{"gate": "набор", "status": "pass"}]), \
                mock.patch.object(release_check.gauntlet, "tree_fingerprint", lambda root=None: "д"), \
                mock.patch.object(release_check, "поломки_в_копиях",
                                  lambda ids, k, t, w: взято.setdefault("ids", ids) and len(ids)), \
                mock.patch.object(release_check.gauntlet, "_записать_вердикт",
                                  lambda в: взято.setdefault("в", в)):
            код, строка, запись = release_check.проверить("9.9.9", None, 2, "auto")
        self.assertEqual(код, 0, строка)
        всего = len(release_check.registry.прочитать(release_check.ROOT, "мутации")["mutations"])
        self.assertEqual(len(взято["ids"]), всего)
        м = взято["в"]["mutations"]
        self.assertEqual(м["executed"], м["registered"])


class ПоломкиВКопиях(unittest.TestCase):
    def test_пустая_правка_ничего_не_гоняет(self):
        with mock.patch.object(release_check.accept_wave, "copy_tree") as cp:
            self.assertEqual(release_check.поломки_в_копиях([], 4, "x", "auto"), 0)
        cp.assert_not_called()

    def test_выжившая_роняет_проверку(self):
        ответ = json.dumps({"gates": [{"gate": "мутации", "status": "fail",
                                       "survived": [{"id": "a.b"}], "executed": 1}]})

        class Процесс:
            def __init__(self, *a, stdout=None, **k):
                stdout.write(ответ)

            def poll(self):
                return 0

        with mock.patch.object(release_check.accept_wave, "copy_tree"), \
                mock.patch.object(release_check.subprocess, "Popen", Процесс), \
                mock.patch.object(release_check.gauntlet, "записать_карту"):
            with self.assertRaisesRegex(release_check.Стоп, "поломка выжила: a.b"):
                release_check.поломки_в_копиях(["a.b"], 2, "x", "auto")

    def test_карта_из_копий_сохраняется_и_при_отказе(self):
        """Обрыв проверки не должен стирать найденное: повтор идёт по карте."""
        ответ = json.dumps({"gates": [{"gate": "мутации", "status": "fail",
                                       "survived": [{"id": "a.b"}], "executed": 2,
                                       "map": {"c.d": {"tests": ["tests/t.py::x"]}}}]})

        class Процесс:
            def __init__(self, *a, stdout=None, **k):
                stdout.write(ответ)

            def poll(self):
                return 0

        with mock.patch.object(release_check.accept_wave, "copy_tree"), \
                mock.patch.object(release_check.subprocess, "Popen", Процесс), \
                mock.patch.object(release_check.gauntlet, "записать_карту") as зап:
            with self.assertRaises(release_check.Стоп):
                release_check.поломки_в_копиях(["a.b", "c.d"], 1, "x", "auto")
        self.assertTrue(any("c.d" in c[0][1] for c in зап.call_args_list))

    def test_без_карты_поровну(self):
        куски = release_check.разложить(["a", "b", "c", "d", "m1", "m2"], 2,
                                         {"m1": {}, "m2": {}})
        без = [sum(1 for i in к if i in "abcd") for к in куски]
        self.assertEqual(без, [2, 2])


class ПараллельныйНабор(unittest.TestCase):
    def test_по_умолчанию_один_процесс(self):
        with mock.patch.dict(os.environ, {gauntlet.WORKERS_ENV: ""}):
            self.assertNotIn("-n", gauntlet.pytest_всего("tests/"))

    def test_заказан_и_есть_xdist(self):
        with mock.patch.dict(os.environ, {gauntlet.WORKERS_ENV: "6"}), \
                mock.patch.object(gauntlet, "_xdist_есть", lambda: True):
            cmd = gauntlet.pytest_всего("tests/", "-q")
        self.assertEqual(cmd[-4:], ["-n", "6", "tests/", "-q"])

    def test_с_xdist_флаг_x_снимается(self):
        """`-n` вместе с `-x` зависал: воркеры не гаснут после первого падения."""
        with mock.patch.dict(os.environ, {gauntlet.WORKERS_ENV: "6"}), \
                mock.patch.object(gauntlet, "_xdist_есть", lambda: True):
            self.assertNotIn("-x", gauntlet.pytest_всего("tests/", "-q", "-x"))

    def test_заказ_не_протекает_в_дочерние_прогоны(self):
        """Иначе тесты, сами зовущие планку, гоняют `-n 10 -x` внутри поломки."""
        with mock.patch.dict(os.environ, {gauntlet.WORKERS_ENV: "10",
                                          gauntlet.BASELINE_ENV: "x"}):
            out = gauntlet._sh([sys.executable, "-c",
                                "import os;print(os.environ.get('%s','-'), os.environ.get('%s','-'))"
                                % (gauntlet.WORKERS_ENV, gauntlet.BASELINE_ENV)], 60)[1]
        self.assertEqual(out.split(), ["-", "-"])

    def test_заказан_без_xdist_не_ломает_вызов(self):
        """`-n` без xdist — ошибка вызова pytest, ворота прочли бы её как красный набор."""
        with mock.patch.dict(os.environ, {gauntlet.WORKERS_ENV: "auto"}), \
                mock.patch.object(gauntlet, "_xdist_есть", lambda: False):
            self.assertNotIn("-n", gauntlet.pytest_всего("tests/"))

    def test_мусор_в_числе_не_доходит_до_pytest(self):
        with mock.patch.dict(os.environ, {gauntlet.WORKERS_ENV: "8; rm"}), \
                mock.patch.object(gauntlet, "_xdist_есть", lambda: True):
            self.assertNotIn("-n", gauntlet.pytest_всего("tests/"))


class ПропавшийТестНеОбнуляетКарту(unittest.TestCase):
    def test_разбор_не_найденных(self):
        out = ("ERROR: not found: /к/tests/test_a.py::К::t_1\n"
               "(no match in any of [<UnitTestCase К>])\n"
               "ERROR: not found: tests/test_b.py::t_2\n")
        self.assertEqual(gauntlet._не_найдены(out, Path("/к")),
                         {"tests/test_a.py::К::t_1", "tests/test_b.py::t_2"})

    def test_выбывает_только_запись_с_пропавшим_тестом(self):
        """Код 4 от одного пропавшего теста прежде сносил карту куска целиком."""
        with tempfile.TemporaryDirectory() as d:
            корень = Path(d)
            (корень / "tests").mkdir()
            (корень / "tests" / "test_x.py").write_text(
                "def test_ok():\n    pass\n", "utf-8")
            (корень / "tests" / "test_y.py").write_text(
                "class Новый:\n    def test_gone(self):\n        pass\n", "utf-8")
            (корень / "f.py").write_text("x = 1\n", "utf-8")
            muts = [{"id": "a", "file": "f.py", "find": "x = 1", "replace": "x = 2"},
                    {"id": "b", "file": "f.py", "find": "x = 1", "replace": "x = 3"}]
            карта = {"a": {"tests": ["tests/test_x.py::test_ok"],
                           "anchor": gauntlet.якорь_поломки(muts[0])},
                     "b": {"tests": ["tests/test_y.py::Старый::test_gone"],
                           "anchor": gauntlet.якорь_поломки(muts[1])}}
            (корень / "data").mkdir()
            (корень / gauntlet.КАРТА_ПОЛОМОК).write_text(
                json.dumps({"mutations": карта}), "utf-8")
            вызовы = []

            def sh(cmd, timeout, env=None, cwd=None):
                тесты = [c for c in cmd if c.startswith("tests/")]
                вызовы.append(тесты)
                if any("Старый" in c for c in тесты):
                    return 4, f"ERROR: not found: {корень}/tests/test_y.py::Старый::test_gone\n"
                if тесты and len(тесты) <= 2 and "-x" not in cmd:
                    return 0, "1 passed"
                return 1, "FAILED tests/test_x.py::test_ok"
            with mock.patch.object(gauntlet, "_sh", sh), \
                    mock.patch.object(gauntlet, "_baseline", lambda k: None), \
                    mock.patch.object(gauntlet, "_write_progress", lambda *a: None), \
                    mock.patch.object(gauntlet, "purge_bytecode", lambda *a: None):
                v = gauntlet._mutate_all(muts, корень)
        self.assertEqual(v["map_runs"]["stale"], 1, v.get("map_runs"))
        self.assertEqual(v["map_runs"]["by_map"], 1, v.get("map_runs"))


class НоваяПоломкаСначалаТестыШага(unittest.TestCase):
    """Поломки без карты шли полным набором последовательно, около 25 минут
    каждая: шесть новых поломок волны 13 — часы. Сначала тесты её шага."""

    def test_поймана_тестами_шага_без_полного_набора(self):
        with tempfile.TemporaryDirectory() as d:
            корень = Path(d)
            (корень / "tests").mkdir()
            (корень / "tests" / "test_x.py").write_text("def test_ok():\n    pass\n", "utf-8")
            (корень / "f.py").write_text("x = 1\n", "utf-8")
            (корень / "data" / "waves").mkdir(parents=True)
            (корень / "data" / "waves" / "W1.S1.json").write_text(json.dumps(
                {"W1.S1": {"mutations": ["a"], "tests": ["tests/test_x.py"]}}), "utf-8")
            muts = [{"id": "a", "file": "f.py", "find": "x = 1", "replace": "x = 2",
                     "why": "w"}]
            вызовы = []

            def sh(cmd, timeout, env=None, cwd=None):
                вызовы.append(cmd)
                return 1, "FAILED tests/test_x.py::test_ok"
            with mock.patch.object(gauntlet, "_sh", sh), \
                    mock.patch.object(gauntlet, "_baseline", lambda k: None), \
                    mock.patch.object(gauntlet, "_write_progress", lambda *a: None), \
                    mock.patch.object(gauntlet, "purge_bytecode", lambda *a: None):
                v = gauntlet._mutate_all(muts, корень)
        self.assertEqual(v["caught"], 1)
        self.assertEqual(v["map_runs"].get("by_step"), 1, v["map_runs"])
        self.assertFalse(any("tests/" in c and "tests/test_x.py" not in c for c in вызовы),
                         "после поимки тестами шага всё равно шёл весь набор")


class БазовыйПрогонОдинРазНаДерево(unittest.TestCase):
    def test_совпал_отпечаток_набор_не_гоняется(self):
        with mock.patch.dict(os.environ, {gauntlet.BASELINE_ENV: "отпечаток-1"}), \
                mock.patch.object(gauntlet, "_ДЕРЕВО", "отпечаток-1"), \
                mock.patch.object(gauntlet, "_sh") as sh:
            self.assertIsNone(gauntlet._baseline(REPO))
        sh.assert_not_called()

    def test_чужой_отпечаток_набор_гоняется(self):
        with mock.patch.dict(os.environ, {gauntlet.BASELINE_ENV: "отпечаток-1"}), \
                mock.patch.object(gauntlet, "_ДЕРЕВО", "отпечаток-2"), \
                mock.patch.object(gauntlet, "_sh", return_value=(1, "FAILED tests/x.py::t")) as sh:
            self.assertIn("красный", gauntlet._baseline(REPO))
        sh.assert_called_once()

    def test_без_отпечатка_дерева_набор_гоняется(self):
        """Отпечаток не снят (None) — пустой заказ не должен совпасть с ним."""
        with mock.patch.dict(os.environ, {gauntlet.BASELINE_ENV: ""}), \
                mock.patch.object(gauntlet, "_ДЕРЕВО", None), \
                mock.patch.object(gauntlet, "_sh", return_value=(0, "1 passed")) as sh:
            self.assertIsNone(gauntlet._baseline(REPO))
        sh.assert_called_once()


if __name__ == "__main__":
    unittest.main()


class ПриёмкаВолныНаБыстрыхВоротах(unittest.TestCase):
    """`accept_wave.py N --fast`: те же быстрые ворота, что у выпуска."""

    def setUp(self):
        import accept_wave
        self.aw = accept_wave
        for имя, знач in (("load_wave", lambda n: (["w.a"], [])),
                          ("check_tests_exist", lambda t: None),
                          ("foreign_run", lambda: None),
                          ("tree_of_gauntlet", lambda: "дерево")):
            p = mock.patch.object(accept_wave, имя, знач)
            p.start()
            self.addCleanup(p.stop)

    def test_поломки_волны_и_правки_вместе(self):
        взяли = {}
        with mock.patch.object(release_check, "быстрая_планка", lambda w: []), \
                mock.patch.object(release_check, "база_по_умолчанию", lambda: "v0"), \
                mock.patch.object(release_check, "поломки_правки", lambda b: (["п.1"], 9)), \
                mock.patch.object(release_check, "поломки_в_копиях",
                                  lambda ids, k, t, w: взяли.setdefault("ids", ids) and 0):
            код, строка = self.aw.accept_fast(13, 4)
        self.assertEqual(код, 0, строка)
        self.assertEqual(взяли["ids"], ["п.1", "w.a"])
        self.assertIn("принята на быстрых воротах", строка)

    def test_красные_ворота_не_принимают(self):
        def красно(w):
            raise release_check.Стоп(1, "ворота «набор» — fail")
        with mock.patch.object(release_check, "быстрая_планка", красно):
            код, строка = self.aw.accept_fast(13, 4)
        self.assertEqual(код, 1)
        self.assertIn("не принята: ворота «набор»", строка)

    def test_флаг_известен(self):
        with mock.patch.object(self.aw, "accept_fast", return_value=(0, "ок")) as f:
            self.assertEqual(self.aw.main(["13", "--fast"]), 0)
        f.assert_called_once()
