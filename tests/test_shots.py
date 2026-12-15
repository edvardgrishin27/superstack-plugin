#!/usr/bin/env python3
"""Снимки каждого экрана на 375 и 1440 точках, привязанные к отпечатку исходников.

Цепочка, а не функция: экраны и команду запуска кладёт в состояние тот же
`state_fields.py`, что и в бою; продукт поднимает `launch.py` внутри
`shots.py`; браузер — подставной скрипт из `fixtures/fake_browser.py`, который
говорит протоколом отладки и отдаёт PNG той ширины, что задала эмуляция.
Ширину снимка тест читает из заголовка PNG, а не из ответа инструмента.
"""
from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402
from test_launch import alive, free_port  # noqa: E402

TOOLS = PKG / "tools"
SHOTS = TOOLS / "shots.py"
FIELDS = TOOLS / "state_fields.py"
FAKE = Path(__file__).resolve().parent / "fixtures" / "fake_browser.py"
PHASE = PKG / "skills" / "go" / "phases" / "5.5-глазами.md"
PY = sys.executable


def png_width(path: Path) -> int:
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", f"{path} не PNG"
    return struct.unpack(">I", data[16:20])[0]


class Стенд(unittest.TestCase):
    """Сайт из двух страниц, команда запуска и экраны в состоянии."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "сайт"
        (self.root / ".superstack").mkdir(parents=True)
        (self.root / "index.html").write_text("<h1>Салон</h1>", "utf-8")
        (self.root / "about.html").write_text("<h1>О нас</h1>", "utf-8")
        self.state = self.root / ".superstack" / "state.json"
        self.port = free_port()
        aux = Path(self.tmp.name)
        self.pidfile, self.log = aux / "browser.pid", aux / "browser.log"
        self.browser = aux / "browser"
        self.browser.write_text(f'#!/bin/sh\nexec "{PY}" "{FAKE}" "$@"\n', "utf-8")
        self.browser.chmod(0o755)
        self.env = {**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1",
                    "PYTHONDONTWRITEBYTECODE": "1",
                    "SUPERSTACK_BROWSER": str(self.browser),
                    "FAKE_BROWSER_PIDFILE": str(self.pidfile),
                    "FAKE_BROWSER_LOG": str(self.log), "FAKE_BROWSER_LIFE": "30"}
        self.addCleanup(self.kill_browser)
        self.field("launch_cmd", f'"{PY}" -m http.server {self.port} --bind 127.0.0.1')
        self.field("launch_url", f"http://127.0.0.1:{self.port}")
        self.field("has_ui", "true")
        self.field("screens", json.dumps([{"name": "Главная", "path": "/"},
                                          {"name": "О нас", "path": "/about.html"}],
                                         ensure_ascii=False))

    def kill_browser(self):
        try:
            os.kill(int(self.pidfile.read_text()), 9)
        except (OSError, ValueError):
            pass

    def field(self, name: str, value: str) -> None:
        r = subprocess.run([PY, str(FIELDS), "set", str(self.state), name, value],
                           capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)

    def shots(self, *args, env=None):
        r = subprocess.run([PY, str(SHOTS), str(self.root), *args, "--json",
                            "--timeout", "20"],
                           capture_output=True, text=True, timeout=180,
                           env={**self.env, **(env or {})})
        try:
            итог = json.loads(r.stdout)
        except ValueError:
            итог = {"lines": [], "files": []}
        return r, итог

    def text(self, итог) -> str:
        return "\n".join(итог.get("lines", []))


@unittest.skipUnless(os.name == "posix", "группы процессов — только POSIX")
class ShotsTest(Стенд):
    def test_every_screen_at_both_widths(self):
        r, итог = self.shots()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        папка = self.root / ".superstack" / "shots"
        снимки = sorted(папка.glob("*.png"))
        self.assertEqual(len(снимки), 4, [p.name for p in снимки])
        ширины = sorted(png_width(p) for p in снимки)
        self.assertEqual(ширины, [375, 375, 1440, 1440])
        for z in json.loads((папка / "index.json").read_text("utf-8"))["shots"]:
            self.assertEqual(png_width(папка / z["file"]), z["width"])
        # Подставной браузер ходил по адресам продукта и получил ответ: снимки
        # сделаны с поднятой страницы, а не с пустой вкладки.
        визиты = [json.loads(s) for s in self.log.read_text().splitlines()]
        self.assertEqual({v["url"] for v in визиты},
                         {f"http://127.0.0.1:{self.port}/",
                          f"http://127.0.0.1:{self.port}/about.html"})
        self.assertTrue(all(v["answered"] for v in визиты), визиты)
        self.assertIn("сняты все экраны", self.text(итог))

    def test_design_probe_runs_in_the_same_pass_and_lands_in_the_index(self):
        r, итог = self.shots()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        оглавление = json.loads((self.root / ".superstack" / "shots" / "index.json")
                                .read_text("utf-8"))
        for z in оглавление["shots"]:
            self.assertIsInstance(z["probe"].get("craft"), dict,
                                  "замер дизайна не попал в оглавление снимков")

    def test_stress_data_only_on_the_phone_and_never_ships(self):
        def снимок_файлов():
            return {str(p.relative_to(self.root)): p.read_bytes()
                    for p in self.root.rglob("*") if p.is_file() and ".superstack" not in p.parts}
        до = снимок_файлов()
        r, итог = self.shots()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(снимок_файлов(), до, "стресс-данные попали в файлы проекта")
        оглавление = json.loads((self.root / ".superstack" / "shots" / "index.json")
                                .read_text("utf-8"))
        for z in оглавление["shots"]:
            if z["width"] < 600:
                self.assertIsInstance(z["probe"].get("craft_stress"), dict)
            else:
                self.assertIsNone(z["probe"].get("craft_stress"))
        стресс = [json.loads(s) for s in self.log.read_text().splitlines() if "stress" in s]
        self.assertEqual(стресс, [], "стресс-данные легли в журнал снимков вместо браузера")

    def test_source_edit_after_shots_makes_them_stale(self):
        r, _ = self.shots()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r, итог = self.shots("--check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        (self.root / "index.html").write_text("<h1>Салон красоты</h1>", "utf-8")
        r, итог = self.shots("--check")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("устарели", self.text(итог))

    def test_check_without_shots_is_1(self):
        r, итог = self.shots("--check")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("снимков нет", self.text(итог))

    def test_no_browser_is_2_with_one_phrase(self):
        r, итог = self.shots(env={"SUPERSTACK_BROWSER": str(self.root / "нет-такого")})
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertEqual(итог["lines"],
                         ["посмотреть на страницу нечем: на этой машине не нашлось браузера"])
        self.assertFalse(list((self.root / ".superstack").glob("shots/*.png")))

    def test_no_ui_is_2_nothing_to_look_at(self):
        self.field("has_ui", "false")
        r, итог = self.shots()
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("смотреть нечего", self.text(итог))

    def test_no_screens_is_2(self):
        self.field("screens", "[]")
        r, итог = self.shots()
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("ни одного экрана", self.text(итог))

    def test_screen_without_address_is_named_not_shot(self):
        self.field("screens", json.dumps([{"name": "Главная", "path": "/"},
                                          {"name": "Корзина"}], ensure_ascii=False))
        r, итог = self.shots()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("экран «Корзина» не снят", self.text(итог))
        self.assertNotIn("сняты все экраны", self.text(итог))
        self.assertEqual(len(итог["files"]), 2, итог)

    def test_product_that_does_not_answer_is_1(self):
        self.field("launch_cmd", "sleep 30")
        r, итог = self.shots("--timeout", "2")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("снимков нет", self.text(итог))

    def test_browser_is_put_out_after_shots(self):
        r, _ = self.shots()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        pid = int(self.pidfile.read_text())
        for _ in range(40):
            if not alive(pid):
                break
            time.sleep(0.1)
        self.assertFalse(alive(pid), "браузер пережил снимки")

    def report(self) -> str:
        if str(TOOLS) not in sys.path:
            sys.path.insert(0, str(TOOLS))
        import report
        return report.human(report.gather(self.root / ".superstack"))

    def test_report_shows_every_shot_by_path(self):
        r, _ = self.shots()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        текст = self.report()
        self.assertIn("КАК ВЫГЛЯДИТ", текст)
        снимки = sorted((self.root / ".superstack" / "shots").glob("*.png"))
        self.assertEqual(len(снимки), 4)
        for p in снимки:
            self.assertIn(p.relative_to(self.root).as_posix(), текст)

    def test_report_names_the_missing_browser(self):
        r, _ = self.shots(env={"SUPERSTACK_BROWSER": str(self.root / "нет-такого")})
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("посмотреть на страницу нечем", self.report())

    def test_report_is_silent_for_a_product_without_pages(self):
        self.field("has_ui", "false")
        self.assertNotIn("КАК ВЫГЛЯДИТ", self.report())

    def test_phase_calls_the_tool_instead_of_prose(self):
        текст = PHASE.read_text("utf-8")
        self.assertIn("tools/shots.py", текст)
        self.assertNotIn("Подними страницу и сними с неё снимок", текст)


@unittest.skipUnless(os.environ.get("SUPERSTACK_REAL_BROWSER") == "1",
                     "НАСТОЯЩИЙ БРАУЗЕР НЕ ПРОВЕРЕН: тест идёт только с "
                     "SUPERSTACK_REAL_BROWSER=1 и в доказательство не засчитывается")
class RealBrowserTest(Стенд):
    def setUp(self):
        super().setUp()
        self.env.pop("SUPERSTACK_BROWSER")

    def test_real_shots(self):
        r, итог = self.shots()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for f in итог["files"]:
            w = png_width(self.root / f)
            self.assertEqual(w, 375 if f.endswith("-375.png") else 1440)


if __name__ == "__main__":
    unittest.main()
