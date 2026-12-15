#!/usr/bin/env python3
"""Волна 6, шаг 3: полосы шагов. Пересечение файлов — по одному; без
пересечения — одновременно, каждый в своей рабочей копии."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import REPO  # noqa: E402

sys.path.insert(0, str(REPO / "tools"))
import lanes  # noqa: E402


class Полосы(unittest.TestCase):
    def test_без_пересечений_все_одновременно(self):
        v = lanes.полосы({"A": ["tools/a.py"], "B": ["tools/b.py"], "C": ["tests/c.py"]})
        self.assertEqual((v["code"], v["lanes"]), (0, [["A", "B", "C"]]))

    def test_общий_файл_по_одному(self):
        v = lanes.полосы({"A": ["tools/a.py", "x.md"], "B": ["tools/a.py"]})
        self.assertEqual(v["code"], 1)
        self.assertEqual(v["pairs"], [{"steps": ["A", "B"], "files": ["tools/a.py"]}])
        self.assertEqual(v["lanes"], [["A"], ["B"]])
        self.assertIn("эти два шага — по одному: A и B", lanes.человеку(v))

    def test_каталог_пересекается_с_файлом_внутри(self):
        v = lanes.полосы({"A": ["plugins/s" "uperstack" "/skills/"],
                          "B": ["plugins/superstack/skills/go/SKILL.md"],
                          "C": ["plugins/superstack/skillset.md"]})
        self.assertEqual([p["steps"] for p in v["pairs"]], [["A", "B"]])
        self.assertEqual(v["lanes"], [["A", "C"], ["B"]])

    def test_шаг_без_файлов_идёт_один(self):
        v = lanes.полосы({"A": ["a.py"], "B": [], "C": ["c.py"]})
        self.assertEqual(v["code"], 2)
        self.assertEqual(v["lanes"], [["A", "C"], ["B"]])

    def test_вызов_по_плану(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "plan.json"
            f.write_text(json.dumps({"A": ["a.py"], "B": ["a.py"]}), "utf-8")
            r = subprocess.run([sys.executable, str(REPO / "tools" / "lanes.py"), "--plan", str(f),
                                "--json"], capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 1)
            self.assertEqual(json.loads(r.stdout)["lanes"], [["A"], ["B"]])
            r = subprocess.run([sys.executable, str(REPO / "tools" / "lanes.py")],
                               capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 3)


if __name__ == "__main__":
    unittest.main()
