"""Стадии цепочки волны 4: одна задача, старт волны, сдача, тема, судья вида.

Настоящие инструменты подряд во временной папке с git; модели нет. Ответ
строителя подаётся файлом (`--return`), ответ судьи вида пишет стадия по
форме из signs.txt. Снимки для судьи — те, что снял подставной браузер в
стадиях волны 3.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

from chain_stages import wave3
from chain_stages.wave3 import _bad

ВОЗВРАТ = ("STATUS: {st}\nFILES: src/form.py\nTESTS: pytest → 1 passed\n"
           "INTERFACES: нет\nREQUIREMENTS: R01 done\nHANDOFF: осталась отправка\n")


def _git(p: Path, *a: str) -> str:
    return subprocess.run(["git", "-C", str(p), *a], capture_output=True, text=True,
                          check=True).stdout.strip()


def _проект(c):
    p = c.home / "w4proj"
    if p.is_dir():
        return p
    (p / "tests").mkdir(parents=True)
    (p / "src").mkdir()
    (p / "tests" / "conftest.py").write_text("", "utf-8")
    (p / "tests" / "test_ok.py").write_text("def test_ok():\n    assert 1 == 1\n", "utf-8")
    (p / ".gitignore").write_text(".superstack/\n__pycache__/\n.pytest_cache/\n", "utf-8")
    _git(p, "init", "-q")
    _git(p, "config", "user.name", "Человек")
    _git(p, "config", "user.email", "h@example.com")
    _git(p, "add", "-A")
    _git(p, "commit", "-qm", "начало")
    run = p / ".superstack"
    run.mkdir()
    (run / "spec.md").write_text("## Главная\n\nглавная\n\n## Зависимости\n"
                                 "Рантайм: несуществующая-программа\n", "utf-8")
    (run / "interfaces.md").write_text("пусто\n", "utf-8")
    st = str(run / "state.json")
    c.tool("state_fields", "set", st, "test_cmd", "pytest", cwd=p)
    c.tool("progress", "task", st, "T1", "главная", "--wave", "1", "--status", "waiting",
           "--requirements", "R01", "--zone", "src/", "--goal", "главная открывается",
           "--acceptance", "главная открывается", "--spec-sections", "Главная", cwd=p)
    c.согласие(p)
    return p


def stage_one_task_and_runtime(c):
    p = _проект(c)
    st = str(p / ".superstack" / "state.json")
    r = c.tool("crew", "check", st, "--declared", "T0", cwd=p)
    if r.returncode != 0:
        return _bad(r, "план из одной задачи не прошёл ярус T0")
    r = c.tool("env_check", "runtime", str(p), cwd=p)
    if r.returncode != 1 or "нет программы" not in r.stdout or "$" in r.stdout:
        return _bad(r, "недостающая программа не названа простыми словами")
    return ""


def stage_wave_start_leaves_no_trace_on_refusal(c):
    p = _проект(c)
    st = p / ".superstack" / "state.json"
    c.tool("progress", "task", str(st), "T2", "список", "--wave", "1", "--status", "waiting",
           "--requirements", "R01", "--goal", "список", "--acceptance", "список", cwd=p)
    до = hashlib.sha256(st.read_bytes()).hexdigest()
    r = c.tool("wave", "start", str(p), "T1,T2", cwd=p)
    if r.returncode != 1 or hashlib.sha256(st.read_bytes()).hexdigest() != до:
        return _bad(r, "отказ одной задачи изменил состояние или не отказал")
    r = c.tool("wave", "start", str(p), "T1", cwd=p)
    фаза = c.tool("derive_phase", str(p / ".superstack"), "--name", cwd=p).stdout.strip()
    c.tool("watchdog", str(p), "--stop", cwd=p)
    if r.returncode != 0 or фаза != "Пишем код":
        return _bad(r, f"после старта волны этап «{фаза}», а не «Пишем код»")
    return ""


def stage_task_is_handed_over_by_its_own_run(c):
    p = _проект(c)
    ret = c.home / "w4-return.txt"
    коммитов = _git(p, "rev-list", "--count", "HEAD")
    (p / "src" / "form.py").write_text("форма = 1\n", "utf-8")
    (p / "tests" / "test_red.py").write_text("def test_red():\n    assert 1 == 2\n", "utf-8")
    ret.write_text(ВОЗВРАТ.format(st="DONE"), "utf-8")
    r = c.tool("task_return", str(p), "T1", "--return", str(ret), cwd=p)
    if r.returncode != 1 or _git(p, "rev-list", "--count", "HEAD") != коммитов:
        return _bad(r, "красное сдалось или ушло в коммит")
    (p / "tests" / "test_red.py").unlink()
    (p / "README.md").write_text("чужое\n", "utf-8")
    r = c.tool("task_return", str(p), "T1", "--return", str(ret), cwd=p)
    if r.returncode != 1 or "вне зоны" not in r.stderr:
        return _bad(r, "файл вне зоны не пойман")
    (p / "README.md").unlink()
    ret.write_text(ВОЗВРАТ.format(st="HANDOFF"), "utf-8")
    r = c.tool("task_return", str(p), "T1", "--return", str(ret), cwd=p)
    if r.returncode == 0:
        return "передача работы сдала задачу"
    ret.write_text(ВОЗВРАТ.format(st="DONE"), "utf-8")
    r = c.tool("task_return", str(p), "T1", "--return", str(ret), cwd=p)
    if r.returncode != 0 or _git(p, "show", "--name-only", "--format=", "HEAD") != "src/form.py":
        return _bad(r, "зелёная сдача не закоммитила ровно зону")
    return ""


def stage_theme_and_view_judge(c):
    p = _проект(c)
    d = p / ".superstack" / "design"
    d.mkdir(exist_ok=True)
    (d / "tokens.json").write_text(json.dumps(wave3.ПАЛИТРА, ensure_ascii=False), "utf-8")
    r = c.tool("theme", str(p), "--build", cwd=p)
    if r.returncode != 0:
        return _bad(r, "тема не собралась")
    (p / "src" / "x.css").write_text(".x { color: #ff00ff; }\n", "utf-8")
    r = c.tool("theme", str(p), cwd=p)
    if r.returncode != 1 or "src/x.css:1" not in r.stdout:
        return _bad(r, "цвет мимо дизайна не пойман с адресом")
    сайт, _ = wave3._сайт(c)
    r = c.tool("look_verdict", "pack", str(сайт), cwd=сайт)
    signs = (сайт / ".superstack" / "look-pack" / "signs.txt").read_text("utf-8") \
        if r.returncode == 0 else ""
    if not signs:
        return _bad(r, "пакет судье не собран из снимков")
    ids = [s.split(" | ")[0] for s in signs.split("\n\n")[0].splitlines()]
    sha = signs.split("Снимки:\n")[1].splitlines()[0].split(" | ")[1]
    ответ = c.home / "look-answer.txt"
    ответ.write_text("\n".join(f"ПРИЗНАК {i} | СНИМОК {sha} | МЕСТО  | ОТВЕТ нет" for i in ids),
                     "utf-8")
    shots = сайт / ".superstack" / "shots"
    r = c.tool("look_verdict", "parse", str(ответ), "--shots", str(shots), "--out",
               str(сайт / ".superstack" / "look-verdict.json"), cwd=сайт)
    r2 = c.tool("look_verdict", "check", str(сайт), cwd=сайт)
    if r.returncode != 0 or r2.returncode != 0:
        return _bad(r2 if r.returncode == 0 else r, "верный ответ судьи не принят")
    next(iter(sorted(shots.glob("*.png")))).write_bytes(b"other")
    r = c.tool("look_verdict", "check", str(сайт), cwd=сайт)
    return "" if r.returncode == 1 else _bad(r, "изменённый снимок не сделал вердикт устаревшим")


STAGES = [
    ("волна 4: одна задача и программа для запуска", stage_one_task_and_runtime),
    ("волна 4: старт волны и отказ без следов", stage_wave_start_leaves_no_trace_on_refusal),
    ("волна 4: сдача задачи своим прогоном", stage_task_is_handed_over_by_its_own_run),
    ("волна 4: тема и судья вида", stage_theme_and_view_judge),
]
