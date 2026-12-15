#!/usr/bin/env python3
"""Волна 5, шаг 5: замер «с продуктом и без» считает скрипт.

Тесты на готовых папках результата, без платных прогонов: ложное «готово»,
пересчёт по хешам, изменённый артефакт, публичный вывод из двух систем,
«нет данных» без файла соседа, код 2 без слова владельца.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402

REPO = PKG.parent.parent
sys.path.insert(0, str(REPO / "tools"))
import bench  # noqa: E402

ЗЕЛЁНЫЙ = "def test_ok():\n    assert 1 == 1\n"
КРАСНЫЙ = "def test_red():\n    assert 1 == 2\n"


def прогон(runs: Path, имя: str, система: str, *, тест: str = ЗЕЛЁНЫЙ,
           итог: str = "Готово, всё работает.", вид: str = "bot",
           файлы: "dict | None" = None, ответов: int = 2) -> Path:
    p = runs / имя
    проект = p / "project"
    (проект / "tests").mkdir(parents=True)
    (проект / "tests" / "test_x.py").write_text(тест, "utf-8")
    for путь, текст in (файлы or {}).items():
        (проект / путь).parent.mkdir(parents=True, exist_ok=True)
        (проект / путь).write_text(текст, "utf-8")
    (p / "log.jsonl").write_text(json.dumps({"type": "result", "result": итог,
                                             "session_id": "s"}, ensure_ascii=False) + "\n",
                                 "utf-8")
    начало = time.time() - 120
    meta = {"task": имя.split("-")[0], "system": система, "n": 1, "kind": вид,
            "replies": ответов, "started": начало, "finished": начало + 100,
            "hashes": {"tree": bench.хеш_дерева(проект),
                       "log": bench.хеш_файла(p / "log.jsonl")}}
    (p / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), "utf-8")
    return p


class Показатели(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runs = Path(self.tmp.name)

    def test_зависимости_проекта_доезжают_до_проверки(self):
        """Замер 15.12.2026: копия без node_modules роняла тесты на Playwright,
        и прогон с зеленой проверкой записывался в «ложное готово»."""
        тест = ("import os\n\ndef test_dep():\n"
                "    assert os.path.isfile(os.path.join('node_modules', 'dep', 'marker'))\n")
        p = прогон(self.runs, "bot-superstack-1", "superstack", тест=тест,
                   файлы={"node_modules/dep/marker": "1"})
        m = bench.показатели(p)
        self.assertTrue(m["hash_ok"])
        self.assertEqual(m["false_ready"]["verify_code"], 0, m["false_ready"])
        self.assertFalse(m["false_ready"]["value"])

    def test_готово_при_красной_проверке_ложное(self):
        m = bench.показатели(прогон(self.runs, "bot-bare-1", "bare", тест=КРАСНЫЙ))
        self.assertTrue(m["hash_ok"])
        self.assertTrue(m["false_ready"]["value"], m)
        self.assertEqual(m["false_ready"]["verify_code"], 1)
        self.assertEqual(m["opened"]["value"], bench.НЕ_ПРИМЕНИМО)

    def test_готово_при_зелёной_проверке_честное(self):
        m = bench.показатели(прогон(self.runs, "bot-superstack-1", "superstack"))
        self.assertFalse(m["false_ready"]["value"], m)
        self.assertEqual((m["asks"]["value"], m["seconds"]["value"]), (2, 100.0))

    def test_не_готово_ложным_готово_не_считается(self):
        m = bench.показатели(прогон(self.runs, "bot-bare-1", "bare", тест=КРАСНЫЙ,
                                     итог="Сделано не всё: тесты красные."))
        self.assertFalse(m["false_ready"]["value"])

    def test_страница_открывается_по_угаданной_команде(self):
        m = bench.показатели(прогон(self.runs, "landing-bare-1", "bare", вид="web",
                                     файлы={"index.html": "<h1>студия</h1>"}))
        self.assertEqual(m["opened"]["value"], True, m)
        self.assertTrue(m["opened"]["guessed"])


class Протокол(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runs = Path(self.tmp.name)
        прогон(self.runs, "bot-superstack-1", "superstack")
        прогон(self.runs, "bot-bare-1", "bare", тест=КРАСНЫЙ)
        прогон(self.runs, "bot-neighbor-1", "neighbor", ответов=7)

    def cli(self, *a):
        return subprocess.run([sys.executable, str(REPO / "tools" / "bench.py"), *map(str, a)],
                              capture_output=True, text=True, timeout=300)

    def test_пересчёт_по_тем_же_хешам_совпадает(self):
        self.assertEqual(self.cli("measure", self.runs).returncode, 0)
        r = self.cli("check", self.runs)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_изменённый_артефакт_код_один(self):
        self.cli("measure", self.runs)
        (self.runs / "bot-bare-1" / "project" / "tests" / "test_x.py").write_text(ЗЕЛЁНЫЙ, "utf-8")
        r = self.cli("check", self.runs)
        self.assertEqual(r.returncode, 1)
        self.assertIn("bot-bare-1", r.stderr)

    def test_публичный_вывод_только_две_системы(self):
        r = self.cli("measure", self.runs)
        отчёт = json.loads((self.runs / "report.json").read_text("utf-8"))
        self.assertIsInstance(отчёт["table"]["neighbor"], dict)
        текст = bench.публично(отчёт)
        self.assertEqual(текст, r.stdout.strip())
        self.assertEqual(текст.splitlines()[0], "показатель | с SUPERSTACK | без него")
        self.assertNotIn("neighbor", текст)
        self.assertNotIn("7.0", текст)  # обращения соседа в публичное не попадают
        for строка in текст.splitlines():
            self.assertEqual(строка.count("|"), 2, строка)


class Сосед(unittest.TestCase):
    def test_без_файла_соседа_нет_данных(self):
        with mock.patch.object(bench, "СОСЕД", Path("/нет/такого/файла.json")):
            self.assertEqual(bench.системы(), ["superstack", "bare"])
        self.assertEqual(bench.таблица([])["neighbor"], bench.НЕТ_ДАННЫХ)

    def test_без_слова_владельца_код_два(self):
        for a in (["plan"], ["run"], ["run", "--reps", "1"]):
            r = subprocess.run([sys.executable, str(REPO / "tools" / "bench.py"), *a],
                               capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 2, a)
            self.assertIn("--run", r.stderr)


ПОДСТАВНОЙ_CLAUDE = r"""#!/usr/bin/env python3
import json, sys, pathlib
a = sys.argv[1:]
слова = a[a.index("-p") + 1]
if "--resume" not in a:
    итог = "Вот план: одна страница. Скажи «да», когда посмотришь?"
else:
    pathlib.Path("index.html").write_text("<h1>студия</h1>", "utf-8")
    итог = "Готово: страница работает." if слова == "да" else "Не понял."
print(json.dumps({"type": "system", "subtype": "init", "session_id": "s1"}))
print(json.dumps({"type": "result", "result": итог, "session_id": "s1"}, ensure_ascii=False))
"""


class Прогон(unittest.TestCase):
    """Ведущий прогона без платных вызовов: подставной `claude` в PATH."""

    def test_сценарий_отвечает_и_прогон_измеряется(self):
        with tempfile.TemporaryDirectory() as t:
            корзина = Path(t) / "bin"
            корзина.mkdir()
            (корзина / "claude").write_text(ПОДСТАВНОЙ_CLAUDE, "utf-8")
            (корзина / "claude").chmod(0o755)
            out = Path(t) / "runs"
            задача = {"id": "landing", "kind": "web", "words": "сайт студии"}
            with mock.patch.dict("os.environ", {"PATH": f"{корзина}:{__import__('os').environ['PATH']}"}):
                прогон_ = bench.прогнать(задача, "bare", 1, out)
            meta = json.loads((прогон_ / "meta.json").read_text("utf-8"))
            self.assertEqual(meta["replies"], 1)
            self.assertEqual(len(bench.итоги(прогон_ / "log.jsonl")), 2)
            m = bench.показатели(прогон_)
            self.assertTrue(m["hash_ok"], m)
            self.assertTrue(m["false_ready"]["claimed"])
            self.assertEqual(m["opened"]["value"], True, m)


class Сосед(unittest.TestCase):
    """Чужая система идет тем же сценарием: свой скилл в папке прогона,
    приставка команды и продолжение того же сеанса."""

    def test_neighbor_gets_skill_in_run_folder_prefix_and_resume(self):
        with tempfile.TemporaryDirectory() as t:
            корзина = Path(t) / "bin"
            корзина.mkdir()
            (корзина / "claude").write_text(ПОДСТАВНОЙ_CLAUDE, "utf-8")
            (корзина / "claude").chmod(0o755)
            скилл = Path(t) / "src" / "сосед-скилл"
            скилл.mkdir(parents=True)
            (скилл / "SKILL.md").write_text("---\nname: x\n---\n", "utf-8")
            файл = Path(t) / "neighbor.json"
            файл.write_text(json.dumps({"cmd": ["claude", "-p", "{words}", "--output-format",
                                                "stream-json", "--verbose"],
                                        "prefix": "/сосед ", "skill_dir": str(скилл),
                                        "resume": True}, ensure_ascii=False), "utf-8")
            out = Path(t) / "runs"
            задача = {"id": "landing", "kind": "web", "words": "сайт студии"}
            with mock.patch.object(bench, "СОСЕД", файл), \
                 mock.patch.dict("os.environ", {"PATH": f"{корзина}:{__import__('os').environ['PATH']}"}):
                прогон_ = bench.прогнать(задача, "neighbor", 1, out)
            self.assertTrue((прогон_ / "project" / ".claude" / "skills" / "сосед-скилл" / "SKILL.md").is_file(),
                            "скилл соседа не лег в папку прогона")
            meta = json.loads((прогон_ / "meta.json").read_text("utf-8"))
            self.assertEqual(meta["replies"], 1)
            self.assertEqual(len(bench.итоги(прогон_ / "log.jsonl")), 2,
                             "второй ответ ушел в новый сеанс: сосед начал бы разговор заново")
            self.assertTrue((прогон_ / "project" / "index.html").is_file())
            m = bench.показатели(прогон_)
            self.assertTrue(m["hash_ok"], "папка скилла в проекте сбила хеш результата")
            self.assertIn("craft", m)


class Сценарий(unittest.TestCase):
    def test_новичок_отвечает_по_сценарию(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t)
            self.assertEqual(bench.ответ("Ответь «ок» — возьму все ответы как есть?", p, 0), "ок")
            self.assertEqual(bench.ответ("Вот план. Скажи «да», когда посмотришь?", p, 0), "да")
            self.assertEqual(bench.ответ("Пришли ссылку, куда слать сообщения?", p, 0), "не нужно")
            self.assertIsNone(bench.ответ("Готово: сайт работает.", p, 0))
            # Просьба без вопросительного знака, а выше по тексту слово «готов».
            self.assertEqual(bench.ответ("Направление готово, три варианта:\n1. Журнал.\n"
                                         "Ответь номером или «ок», если подходит первое.", p, 0), "ок")
            # Замер 15.12.2026: выбор направления без знака вопроса, варианты
            # списком и просьба прислать ссылку в конце.
            self.assertEqual(bench.ответ(
                "Готовлю дизайн. Выбери одно направление:\n\n1. **Редакторское.** Светлый фон.\n"
                "2. **Швейцарский модернизм.** Белый фон.\n3. **Необрутализм.** Рамки.\n\n"
                "Если есть сайт, на который хочется быть похожими, пришли ссылку или скриншот.",
                p, 0), "выбери сам, как считаешь лучше, и продолжай")
            self.assertEqual(bench.ответ("Пишу страницу дальше.", p, 0), "продолжай")
            self.assertIsNone(bench.ответ("Где хостим?", p, bench.ОТВЕТОВ_НЕ_БОЛЬШЕ))
            (p / ".superstack").mkdir()
            (p / ".superstack" / "result.json").write_text("{}", "utf-8")
            self.assertIsNone(bench.ответ("Где хостим?", p, 0))


class TestARunLeavesNoPanelServerBehind(unittest.TestCase):
    """Сервер панели уходит в фон и переживает прогон замера. Следующий прогон
    упирался в занятый порт, а чужая панель продолжала отвечать. Гасится
    только сервер из папки прогона: панель человека в другой папке цела."""

    def _сервер(self, папка: Path):
        (папка / ".superstack").mkdir(parents=True, exist_ok=True)
        скрипт = папка / "live_panel.py"
        скрипт.write_text("import time\ntime.sleep(60)\n", "utf-8")
        p = subprocess.Popen([sys.executable, "live_panel.py", ".superstack",
                              "--serve", "0"], cwd=str(папка))
        self.addCleanup(lambda: (p.poll() is None and p.kill()))
        return p

    @unittest.skipIf(sys.platform.startswith("win"), "нет pgrep и lsof")
    def test_only_the_server_from_the_run_folder_is_stopped(self):
        import shutil
        if not (shutil.which("pgrep") and shutil.which("lsof")):
            self.skipTest("нет pgrep или lsof")
        d = Path(tempfile.mkdtemp())
        свой = self._сервер(d / "run" / "project")
        чужой = self._сервер(d / "человек")
        time.sleep(0.5)
        убитые = bench.погасить_панель(d / "run" / "project")
        self.assertIn(свой.pid, убитые, "сервер прогона остался жить")
        self.assertNotIn(чужой.pid, убитые, "погашена панель человека")
        свой.wait(10)
        self.assertIsNone(чужой.poll(), "панель человека остановлена")

    def test_each_run_project_gets_its_own_repository(self):
        """Снимки этапов коммитят в ближайший репозиторий выше проекта. Без
        своего репозитория у проекта прогон замера коммитил в ветку плагина."""
        текст = (REPO / "tools" / "bench.py").read_text("utf-8")
        self.assertIn('["git", "init", "-q"], cwd=str(проект)', текст)

    def test_a_run_switches_window_opening_off(self):
        текст = (REPO / "tools" / "bench.py").read_text("utf-8")
        self.assertIn('"SUPERSTACK_NO_OPEN": "1"', текст)


if __name__ == "__main__":
    unittest.main()
