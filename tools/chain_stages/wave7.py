"""Стадии цепочки волны 7: журналы ведущего и помощников, роли и модели,
цены, бюджет, потолок и вопрос человеку — настоящими инструментами на
фикстурах журналов (модели нет). Журналы лежат там, где их пишет хост:
`~/.claude/projects/<папка>/<сессия>/subagents/`, под временным домом цепочки.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from chain_stages.wave3 import _bad


def _запись(mid: str, out: int, model: str = "") -> str:
    msg = {"id": mid, "usage": {"output_tokens": out, "input_tokens": 0,
                                "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}}
    if model:
        msg["model"] = model
    return json.dumps({"timestamp": datetime.now(timezone.utc).isoformat(),
                       "message": msg}) + "\n"


def _проект(c) -> Path:
    p = c.home / "w7proj"
    if p.is_dir():
        return p
    (p / ".superstack").mkdir(parents=True)
    st = str(p / ".superstack" / "state.json")
    for tid in ("01", "02"):
        c.tool("progress", "task", st, tid, f"часть {tid}", "--wave", "1", "--status", "waiting",
               "--requirements", "R01", "--zone", f"src/{tid}/", "--goal", "работает",
               "--acceptance", "открывается", cwd=p)
    журналы = c.home / ".claude" / "projects" / re.sub(r"[^a-zA-Z0-9]", "-", str(p.resolve()))
    помощники = журналы / "s1" / "subagents"
    помощники.mkdir(parents=True)
    (журналы / "s1.jsonl").write_text(_запись("m1", 2000, "claude-opus-5-5"), "utf-8")
    (помощники / "agent-a.jsonl").write_text(_запись("a1", 30000), "utf-8")
    (помощники / "agent-a.meta.json").write_text(json.dumps(
        {"agentType": "builder", "model": "claude-sonnet-5-5"}), "utf-8")
    (помощники / "agent-b.jsonl").write_text(_запись("b1", 1000, "claude-fable-5-2"), "utf-8")
    (помощники / "agent-b.meta.json").write_text(json.dumps({"agentType": "blind-acceptance"}),
                                                  "utf-8")
    return p


def stage_measure_sees_helpers_roles_and_prices(c):
    p = _проект(c)
    r = c.tool("measure_run", str(p), "--json", cwd=p)
    try:
        v = json.loads(r.stdout)
    except ValueError:
        return _bad(r, "замер не дал ответа")
    if c.host in ("codex", "antigravity"):
        # Журналы сессий Codex не описаны (data/hosts/codex.json): журналы
        # Claude Code под тем же домом замер читать не должен.
        if r.returncode != 2 or v.get("status") != "unknown" or v.get("sessions"):
            return _bad(r, "на Codex замер назвал расход вместо «не измерено»")
        return ""
    if r.returncode != 0 or (v.get("read"), v.get("found")) != (3, 3):
        return _bad(r, f"журналов прочитано {v.get('read')} из {v.get('found')}")
    if set(v.get("by_role") or {}) != {"ведущий", "builder", "blind-acceptance"}:
        return f"роли не разложены: {sorted(v.get('by_role') or {})}"
    if v["total"].get("cost_usd") is None:
        return f"цена в деньгах не посчитана при известных моделях: {v.get('prices')}"
    return ""


def stage_budget_ceiling_asks_the_human(c):
    p = _проект(c)
    # На Codex данные в .superstack/host проекта (живой прогон 16.12.2026).
    данные = p / ".superstack" / "host" if c.host == "codex" else c.state
    r = c.tool("budget", "estimate", str(p), cwd=p)
    if r.returncode != 0 or "первая стройка такого размера" not in r.stdout:
        return _bad(r, "первая стройка получила цену без замеров")
    (данные / "runs.jsonl").write_text(
        json.dumps({"tier": "T1", "cost": 1000, "minutes": 45}) + "\n", "utf-8")
    r = c.tool("budget", "estimate", str(p), cwd=p)
    if r.returncode != 0 or "около 45 мин" not in r.stdout:
        return _bad(r, "оценка по прошлым стройкам не названа временем")
    r = c.tool("budget", "check", str(p), cwd=p)
    if c.host in ("codex", "antigravity"):
        # Без замера потолок не проверить: «не измерено» (код 2), а не «в пределах».
        if r.returncode != 2 or "не измерен" not in r.stdout:
            return _bad(r, "на Codex потолок назван пройденным или целым без замера")
        r = c.tool("budget", "record", str(p), cwd=p)
        строк = len((данные / "runs.jsonl").read_text("utf-8").splitlines())
        return "" if r.returncode == 0 and строк == 1 else _bad(r, "записан замер, которого не было")
    if r.returncode != 1 or "продолжать?" not in r.stdout:
        return _bad(r, "потолок пройден, а человека не спросили")
    r = c.tool("budget", "record", str(p), cwd=p)
    строк = len((данные / "runs.jsonl").read_text("utf-8").splitlines())
    return "" if r.returncode == 0 and строк == 2 else _bad(r, "замер прогона не записан")


STAGES = [
    ("волна 7: замер видит помощников, роли и цены", stage_measure_sees_helpers_roles_and_prices),
    ("волна 7: бюджет, потолок и вопрос человеку", stage_budget_ceiling_asks_the_human),
]
