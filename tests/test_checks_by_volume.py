#!/usr/bin/env python3
"""Волна 7, шаг 6: проверки по объёму. По ходу строитель гоняет тесты своей
зоны, полный набор — один раз при сдаче (его гоняет инструмент сдачи, без
зелёного сдачи нет). Дозапрос продолжает того же помощника, а не нового."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402

sys.path.insert(0, str(PKG / "tools"))
import handoff as ho  # noqa: E402
import review  # noqa: E402


def task(**over):
    t = {"id": "03", "name": "бот", "goal": "бот отвечает", "requirements": ["R01"],
         "zone": ["src/bot/"], "acceptance": ["отвечает"]}
    return {**t, **over}


class Объём(unittest.TestCase):
    def test_промпт_зовёт_тесты_зоны_и_полный_набор_раз(self):
        p = ho.build({"waves": {"1": [task()]}}, task(), "", "", "pytest", None, None)
        self.assertIn("По ходу работы гоняй только тесты своей зоны (src/bot/)", p)
        self.assertIn("Весь набор `pytest` — один раз перед сдачей", p)
        self.assertIn("сдача без полного зелёного не примется", p)

    def test_дозапрос_продолжает_того_же(self):
        r = review.repair_route({"followups": 0}, review.SHORTFALL, "падает тест")
        self.assertEqual(r["step"], "дозапрос")
        self.assertIn("Resume agent", r["how"])

    def test_сдача_гоняет_полный_набор_сама(self):
        """Сужение проверки строителя держится на том, что сдача — полный
        прогон: task_return зовёт verify, а не тесты зоны."""
        t = (PKG / "tools" / "task_return.py").read_text("utf-8")
        self.assertIn("verify", t)


if __name__ == "__main__":
    unittest.main()
