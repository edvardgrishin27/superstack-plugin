#!/usr/bin/env python3
"""Русский текст не роняет инструменты там, где система не в UTF-8.

Настоящая Windows, 30.12.2026: Python 3.12 и 3.14 пишут и читают в кодировке
системы. Инструмент падал на первой русской букве вывода, а сторож «готово»
не отвечал вовсе. На macOS и Linux этого не видно, поэтому правило проверяется
по коду, а поведение — запуском с чужой кодировкой вывода."""
from __future__ import annotations

import ast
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

ИНСТРУМЕНТЫ = {f.stem: f for f in (PKG / "tools").glob("*.py")}
ХУКИ = sorted((PKG / "hooks").glob("*.py"))


def зовет(путь: Path) -> set:
    """Наши модули, которые файл подключает сразу, а не внутри функций."""
    тело = [x for x in ast.parse(путь.read_text("utf-8")).body
            if not isinstance(x, (ast.FunctionDef, ast.ClassDef))]
    out = set()
    for n in ast.walk(ast.Module(body=тело, type_ignores=[])):
        if isinstance(n, ast.Import):
            out |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            out.add(n.module)
    return out & set(ИНСТРУМЕНТЫ)


def дошел(имя: str, был: tuple = ()) -> bool:
    return имя == "host" or any(дошел(x, (*был, имя)) for x in зовет(ИНСТРУМЕНТЫ[имя])
                                if x not in был)


class ПравилоПоКоду(unittest.TestCase):
    def test_каждая_команда_идет_через_прослойку(self):
        мимо = [имя for имя, f in sorted(ИНСТРУМЕНТЫ.items())
                if '__name__ == "__main__"' in f.read_text("utf-8") and not дошел(имя)]
        self.assertEqual(мимо, [], "вывод этих команд пойдет в кодировке системы")

    def test_вывод_других_команд_читается_в_utf8(self):
        мимо = [f"{f.name}: {len(к)}" for f in [*(PKG / "tools").rglob("*.py"), *ХУКИ]
                if (к := re.findall(r"\btext=True\b|universal_newlines", f.read_text("utf-8")))]
        self.assertEqual(мимо, [])

    def test_хуки_не_читают_вход_в_кодировке_системы(self):
        for f in ХУКИ:
            for n, s in enumerate(f.read_text("utf-8").splitlines(), 1):
                if "sys.stdin.read()" in s:
                    self.assertIn('hasattr(host, "вход_хука")', s, f"{f.name}:{n}")


class ЧужаяКодировка(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve() / "сайт"
        (self.root / ".superstack").mkdir(parents=True)
        (self.root / "tests").mkdir()
        (self.root / "tests" / "test_x.py").write_text(
            "def test_x():\n    assert False, 'Итог'\n", encoding="utf-8")
        self.env = {**os.environ, "PYTHONIOENCODING": "cp1252", "NO_COLOR": "1",
                    "SUPERSTACK_STATE_DIR": str(Path(self.tmp.name) / "state")}
        for k in ("SUPERSTACK_IGNORE_PAUSE", "SUPERSTACK_DISABLE", "CLAUDE_PROJECT_DIR",
                  "SUPERSTACK_PROJECT_DIR"):
            self.env.pop(k, None)

    def пуск(self, путь: Path, *a, вход: bytes = b""):
        return subprocess.run([sys.executable, str(путь), *map(str, a)], input=вход, timeout=170,
                              capture_output=True, cwd=str(self.root), env=self.env)

    def test_инструмент_говорит_по_русски(self):
        p = self.пуск(PKG / "tools" / "enable.py", ".")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("ЗАВЕДЁН", p.stderr.decode("utf-8"))

    def test_сторож_держит_готово_при_красном_тесте(self):
        self.пуск(PKG / "tools" / "enable.py", ".")
        вход = json.dumps({"session_id": "s1", "cwd": str(self.root), "hook_event_name": "Stop",
                           "stop_hook_active": False}, ensure_ascii=False).encode("utf-8")
        p = self.пуск(PKG / "hooks" / "verify-gate.py", вход=вход)
        self.assertEqual(p.returncode, 0, p.stderr[-400:])
        self.assertEqual(json.loads(p.stdout.decode("utf-8")).get("decision"), "block")


if __name__ == "__main__":
    unittest.main()
