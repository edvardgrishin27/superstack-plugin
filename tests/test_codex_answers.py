#!/usr/bin/env python3
"""Слова человека доходят до журнала на Codex и на Windows.

Живой случай 30.12.2026 (Codex, Windows): приемка не закрылась. Ответы из
формы Codex не записались, чат был открыт папкой выше проекта, а проверка
проекта не могла запустить npm. Журнал при этом обязан остаться честным:
слова модели и «да» из чужого разговора в него не попадают."""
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
from paths import PKG  # noqa: E402

sys.path.insert(0, str(PKG / "tools"))
import host  # noqa: E402

ЛИШНИЕ = ("CLAUDECODE", "CLAUDE_PROJECT_DIR", "SUPERSTACK_STATE_DIR", "SUPERSTACK_HOST",
          "SUPERSTACK_DISABLE", "SUPERSTACK_PROJECT_DIR", "SUPERSTACK_HOOK_CWD",
          "CODEX_SESSION_ID", "CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID", "PLUGIN_ROOT",
          "PYTHONUTF8", "PYTHONIOENCODING")


class Чат(unittest.TestCase):
    """Проект «портал» лежит внутри папки, в которой открыт чат."""

    CODEX = True

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        база = Path(self.tmp.name).resolve()
        self.дом = база / "home"
        self.дом.mkdir()
        self.выше = база / "работа"
        self.портал = self._проект("портал")

    def _проект(self, имя: str) -> Path:
        p = self.выше / имя
        (p / ".superstack").mkdir(parents=True)
        self.пуск("enable.py", ".", cwd=p, чат="")
        return p

    def env(self, чат: str = "", хук: bool = False) -> dict:
        e = {k: v for k, v in os.environ.items() if k not in ЛИШНИЕ}
        e.update({"HOME": str(self.дом), "USERPROFILE": str(self.дом),
                  "PYTHONDONTWRITEBYTECODE": "1", "SUPERSTACK_IGNORE_PAUSE": "1"})
        if not self.CODEX:
            e["CLAUDECODE"] = "1"
            if чат and not хук:
                e["CLAUDE_CODE_SESSION_ID"] = чат
        elif хук:
            e["PLUGIN_ROOT"] = str(PKG)
        else:
            e["CODEX_SESSION_ID"] = чат or "chat-setup"
        return e

    def пуск(self, имя: str, *a, cwd: "Path | None" = None, чат: str = "chat-1"):
        return subprocess.run([sys.executable, str(PKG / "tools" / имя), *map(str, a)],
                              capture_output=True, timeout=60, cwd=str(cwd or self.портал),
                              env=self.env(чат))

    def хук(self, событие: dict, чат: str = "chat-1", cwd: "Path | None" = None):
        вход = {"session_id": чат, "cwd": str(cwd or self.выше), **событие}
        p = subprocess.run([sys.executable, str(PKG / "hooks" / "said-record.py")],
                           input=json.dumps(вход, ensure_ascii=False).encode("utf-8"),
                           capture_output=True, timeout=60, cwd=str(cwd or self.выше),
                           env=self.env(хук=True))
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""))

    def сказал(self, текст: str, **k):
        self.хук({"hook_event_name": "UserPromptSubmit", "prompt": текст}, **k)

    def форма(self, ответы: dict, имя: str = "request_user_input", вопросы=(), **k):
        self.хук({"hook_event_name": "PostToolUse", "tool_name": имя,
                  "tool_input": {"questions": list(вопросы)},
                  "tool_response": json.dumps(
                      {"answers": {i: {"answers": v} for i, v in ответы.items()}},
                      ensure_ascii=False)}, **k)

    def слышно(self, цитата: str, проект: "Path | None" = None, cwd: "Path | None" = None) -> bool:
        # Проверка идет из другого чата: сама она связь этого чата не ставит.
        p = self.пуск("said.py", "has", проект or self.портал, цитата, cwd=cwd, чат="chat-check")
        self.assertIn(p.returncode, (0, 1), p.stderr)
        return p.returncode == 0

    def план(self, проект: "Path | None" = None, чат: str = "chat-1"):
        p = self.пуск("said.py", "plan-shown", ".", cwd=проект or self.портал, чат=чат)
        self.assertEqual(p.returncode, 0, p.stderr)


class ФормаCodex(Чат):
    def test_ответ_из_формы_записан(self):
        self.форма({"norma": ["Восемь часов (Recommended)"]}, cwd=self.портал)
        self.assertTrue(self.слышно("Восемь часов"))

    def test_свои_слова_записаны_без_служебной_приставки(self):
        self.форма({"norma": ["None of the above", "user_note: считай по сменам"]},
                   имя="message_use" "r__request_" "user_input", cwd=self.портал)
        self.assertTrue(self.слышно("считай по сменам"))
        self.assertFalse(self.слышно("user_note"))

    def test_тайный_ответ_не_записан(self):
        self.форма({"key": ["синий-слон-42"], "ok": ["да, ставь"]}, cwd=self.портал,
                   вопросы=[{"id": "key", "question": "Пароль?", "isSecret": True},
                            {"id": "ok", "question": "Ставить?"}])
        self.assertFalse(self.слышно("синий-слон-42"))
        self.assertTrue(self.слышно("да, ставь"))

    def test_сам_вызов_отложенной_формы_не_ответ(self):
        self.форма({"q": ["да"]}, имя="request_" "user_inp" "ut_async", cwd=self.портал)
        self.assertFalse(self.слышно("да"))

    def test_хук_объявлен_на_форму(self):
        d = json.loads((PKG / "hooks" / "hooks.json").read_text("utf-8"))["hooks"]
        self.assertIn("request_user_input", d["PostToolUse"][0]["matcher"].split("|"))

    def test_отложенная_форма_ответ_записан_а_вопрос_нет(self):
        тело = [{"questionItemId": "a", "question": "Снять экспорт в PDF?", "answer": "нет, оставь"},
                {"questionItemId": "b", "question": "Норма времени?", "answer": "восемь часов"}]
        for перед in ("", "# Context from my IDE setup:\n\n## Open tabs:\n- тайна.py\n"
                          "\n## My request for Codex:\n"):
            self.сказал(перед + "<send_user_message_question_reply>\n"
                        + json.dumps(тело, ensure_ascii=False)
                        + "\n</send_user_message_question_reply>", cwd=self.портал)
        self.assertTrue(self.слышно("нет, оставь"))
        self.assertTrue(self.слышно("восемь часов"))
        self.assertFalse(self.слышно("Снять экспорт в PDF"), "вопрос модели записан словами человека")
        self.assertFalse(self.слышно("тайна.py"))

    def test_сломанная_обертка_не_пишется(self):
        self.сказал("<send_user_message_question_reply>{\"question\": \"да\"", cwd=self.портал)
        self.assertFalse(self.слышно("да"))

    def test_сведения_о_редакторе_не_слова_человека(self):
        self.сказал("# Context from my IDE setup:\n\n## Open tabs:\n- тайна.py\n"
                    "\n## My request for Codex:\nпоправь подвал", cwd=self.портал)
        self.assertTrue(self.слышно("поправь подвал"))
        self.assertFalse(self.слышно("тайна.py"))


class ЧатВышеПроекта(Чат):
    def test_после_показа_плана_слова_доходят(self):
        self.план()
        self.сказал("да, план годится")
        self.форма({"norma": ["Восемь часов"]})
        self.assertTrue(self.слышно("да, план годится"))
        self.assertTrue(self.слышно("Восемь часов"))
        self.assertEqual(self.пуск("said.py", "plan-ok", ".", "да, план годится").returncode, 0)

    def test_чужой_разговор_в_той_же_папке_не_согласие(self):
        self.план()
        self.сказал("да, удаляй", чат="chat-2")
        self.assertFalse(self.слышно("да, удаляй"))

    def test_слова_идут_в_тот_проект_о_котором_спросили_последним(self):
        второй = self._проект("витрина")
        self.план()
        self.план(второй)
        for p, когда in ((self.портал, 1_000), (второй, 2_000)):
            f = p / ".superstack" / "host" / "chats" / "chat-1"
            if f.is_file():
                os.utime(f, (когда, когда))
        self.сказал("да, витрина годится")
        self.assertTrue(self.слышно("да, витрина годится", второй))
        self.assertFalse(self.слышно("да, витрина годится"))

    def test_новый_чат_после_отказа_переспрашивает_и_слышит(self):
        """Прогон начали в другом чате: первая сверка отвечает «таких слов
        нет», и ответ на повторный вопрос уже доходит."""
        self.сказал("норма восемь часов", чат="chat-9")
        p = self.пуск("said.py", "has", ".", "норма восемь часов", чат="chat-9")
        self.assertEqual(p.returncode, 1)
        self.сказал("норма восемь часов", чат="chat-9")
        self.assertTrue(self.слышно("норма восемь часов"))

    def test_сверка_находит_журнал_из_папки_выше(self):
        self.сказал("поправь подвал", cwd=self.портал)
        self.assertTrue(self.слышно("поправь подвал", cwd=self.выше))

    def test_связь_не_уводит_наружу(self):
        self.план()
        другая = self.выше.parent / "другое"
        другая.mkdir()
        self.сказал("да, годится", cwd=другая)
        self.assertFalse(self.слышно("да, годится"))


class ЧатВышеПроектаВClaude(ЧатВышеПроекта):
    CODEX = False


class ПоискПодПапкойЧата(unittest.TestCase):
    def test_домашняя_папка_не_обходится(self):
        with tempfile.TemporaryDirectory() as t:
            дом = Path(t).resolve()
            (дом / "проект").mkdir()
            with mock.patch.object(Path, "home", return_value=дом):
                self.assertEqual(host._папки_под(дом), [])
            self.assertEqual([p.name for p in host._папки_под(дом)], ["проект"])

    def test_обход_конечен_и_не_ходит_в_чужое(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(host, "ПРЕДЕЛ_ПАПОК", 5):
            корень = Path(t).resolve()
            for i in range(9):
                (корень / f"p{i}").mkdir()
            (корень / "node_modules").mkdir()
            self.assertEqual(len(host._папки_под(корень)), 5)

    def test_номер_чата_не_путь(self):
        for плохой in ("../../x", "a/b", "", None, ".", "a\\b"):
            self.assertEqual(host._имя_чата(плохой), "")


class РусскийТекстНаWindows(Чат):
    def env(self, чат: str = "", хук: bool = False) -> dict:
        # Так читает вход Python до 3.15 на русской Windows.
        return {**super().env(чат, хук), **({"PYTHONIOENCODING": "cp1251"} if хук else {})}

    def test_слова_читаются_в_utf8_при_любой_кодировке_системы(self):
        self.сказал("да, Иван согласен", cwd=self.портал)
        self.assertTrue(self.слышно("да, Иван согласен"))


class КомандыНаWindows(unittest.TestCase):
    def test_чужие_байты_в_выводе_не_роняют_проверку(self):
        import bar
        import prove_tests
        import verify
        код = "import sys; sys.stdout.buffer.write(b'\\xff\\x98 1 passed')"
        питон = [sys.executable, "-c", код]
        with tempfile.TemporaryDirectory() as t:
            r = verify._run(verify.Check("npm:test", "тесты", tuple(питон), ""), Path(t))
            self.assertEqual(r.code, 0)
            self.assertIn("1 passed", r.output)
            with mock.patch.object(bar, "запускаемое", return_value=питон):
                self.assertEqual(bar.run_gate(Path(t), {"name": "t", "run": "x"})["status"], "pass")
            with mock.patch.object(prove_tests, "запускаемое", return_value=питон):
                self.assertEqual(prove_tests.run_tests(Path(t), "x")[0], 0)

    def test_npm_запускается_полным_путем(self):
        with mock.patch.object(host, "_виндоус", return_value=True), \
                mock.patch("shutil.which", return_value="C:\\node\\npm.cmd"):
            self.assertEqual(host.запускаемое(("npm", "test")), ["C:\\node\\npm.cmd", "test"])
        with mock.patch.object(host, "_виндоус", return_value=True), \
                mock.patch("shutil.which", return_value=None):
            self.assertEqual(host.запускаемое(["нет-такой"]), ["нет-такой"])
        with mock.patch.object(host, "_виндоус", return_value=False):
            self.assertEqual(host.запускаемое(["npm", "test"]), ["npm", "test"])

    def test_все_три_запуска_идут_через_прослойку(self):
        """В записи остается команда проекта, в запуск уходит полный путь."""
        import bar
        import prove_tests
        import verify
        питон = [sys.executable, "-c",
                 "import sys; sys.stdout.buffer.write('Итог: 1 passed'.encode('utf-8'))"]
        with tempfile.TemporaryDirectory() as t:
            корень = Path(t)
            подмена = mock.Mock(return_value=питон)
            with mock.patch.object(host, "запускаемое", подмена):
                r = verify._run(verify.Check("npm:test", "тесты", ("npm", "test"), ""), корень)
            self.assertEqual((r.code, r.check.cmd), (0, ("npm", "test")))
            self.assertIn("Итог", r.output)
            with mock.patch.object(bar, "запускаемое", подмена):
                self.assertNotEqual(bar.run_gate(корень, {"name": "t", "run": "npm test"})["status"],
                                    "unknown")
            with mock.patch.object(prove_tests, "запускаемое", подмена):
                self.assertEqual(prove_tests.run_tests(корень, "npm test")[0], 0)
            self.assertEqual(подмена.call_count, 3)


if __name__ == "__main__":
    unittest.main()
