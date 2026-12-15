"""Стадии цепочки волны 3: поднять, снять, измерить, дизайн в промпт, перекраска.

Настоящие инструменты подряд на временном сайте из двух страниц. Браузер —
подставной скрипт из tests/fixtures: он говорит протоколом отладки и отдаёт
PNG нужной ширины. Доски и токены дизайна пишутся руками (холст здесь не
нужен), всё остальное — инструментами поставки, как в бою.
"""
from __future__ import annotations

import json
import socket
import sys
from pathlib import Path

FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures"
ПАЛИТРА = {"фон": "#0a0a0c", "текст": "#f2f2f4",
           "приглушённый": "#86868f", "акцент": "#6355d9"}
ДОСКА = ('<div style="background:#0a0a0c;color:#f2f2f4;font-family:Inter">'
         '<p style="color:#86868f">т</p><button style="background:#6355d9">д</button></div>')


def _bad(r, what: str) -> str:
    tail = (r.stderr or r.stdout or "").strip().splitlines()
    return f"{what} (код {r.returncode}): {tail[-1][:160] if tail else 'пусто'}"


def _порт() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _открыт(порт: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", порт)) == 0


def _сайт(c):
    """Сайт, браузер и среда: (папка, среда). Создаётся один раз на прогон."""
    p = c.home / "w3site"
    if p.is_dir():
        return p, c.w3env
    (p / ".superstack").mkdir(parents=True)
    (p / "index.html").write_text("<h1>Салон</h1>", "utf-8")
    (p / "about.html").write_text("<h1>О нас</h1>", "utf-8")
    браузер = c.home / "browser"
    браузер.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FIXTURES / "fake_browser.py"}" "$@"\n',
                       "utf-8")
    браузер.chmod(0o755)
    c.w3env = {"SUPERSTACK_BROWSER": str(браузер), "FAKE_BROWSER_LIFE": "60"}
    c.w3port = _порт()
    st = str(p / ".superstack" / "state.json")
    for имя, значение in (
            ("launch_cmd", f'"{sys.executable}" -m http.server {c.w3port} --bind 127.0.0.1'),
            ("launch_url", f"http://127.0.0.1:{c.w3port}"), ("has_ui", "true"),
            ("screens", json.dumps([{"name": "Главная", "path": "/"},
                                    {"name": "О нас", "path": "/about.html"}],
                                   ensure_ascii=False))):
        r = c.tool("state_fields", "set", st, имя, значение, cwd=p)
        if r.returncode != 0:
            raise RuntimeError(_bad(r, f"поле {имя} не записано"))
    return p, c.w3env


def stage_launch_and_put_out(c):
    p, env = _сайт(c)
    r = c.tool("launch", str(p), "--probe", "--timeout", "20", cwd=p, extra_env=env)
    if r.returncode != 0:
        return _bad(r, "продукт не поднялся")
    return "после подъёма порт остался занят" if _открыт(c.w3port) else ""


def stage_shots_and_rendered_verdict(c):
    p, env = _сайт(c)
    r = c.tool("shots", str(p), "--json", "--timeout", "20", cwd=p, extra_env=env)
    снимки = sorted((p / ".superstack" / "shots").glob("*.png"))
    if r.returncode != 0 or len(снимки) != 4:
        return _bad(r, f"снимков {len(снимки)} вместо 4")
    (p / "index.html").write_text("<h1>Салон красоты</h1>", "utf-8")
    r = c.tool("shots", str(p), "--check", cwd=p, extra_env=env)
    if r.returncode != 1 or "устарели" not in r.stdout:
        return _bad(r, "правка исходника не сделала снимки устаревшими")
    страницы = c.home / "pages.json"
    страницы.write_text(json.dumps({"/": {"text": "", "media": 0}}), "utf-8")
    r = c.tool("shots", str(p), "--timeout", "20", cwd=p,
               extra_env={**env, "FAKE_BROWSER_PAGES": str(страницы)})
    if r.returncode != 1 or "пустой экран" not in r.stdout:
        return _bad(r, "пустая страница не дала «пустой экран»")
    return ""


def stage_design_reaches_the_builder(c):
    p, env = _сайт(c)
    d = p / ".superstack" / "design"
    d.mkdir()
    (d / "Main.dc.html").write_text(ДОСКА, "utf-8")
    (d / "tokens.json").write_text(json.dumps(ПАЛИТРА, ensure_ascii=False), "utf-8")
    run, st = p / ".superstack", str(p / ".superstack" / "state.json")
    for tool, *args in (
            ("design_pull", str(d), "--record", "extract", "--canvas", "https://x/холст"),
            ("design_intent", str(d), "--reference", "как linear.app", "--direction", "тёмная роскошь"),
            ("state_fields", "set", st, "design_dir", ".superstack/design"),
            ("progress", "task", st, "01", "Главная", "--status", "waiting",
             "--requirements", "R01", "--zone", "src/pages/", "--goal", "главная",
             "--acceptance", "главная открывается", "--quotes", "как linear.app",
             "--spec-sections", "Главная")):
        r = c.tool(tool, *args, cwd=p)
        if r.returncode != 0:
            return _bad(r, f"«{tool}» не удалось")
    (run / "iface.md").write_text("пусто", "utf-8")
    (run / "spec.md").write_text("## Главная\n\nглавная страница салона\n", "utf-8")
    if not c.согласие(p):
        return "«да» на план не записалось"
    r = c.tool("handoff", st, "01", "--interfaces", str(run / "iface.md"),
               "--spec", str(run / "spec.md"),
               "--test-cmd", "true", "--design", str(d), cwd=p)
    if r.returncode != 0 or not all(f"{k}: {v}" in r.stdout for k, v in ПАЛИТРА.items()):
        return _bad(r, "промпт таска без утверждённых цветов")
    r = c.tool("handoff", "--single", "кнопка заметнее", "--zone", "src/", "--done",
               "видно", "--tests", "true", cwd=p)
    if r.returncode != 0 or ПАЛИТРА["акцент"] not in r.stdout:
        return _bad(r, "одна правка без утверждённых цветов")
    r = c.tool("design_recolor", str(d), "--role", "акцент", "--to", "#2f6fdb", cwd=p)
    if r.returncode != 0:
        return _bad(r, "перекраска не прошла")
    r = c.tool("design_pull", str(d), "--check", cwd=p)
    return "" if r.returncode == 0 else _bad(r, "гейт красный после перекраски")


def stage_report_shows_shots_without_the_command(c):
    p, env = _сайт(c)
    r = c.tool("report", str(p / ".superstack"), cwd=p, extra_env=env)
    if r.returncode != 0:
        return _bad(r, "отчёт не собрался")
    if "http.server" in r.stdout:
        return "отчёт показывает человеку команду запуска"
    if "КАК ВЫГЛЯДИТ" not in r.stdout or ".superstack/shots/screen-01-375.png" not in r.stdout:
        return "отчёт не показывает снимки"
    return ""


STAGES = [
    ("волна 3: поднять и погасить", stage_launch_and_put_out),
    ("волна 3: снимки и вердикт по отрисованной странице", stage_shots_and_rendered_verdict),
    ("волна 3: дизайн доезжает до строителя и перекраска", stage_design_reaches_the_builder),
    ("волна 3: отчёт со снимками и без команды", stage_report_shows_shots_without_the_command),
]
