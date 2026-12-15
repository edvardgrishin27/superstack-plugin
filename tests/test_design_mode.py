#!/usr/bin/env python3
"""Дизайн картинками без тупика, гейт только у интерфейсных тасков, правдивая панель.

Режим «картинками» пишет тот же `state_fields.py`, что и в бою. Доски и
токены в фикстурах — руками (формат тот же, что читает гейт), отметку ставит
сам `design_pull.py --record`. Панель и «где я» сравниваются друг с другом:
это требование шага, а не ожидание, взятое из кода.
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
sys.path.insert(0, str(TOOLS))
import handoff as ho  # noqa: E402
import live_panel  # noqa: E402
import report as rp  # noqa: E402

FIELDS = TOOLS / "state_fields.py"
PULL = TOOLS / "design_pull.py"
WHAT = TOOLS / "what.py"
PY = sys.executable
СРЕДА = {**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1", "PYTHONDONTWRITEBYTECODE": "1"}


def run(*args, cwd=None):
    return subprocess.run([PY, *map(str, args)], capture_output=True, text=True,
                          timeout=60, cwd=cwd, env=СРЕДА)


def task(zone):
    return {"id": "01", "name": "часть", "goal": "часть работает",
            "requirements": ["R01"], "zone": zone,
            "acceptance": ["часть работает"]}


class Проект(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.run_dir = self.root / ".superstack"
        self.design = self.run_dir / "design"
        self.design.mkdir(parents=True)
        self.state = self.run_dir / "state.json"

    def field(self, *args):
        r = run(FIELDS, "set", self.state, *args)
        self.assertEqual(r.returncode, 0, r.stderr)

    def st(self, *tasks):
        d = json.loads(self.state.read_text("utf-8")) if self.state.is_file() else {}
        return {**d, "schema": "superstack.progress.v1", "waves": {"1": list(tasks)}}

    def blockers(self, zone):
        t = task(zone)
        return ho.blockers(self.st(t), t, "что-то", "", "npm test", None, self.design)


class GateOnlyForInterfaceTest(Проект):
    def setUp(self):
        super().setUp()
        self.field("has_ui", "true")
        self.field("design_dir", str(self.design))

    def test_server_task_does_not_wait_for_the_design(self):
        self.assertEqual(self.blockers(["api/"]), [])

    def test_interface_task_with_empty_design_is_blocked(self):
        b = self.blockers(["src/components/"])
        self.assertTrue(any("дизайн не подтянут" in x for x in b), b)

    def test_vue_file_is_interface(self):
        self.assertTrue(ho.трогает_интерфейс(task(["src/views/Home.vue"])))
        self.assertFalse(ho.трогает_интерфейс(task(["api/", "src/db.py"])))

    def test_picture_mode_lets_the_interface_task_through_marked(self):
        self.field("design_mode", "картинками", "--brought", "три скриншота главной")
        self.assertEqual(self.blockers(["src/components/"]), [])
        t = task(["src/components/"])
        p = ho.build(self.st(t), t, "x", "", "npm test", None, self.design)
        self.assertIn("Дизайн принесён картинками", p)
        self.assertIn("три скриншота главной", p)


class DeclaredUiTest(Проект):
    def test_ui_without_design_blocks_the_interface_task(self):
        self.field("has_ui", "true")
        t = task(["src/pages/"])
        b = ho.blockers(self.st(t), t, "что-то", "", "npm test", None, None)
        self.assertTrue(any("у продукта есть интерфейс, а дизайна нет" in x for x in b), b)

    def test_no_ui_with_vue_in_the_zone_is_a_contradiction(self):
        self.field("has_ui", "false")
        t = task(["src/App.vue"])
        b = ho.blockers(self.st(t), t, "что-то", "", "npm test", None, None)
        self.assertTrue(any("признак разошёлся" in x for x in b), b)


class ModeFieldTest(Проект):
    def test_mode_needs_what_was_brought(self):
        self.assertEqual(run(FIELDS, "set", self.state, "design_mode",
                             "картинками").returncode, 3)
        self.assertEqual(run(FIELDS, "set", self.state, "design_mode", "картинками",
                             "--brought", " ").returncode, 3)
        self.assertEqual(run(FIELDS, "set", self.state, "design_mode", "словами",
                             "--brought", "x").returncode, 3)

    def test_report_says_the_look_rests_on_word(self):
        self.field("design_mode", "картинками", "--brought", "скриншоты из Figma")
        текст = rp.human(rp.gather(self.run_dir))
        self.assertIn("внешний вид держится на слове, а не на сверке", текст)
        self.assertIn("скриншоты из Figma", текст)


class PanelAndWhereAmITest(Проект):
    """Доски, токены и отметка дают этап дизайна, и панель с «где я» согласны."""

    def setUp(self):
        super().setUp()
        (self.design / "Main.dc.html").write_text(
            "<div style=\"background:#0a0a0c;color:#f2f2f4\">главная</div>", "utf-8")
        (self.design / "tokens.json").write_text(json.dumps(
            {"фон": "#0a0a0c", "текст": "#f2f2f4"}), "utf-8")
        r = run(PULL, self.design, "--record", "extract", "--canvas", "https://x/холст")
        self.assertEqual(r.returncode, 0, r.stderr)
        (self.run_dir / "spec.md").write_text("# спека", "utf-8")
        # Фаза 0 учила записывать «Дизайн-система» с держателем «человек».
        self.state.write_text(json.dumps({"phase": {
            "name": "Дизайн-система", "owner": "человек", "detail": "правлю холст"}},
            ensure_ascii=False), "utf-8")

    def where_am_i(self) -> dict:
        r = run(WHAT, self.root)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_accepted_design_is_the_design_stage_not_the_spec(self):
        panel = live_panel.state_with_phase(self.run_dir)["phase"]
        self.assertEqual(panel["name"], "Дизайн-система")
        self.assertIn("дизайн принят", panel["why"])

    def test_panel_and_where_am_i_name_the_same_owner(self):
        panel = live_panel.state_with_phase(self.run_dir)["phase"]
        ответ = self.where_am_i()
        self.assertEqual(ответ["evidence"]["phase"]["owner"], panel["owner"])
        self.assertEqual(ответ["evidence"]["phase"]["name"], panel["name"])


if __name__ == "__main__":
    unittest.main()
