#!/usr/bin/env python3
"""«Сайт сломался» получает хозяина: при целой системе /fix смотрит продукт.

Проекты — временные папки с одним тестом pytest; продукт поднимается тем же
`launch.py` (команда в состоянии). Счётчик заходов проверки направлен в
файл теста через переменную окружения, как у самой проверки.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402

TOOLS = PKG / "tools"
PY = sys.executable


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Продукт(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "продукт"
        (self.root / "tests").mkdir(parents=True)
        (self.root / ".superstack").mkdir()
        (self.root / "tests" / "conftest.py").write_text("", "utf-8")
        self.attempts = Path(self.tmp.name) / "attempts.json"
        import site
        self.env = {**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1",
                    "PYTHONDONTWRITEBYTECODE": "1",
                    "SUPERSTACK_VERIFY_STATE": str(self.attempts),
                    "PYTHONUSERBASE": site.getuserbase()}

    def тест(self, зелёный: bool):
        (self.root / "tests" / "test_form.py").write_text(
            "def test_order_form_sends():\n    assert " + ("1 == 1" if зелёный else
            "'оплата' == 'отправлено', 'форма заказа не отправляется'") + "\n", "utf-8")

    def check(self, said="кнопка не нажимается"):
        r = subprocess.run([PY, str(TOOLS / "product_check.py"), str(self.root), "--said", said,
                            "--json"], capture_output=True, text=True, env=self.env, timeout=300)
        return r.returncode, json.loads(r.stdout)

    def поле(self, имя, значение):
        r = subprocess.run([PY, str(TOOLS / "state_fields.py"), "set",
                            str(self.root / ".superstack" / "state.json"), имя, значение],
                           capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)


class ProductCheckTest(Продукт):
    def test_red_check_is_named_without_the_system_word(self):
        self.тест(зелёный=False)
        код, итог = self.check()
        self.assertEqual(код, 1, итог)
        текст = "\n".join(итог["lines"])
        self.assertIn("не проходит проверка", текст)
        self.assertIn("кнопка не нажимается", текст)
        self.assertNotIn("звен", текст.lower())

    def test_green_checks_ask_to_be_shown(self):
        self.тест(зелёный=True)
        порт = free_port()
        self.поле("launch_cmd", f'"{PY}" -m http.server {порт} --bind 127.0.0.1')
        self.поле("launch_url", f"http://127.0.0.1:{порт}")
        код, итог = self.check()
        self.assertEqual(код, 0, итог)
        self.assertIn("проверки ничего не нашли — покажи, что не так", итог["lines"])

    def test_no_checks_is_2(self):
        код, итог = self.check()
        self.assertEqual(код, 2, итог)

    def test_green_checks_but_the_product_does_not_rise(self):
        self.тест(зелёный=True)
        self.поле("launch_cmd", "sleep 2")
        self.поле("launch_url", f"http://127.0.0.1:{free_port()}")
        env = dict(self.env)
        код, итог = self.check()
        self.assertEqual(код, 1, итог)
        self.assertIn("продукт не поднимается", "\n".join(итог["lines"]))

    def test_third_failed_attempt_stops_and_offers_the_snapshot(self):
        self.тест(зелёный=False)
        итог = {}
        for _ in range(3):
            (self.root / "tests" / "test_form.py").write_text(
                (self.root / "tests" / "test_form.py").read_text("utf-8") + "\n", "utf-8")
            _, итог = self.check()
        self.assertTrue(итог["gave_up"], итог)
        self.assertIn("/oops", "\n".join(итог["lines"]))


class WiringTest(unittest.TestCase):
    def test_fix_skill_goes_to_the_product(self):
        t = (PKG / "skills" / "fix" / "SKILL.md").read_text("utf-8")
        self.assertIn('product_check.py" .', t)
        self.assertIn('checkpoint.py" . snap "до починки"', t)
        self.assertIn("handoff.py\" --single", t)
        self.assertNotIn("расскажи двумя словами", (TOOLS / "fix.py").read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
