#!/usr/bin/env python3
"""Вердикт независимого судьи вида: форма ответа, отпечатки снимков, круги.

Ответ судьи тест пишет сам (модели в петле набора нет). Отпечатки снимков
тест считает сам через hashlib, а не спрашивает у инструмента.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402

TOOL = PKG / "tools" / "look_verdict.py"
SIGNS = [s["id"] for s in json.loads((PKG / "data" / "template-signs.json")
                                     .read_text("utf-8"))["signs"]]
PY = sys.executable


def run(*a):
    return subprocess.run([PY, str(TOOL), *map(str, a)], capture_output=True, text=True,
                          timeout=60, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})


class Судья(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.shots = self.root / ".superstack" / "shots"
        self.shots.mkdir(parents=True)
        for i in range(3):
            (self.shots / f"screen-0{i + 1}-375.png").write_bytes(b"png" + bytes([i]))
        self.sha = hashlib.sha256((self.shots / "screen-01-375.png").read_bytes()).hexdigest()[:12]
        self.answer = self.root / "answer.txt"
        self.verdict = self.root / ".superstack" / "look-verdict.json"

    def ответ(self, есть=(), пропустить=(), лишнее=""):
        строки = []
        for pid in SIGNS:
            if pid in пропустить:
                continue
            место = "первый экран" if pid in есть else ""
            строки.append(f"ПРИЗНАК {pid} | СНИМОК {self.sha} | МЕСТО {место} | "
                          f"ОТВЕТ {'есть' if pid in есть else 'нет'}")
        self.answer.write_text("\n".join(строки) + ("\n" + лишнее if лишнее else ""), "utf-8")
        return run("parse", self.answer, "--shots", self.shots, "--out", self.verdict)

    def check(self):
        r = run("check", self.root, "--json")
        return r.returncode, json.loads(r.stdout)


class ParseTest(Судья):
    def test_full_clean_answer_is_0(self):
        self.assertEqual(self.ответ().returncode, 0)
        self.assertEqual(self.check()[0], 0)

    def test_missing_sign_is_1_and_named(self):
        r = self.ответ(пропустить=(SIGNS[2],))
        self.assertEqual(r.returncode, 1)
        self.assertIn(SIGNS[2], r.stderr)

    def test_free_prose_is_1(self):
        self.assertEqual(self.ответ(лишнее="В целом выглядит неплохо.").returncode, 1)

    def test_foreign_sign_is_1(self):
        r = self.ответ(лишнее=f"ПРИЗНАК чужой | СНИМОК {self.sha} | МЕСТО | ОТВЕТ нет")
        self.assertEqual(r.returncode, 1)

    def test_yes_without_a_place_is_1(self):
        self.ответ()
        текст = self.answer.read_text("utf-8").replace(
            f"ПРИЗНАК {SIGNS[0]} | СНИМОК {self.sha} | МЕСТО  | ОТВЕТ нет",
            f"ПРИЗНАК {SIGNS[0]} | СНИМОК {self.sha} | МЕСТО  | ОТВЕТ есть")
        self.answer.write_text(текст, "utf-8")
        r = run("parse", self.answer, "--shots", self.shots, "--out", self.verdict)
        self.assertEqual(r.returncode, 1, r.stderr)

    def test_unknown_fingerprint_is_1(self):
        self.ответ()
        self.answer.write_text(self.answer.read_text("utf-8").replace(self.sha, "0" * 12, 1),
                               "utf-8")
        r = run("parse", self.answer, "--shots", self.shots, "--out", self.verdict)
        self.assertEqual(r.returncode, 1)


class CheckTest(Судья):
    def test_no_verdict_is_1(self):
        self.assertEqual(self.check()[0], 1)

    def test_shot_changed_after_the_verdict_is_1(self):
        self.ответ()
        (self.shots / "screen-02-375.png").write_bytes("новый".encode())
        код, итог = self.check()
        self.assertEqual(код, 1)
        self.assertIn("снимки поменялись", итог["lines"][0])

    def test_no_shots_is_2(self):
        for f in self.shots.glob("*.png"):
            f.unlink()
        self.assertEqual(self.check()[0], 2)

    def test_findings_keep_it_red_and_third_round_goes_to_the_human(self):
        for круг in (1, 2):
            self.ответ(есть=(SIGNS[0], SIGNS[1], SIGNS[3]))
            код, итог = self.check()
            self.assertEqual(код, 1)
            self.assertNotIn("to_human", итог)
        self.ответ(есть=(SIGNS[0], SIGNS[1], SIGNS[3]))
        код, итог = self.check()
        self.assertEqual(код, 1)
        self.assertTrue(итог.get("to_human"))
        self.assertEqual(итог["lines"][0], "нашёл мест: 3, довести или принять как есть?")

    def test_accept_without_the_human_record_is_not_possible(self):
        self.ответ(есть=(SIGNS[0],))
        r = run("accept", self.root, "устраивает как есть")
        self.assertIn(r.returncode, (1, 2))
        self.assertEqual(self.check()[0], 1)


class PackTest(Судья):
    def test_pack_holds_only_shots_words_direction_signs(self):
        d = self.root / ".superstack" / "design"
        d.mkdir()
        (d / "intent.json").write_text(json.dumps(
            {"reference": "как linear.app", "direction": "тёмная роскошь"},
            ensure_ascii=False), "utf-8")
        (self.root / ".superstack" / "spec.md").write_text("секретная спека", "utf-8")
        self.assertEqual(run("pack", self.root).returncode, 0)
        пакет = self.root / ".superstack" / "look-pack"
        self.assertEqual(sorted(f.name for f in пакет.iterdir()),
                         sorted(["brief.txt", "direction.txt", "signs.txt",
                                 "screen-01-375.png", "screen-02-375.png", "screen-03-375.png"]))
        self.assertIn("как linear.app", (пакет / "brief.txt").read_text("utf-8"))
        self.assertIn(self.sha, (пакет / "signs.txt").read_text("utf-8"))


class WiringTest(unittest.TestCase):
    def test_phase_55_requires_the_verdict(self):
        t = (PKG / "skills" / "go" / "phases" / "5.5-глазами.md").read_text("utf-8")
        for шаг in ("look_verdict.py\" pack", "look_verdict.py\" parse", "look_verdict.py\" check"):
            self.assertIn(шаг, t)

    def test_judge_is_registered_with_read_only(self):
        d = json.loads((PKG / ".claude-plugin" / "plugin.json").read_text("utf-8"))
        self.assertIn("./agents/view-judge.md", d["agents"])
        голова = (PKG / "agents" / "view-judge.md").read_text("utf-8").split("---")[1]
        self.assertIn("tools: Read\n", голова)

    def test_report_says_an_independent_judge_looked(self):
        sys.path.insert(0, str(PKG / "tools"))
        import report
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            shots = root / ".superstack" / "shots"
            shots.mkdir(parents=True)
            (shots / "a.png").write_bytes(b"x")
            sha = hashlib.sha256(b"x").hexdigest()[:12]
            (root / ".superstack" / "look-verdict.json").write_text(json.dumps(
                {"at": "t", "shots": {"a.png": sha}, "rows": [
                    {"sign": s, "shot": sha, "place": "", "answer": "нет"} for s in SIGNS]}),
                "utf-8")
            текст = report.human(report.gather(root / ".superstack"))
        self.assertIn("вид посмотрел независимый судья", текст)
        self.assertNotIn("дизайн проверен", текст)


if __name__ == "__main__":
    unittest.main()
