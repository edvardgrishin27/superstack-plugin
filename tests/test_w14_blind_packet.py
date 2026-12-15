#!/usr/bin/env python3
"""Волна 14, шаг 2: пакет слепой приёмки уходит в файл, на экран короткая сводка.

Замер 15.12.2026: collect и pack напечатали 52.8 КБ и 40 КБ. Этот текст
остаётся в контексте до конца прогона и ничего там не делает."""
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

TOOL = PKG / "tools" / "blind_accept.py"
ENV = {**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1"}
БОЛЬШОЙ = "".join(f"+строка {i} " + "x" * 60 + "\n" for i in range(600))
DIFF = ("diff --git a/index.html b/index.html\n--- a/index.html\n+++ b/index.html\n"
        f"@@ -1 +1,601 @@\n{БОЛЬШОЙ}")


class Пакет(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.addCleanup(self._t.cleanup)
        self.dir = Path(self._t.name)
        (self.dir / "brief.md").write_text("Сделай сайт-визитку", "utf-8")
        (self.dir / "p.diff").write_text(DIFF, "utf-8")

    def pack(self, *extra):
        return subprocess.run([sys.executable, str(TOOL), "pack", *extra,
                               str(self.dir / "brief.md"), str(self.dir / "p.diff")],
                              capture_output=True, text=True, env=ENV, timeout=60)

    def test_большой_пакет_уходит_в_файл(self):
        r = self.pack()
        self.assertEqual(r.returncode, 0, r.stderr)
        файл = self.dir / "blind-packet.json"
        self.assertTrue(файл.is_file())
        self.assertIn("строка 599", json.loads(файл.read_text("utf-8"))["changes"])
        self.assertLess(len(r.stdout), 1500)
        self.assertIn("blind-packet.json", r.stdout)
        self.assertNotIn("строка 599", r.stdout)

    def test_json_режим_печатает_пакет_целиком(self):
        r = self.pack("--json")
        self.assertIn("строка 599", json.loads(r.stdout)["changes"])
        self.assertFalse((self.dir / "blind-packet.json").exists())


if __name__ == "__main__":
    unittest.main()
