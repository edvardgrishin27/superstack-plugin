#!/usr/bin/env python3
"""Волна 6, шаг 1: общие списки проверки — каталогами.

Два шага больше не правят одну строку. Чтение строгое: повтор id в двух файлах,
непрочитанный файл каталога и файл, который git знает, а чтение не увидело, —
сбой, а планка по такому реестру даёт fail, а не вердикт по части поломок.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import REPO  # noqa: E402

sys.path.insert(0, str(REPO / "tools"))
import gauntlet as gt  # noqa: E402
import registry  # noqa: E402


def m(id_: str) -> dict:
    return {"id": id_, "file": "x.py", "find": "a", "replace": "b", "why": "w"}


class Каталог(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.d = self.root / "tests" / "mutations"
        self.d.mkdir(parents=True)

    def put(self, имя: str, data) -> Path:
        f = self.d / имя
        f.write_text(json.dumps(data, ensure_ascii=False), "utf-8")
        return f

    def git(self, *a):
        subprocess.run(["git", "-C", str(self.root), *a], check=True, capture_output=True,
                       env={"GIT_CONFIG_NOSYSTEM": "1", "HOME": self.tmp.name,
                            "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"})

    def test_каталог_читается_целиком_с_метой(self):
        self.put("W6.S1.json", {"mutations": [m("a.1")]})
        self.put("area.json", {"mutations": [m("b.1"), m("b.2")]})
        self.put(registry.МЕТА, {"schema": "s", "rule": "r"})
        d = registry.прочитать(self.root, "мутации")
        self.assertEqual(sorted(z["id"] for z in d["mutations"]), ["a.1", "b.1", "b.2"])
        self.assertEqual(d["schema"], "s")
        self.assertEqual(len(d["_files"]), 3)

    def test_повтор_id_в_двух_файлах_сбой(self):
        self.put("W6.S1.json", {"mutations": [m("a.1")]})
        self.put("W6.S2.json", {"mutations": [m("a.1")]})
        with self.assertRaisesRegex(registry.Сбой, "в двух файлах"):
            registry.прочитать(self.root, "мутации")

    def test_непрочитанный_файл_каталога_сбой(self):
        self.put("W6.S1.json", {"mutations": [m("a.1")]})
        (self.d / "W6.S2.jsonl").write_text("{}", "utf-8")
        with self.assertRaisesRegex(registry.Сбой, "не прочитан"):
            registry.прочитать(self.root, "мутации")

    def test_файл_чужого_вида_сбой(self):
        self.put("W6.S1.json", {"mechanisms": [m("a.1")]})
        with self.assertRaisesRegex(registry.Сбой, "не того вида"):
            registry.прочитать(self.root, "мутации")

    def test_git_знает_а_чтение_не_увидело_сбой(self):
        self.put("W6.S1.json", {"mutations": [m("a.1")]})
        пропал = self.put("W6.S2.json", {"mutations": [m("a.2")]})
        self.git("init", "-q")
        self.git("add", "-A")
        пропал.unlink()
        with self.assertRaisesRegex(registry.Сбой, "git знает"):
            registry.прочитать(self.root, "мутации")

    def test_шаг_волны_в_двух_файлах_сбой(self):
        w = self.root / "data" / "waves"
        w.mkdir(parents=True)
        (w / "W1.json").write_text(json.dumps({"W1.S1": {"mutations": [], "tests": []}}), "utf-8")
        (w / "W1b.json").write_text(json.dumps({"W1.S1": {"mutations": [], "tests": []}}), "utf-8")
        with self.assertRaisesRegex(registry.Сбой, "шаг «W1.S1» в двух"):
            registry.прочитать(self.root, "волны")

    def test_старый_файл_без_каталога_читается(self):
        self.d.rmdir()
        (self.root / "tests" / "mutations.json").write_text(
            json.dumps({"mutations": [m("a.1")]}), "utf-8")
        self.assertEqual(registry.прочитать(self.root, "мутации")["_files"],
                         ["tests/mutations.json"])

    def test_планка_по_противоречивому_реестру_fail(self):
        self.put("W6.S1.json", {"mutations": [m("a.1")]})
        self.put("W6.S2.json", {"mutations": [m("a.1")]})
        with mock.patch.object(gt, "PLUG", self.root):
            v = gt.gate_mutations()
        self.assertEqual(v["status"], "fail", v)
        self.assertIn("в двух файлах", v["detail"])

    def test_файл_шага_свой(self):
        self.assertEqual(registry.файл_шага(self.root, "мутации", "W6.S1"),
                         self.d / "W6.S1.json")
        with self.assertRaises(registry.Сбой):
            registry.файл_шага(self.root, "мутации", "../x")


class Раскладка(unittest.TestCase):
    def test_раскладка_сохраняет_всё(self):
        with tempfile.TemporaryDirectory() as t:
            r = Path(t)
            (r / "tests").mkdir()
            (r / "data").mkdir()
            муты = {"schema": "s", "mutations": [m("W.a"), m("area.b"), m("area.c")]}
            карта = {"schema": "k", "reconciled": {"digest": "d"},
                     "mechanisms": [{"id": "W6.x", "evidence": {}}, {"id": "Q.y", "evidence": {}}]}
            волны = {"W6.S1": {"mutations": ["W.a"], "tests": []}, "W5.S1": {"mutations": [], "tests": []}}
            for путь, data in (("tests/mutations.json", муты), ("data/plan-coverage.json", карта),
                               ("data/waves.json", волны)):
                (r / путь).write_text(json.dumps(data), "utf-8")
            registry.разложить(r)
            self.assertTrue((r / "tests" / "mutations" / "W6.S1.json").is_file())
            self.assertTrue((r / "data" / "plan-coverage" / "W6.json").is_file())
            self.assertEqual(registry.чисто(registry.прочитать(r, "волны")), волны)
            k = registry.прочитать(r, "карта")
            self.assertEqual(k["reconciled"], {"digest": "d"})
            self.assertEqual(sorted(z["id"] for z in registry.прочитать(r, "мутации")["mutations"]),
                             ["W.a", "area.b", "area.c"])


class Настоящий(unittest.TestCase):
    def test_реестры_репозитория_читаются(self):
        r = subprocess.run([sys.executable, str(REPO / "tools" / "registry.py"), "check", str(REPO)],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        for вид in registry.ВИДЫ:
            self.assertTrue(registry.место(REPO, вид).is_dir(), вид)


if __name__ == "__main__":
    unittest.main()
