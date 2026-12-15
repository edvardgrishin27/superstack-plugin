#!/usr/bin/env python3
"""Тема из утверждённых токенов и сверка цветов в коде продукта.

Доски и токены — руками (формат тот же, что читает гейт); отметку ставит
`design_pull.py --record`, перекраску делает `design_recolor.py`. Ожидаемые
адреса «файл:строка» тест знает сам: он сам писал фикстуру.
"""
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

TOOLS = PKG / "tools"
THEME, PULL, RECOLOR, FIELDS = (TOOLS / f"{n}.py" for n in
                                ("theme", "design_pull", "design_recolor", "state_fields"))
PY = sys.executable
ПАЛИТРА = {"фон": "#0a0a0c", "текст": "#f2f2f4",
           "приглушённый": "#86868f", "акцент": "#6355d9"}
ДОСКА = ('<div style="background:#0a0a0c;color:#f2f2f4;font-family:Inter">'
         '<p style="color:#86868f">т</p><button style="background:#6355d9">д</button></div>')


def run(*a):
    return subprocess.run([PY, *map(str, a)], capture_output=True, text=True, timeout=60,
                          env={**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1",
                               "PYTHONDONTWRITEBYTECODE": "1"})


class Проект(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.d = self.root / ".superstack" / "design"
        self.d.mkdir(parents=True)
        (self.d / "Main.dc.html").write_text(ДОСКА, "utf-8")
        (self.d / "tokens.json").write_text(json.dumps(ПАЛИТРА, ensure_ascii=False), "utf-8")
        self.assertEqual(run(PULL, self.d, "--record", "extract", "--canvas",
                             "https://x/холст").returncode, 0)
        (self.d / "intent.json").write_text(json.dumps(
            {"reference": "строго", "direction": "тёмная"}, ensure_ascii=False), "utf-8")
        self.bar = self.root / ".superstack" / "bar.json"
        self.bar.write_text(json.dumps({"schema": "superstack.bar.v1", "why": "x",
                                        "gates": [{"name": "набор", "run": "true"}]}), "utf-8")
        self.css("body { color: var(--color-text); background: var(--color-bg); }\n")

    def css(self, текст, имя="src/index.css"):
        f = self.root / имя
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(текст, "utf-8")

    def check(self):
        r = run(THEME, self.root, "--json")
        return r.returncode, (json.loads(r.stdout) if r.stdout.strip() else {})


class BuildTest(Проект):
    def test_theme_has_every_role(self):
        self.assertEqual(run(THEME, self.root, "--build").returncode, 0)
        тема = (self.d / "theme.css").read_text("utf-8")
        for имя, значение in (("--color-bg", "#0a0a0c"), ("--color-text", "#f2f2f4"),
                              ("--color-muted", "#86868f"), ("--color-accent", "#6355d9")):
            self.assertIn(f"{имя}: {значение};", тема)

    def test_build_adds_the_theme_gate_once(self):
        run(THEME, self.root, "--build")
        run(THEME, self.root, "--build")
        ворота = json.loads(self.bar.read_text("utf-8"))["gates"]
        self.assertEqual([g.get("builtin") for g in ворота].count("theme"), 1)

    def test_product_without_pages_gets_no_gate(self):
        self.assertEqual(run(FIELDS, "set", self.root / ".superstack" / "state.json",
                             "has_ui", "false").returncode, 0)
        run(THEME, self.root, "--build")
        ворота = json.loads(self.bar.read_text("utf-8"))["gates"]
        self.assertNotIn("theme", [g.get("builtin") for g in ворота])

    def test_role_without_a_variable_name_is_2(self):
        (self.d / "tokens.json").write_text(json.dumps(dict(ПАЛИТРА, тень="#000000"),
                                                       ensure_ascii=False), "utf-8")
        r = run(THEME, self.root, "--build")
        self.assertEqual(r.returncode, 2)
        self.assertIn("тень", r.stdout)

    def test_recolor_then_rebuild_carries_the_new_value(self):
        self.assertEqual(run(RECOLOR, self.d, "--role", "акцент", "--to", "#2f6fdb").returncode, 0)
        self.assertEqual(run(THEME, self.root, "--build").returncode, 0)
        self.assertIn("--color-accent: #2f6fdb;", (self.d / "theme.css").read_text("utf-8"))
        self.assertEqual(self.check()[0], 0)


class CheckTest(Проект):
    def test_clean_code_is_0(self):
        self.assertEqual(self.check()[0], 0)

    def test_foreign_hex_is_1_with_the_address(self):
        self.css("a { color: var(--color-accent); }\n.x { color: #ff00ff; }\n", "src/x.css")
        код, итог = self.check()
        self.assertEqual(код, 1)
        self.assertIn("src/x.css:2", "\n".join(итог["lines"]))
        self.assertIn("нет в утверждённом дизайне", "\n".join(итог["lines"]))

    def test_functional_colours_are_caught(self):
        self.css(".a { color: rgb(255 0 255); }\n.b { color: oklch(70% 0.2 30); }\n",
                 "src/f.css")
        код, итог = self.check()
        self.assertEqual(код, 1)
        self.assertEqual({(x["line"], x["kind"]) for x in итог["issues"]},
                         {(1, "foreign"), (2, "foreign")})

    def test_token_value_written_as_a_number_is_1(self):
        self.css(".a { color: #6355D9; }\n", "src/a.css")
        код, итог = self.check()
        self.assertEqual(код, 1)
        self.assertEqual(итог["issues"][0]["kind"], "hardcoded")

    def test_vue_and_svelte_are_read(self):
        for имя in ("src/App.vue", "src/Card.svelte"):
            with self.subTest(файл=имя):
                self.css('<template><p style="color:#ff00ff">x</p></template>\n', имя)
                код, итог = self.check()
                self.assertEqual(код, 1)
                self.assertIn(имя, {x["file"] for x in итог["issues"]})
                (self.root / имя).unlink()

    def test_library_palette_class_is_1(self):
        self.css('<div class="p-4 bg-red-500">x</div>\n', "src/page.html")
        код, итог = self.check()
        self.assertEqual(код, 1)
        self.assertEqual(итог["issues"][0]["value"], "bg-red-500")

    def test_third_font_family_is_1_monospace_is_not(self):
        self.css("a{font-family:Inter} b{font-family:'Fraunces',serif}"
                 " code{font-family:'JetBrains Mono',monospace}\n", "src/t.css")
        self.assertEqual(self.check()[0], 0)
        self.css("i{font-family:Georgia,serif}\n", "src/u.css")
        self.assertEqual(self.check()[0], 1)

    def test_anchors_entities_and_selectors_are_not_colours(self):
        self.css('<a href="#add">x</a> &#123; <style>#fade-in{opacity:1}</style>\n',
                 "src/p.html")
        self.assertEqual(self.check()[0], 0)

    def test_no_interface_sources_is_2(self):
        (self.root / "src" / "index.css").unlink()
        self.assertEqual(self.check()[0], 2)

    def test_no_tokens_is_2(self):
        (self.d / "tokens.json").unlink()
        self.assertEqual(self.check()[0], 2)


class HandoffTest(Проект):
    def prompt(self):
        sys.path.insert(0, str(TOOLS))
        import handoff
        t = {"id": "01", "name": "главная", "requirements": ["R1"], "zone": ["src/"],
             "goal": "главная", "acceptance": ["открывается"]}
        return handoff.build({"waves": {"1": [t]}}, t, "x", "", "true", None, self.d)

    def test_task_prompt_names_the_theme_when_it_exists(self):
        self.assertNotIn("## Тема", self.prompt())
        run(THEME, self.root, "--build")
        p = self.prompt()
        self.assertIn("## Тема", p)
        self.assertIn(str(self.d / "theme.css"), p)


class WiringTest(unittest.TestCase):
    def test_phase_55_checks_the_theme_before_page_check(self):
        t = (PKG / "skills" / "go" / "phases" / "5.5-глазами.md").read_text("utf-8")
        self.assertLess(t.index("tools/theme.py"), t.index("tools/page_check.py"))

    def test_change_skill_recolor_then_build_then_check(self):
        t = (PKG / "skills" / "change" / "SKILL.md").read_text("utf-8")
        a = t.index("design_recolor.py")
        b = t.index('theme.py" . --build')
        c = t.index('theme.py" .\n')
        self.assertTrue(a < b < c, (a, b, c))

    def test_bar_knows_the_theme_gate(self):
        sys.path.insert(0, str(TOOLS))
        import bar
        self.assertEqual(bar.BUILTINS["theme"][0], "theme.py")


if __name__ == "__main__":
    unittest.main()
