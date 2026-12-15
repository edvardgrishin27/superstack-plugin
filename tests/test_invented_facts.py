#!/usr/bin/env python3
"""Волна 13, шаг 2: факт о бизнесе на странице, которого человек не говорил.

Замер 07.12.2026: на лендинге студии растяжки стояло «тренер с медицинским
образованием», «группы до 8 человек», адрес и ник — ничего из этого человек
не говорил, а пометка «Пример» была только у расписания и цен."""
from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402

sys.path.insert(0, str(PKG / "tools"))
import invented_facts as f  # noqa: E402
import page_probe  # noqa: E402

ЛЕНДИНГ = ("Студия растяжки. Ведёт занятия тренер с опытом и медицинским образованием. "
           "Группы до 8 человек. Первое занятие — знакомство. ул. Примерная, 1, 2 этаж. "
           "Пишите @stretch_studio. Разовое 1200 ₽. Рейтинг 4.9 из 5. 10 лет опыта. "
           "Телефон +7 (999) 123-45-67, hello@studio.ru.")


class Факты(unittest.TestCase):
    def test_находит_все_виды_с_лендинга_замера(self):
        виды = {вид for вид, _ in f.факты(ЛЕНДИНГ)}
        self.assertEqual(виды, {"образование", "размер групп", "адрес", "ник", "цена",
                                "рейтинг", "стаж", "телефон", "почта"})

    def test_обычный_текст_не_факт(self):
        self.assertEqual(f.факты("Первое занятие — знакомство. Коврики и пледы есть. "
                                 "Запишитесь в Telegram за минуту."), [])


class Непомеченные(unittest.TestCase):
    def test_выдумка_без_пометки_ловится(self):
        вышло = {ф["text"] for ф in f.непомеченные(ЛЕНДИНГ, [], "хочу сайт для студии растяжки")}
        self.assertIn("медицинским образованием", вышло)
        self.assertIn("до 8 человек", вышло)
        self.assertIn("@stretch_studio", вышло)

    def test_сказанное_человеком_не_выдумка(self):
        слова = "Студия растяжки, занимаемся в группах до 8 человек, пишите мне @stretch_studio"
        вышло = {ф["text"] for ф in f.непомеченные(ЛЕНДИНГ, [], слова)}
        self.assertNotIn("до 8 человек", вышло)
        self.assertNotIn("@stretch_studio", вышло)
        self.assertIn("медицинским образованием", вышло)

    def test_число_без_слова_не_засчитывается_за_сказанное(self):
        """«8» в словах про другое не делает «до 8 человек» сказанным."""
        вышло = {ф["text"] for ф in f.непомеченные("Группы до 8 человек", [],
                                                     "открыты с 8 утра")}
        self.assertIn("до 8 человек", вышло)

    def test_в_блоке_пример_помечено(self):
        вышло = f.непомеченные("Разовое 1200 ₽. Группы до 8 человек.",
                               ["Пример\nРазовое 1200 ₽"], "")
        self.assertEqual([ф["text"] for ф in вышло], ["до 8 человек"])

    def test_заглушка_не_выдумка(self):
        self.assertEqual(f.непомеченные("Адрес: [ВПИШИ: адрес студии]", [], ""), [])


class ВердиктСтраницы(unittest.TestCase):
    def test_выдумка_роняет_вердикт_и_называет_факт(self):
        провалы = page_probe.вердикт([{"screen": "Главная", "width": 375, "text": "x",
                                       "media": 1, "scrollWidth": 375, "viewport": 375,
                                       "invented": [{"kind": "образование",
                                                     "text": "медицинским образованием"}]}])
        self.assertEqual([п["why"] for п in провалы], ["probe_invented_facts"])
        self.assertIn("медицинским образованием", провалы[0]["detail"])

    def test_замер_отдаёт_тексты_блоков_пример(self):
        self.assertIn("querySelectorAll('[data-sample]')", page_probe.ЗАМЕР)
        self.assertIn("sample", page_probe.ЗАМЕР)

    def test_снимки_считают_выдумки_по_словам_человека(self):
        текст = (PKG / "tools" / "shots.py").read_text("utf-8")
        self.assertIn('замер["invented"] = invented_facts.непомеченные(', текст)
        self.assertIn("слова = слова_человека(root)", текст)

    def test_строитель_знает_правило(self):
        роль = (PKG / "agents" / "builder.md").read_text("utf-8")
        self.assertIn("`data-sample`", роль)
        self.assertIn("invented_facts.py", роль)
        языки = json.loads((PKG / "data" / "plain-ru.json").read_text("utf-8"))
        self.assertIn("probe_invented_facts", json.dumps(языки, ensure_ascii=False))


@unittest.skipUnless(os.environ.get("SUPERSTACK_REAL_BROWSER") == "1",
                     "настоящий браузер — SUPERSTACK_REAL_BROWSER=1")
class ВНастоящемБраузере(unittest.TestCase):
    def test_блок_пример_доходит_до_замера(self):
        import re
        import subprocess
        import tempfile
        import shots
        тело = ("<section data-sample><b>Пример</b><p>Разовое 1200 ₽</p></section>"
                "<p>Группы до 8 человек</p>")
        html = ("<!doctype html><html lang=ru><head><meta charset=utf-8></head><body>"
                f"{тело}<pre id=out></pre><script>document.getElementById('out')"
                f".textContent = 'RESULT' + JSON.stringify({page_probe.ЗАМЕР});</script>"
                "</body></html>")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "p.html"
            p.write_text(html, "utf-8")
            out = subprocess.run([shots.найти_браузер(), "--headless=new", "--disable-gpu",
                                  f"--user-data-dir={d}/u", "--virtual" "-time-bud" "get=2000",
                                  "--dump-dom", p.as_uri()],
                                 capture_output=True, text=True, timeout=60).stdout
        замер = json.loads(re.search(r"RESULT(\{.*?\})</pre>", out, re.S).group(1)
                           .replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">"))
        вышло = f.непомеченные(замер["text"], замер["sample"], "")
        self.assertEqual([ф["text"] for ф in вышло], ["до 8 человек"])


if __name__ == "__main__":
    unittest.main()
