#!/usr/bin/env python3
"""Во время сборки красное держит ход по счётчику, а не один раз (шаг W2.S5).

Прежнее решение «блокировка ровно одна на попытку закрытия» снято решением
владельца №11. Один блок на красном значил: модель закрывала ход со второго
захода, ничего не починив, и человек узнавал об этом из отчёта — или не
узнавал. Теперь во время сборки красное держит, пока дерево меняется и
попыток меньше трёх. На потолке ход отпускается, а «не починилось» ложится в
состояние прогона и видно в отчёте. Вне сборки всё как раньше.

Что здесь заперто, по буквам из задания:
  а) красный и повторная остановка во время сборки — блок;
  б) три красных захода с меняющимся деревом — третий отпускает, запись есть;
  в) дерево не менялось с прошлого блока — проверка не гоняется, запись есть;
  г) «тестов нет» до кода — блока нет;
  д) «тестов нет» во время сборки — блок один раз на состояние дерева;
  е) действующий итог сдачи — хук не держит даже на красном;
  ж) прямой зелёный прогон verify.py оставляет отпечаток, хук по нему молчит;
  з) бюджет хука меньше предела задания минимум на 30 секунд;
  и) тексты человеку без слов «гейт», «хук», «код возврата»;
  к) состояние собрано настоящими командами — и красное держит.

Песочница — настоящая раскладка плагина: инструменты и словарь скопированы,
подменён только verify.py. Подставка печатает тот же JSON, что настоящая
проверка (`attempt`, `gave_up`), и считает свои запуски: по счёту видно,
гонял ли хук набор.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402

GATE = PKG / "hooks" / "verify-gate.py"
HOOKS_JSON = PKG / "hooks" / "hooks.json"
PROGRESS = PKG / "tools" / "progress.py"
VERIFY = PKG / "tools" / "verify.py"

#: Слова, которых нет в текстах человеку. Английские — для второго языка.
ЖАРГОН_RU = ("гейт", "хук", "код возврата")
ЖАРГОН_EN = ("gate", "hook", "exit code")

#: Отпечаток подставки: меняется вместе с файлами проекта и не видит
#: свою бухгалтерию (`.superstack`) — как настоящий `_reuse_fingerprint`.
ОТПЕЧАТОК = (
    "def _reuse_fingerprint(project):\n"
    "    import hashlib, os\n"
    "    from pathlib import Path\n"
    "    h = hashlib.sha256()\n"
    "    for d, dirs, files in os.walk(str(project)):\n"
    "        dirs[:] = sorted(x for x in dirs if x != '.superstack')\n"
    "        for name in sorted(files):\n"
    "            f = Path(d) / name\n"
    "            h.update(('%s:%s' % (f, f.read_bytes())).encode())\n"
    "    return h.hexdigest()\n")


def _сейчас() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _загрузить(путь: Path, имя: str):
    спец = importlib.util.spec_from_file_location(имя, путь)
    модуль = importlib.util.module_from_spec(спец)
    sys.modules[имя] = модуль
    try:
        спец.loader.exec_module(модуль)
    finally:
        sys.modules.pop(имя, None)
    return модуль


class Песочница(unittest.TestCase):
    """Плагин во временной папке и проект рядом."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.state = base / "state"
        self.project = base / "project"
        self.project.mkdir()
        self.plug = base / "plug"
        (self.plug / "hooks").mkdir(parents=True)
        shutil.copytree(PKG / "tools", self.plug / "tools",
                        ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(PKG / "data", self.plug / "data")
        self.script = self.plug / "hooks" / "verify-gate.py"
        shutil.copy2(GATE, self.script)
        self.count = base / "verify-runs"
        self.run_dir = self.project / ".superstack"
        self.state_file = self.run_dir / "state.json"

    def tearDown(self):
        self.tmp.cleanup()

    # --- подставки ---------------------------------------------------------

    def stub(self, code: int) -> None:
        """Подставная проверка с отпечатком и счётчиком попыток.

        Попытка — номер запуска: дерево между запусками меняет сам тест, и
        так подставка ведёт себя как настоящий счётчик попыток.
        """
        src = ("import json, sys\n" + ОТПЕЧАТОК +
               'if __name__ == "__main__":\n'
               "    from pathlib import Path\n"
               f"    счёт = Path({str(self.count)!r})\n"
               "    n = int(счёт.read_text()) + 1 if счёт.exists() else 1\n"
               "    счёт.write_text(str(n))\n"
               f"    code = {code}\n"
               "    print(json.dumps({'status': {0: 'pass', 1: 'fail'}.get(code, 'absent'),\n"
               "                      'attempt': n, 'gave_up': code == 1 and n >= 3,\n"
               "                      'blockers': ['тесты: код возврата 1'],\n"
               "                      'evidence': [{'label': 'тесты', 'state': 'fail',\n"
               "                                    'cmd': 'make test'}],\n"
               "                      'next': 'починить: тесты (make test)'}))\n"
               "    sys.stderr.write('НЕ ПРОШЛО\\n  x тесты  (make test)\\n')\n"
               "    sys.exit(code)\n")
        (self.plug / "tools" / "verify.py").write_text(src, encoding="utf-8")

    def runs(self) -> int:
        return int(self.count.read_text()) if self.count.exists() else 0

    # --- состояние прогона -------------------------------------------------

    def build_state(self, tasks: bool = True, lang: "str | None" = None,
                    updated: str = "2000-01-01T00:00:00+00:00") -> None:
        """Подложенное состояние: план нарезан (есть задачи) или ещё нет."""
        self.run_dir.mkdir(exist_ok=True)
        pr = _загрузить(self.plug / "tools" / "progress.py", "ss_hold_progress")
        data = json.loads(json.dumps(pr.EMPTY))
        data["project"] = "проба"
        data["lang"] = lang
        if tasks:
            data["waves"] = {"1": [{"id": "01", "name": "форма заявок",
                                    "status": "waiting"}]}
        pr.save(self.state_file, data, now=updated)

    def result(self, verdict: str = "not_all") -> None:
        self.run_dir.mkdir(exist_ok=True)
        (self.run_dir / "result.json").write_text(json.dumps(
            {"schema": "superstack.result.v1", "verdict": verdict,
             "exit_code": 1, "reasons": [], "at": _сейчас()}), encoding="utf-8")

    def unfixed(self) -> list:
        try:
            data = json.loads(self.state_file.read_text("utf-8"))
        except (OSError, ValueError):
            return []
        return data.get("unfixed") or []

    def touch(self, n: int) -> None:
        (self.project / "src.py").write_text(f"x = {n}\n", encoding="utf-8")

    # --- запуск хука -------------------------------------------------------

    def gate(self, active: bool = False, session: str = "s1",
             script: "Path | None" = None, env_extra: "dict | None" = None):
        env = {**os.environ,
               "SUPERSTACK_STATE_DIR": str(self.state),
               "SUPERSTACK_PROJECT_DIR": str(self.project)}
        for k in ("SUPERSTACK_DISABLE", "SUPERSTACK_IGNORE_PAUSE",
                  "SUPERSTACK_GATE_TIMEOUT"):
            env.pop(k, None)
        env.update(env_extra or {})
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / "projects").write_text(str(self.project) + "\n",
                                             encoding="utf-8")
        вход = json.dumps({"session_id": session, "hook_event_name": "Stop",
                           "stop_hook_active": active, "cwd": str(self.project)})
        r = subprocess.run([sys.executable, str(script or self.script)],
                           input=вход, capture_output=True, text=True,
                           timeout=120, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else {}

    def assertBlocked(self, d: dict, why: str) -> None:
        self.assertEqual(d.get("decision"), "block", f"{why}: {d}")

    def assertReleased(self, d: dict, why: str) -> None:
        self.assertNotIn("decision", d, f"{why}: {d}")


class КрасноеВоВремяСборки(Песочница):

    def test_а_повторная_остановка_на_красном_во_время_сборки_держит(self):
        self.build_state()
        self.stub(1)
        self.touch(1)
        self.assertBlocked(self.gate(), "первая остановка на красном")
        self.touch(2)
        self.assertBlocked(self.gate(active=True),
                           "повторная остановка отпустила ход во время сборки")
        self.assertEqual(self.runs(), 2)

    def test_б_третий_красный_заход_отпускает_и_оставляет_запись(self):
        self.build_state()
        self.stub(1)
        self.touch(1)
        self.assertBlocked(self.gate(), "первый заход")
        self.touch(2)
        self.assertBlocked(self.gate(active=True), "второй заход")
        self.touch(3)
        третий = self.gate(active=True)
        self.assertReleased(третий, "на потолке попыток ход не отпущен")
        self.assertIn("systemMessage", третий,
                      "ход отпущен на красном, а человеку не сказали")
        self.assertEqual(self.runs(), 3)
        записи = self.unfixed()
        self.assertEqual(len(записи), 1, записи)
        self.assertEqual(записи[0]["attempts"], 3)
        self.assertTrue(записи[0]["what"].strip())
        self.assertFalse(записи[0].get("resolved"))

    def test_в_нетронутое_дерево_отпускается_без_прогона_и_с_записью(self):
        self.build_state()
        self.stub(1)
        self.touch(1)
        self.assertBlocked(self.gate(), "первый заход")
        второй = self.gate(active=True)
        self.assertReleased(второй, "дерево не менялось, а ход держится")
        self.assertEqual(self.runs(), 1, "набор прогнали второй раз на том же дереве")
        self.assertIn("systemMessage", второй)
        self.assertEqual(len(self.unfixed()), 1, "отпуск на красном без записи")
        # Следующая остановка на том же дереве — запись не дублируется.
        self.gate(active=True)
        self.assertEqual(len(self.unfixed()), 1, self.unfixed())
        self.assertEqual(self.runs(), 1)

    def test_вне_сборки_повторная_остановка_отпускает_как_раньше(self):
        self.stub(1)
        self.touch(1)
        self.assertBlocked(self.gate(), "вне сборки первый заход")
        self.touch(2)
        self.assertReleased(self.gate(active=True), "вне сборки второй заход")
        self.assertEqual(self.runs(), 1)

    def test_зелёный_прогон_закрывает_запись(self):
        self.build_state()
        self.stub(1)
        self.touch(1)
        self.gate()
        self.gate(active=True)
        self.assertEqual(len(self.unfixed()), 1)
        self.stub(0)
        self.touch(2)
        self.assertReleased(self.gate(), "зелёная проверка держит ход")
        записи = self.unfixed()
        self.assertEqual(len(записи), 1)
        self.assertTrue(записи[0].get("resolved"),
                        "зелёный прогон не закрыл «не починилось»")


class БезОтветаПроверки(Песочница):

    def test_г_тестов_нет_до_кода_не_держит(self):
        self.build_state(tasks=False)
        self.stub(2)
        d = self.gate()
        self.assertReleased(d, "до нарезки плана «тестов нет» держит ход")
        self.assertIn("systemMessage", d)

    def test_д_тестов_нет_во_время_сборки_держит_один_раз_на_дерево(self):
        self.build_state()
        self.stub(2)
        self.touch(1)
        первый = self.gate()
        self.assertBlocked(первый, "во время сборки «тестов нет» не держит")
        self.assertIn("verify.py", первый.get("reason", ""),
                      "просьба запустить проверку не названа")
        второй = self.gate(active=True)
        self.assertReleased(второй, "на том же дереве держит второй раз")
        self.assertEqual(self.runs(), 1)
        self.touch(2)
        self.assertBlocked(self.gate(active=True),
                           "новое дерево — снова один блок")

    def test_таймаут_во_время_сборки_держит_один_раз(self):
        self.build_state()
        (self.plug / "tools" / "verify.py").write_text(
            "import time\n" + ОТПЕЧАТОК +
            'if __name__ == "__main__":\n    time.sleep(30)\n', encoding="utf-8")
        self.touch(1)
        быстро = {"SUPERSTACK_GATE_TIMEOUT": "2"}
        self.assertBlocked(self.gate(env_extra=быстро), "таймаут не держит")
        self.assertReleased(self.gate(active=True, env_extra=быстро),
                            "таймаут на том же дереве держит второй раз")


class ПослеИтога(Песочница):

    def test_е_действующий_итог_гасит_держание(self):
        self.build_state()
        self.result()
        self.stub(1)
        self.touch(1)
        self.assertReleased(self.gate(), "после сдачи хук держит красное")
        self.assertReleased(self.gate(active=True), "после сдачи хук держит")

    def test_устаревший_итог_возвращает_держание(self):
        self.result()
        self.build_state(updated="2999-01-01T00:00:00+00:00")
        self.stub(1)
        self.touch(1)
        self.assertBlocked(self.gate(), "новая работа после сдачи не держится")


class Бюджет(unittest.TestCase):

    def test_з_бюджет_меньше_предела_задания_на_30_секунд(self):
        cfg = json.loads(HOOKS_JSON.read_text("utf-8"))
        сроки = [h["timeout"] for e in cfg["hooks"]["Stop"] for h in e["hooks"]
                 if "verify-gate.py" in h["command"]]
        self.assertEqual(len(сроки), 1, сроки)
        бюджет = int(re.search(r"^БЮДЖЕТ = (\d+)", GATE.read_text("utf-8"),
                               re.M).group(1))
        self.assertLessEqual(бюджет + 30, сроки[0],
                             f"бюджет {бюджет} с, предел задания {сроки[0]} с")


class ТекстыЧеловеку(Песочница):

    def сообщения(self) -> list:
        out = []
        self.stub(2)
        out.append(self.gate(session="a"))
        out.append(self.gate(active=True, session="b"))
        self.stub(3)
        out.append(self.gate(session="c"))
        self.build_state()
        self.stub(1)
        for n in range(3):
            self.touch(n)
            out.append(self.gate(active=n > 0, session="d"))
        return [d["systemMessage"] for d in out if "systemMessage" in d]

    def test_и_в_текстах_человеку_нет_жаргона(self):
        тексты = self.сообщения()
        self.assertGreaterEqual(len(тексты), 4, тексты)
        for т in тексты:
            for слово in ЖАРГОН_RU:
                self.assertNotIn(слово, т.lower(), т)

    def test_и_словарь_хука_без_жаргона_на_обоих_языках(self):
        data = json.loads((PKG / "data" / "plain-ru.json").read_text("utf-8"))
        ru = {k: v for k, v in data["tools"]["map"].items() if k.startswith("gate_")}
        en = data["en"]["tools"]
        self.assertGreaterEqual(len(ru), 5, ru)
        for k, v in ru.items():
            self.assertTrue(en.get(k), f"нет английской пары для {k}")
            for слово in ЖАРГОН_RU:
                self.assertNotIn(слово, v.lower(), k)
            for слово in ЖАРГОН_EN:
                self.assertNotIn(слово, en[k].lower(), k)

    def test_язык_берётся_из_состояния(self):
        self.build_state(lang="en")
        self.stub(1)
        self.touch(1)
        self.gate()
        d = self.gate(active=True)
        self.assertReleased(d, "на нетронутом дереве держит")
        self.assertNotRegex(d["systemMessage"], "[а-яё]",
                            "человек с английским получил русский текст")


class ЗелёныйОтпечатокПишетПроверка(unittest.TestCase):
    """ж) Строитель сам прогнал набор — хук на закрытии второй раз не гоняет."""

    @unittest.skipIf(shutil.which("git") is None, "нет git: отпечатка нет")
    def test_ж_прямой_зелёный_прогон_оставляет_отпечаток_для_хука(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        project, state = base / "project", base / "state"
        project.mkdir()
        журнал = base / "runs.log"
        (project / "Makefile").write_text(
            f"test:\n\t@echo прогон >> {журнал}\n", encoding="utf-8")
        for args in (["init", "-q"], ["add", "-A"],
                     ["-c", "user.email=t@t", "-c", "user.name=t", "commit",
                      "-q", "-m", "снимок"]):
            subprocess.run(["git", *args], cwd=str(project), check=True,
                           capture_output=True, timeout=60)
        (project / ".superstack").mkdir()
        env = {**os.environ, "SUPERSTACK_STATE_DIR": str(state),
               "SUPERSTACK_IGNORE_PAUSE": "1",
               "SUPERSTACK_VERIFY_STATE": str(base / "attempts.json"),
               "SUPERSTACK_PROJECT_DIR": str(project)}
        env.pop("SUPERSTACK_DISABLE", None)
        прямой = subprocess.run([sys.executable, str(VERIFY), str(project)],
                                capture_output=True, text=True, timeout=300,
                                env=env)
        if прямой.returncode != 0:
            self.skipTest(f"проверка проекта не зелёная на этой машине: "
                          f"{прямой.stderr[-300:]}")
        self.assertEqual(журнал.read_text("utf-8").count("прогон"), 1)
        следы = list((state / "gate-green").glob("*.fp"))
        self.assertEqual(len(следы), 1, "прямой зелёный прогон не оставил отпечатка")

        state.mkdir(exist_ok=True)
        (state / "projects").write_text(str(project) + "\n", encoding="utf-8")
        r = subprocess.run([sys.executable, str(GATE)], input=json.dumps(
            {"session_id": "z", "hook_event_name": "Stop",
             "stop_hook_active": False, "cwd": str(project)}),
            capture_output=True, text=True, timeout=300, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("decision", r.stdout)
        self.assertEqual(журнал.read_text("utf-8").count("прогон"), 1,
                         "хук прогнал набор второй раз поверх зелёного")


class ЦепочкаНастоящимиКомандами(Песочница):
    """к) Состояние собрано командами записи хода работ, а не подложено."""

    def progress(self, *args: str) -> None:
        r = subprocess.run([sys.executable, str(PROGRESS), args[0],
                            str(self.state_file), *args[1:]],
                           capture_output=True, text=True, timeout=60,
                           env={**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1"})
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_к_красное_держит_на_состоянии_из_настоящих_команд(self):
        self.run_dir.mkdir()
        self.progress("init", "проба")
        self.progress("phase", "Пишем код", "исполнитель")
        self.progress("task", "01", "форма заявок", "--wave", "1",
                      "--status", "waiting")
        self.stub(1)
        self.touch(1)
        self.assertBlocked(self.gate(), "первый заход")
        self.touch(2)
        self.assertBlocked(self.gate(active=True),
                           "красное отпущено на состоянии настоящей сборки")


if __name__ == "__main__":
    unittest.main()
