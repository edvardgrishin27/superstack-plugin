#!/usr/bin/env python3
"""Дизайн доезжает до строителя: в таск хода, в одну правку и через перекраску.

Доски в фикстуре написаны руками (настоящий холст здесь не нужен): их формат
тот же, что меряет гейт, — `*.dc.html` со стилями прямо в разметке. Значения
ролей тест берёт из своей палитры и ищет их в промпте, а не спрашивает у
кода, что он туда положил.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402
import said_kit  # noqa: E402
from unittest import mock  # noqa: E402

TOOLS = PKG / "tools"
HANDOFF = TOOLS / "handoff.py"
PULL = TOOLS / "design_pull.py"
INTENT = TOOLS / "design_intent.py"
RECOLOR = TOOLS / "design_recolor.py"
FIELDS = TOOLS / "state_fields.py"
sys.path.insert(0, str(TOOLS))
import design_pull as dp  # noqa: E402
import handoff as ho  # noqa: E402

PY = sys.executable
ПАЛИТРА = {"фон": "#0a0a0c", "текст": "#f2f2f4",
           "приглушённый": "#86868f", "акцент": "#6355d9"}
ДОСКА = ("<div style=\"background:#0A0A0C;color:#f2f2f4;font-family:Inter;"
         "font-size:16px\"><p style=\"color:#86868f;font-size:14px\">т</p>"
         "<button style=\"background:#6355d9\">д</button>"
         "<a style=\"color:#6355d9\">ещё</a></div>")
ОРИЕНТИР = "как linear.app — вот прям такой уровень"
ПРАВИЛО = "Фокус с клавиатуры виден всегда"


def run(*args, cwd=None):
    return subprocess.run([PY, *map(str, args)], capture_output=True, text=True,
                          timeout=120, cwd=cwd,
                          env={**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1",
                               "PYTHONDONTWRITEBYTECODE": "1"})


def task():
    return {"id": "01", "name": "главная", "requirements": ["R1"],
            "zone": ["src/"], "goal": "главная страница",
            "acceptance": [{"что": "страница открывается", "где": "npm test"}]}


class Проект(unittest.TestCase):
    """Проект с утверждённым дизайном: доски, токены, отметка, намерение."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.d = self.root / ".superstack" / "design"
        self.d.mkdir(parents=True)
        (self.d / "Main.dc.html").write_text(ДОСКА, "utf-8")
        (self.d / "tokens.json").write_text(json.dumps(ПАЛИТРА, ensure_ascii=False), "utf-8")
        r = run(PULL, self.d, "--record", "extract", "--canvas", "https://x/холст")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = run(INTENT, self.d, "--reference", ОРИЕНТИР, "--direction", "тёмная роскошь")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.state = self.root / ".superstack" / "state.json"

    def объявить(self):
        r = run(FIELDS, "set", self.state, "design_dir", ".superstack/design")
        self.assertEqual(r.returncode, 0, r.stderr)

    def assertCarriesDesign(self, prompt: str):
        for роль, значение in ПАЛИТРА.items():
            self.assertIn(f"{роль}: {значение}", prompt)
        self.assertIn(str(self.d / "Main.dc.html"), prompt)
        self.assertIn(ОРИЕНТИР, prompt)
        self.assertIn("тёмная роскошь", prompt)
        self.assertIn(ПРАВИЛО, prompt)
        self.assertIn("inter", prompt.lower())


class BuildTest(Проект):
    def test_task_prompt_carries_the_approved_design(self):
        p = ho.build({"waves": {"1": [task()]}}, task(), "x", "", "npm test",
                     None, self.d)
        self.assertCarriesDesign(p)

    def test_without_design_the_prompt_is_unchanged(self):
        p = ho.build({"waves": {"1": [task()]}}, task(), "x", "", "npm test")
        self.assertNotIn("Дизайн, из которого нельзя выходить", p)
        self.assertNotIn(ПАЛИТРА["акцент"], p)

    def test_cli_end_to_end_from_state(self):
        self.объявить()
        st = json.loads(self.state.read_text("utf-8"))
        st.update(schema="superstack.progress.v1", waves={"1": [task()]})
        self.state.write_text(json.dumps(st, ensure_ascii=False), "utf-8")
        iface = self.root / "iface.md"
        iface.write_text("пусто", "utf-8")
        # Волна 5: передача ждёт «да» на план из журнала реплик человека.
        env = said_kit.среда(dict(os.environ))
        said_kit.согласиться(self.root, env)
        with mock.patch.dict(os.environ, env):
            r = run(HANDOFF, self.state, "01", "--interfaces", iface, "--test-cmd",
                    "npm test", "--design", self.d, "--json", cwd=self.root)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertCarriesDesign(json.loads(r.stdout)["prompt"])


class SingleTest(Проект):
    def single(self):
        return run(HANDOFF, "--single", "сделай кнопку заметнее", "--zone", "src/",
                   "--done", "кнопка видна", "--tests", "npm test", "--json",
                   cwd=self.root)

    def test_single_change_carries_the_design_when_declared(self):
        self.объявить()
        r = self.single()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertCarriesDesign(json.loads(r.stdout)["prompt"])

    def test_single_change_without_declared_design_is_unchanged(self):
        r = self.single()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("Дизайн, из которого нельзя выходить",
                         json.loads(r.stdout)["prompt"])

    def test_single_change_refuses_a_broken_declared_design(self):
        self.объявить()
        (self.d / "tokens.json").write_text(json.dumps(
            dict(ПАЛИТРА, акцент="#ff0055"), ensure_ascii=False), "utf-8")
        r = self.single()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("#ff0055", r.stdout + r.stderr)


class IntentTest(Проект):
    def test_gate_requires_the_recorded_reference(self):
        self.assertEqual(dp.проверить(self.d)["код"], 0)
        (self.d / "intent.json").unlink()
        итог = dp.проверить(self.d)
        self.assertEqual(итог["код"], 1)
        self.assertTrue(any("design_intent.py" in о for о in итог["отказы"]), итог)

    def test_empty_reference_or_direction_is_refused(self):
        self.assertEqual(run(INTENT, self.d, "--reference", " ",
                             "--direction", "x").returncode, 3)
        self.assertEqual(run(INTENT, self.d, "--reference", "x",
                             "--direction", "").returncode, 3)

    def test_reference_is_kept_verbatim(self):
        d = json.loads((self.d / "intent.json").read_text("utf-8"))
        self.assertEqual(d["reference"], ОРИЕНТИР)


class RecolorTest(Проект):
    def доски(self) -> str:
        return (self.d / "Main.dc.html").read_text("utf-8").lower()

    def test_recolor_updates_boards_tokens_and_mark(self):
        time.sleep(1.1)
        r = run(RECOLOR, self.d, "--role", "акцент", "--to", "#2f6fdb")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(dp.проверить(self.d)["код"], 0, dp.проверить(self.d)["отказы"])
        self.assertEqual(dp.отметка(self.d)["откуда"], "продиктован")
        self.assertEqual(dp.отметка(self.d)["холст"], "https://x/холст")
        self.assertEqual(self.доски().count("#2f6fdb"), 2)
        self.assertNotIn("#6355d9", self.доски())
        self.assertEqual(json.loads((self.d / "tokens.json").read_text("utf-8"))["акцент"],
                         "#2f6fdb")

    def test_other_spelling_of_the_same_colour_is_recoloured(self):
        r = run(RECOLOR, self.d, "--role", "фон", "--to", "#101014")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("#0a0a0c", self.доски())
        self.assertIn("#101014", self.доски())

    def test_failing_gate_puts_everything_back(self):
        до = {f.name: f.read_text("utf-8") for f in self.d.iterdir()}
        # Тёмный текст на тёмном фоне: контраст ниже порога, гейт откажет.
        r = run(RECOLOR, self.d, "--role", "текст", "--to", "#1a1a1e")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("контраст", r.stderr)
        после = {f.name: f.read_text("utf-8") for f in self.d.iterdir()}
        self.assertEqual(после, до)
        self.assertEqual(dp.проверить(self.d)["код"], 0)

    def test_unknown_role_is_a_call_error(self):
        self.assertEqual(run(RECOLOR, self.d, "--role", "кнопка", "--to",
                             "#000000").returncode, 3)


class TextsTest(unittest.TestCase):
    def test_change_skill_recolors_before_the_builder(self):
        t = (PKG / "skills" / "change" / "SKILL.md").read_text("utf-8")
        self.assertIn("design_recolor.py", t)
        self.assertLess(t.index("design_recolor.py"), t.index("handoff.py\" --single"))

    def test_direction_records_intent_and_declares_with_the_tool(self):
        t = (PKG / "skills" / "go" / "phases" / "direction.md").read_text("utf-8")
        self.assertIn("design_intent.py", t)
        self.assertIn("state_fields.py\" set .superstack/state.json design_dir", t)

    def test_craft_rules_are_short(self):
        d = json.loads((PKG / "data" / "craft-rules.json").read_text("utf-8"))
        self.assertLessEqual(len(d["rules"]), 15)


if __name__ == "__main__":
    unittest.main()
