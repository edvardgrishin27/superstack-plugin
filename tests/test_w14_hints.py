#!/usr/bin/env python3
"""Волна 14: ответ инструмента сам говорит, что делать дальше.

Замер 15.12.2026: за прогон лендинга модель 26-27 раз читала исходники
инструментов плагина (Read/Grep), потому что вызов или отказ не называл форму
правильного вызова. Каждое такое чтение остаётся в контексте до конца прогона и
стоит ходов. Здесь заперто: форма вызова и следующий шаг стоят в самом выводе.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402

TOOLS = PKG / "tools"
ENV = {**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1"}


def run(name: str, *args, cwd=None, env=None):
    return subprocess.run([sys.executable, str(TOOLS / f"{name}.py"), *map(str, args)],
                          capture_output=True, text=True, timeout=120,
                          cwd=str(cwd) if cwd else None, env=env or ENV)


class Папка(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.addCleanup(self._t.cleanup)
        self.root = Path(self._t.name)
        (self.root / ".superstack").mkdir()


class Манифест(Папка):
    def test_help_печатает_формы_вызова_а_не_одни_коды(self):
        r = run("manifest", "--help")
        self.assertEqual(r.returncode, 3)
        for форма in ("manifest.py init", "manifest.py add", "--answer", "coverage"):
            self.assertIn(форма, r.stderr)

    def test_чужие_слова_в_ответе_называют_что_принимается(self):
        f = self.root / ".superstack" / "manifest.json"
        brief = self.root / "brief.md"
        brief.write_text("Сделай сайт", "utf-8")
        self.assertEqual(run("manifest", "init", f, brief, cwd=self.root).returncode, 0)
        r = run("manifest", "add", f, "G01", "--answer", "придуманный ответ",
                cwd=self.root,
                env={**ENV, "SUPERSTACK_STATE_DIR": str(self.root / "state")})
        self.assertEqual(r.returncode, 1)
        self.assertIn("дословно", r.stderr)


class Критерии(Папка):
    def test_несуществующий_файл_в_где_подсказывает_команду(self):
        state = self.root / ".superstack" / "state.json"
        state.write_text(json.dumps({"waves": {"1": [{"id": "01", "acceptance": [
            {"что": "ссылка", "где": "tests/lib.test.js", "высоко": "а", "низко": "б"}]}]}}),
            "utf-8")
        r = run("criteria", state, "01", "--root", self.root)
        self.assertIn("не существует", r.stderr)
        self.assertIn("что делать", r.stderr)
        self.assertIn("npm test", r.stderr)

    def test_progress_help_печатает_форму_критерия(self):
        r = run("progress", "task", "--help")
        self.assertEqual(r.returncode, 3)
        self.assertIn("--criterion", r.stderr)
        self.assertIn("пример: progress.py task", r.stderr)


class Дизайн(Папка):
    def test_отметка_происхождения_называет_допустимые_значения(self):
        d = self.root / "design"
        d.mkdir()
        r = run("design_pull", d, "--record", "левое", "--canvas", "https://x")
        self.assertEqual(r.returncode, 3)
        self.assertIn("extract", r.stderr)
        self.assertIn("--canvas", r.stderr)

    def test_нет_токенов_называет_имя_файла_и_форму(self):
        d = self.root / "design"
        d.mkdir()
        (d / "Main.dc.html").write_text("<p style='color:#112233'>x</p>", "utf-8")
        r = run("design_pull", d, "--check")
        self.assertIn("tokens.json", r.stderr)
        self.assertIn('"фон"', r.stderr)

    def test_без_каталога_ориентир_подсказывает_mkdir(self):
        r = run("design_intent", self.root / "нет", "--reference", "как linear.app",
                "--direction", "строгое")
        self.assertEqual(r.returncode, 3)
        self.assertIn("mkdir -p", r.stderr)

    def test_тема_называет_замену_числа_переменной(self):
        d = self.root / ".superstack" / "design"
        d.mkdir()
        (d / "tokens.json").write_text(json.dumps(
            {"фон": "#f4ece1", "текст": "#2b211c", "приглушённый": "#6e5e52",
             "акцент": "#b5532f"}), "utf-8")
        (self.root / "styles.css").write_text("body { color: #2b211c; }\n", "utf-8")
        r = run("theme", self.root)
        self.assertEqual(r.returncode, 1)
        self.assertIn("var(--color-text)", r.stdout)
        self.assertIn("theme.py . --build", r.stdout)


class Проверка(Папка):
    def test_нет_тестов_называет_что_гейт_распознаёт(self):
        r = run("verify", "--json", self.root)
        self.assertEqual(r.returncode, 2)
        self.assertIn("package.json", json.loads(r.stdout)["next"])

    def test_нет_набора_поломок_печатает_форму_файла(self):
        r = run("prove_tests", self.root)
        self.assertEqual(r.returncode, 3)
        self.assertIn("mutations.json", r.stderr)
        self.assertIn('"find"', r.stderr)

    def test_нет_команды_тестов_называет_поле_состояния(self):
        sys.path.insert(0, str(TOOLS))
        import handoff
        bad = handoff.blockers({"waves": {}}, {"id": "01", "zone": ["a/"]}, "", "", "")
        строка = next(b for b in bad if "команда тестов" in b)
        self.assertIn("state_fields.py", строка)
        self.assertIn("test_cmd", строка)

    def test_единичная_передача_при_прямом_запуске_называет_рабочий_вызов(self):
        r = run("handoff_single")
        self.assertEqual(r.returncode, 3)
        self.assertIn("handoff.py", r.stderr)
        self.assertIn("--single", r.stderr)

    def test_гейт_g1_называет_команду_закрытия_строки(self):
        sys.path.insert(0, str(TOOLS))
        import gates
        self.assertIn("manifest.py set", gates.NEXT["G1"])
        self.assertIn("coverage", gates.NEXT["G2"])


class Запуск(Папка):
    def test_без_команды_запуска_называется_пример_для_статики(self):
        r = run("launch", self.root)
        self.assertEqual(r.returncode, 1)
        self.assertIn("http.server", r.stderr)
        self.assertIn("launch_cmd", r.stderr)


class Хвосты(unittest.TestCase):
    def test_в_фазах_нет_составной_команды_cd_и_python(self):
        """Составная команда `cd … && python3 …` упирается в запрос разрешения:
        проект передаётся аргументом, а не сменой каталога."""
        плохо = []
        for f in sorted((PKG / "skills").rglob("*.md")):
            for n, строка in enumerate(f.read_text("utf-8").splitlines(), 1):
                if re.search(r"\bcd\s+\S+.*&&\s*python3", строка):
                    плохо.append(f"{f.name}:{n}")
        self.assertEqual(плохо, [])


if __name__ == "__main__":
    unittest.main()
