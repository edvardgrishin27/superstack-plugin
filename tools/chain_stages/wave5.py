"""Стадии цепочки волны 5: починка, журнал реплик, согласие, продолжение,
красное по цитате, раунд интервью. Хуки зовутся как у хоста: по `hooks.json`
с отбором по `matcher`, поэтому расхождение события и хука роняет стадию."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from chain_stages.wave3 import _bad

КЛЮЧ = "ghp_" + "Q1w2E3r4T5y6U7i8O9p0A1s2D3f4"


def сказал(c, p: Path, текст: str, откуда: "Path | None" = None) -> None:
    c.hook("UserPromptSubmit", "", {"hook_event_name": "UserPromptSubmit",
                                     "prompt": текст, "cwd": str(откуда or p)}, откуда or p)


def красный(p: Path, есть: bool) -> None:
    f = p / "tests" / "test_red.py"
    f.write_text("def test_red():\n    assert 1 == 2\n", "utf-8") if есть else f.unlink()


def _проект(c) -> Path:
    p = c.home / "w5proj"
    if p.is_dir():
        return p
    run = p / ".superstack"
    (p / "tests").mkdir(parents=True)
    (p / "src").mkdir()
    (p / "tests" / "test_ok.py").write_text("def test_ok():\n    assert 1 == 1\n", "utf-8")
    run.mkdir()
    for имя, текст in (("brief.md", "запись на занятия и оплата онлайн\n"),
                       ("spec.md", "## Запись\n\nзапись\n"), ("iface.md", "пусто\n")):
        (run / имя).write_text(текст, "utf-8")
    st = str(run / "state.json")
    for t, *a in (("enable", str(p)),
                  ("manifest", "init", str(run / "manifest.json"), str(run / "brief.md")),
                  ("manifest", "add", str(run / "manifest.json"), "R01", "--quote", "оплата онлайн"),
                  ("state_fields", "set", st, "test_cmd", "pytest"),
                  ("progress", "task", st, "T1", "запись", "--wave", "1", "--status", "waiting",
                   "--requirements", "R01", "--zone", "src/", "--goal", "запись работает",
                   "--acceptance", "запись открывается", "--spec-sections", "Запись")):
        r = c.tool(t, *a, cwd=p)
        if r.returncode != 0:
            raise RuntimeError(f"{t}: {r.stderr.strip()[-200:]}")
    return p


def stage_fix_names_the_breakage(c):
    p = _проект(c)
    красный(p, True)
    r = c.tool("product_check", str(p), "--said", "сайт сломался", cwd=p)
    красный(p, False)
    if r.returncode != 1 or "звено" in r.stdout or "не проходит проверка" not in r.stdout:
        return _bad(r, "красная проверка не названа как поломка простыми словами")
    return ""


def stage_said_journal_outside_and_clean(c):
    p = _проект(c)
    сказал(c, p, f"вот токен {КЛЮЧ}, оплата онлайн не нужна", откуда=p / "src")
    if c.host == "codex":
        # Живой прогон 16.12.2026: на Codex данные в .superstack/host проекта
        # (песочница не пускает дальше). Журнал там, но вне git и снимков.
        место = p / ".superstack" / "host"
        текст = "".join(f.read_text("utf-8") for f in (место / "said").glob("*.jsonl"))
        вне = (место / ".gitignore").is_file() and \
            (место / ".gitignore").read_text("utf-8").strip() == "*"
        if not вне or КЛЮЧ in текст or "оплата онлайн не нужна" not in текст:
            return "журнал не спрятан от git, ключ остался в нём или реплика не записана"
    else:
        текст = "".join(f.read_text("utf-8") for f in (c.state / "said").glob("*.jsonl"))
        if any(p.rglob("*.jsonl")) or КЛЮЧ in текст or "оплата онлайн не нужна" not in текст:
            return "журнал лежит в проекте, ключ остался в нём или реплика не записана"
    m = str(p / ".superstack" / "manifest.json")
    r = c.tool("manifest", "drop", m, "R01", "--said", "оплату убираем", cwd=p)
    r2 = c.tool("manifest", "drop", m, "R01", "--said", "оплата онлайн не нужна", cwd=p)
    return "" if (r.returncode, r2.returncode) == (1, 0) else \
        _bad(r if r.returncode != 1 else r2, "снятие требования мимо журнала реплик")


def stage_handoff_waits_for_the_yes(c):
    p = _проект(c)
    st, run = str(p / ".superstack" / "state.json"), p / ".superstack"
    вызов = ("handoff", st, "T1", "--interfaces", str(run / "iface.md"), "--spec",
             str(run / "spec.md"), "--test-cmd", "pytest")
    r = c.tool(*вызов, cwd=p)
    if r.returncode != 1 or "не подтвердил план" not in r.stderr:
        return _bad(r, "передача прошла без «да» на план")
    c.tool("said", "plan-shown", str(p), cwd=p)
    сказал(c, p, "да, план годится")
    r = c.tool("said", "plan-ok", str(p), "да, план годится", cwd=p)
    r2 = c.tool(*вызов, cwd=p)
    return "" if r.returncode == 0 and r2.returncode == 0 else _bad(r2, "«да» из журнала не открыло передачу")


def stage_resume_after_compact_and_break(c):
    if c.host == "antigravity":
        # Сжатия и продолжения сессии у Antigravity нет (data/hosts/antigravity.json:
        # precompact): мост такие зовы не передает, и стадия это подтверждает.
        p = _проект(c)
        return "" if c.hook("SessionStart", "compact", {"source": "compact", "cwd": str(p)}, p) == [] \
            else "на Antigravity сводка после сжатия будто бы пришла"
    p = _проект(c)
    st, run = p / ".superstack" / "state.json", p / ".superstack"
    сейчас = datetime.now(timezone.utc)
    c.tool("progress", "task", str(st), "T1", "запись", "--status", "running",
           "--started", сейчас.isoformat(timespec="seconds"), cwd=p)
    до = st.read_bytes()
    этап = c.tool("derive_phase", str(run), "--name", cwd=p).stdout.strip()
    ответы = c.hook("SessionStart", "compact", {"source": "compact", "cwd": str(p)}, p)
    if not ответы or st.read_bytes() != до:
        return "после сжатия хук не позван или состояние изменилось"
    срез = json.loads(ответы[0].stdout or "{}").get("hookSpecificOutput", {})
    if not этап or этап not in срез.get("additionalContext", ""):
        return f"срез после сжатия не называет этап «{этап}»"
    давно = (сейчас - timedelta(hours=3)).isoformat(timespec="seconds")
    c.tool("progress", "task", str(st), "T1", "запись", "--status", "running", "--started", давно, cwd=p)
    c.hook("SessionStart", "resume", {"source": "resume", "cwd": str(p)}, p)
    статус = [t for t in json.loads(st.read_text("utf-8"))["waves"]["1"] if t["id"] == "T1"][0]["status"]
    return "" if статус == "waiting" else f"на продолжении задача осталась «{статус}»"


def stage_red_accepted_only_by_his_quote(c):
    p = _проект(c)
    красный(p, True)
    r = c.tool("close_run", str(p), "--accept-quote", "принимаю как есть", cwd=p)
    if r.returncode != 1 or (p / ".superstack" / "result.json").is_file():
        return _bad(r, "красное принято выдуманной цитатой")
    сказал(c, p, "принимаю как есть, доделаем потом")
    r = c.tool("close_run", str(p), "--accept-quote", "принимаю как есть", "--json", cwd=p)
    красный(p, False)
    вердикт = json.loads((p / ".superstack" / "result.json").read_text("utf-8")).get("verdict") \
        if (p / ".superstack" / "result.json").is_file() else None
    return "" if вердикт == "accepted" else _bad(r, f"вердикт «{вердикт}», а не «принято»")


def stage_interview_round_and_ok(c):
    p = c.home / "w5iv"
    (p / ".superstack").mkdir(parents=True, exist_ok=True)
    c.tool("enable", str(p), cwd=p)
    for i in range(1, 6):
        c.tool("interview", str(p), "add", f"Q{i}", "--question", f"вопрос {i}",
               "--recommend", f"ответ {i}", cwd=p)
    r = c.tool("interview", str(p), "round", "Q1,Q2,Q3,Q4,Q5", cwd=p)
    if r.returncode != 1:
        return _bad(r, "раунд из пяти вопросов выдан")
    c.tool("interview", str(p), "round", "Q1,Q2,Q3,Q4", cwd=p)
    сказал(c, p, "ок")
    r = c.tool("interview", str(p), "ok", "--said", "ок", "--json", cwd=p)
    улажено = {у["id"] for у in json.loads(r.stdout or "{}").get("улажено", [])}
    return "" if улажено == {"Q1", "Q2", "Q3", "Q4"} else _bad(r, f"«ок» закрыло {sorted(улажено)}")


STAGES = [
    ("волна 5: починка называет поломку", stage_fix_names_the_breakage),
    ("волна 5: журнал реплик вне проекта и без ключей", stage_said_journal_outside_and_clean),
    ("волна 5: передача ждёт «да» на план", stage_handoff_waits_for_the_yes),
    ("волна 5: продолжение после сжатия и перерыва", stage_resume_after_compact_and_break),
    ("волна 5: красное принимается только его словами", stage_red_accepted_only_by_his_quote),
    ("волна 5: раунд интервью и одно «ок»", stage_interview_round_and_ok),
]
