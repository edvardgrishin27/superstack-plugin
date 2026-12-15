#!/usr/bin/env python3
"""Волна 5, шаг 3: только сказанное человеком принимается его словами.

Журнал реплик пишет хук, а не модель. Снять требование, принять ответ,
согласиться с планом и принять красное можно только цитатой, которая в
журнале есть. Каждый тест — один из случаев плана (а–и).
"""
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
import said_kit  # noqa: E402

sys.path.insert(0, str(PKG / "tools"))
import said  # noqa: E402

PY = sys.executable
SAID = PKG / "tools" / "said.py"
HOOK = PKG / "hooks" / "said-record.py"
КЛЮЧ = "ghp_" + "A1b2C3d4E5" "f6G7h8I9j0" "K1l2M3n4"


class Журнал(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "проект"
        (self.root / ".superstack").mkdir(parents=True)
        self.state = Path(self.tmp.name) / "state"
        self.env = {**os.environ, "SUPERSTACK_STATE_DIR": str(self.state),
                    "SUPERSTACK_IGNORE_PAUSE": "1", "PYTHONDONTWRITEBYTECODE": "1"}
        патч = mock.patch.dict(os.environ, {"SUPERSTACK_STATE_DIR": str(self.state)})
        патч.start()
        self.addCleanup(патч.stop)
        r = subprocess.run([PY, str(PKG / "tools" / "enable.py"), str(self.root)],
                           capture_output=True, text=True, env=self.env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)

    def хук(self, событие: dict, cwd: "Path | None" = None):
        событие = {"cwd": str(cwd or self.root), **событие}
        return subprocess.run([PY, str(HOOK)], input=json.dumps(событие, ensure_ascii=False),
                              capture_output=True, text=True, env=self.env, timeout=60)

    def сказал(self, текст: str):
        return self.хук({"hook_event_name": "UserPromptSubmit", "prompt": текст})

    def said(self, *a):
        return subprocess.run([PY, str(SAID), *map(str, a)], capture_output=True,
                              text=True, env=self.env, timeout=60)


class ХукТест(Журнал):
    def test_а_реплика_пишется_и_находится(self):
        r = self.сказал("убери, пожалуйста, экспорт в PDF")
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
        self.assertTrue(said.has(self.root, "убери, пожалуйста, экспорт в PDF"))
        self.assertTrue(said.has(self.root, "экспорт в pdf"))
        self.assertFalse(said.has(self.root, "экспорт не нужен"))

    def test_а_уведомление_хоста_не_слова_человека(self):
        """Замер 15.12.2026: уведомление о фоновой задаче легло в журнал словами
        человека, и выдуманный ник из него сошел за сказанный."""
        self.сказал("<task-notification>\n<task-id>a1</task-id>\n"
                    "<result>подвал: @stretch_studio, да</result>\n</task-notification>")
        self.assertFalse(said.has(self.root, "@stretch_studio"))
        self.assertFalse(said.has(self.root, "да"))
        self.сказал("  <system-reminder>да</system-reminder>")
        self.assertFalse(said.has(self.root, "да"))
        self.сказал("да, ставь")
        self.assertTrue(said.has(self.root, "да"))

    def test_б_ключ_не_доходит_до_журнала(self):
        self.сказал(f"вот токен {КЛЮЧ} для гитхаба")
        текст = said.журнал(self.root).read_text("utf-8")
        self.assertNotIn(КЛЮЧ, текст)
        self.assertIn("[ключ убран]", текст)

    def test_в_журнал_лежит_вне_проекта(self):
        self.сказал("да")
        f = said.журнал(self.root)
        self.assertTrue(f.is_file())
        self.assertFalse(str(f.resolve()).startswith(str(self.root.resolve())))
        self.assertEqual([p for p in self.root.rglob("*") if p.suffix == ".jsonl"], [])

    def test_г_ответ_на_вопрос_пишется_а_вопрос_помощника_нет(self):
        вопрос = {"hook_event_name": "PostToolUse", "tool_name": "AskUserQuestion",
                  "tool_input": {"questions": []},
                  "tool_response": {"answers": {"Какой цвет?": "тёмно-синий"}}}
        self.хук(вопрос)
        self.хук({**вопрос, "agent_id": "a1",
                 "tool_response": {"answers": {"Какой цвет?": "розовый"}}})
        self.assertTrue(said.has(self.root, "тёмно-синий"))
        self.assertFalse(said.has(self.root, "розовый"))

    def test_д_в_незаведённом_проекте_хук_молчит(self):
        """Хуки объявлены глобально: слова из чужого проекта не пишутся,
        даже если там лежит своя папка `.superstack`."""
        чужой = Path(self.tmp.name) / "чужой"
        (чужой / ".superstack").mkdir(parents=True)
        r = self.хук({"hook_event_name": "UserPromptSubmit", "prompt": "секретный план"},
                     cwd=чужой)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
        self.assertFalse(said.журнал(чужой).exists())

    def test_д_из_подпапки_слова_ложатся_в_журнал_проекта(self):
        (self.root / "src" / "web").mkdir(parents=True)
        self.хук({"hook_event_name": "UserPromptSubmit", "prompt": "да, годится"},
                 cwd=self.root / "src" / "web")
        self.assertTrue(said.has(self.root, "да, годится"))

    def test_д_без_папки_прогона_хук_молчит_и_ничего_не_пишет(self):
        чужая = Path(self.tmp.name) / "чужая"
        чужая.mkdir()
        r = self.хук({"hook_event_name": "UserPromptSubmit", "prompt": "привет"}, cwd=чужая)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
        self.assertFalse(said.журнал(чужая).exists())

    def test_е_сломанный_вход_не_роняет_разговор(self):
        r = subprocess.run([PY, str(HOOK)], input="{не json", capture_output=True,
                           text=True, env=self.env, timeout=60)
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_ж_слово_ищется_целиком(self):
        self.сказал("когда будет готово? надо быстрее")
        self.assertFalse(said.has(self.root, "да"))
        self.сказал("да")
        self.assertTrue(said.has(self.root, "да"))


class СогласиеТест(Журнал):
    def test_з_да_до_показа_плана_не_считается(self):
        self.сказал("да, делай")
        self.assertEqual(self.said("plan-shown", self.root).returncode, 0)
        r = self.said("plan-ok", self.root, "да, делай")
        self.assertEqual(r.returncode, 1)
        self.assertIn(said.НЕТ, r.stderr)
        self.assertFalse(said.согласие(self.root))
        self.сказал("да, делай")
        r = self.said("plan-ok", self.root, "да, делай")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(said.ОГОВОРКА, r.stdout)
        self.assertTrue(said.согласие(self.root))

    def test_з_новый_план_требует_нового_да(self):
        said_kit.согласиться(self.root, self.env)
        self.assertTrue(said.согласие(self.root))
        self.said("plan-shown", self.root)
        self.assertFalse(said.согласие(self.root))

    def test_з_выдуманное_да_не_записывается(self):
        self.said("plan-shown", self.root)
        r = self.said("plan-ok", self.root, "да, всё отлично")
        self.assertEqual(r.returncode, 1)
        self.assertFalse(said.согласие(self.root))

    def test_неверный_вызов_код_три(self):
        self.assertEqual(self.said("plan-ok", self.root).returncode, 3)
        self.assertEqual(self.said().returncode, 3)


class ЦитатыТест(Журнал):
    """и) снять требование и принять ответ — только словами из журнала."""

    def manifest(self, *a):
        return subprocess.run([PY, str(PKG / "tools" / "manifest.py"), *map(str, a)],
                              capture_output=True, text=True, env=self.env, timeout=60,
                              cwd=str(self.root))

    def завести(self) -> Path:
        m = self.root / ".superstack" / "manifest.json"
        бриф = self.root / ".superstack" / "brief.md"
        бриф.write_text("сайт записи с оплатой и напоминаниями\n", "utf-8")
        r = self.manifest("init", m, бриф)
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.manifest("add", m, "R01", "--quote", "с оплатой")
        self.assertEqual(r.returncode, 0, r.stderr)
        return m

    def test_и_снять_требование_выдуманной_цитатой_нельзя(self):
        m = self.завести()
        до = m.read_bytes()
        r = self.manifest("drop", m, "R01", "--said", "оплата не нужна")
        self.assertEqual(r.returncode, 1)
        self.assertIn(said.НЕТ, r.stderr)
        self.assertEqual(m.read_bytes(), до)
        self.сказал("оплата не нужна, уберём её")
        r = self.manifest("drop", m, "R01", "--said", "оплата не нужна")
        self.assertEqual(r.returncode, 0, r.stderr)


class АвтоматТест(Журнал):
    def test_фраза_про_автомат_только_когда_он_включён(self):
        r = subprocess.run([PY, str(PKG / "tools" / "autonomy.py"), str(self.root),
                            "--words", "полный автомат"], capture_output=True, text=True,
                           env=self.env, timeout=60)
        self.assertIn("НЕ ЗАСЛУЖЕНА", r.stderr)
        self.assertNotIn("На полном автомате я не спрашиваю", r.stderr)


if __name__ == "__main__":
    unittest.main()
