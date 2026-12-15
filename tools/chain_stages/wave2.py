"""Стадии цепочки волны 2: от точки начала прогона до слова «готово».

Настоящие инструменты на временной папке с git, модели в петле нет: ответ
судьи берётся готовым файлом из tests/fixtures. Зелёный путь кончается
словом «Готово.», красный — словами «Сделано не всё», и каждый путь сверен по
четырём читателям итога: отчёту, «что там», уведомлению и хуку хода.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

FIXTURE = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "judge_answer.txt"
BRIEF = "принимает заявки на ремонт техники\n"
BAR = {"schema": "superstack.bar.v1", "why": "проверка зелёная",
       "gates": [{"name": "проверка", "builtin": "verify"}]}


def _bad(r, what: str) -> str:
    tail = (r.stderr or r.stdout or "").strip().splitlines()
    return f"{what} (код {r.returncode}): {tail[-1][:160] if tail else 'пусто'}"


def _git(p: Path, *a: str) -> None:
    subprocess.run(["git", *a], cwd=str(p), check=True, capture_output=True,
                   env={"PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin",
                        "HOME": str(p.parent), "GIT_AUTHOR_NAME": "t",
                        "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                        "GIT_COMMITTER_EMAIL": "t@t"})


def _project(c, name: str, red: bool):
    """Проект до слова «готово»: (папка, None) или (None, что не вышло)."""
    p = c.home / name
    (p / "tests").mkdir(parents=True)
    (p / "tests" / "conftest.py").write_text("", "utf-8")
    (p / "tests" / "test_ok.py").write_text("def test_ok():\n    assert 1 == 1\n", "utf-8")
    _git(p, "init", "-q")
    _git(p, "add", "-A")
    _git(p, "commit", "-qm", "init")
    for args, what in ((("enable", str(p)), "заведение"),
                       (("checkpoint", str(p), "start"), "точка начала")):
        r = c.tool(*args)
        if r.returncode != 0:
            return None, _bad(r, f"{what} не удалось")
    run = p / ".superstack"
    (run / "brief.md").write_text(BRIEF, "utf-8")
    (p.parent / f"{name}-request.txt").write_text(BRIEF, "utf-8")
    man, state = str(run / "manifest.json"), str(run / "state.json")
    steps = [("manifest", "init", man, str(run / "brief.md")),
             ("manifest", "add", man, "R01", "--quote", "принимает заявки"),
             ("manifest", "add", man, "R02", "--quote", "ремонт техники"),
             # Волна 3: G2 требует признака интерфейса; здесь продукт без страниц.
             ("state_fields", "set", state, "has_ui", "false")]
    for i, (tid, rid) in enumerate((("T1", "R01"), ("T2", "R02")), 1):
        (p / f"f{i}.py").write_text(f"v{i} = {i}\n", "utf-8")
        _git(p, "add", "-A")
        _git(p, "commit", "-qm", f"часть {i}")
        st = "waiting" if i == 1 else "claimed"
        steps.append(("progress", "task", state, tid, f"Часть {i}", "--status", st,
                      "--requirements", rid))
    for tool, *args in steps:
        r = c.tool(tool, *args)
        if r.returncode != 0:
            return None, _bad(r, f"«{tool} {args[0]}» не удалось")
    if red:
        (p / "tests" / "test_red.py").write_text("def test_red():\n    assert 1 == 2\n", "utf-8")
    r = c.tool("blind_accept", "collect", "--json", str(p), str(p.parent / f"{name}-request.txt"))
    shown = (json.loads(r.stdout).get("shown_files") if r.stdout.strip() else None) or []
    if not {"f1.py", "f2.py"} <= set(shown):
        return None, f"в пакет приёмки не вошли оба файла работы: {shown}"
    shutil.copy(FIXTURE, run / "blind-answer.txt")
    r = c.tool("blind_answer", "record", "--json", str(p))
    if r.returncode != 0:
        return None, _bad(r, "вердикт приёмки не записан")
    for rid in ("R01", "R02"):
        c.tool("manifest", "set", man, rid, "done", "--where", "f1.py")
    r = c.tool("manifest", "coverage", man, "--found", "0", "--fixed", "0",
               "--deferred", "0", "--by", "цепочка", "--deferred-what", "")
    if r.returncode != 0:
        return None, _bad(r, "покрытие не записано")
    (run / "bar.json").write_text(json.dumps(BAR), "utf-8")
    return p, None


def _hook(c, p: Path) -> str:
    r = c.run(c.hooks / "verify-gate.py", stdin=json.dumps({"cwd": str(p), "session_id": "w2"}),
              cwd=p, extra_env={"CLAUDE_PROJECT_DIR": str(p)})
    return r.stdout


def _notice(c, p: Path) -> str:
    код = ("import sys; sys.path.insert(0, sys.argv[1]); import notify; "
           "from pathlib import Path; print(notify.текст_итога(Path(sys.argv[2]))[0])")
    r = subprocess.run([sys.executable, "-c", код, str(c.tools), str(p)],
                       capture_output=True, text=True, env=c.env(), cwd=str(p))
    return r.stdout.strip()


def _readers(c, p: Path, want_ready: bool):
    """Итог сдачи читают отчёт, «что там» и уведомление — все одним словом."""
    run = p / ".superstack"
    итог = json.loads((run / "result.json").read_text("utf-8"))
    if итог["verdict"] != ("ready" if want_ready else "not_all"):
        return f"вердикт итога «{итог['verdict']}»: {[x['text'] for x in итог['reasons']][:2]}"
    first = (c.tool("report", str(run)).stdout.strip().splitlines() or [""])[0]
    ok = first.startswith("Готово.") if want_ready else first.startswith("Сделано не всё")
    if not ok:
        return f"отчёт начался словами «{first[:50]}»"
    line = json.loads(c.tool("what", "--json", str(p)).stdout).get("line", "")
    if ("готово" in line.lower()) != want_ready:
        return f"«что там» сказал «{line[:60]}»"
    note = _notice(c, p)
    return None if note.splitlines()[:1] == итог["notice"][:1] else f"уведомление «{note[:50]}»"


def stage_green_run_says_ready(c):
    p, why = _project(c, "w2green", red=False)
    if why:
        return why
    r = c.tool("verify", "--json", str(p), cwd=p)
    st = str(p / ".superstack" / "state.json")
    r2 = r
    for tid, name in (("T1", "Часть 1"), ("T2", "Часть 2")):
        r2 = c.tool("progress", "task", st, tid, name, "--status", "proven", cwd=p) \
            if r.returncode == 0 else r2
    if r.returncode != 0 or r2.returncode != 0 or '"claimed"' in Path(st).read_text("utf-8") \
            or '"waiting"' in Path(st).read_text("utf-8"):
        return _bad(r2 if r.returncode == 0 else r, "части не стали доказанными")
    if '"block"' in _hook(c, p):
        return "хук держит ход на зелёной проверке"
    r = c.tool("close_run", str(p), "--json", cwd=p)
    return _readers(c, p, True) if r.returncode == 0 else _bad(r, "сдача не сказала «готово»")


def stage_red_run_says_not_all(c):
    p, why = _project(c, "w2red", red=True)
    if why:
        return why
    if '"block"' not in _hook(c, p):
        return "хук не держит ход на красном тесте"
    r = c.tool("close_run", str(p), "--json", cwd=p)
    if r.returncode != 1:
        return _bad(r, "сдача не отказала красному")
    return _readers(c, p, False)


STAGES = [
    ("волна 2: зелёный путь до слова «Готово»", stage_green_run_says_ready),
    ("волна 2: красный путь до слов «Сделано не всё»", stage_red_run_says_not_all),
]
