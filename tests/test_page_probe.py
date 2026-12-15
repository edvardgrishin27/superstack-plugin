#!/usr/bin/env python3
"""Провал по отрисованной странице: пустота, ошибки загрузки, заглушки, прокрутка вбок.

Два слоя. Вердикт кормится замерами напрямую: так видно каждое правило по
отдельности. Цепочка идёт через `shots.py` и подставной браузер: страница
«отрисовывает» то, что задаёт фикстура, и инструмент обязан упасть по
отрисованному, даже когда исходники чистые.
"""
from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402
from test_shots import Стенд  # noqa: E402

sys.path.insert(0, str(PKG / "tools"))
import page_probe  # noqa: E402

DIRECTION = PKG / "skills" / "go" / "phases" / "direction.md"
PHASE = PKG / "skills" / "go" / "phases" / "5.5-глазами.md"


def замер(**kw):
    base = {"screen": "Главная", "width": 375, "text": "Салон на Лесной",
            "media": 1, "errors": [], "scrollWidth": 375, "viewport": 375,
            "widest": None}
    return {**base, **kw}


def причины(*замеры):
    return [p["why"] for p in page_probe.вердикт(list(замеры))]


class VerdictTest(unittest.TestCase):
    def test_page_with_text_passes(self):
        self.assertEqual(причины(замер(), замер(width=1440, viewport=1440,
                                                scrollWidth=1440)), [])

    def test_empty_page_is_white_screen(self):
        self.assertEqual(причины(замер(text="  ", media=0)), ["probe_white_screen"])

    def test_picture_alone_is_not_white(self):
        self.assertEqual(причины(замер(text="", media=1)), [])

    def test_load_error_fails(self):
        self.assertEqual(причины(замер(errors=["TypeError: x is undefined"])),
                         ["probe_errors"])

    def test_three_distinct_placeholders_fail_two_pass(self):
        два = "[ВПИШИ: цена] и [ВПИШИ: адрес]"
        self.assertEqual(причины(замер(text=два)), [])
        self.assertEqual(причины(замер(text=два + " [ВПИШИ: телефон]")),
                         ["probe_placeholders"])

    def test_sideways_scroll_only_on_phone(self):
        self.assertEqual(причины(замер(scrollWidth=900, widest="div.wide")),
                         ["probe_scrolls_sideways"])
        self.assertEqual(причины(замер(width=1440, viewport=1440, scrollWidth=1600)), [])
        self.assertEqual(page_probe.вердикт([замер(scrollWidth=900, widest="div.wide")])
                         [0]["selector"], "div.wide")


@unittest.skipUnless(os.name == "posix", "группы процессов — только POSIX")
class RenderedChainTest(Стенд):
    def pages(self, spec: dict) -> None:
        f = Path(self.tmp.name) / "pages.json"
        f.write_text(json.dumps(spec, ensure_ascii=False), "utf-8")
        self.env["FAKE_BROWSER_PAGES"] = str(f)

    def test_page_with_text_is_0(self):
        self.pages({"/": {"text": "Салон"}, "/about.html": {"text": "О нас"}})
        r, итог = self.shots()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_empty_root_is_white_screen(self):
        self.pages({"/": {"text": "", "media": 0}})
        r, итог = self.shots()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("экран «Главная» на ширине 375: пустой экран", self.text(итог))

    def test_error_while_loading_is_1(self):
        self.pages({"/about.html": {"text": "О нас",
                                    "errors": ["TypeError: cart is undefined"]}})
        r, итог = self.shots()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("ошибку при загрузке", self.text(итог))
        self.assertIn("cart is undefined", self.text(итог))

    def test_rendered_placeholders_fail_even_with_clean_vue_source(self):
        # Исходник на .vue без единой заглушки: заглушки приходят из данных
        # во время отрисовки. Проверка по исходникам их не видит.
        (self.root / "App.vue").write_text("<template><main>{{ text }}</main></template>",
                                           "utf-8")
        текст = " ".join(f"[ВПИШИ: поле {i}]" for i in range(5))
        self.pages({"/": {"text": текст}})
        r, итог = self.shots()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("5 незаполненных мест", self.text(итог))

    def test_wide_block_on_phone_is_1_and_selector_stays_in_json(self):
        self.pages({"/": {"text": "Салон", "scrollWidth": 900,
                          "widest": "div.price-table"}})
        r, итог = self.shots()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("экран «Главная» на ширине 375: на телефоне страница уезжает вбок",
                      self.text(итог))
        self.assertNotIn("1440: на телефоне", self.text(итог))
        self.assertNotIn("price-table", self.text(итог))
        self.assertIn("div.price-table", [p.get("selector") for p in итог["problems"]])

    def test_report_carries_the_verdict(self):
        self.pages({"/": {"text": "", "media": 0}})
        self.shots()
        if str(PKG / "tools") not in sys.path:
            sys.path.insert(0, str(PKG / "tools"))
        import report
        текст = report.human(report.gather(self.root / ".superstack"))
        self.assertIn("КАК ВЫГЛЯДИТ", текст)
        self.assertIn("пустой экран", текст)


class PhaseTextTest(unittest.TestCase):
    def test_direction_says_what_the_rendered_check_measures(self):
        текст = DIRECTION.read_text("utf-8")
        self.assertNotIn("движение, состояния и размеры экрана этот инструмент не измеряет",
                         текст)
        self.assertIn("белый экран", текст)

    def test_phase_names_the_rendered_measures(self):
        текст = PHASE.read_text("utf-8")
        for слово in ("белый экран", "ошибк", "заглуш", "вбок"):
            self.assertIn(слово, текст)


if __name__ == "__main__":
    unittest.main()
