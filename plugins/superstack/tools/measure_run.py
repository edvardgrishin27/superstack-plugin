#!/usr/bin/env python3
"""SUPERSTACK — сколько стоил прогон. По логам, а не по ощущению.

Зачем это существует.

Все пороги в системе — «не больше шестнадцати частей», «потолок контекста»,
«два дозапроса» — до сих пор опирались на самооценку модели. Модель не видит
своих токенов: она не может ни подтвердить порог, ни заметить, что его давно
пробили. Единственный источник правды, который есть у всех и который никто
не читает, — журналы сессий, которые Claude Code пишет сам.

Что здесь считается и почему именно это.

  · ВЫХОД — то, за что платят дороже всего и что растёт от многословия;
  · ЧТЕНИЕ КЭША — почти бесплатно, но именно оно раздувает «объём» в отчётах,
    создавая ложное впечатление огромной работы;
  · ЗАПИСЬ КЭША — цена входа в новый контекст: каждый свежий помощник платит
    её заново, и отсюда видно, сколько стоила нарезка на части;
  · РАЗМЕР КОНТЕКСТА — сколько ходов уместилось; максимум показывает, кто
    подошёл к краю;
  · ВРЕМЯ — календарное и рабочее. Разница между ними это ожидание человека,
    и её полезно видеть отдельно: она не стоит денег, но стоит вечера.

Денег здесь нет намеренно. Цены меняются, тарифы разные, а придуманный рубль
в отчёте выглядит как измеренный. Вместо этого — нормированная единица, по
которой прогоны сравнивают между собой: выход вчетверо дороже записи кэша,
чтение кэша почти даром.

Помощники (волна 7). Основная работа идёт в помощниках, а их журналы лежат
глубже: `<сессия>/subagents/agent-<id>.jsonl` (документация хоста о
помощниках). Раньше замер читал только корень и не видел больше половины
расхода. Теперь читаются оба уровня. Роль помощника — из `agentType` его
подписи (`agent-<id>.meta.json`, рядом с журналом), модель — из подписи или из
поля `model` сообщения. Подписи нет — роль «помощник», а не догадка по тексту.
Итог разложен по ролям и по моделям.

Окно прогона — от точки начала в состоянии (`run_start`, его пишет
`state_fields.py`), а не «последний журнал»: многодневный прогон иначе
считался частично. `--last N` оставлен для ручного вызова.

Сколько журналов прочитано из скольких — печатается всегда. Прочитано меньше,
чем найдено, — код 1: замер, тихо пропустивший журнал, называет меньшую цену.

  python3 measure_run.py <каталог проекта> [--json] [--last N]

  код 0 — измерено, 1 — прочитаны не все журналы окна, 2 — журналов нет (не
  смог измерить), 3 — ошибка вызова
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path

#: Во сколько раз дороже единица каждого вида. Не деньги — соотношение, по
#: которому прогоны сравнимы между собой при любых тарифах.
COST = {"out": 5.0, "cache_write": 1.25, "cache_read": 0.1, "in": 1.0}

#: Разрыв, после которого пауза считается ожиданием человека, а не работой.
#: Пять минут: меньше — обычная задумчивость между ходами, больше — человек
#: ушёл. Величина выбрана, а не измерена, и потому названа.
IDLE_GAP_SEC = 300

#: Потолок контекста, о котором предупреждён исполнитель. Здесь он нужен, чтобы
#: посчитать, сколько раз его прошли на самом деле: правило без замера остаётся
#: пожеланием.
CONTEXT_CEILING = 120_000


def logs_dir(project: Path) -> "Path | None":
    """Каталог журналов Claude Code для этого проекта. None — хост журналов
    сессий не описывает (Codex, W8.S6): измерять нечем, и это «не измерено».

    Путь превращается в имя заменой разделителей на дефис — так делает сам
    Claude Code; ничего умнее здесь придумывать нельзя, иначе измеритель будет
    честно считать пустоту.
    """
    import re
    # Дефисом становится КАЖДЫЙ символ вне латиницы и цифр, а не только слэш:
    # у каталога «Super стэк» имя журнала — «...-Super-----», по одному дефису
    # на букву. Наивная замена одних слэшей давала несуществующий путь, и
    # измеритель честно докладывал «журналов нет» на живом проекте — то есть
    # молча превращался в ноль.
    slug = re.sub(r"[^a-zA-Z0-9]", "-", str(project.resolve()))
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import host
    return host.журналы(slug)


def _iso(v) -> "datetime | None":
    if not v:
        return None
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None


def подпись(path: Path) -> dict:
    """Роль и модель помощника из `agent-<id>.meta.json`. Нет — пусто."""
    meta = path.with_name(path.name[:-len(".jsonl")] + ".meta.json")
    try:
        d = json.loads(meta.read_text("utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def measure_file(path: Path, since: "datetime | None" = None) -> dict:
    """Один журнал сессии. С `since` — только записи с этой минуты."""
    out = cache_w = cache_r = inp = 0
    sizes, stamps = [], []
    tool_calls = 0
    # Одно сообщение приходит в журнал НЕСКОЛЬКО раз — по записи на каждый блок
    # ответа. Проверено на живом журнале: 5244 записи с расходом при 2505
    # сообщениях, отдельные повторялись девять раз. Считать построчно значило
    # завышать расход вдвое и объявлять контексты, которых не бывает.
    #
    # Инструмент, который считает неверно, хуже отсутствующего: его числам
    # верят и по ним меняют пороги.
    seen_msgs, seen_tools = set(), set()
    helpers_over = []
    модель = None
    инструкции = []
    служебные = 0

    with path.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            msg = d.get("message") or {}
            u = msg.get("usage")
            when = _iso(d.get("timestamp"))
            if since and when and when.tzinfo and since.tzinfo and when < since:
                continue
            if when:
                stamps.append(when)
            if not модель and msg.get("model"):
                модель = str(msg["model"])
            content = msg.get("content")
            if isinstance(content, list):
                for b in content:
                    if not (isinstance(b, dict) and b.get("type") == "tool_use"):
                        continue
                    key = b.get("id") or f"{msg.get('id')}:{len(seen_tools)}"
                    if key not in seen_tools:
                        seen_tools.add(key)
                        tool_calls += 1
                        путь = str((b.get("input") or {}).get("file_path") or "")
                        if b.get("name") == "Read" and "/skills/" in путь and путь.endswith(".md"):
                            инструкции.append(путь)
                        команда = str((b.get("input") or {}).get("command") or "")
                        if b.get("name") == "Bash" and "CLAUDE_PLUGIN_ROOT/tools/" in команда:
                            служебные += 1
            mid = msg.get("id")
            if not u or (mid and mid in seen_msgs):
                continue
            if mid:
                seen_msgs.add(mid)
            out += u.get("output_tokens", 0) or 0
            cache_w += u.get("cache_creation_input_tokens", 0) or 0
            cache_r += u.get("cache_read_input_tokens", 0) or 0
            inp += u.get("input_tokens", 0) or 0
            size = ((u.get("input_tokens", 0) or 0)
                    + (u.get("cache_read_input_tokens", 0) or 0)
                    + (u.get("cache_creation_input_tokens", 0) or 0))
            sizes.append(size)
            # Потолок 120к — про ПОМОЩНИКОВ, а не про ведущую сессию: у неё
            # окно на порядок больше, и её большой контекст это норма работы, а
            # не тревога. Сравнивать их одной меркой значит показывать тысячи
            # «превышений» там, где всё в порядке, и утопить в них настоящие.
            if d.get("isSidechain") and size > CONTEXT_CEILING:
                helpers_over.append(size)

    stamps.sort()
    active = idle = 0.0
    for a, b in zip(stamps, stamps[1:]):
        gap = (b - a).total_seconds()
        if gap <= IDLE_GAP_SEC:
            active += gap
        else:
            idle += gap

    return {
        "file": path.name,
        "model": модель,
        "instructions_read": инструкции,
        "service_commands": служебные,
        "answers": len(sizes),
        "tokens": {"out": out, "cache_write": cache_w, "cache_read": cache_r,
                   "in": inp},
        "cost": round(out * COST["out"] + cache_w * COST["cache_write"]
                      + cache_r * COST["cache_read"] + inp * COST["in"]),
        "context": {"max": max(sizes) if sizes else 0,
                    "avg": round(sum(sizes) / len(sizes)) if sizes else 0,
                    "helpers_over_ceiling": len(helpers_over)},
        "tool_calls": tool_calls,
        "started": stamps[0].isoformat(timespec="seconds") if stamps else None,
        "finished": stamps[-1].isoformat(timespec="seconds") if stamps else None,
        "active_sec": round(active),
        "idle_sec": round(idle),
    }


def точка_начала(project: Path) -> "datetime | None":
    """`run_start` из состояния прогона. Нет — окна нет, читаются все журналы."""
    try:
        d = json.loads((project / ".superstack" / "state.json").read_text("utf-8"))
    except (OSError, ValueError):
        return None
    t = _iso(d.get("run_start")) if isinstance(d, dict) else None
    return t if t and t.tzinfo else None


def задач_в_прогоне(project: Path) -> int:
    try:
        d = json.loads((project / ".superstack" / "state.json").read_text("utf-8"))
        return sum(len(w) for w in (d.get("waves") or {}).values() if isinstance(w, list))
    except (OSError, ValueError, AttributeError):
        return 0


def _свод(items: list, ключ) -> dict:
    out: dict = {}
    for s in items:
        k = ключ(s) or "не названа"
        z = out.setdefault(k, {"journals": 0, "cost": 0, "answers": 0, "out": 0})
        z["journals"] += 1
        z["cost"] += s["cost"]
        z["answers"] += s["answers"]
        z["out"] += s["tokens"]["out"]
    return dict(sorted(out.items(), key=lambda kv: -kv[1]["cost"]))


def measure(project: Path, last: int = 0, since: "datetime | None" = None) -> dict:
    d = logs_dir(project)
    if d is None:
        return {"status": "unknown", "dir": None, "sessions": [], "helpers": [],
                "detail": "этот хост журналов сессий не описывает (Codex): расход "
                          "не измерен. Это не «ноль расхода», а отсутствие данных"}
    files = sorted(d.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
    if last:
        files = files[:last]
        помощники = [h for f in files for h in sorted((d / f.stem / "subagents").glob("agent-*.jsonl"))]
    else:
        помощники = sorted(d.glob("*/subagents/agent-*.jsonl"))
        since = since or точка_начала(project)
    if not files and not помощники:
        return {"status": "unknown", "dir": str(d), "sessions": [], "helpers": [],
                "detail": "журналов сессий нет — измерять нечего. Это не «ноль "
                          "расхода», а отсутствие данных, и путать их нельзя"}

    def в_окне(f: Path) -> bool:
        if not since:
            return True
        try:
            return datetime.fromtimestamp(f.stat().st_mtime, since.tzinfo) >= since
        except OSError:
            return True

    кандидаты = [(f, False) for f in files if в_окне(f)] + [(h, True) for h in помощники if в_окне(h)]
    sessions, helpers, не_прочитаны = [], [], []
    for f, помощник in кандидаты:
        try:
            m = measure_file(f, since)
        except (OSError, UnicodeError) as e:
            не_прочитаны.append(f"{f.name}: {e}")
            continue
        if помощник:
            п = подпись(f)
            m["role"] = str(п.get("agentType") or "помощник")
            m["model"] = str(п.get("model") or m.get("model") or "") or None
            helpers.append(m)
        else:
            m["role"] = "ведущий"
            sessions.append(m)
    все = sessions + helpers
    # Деньги — только по датированной таблице цен и только для модели, которая
    # в ней названа. Хоть один журнал без цены — итога в деньгах нет: часть
    # суммы, выданная за всю, хуже условных единиц.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import prices
    таблица = prices.загрузить()
    for s in все:
        s["cost_usd"] = prices.цена(s["tokens"], s.get("model"), таблица) if таблица else None
    без_цены = [s["file"] for s in все if s["cost_usd"] is None]
    tot = {k: sum(s["tokens"][k] for s in все) for k in COST}
    прочитано, найдено = len(все), len(кандидаты)
    # Сколько инструкций прочитано за прогон: каждое чтение скилла или фазы,
    # байтами файла, как он лежит сейчас. Вес фаз меряется расходом, а не
    # только их длиной на диске.
    чтения = [p for s in все for p in s.get("instructions_read") or []]
    байт = 0
    for p_ in чтения:
        try:
            байт += Path(p_).stat().st_size
        except OSError:
            pass
    return {
        "status": "pass" if прочитано == найдено else "fail",
        "dir": str(d),
        "since": since.isoformat(timespec="seconds") if since else None,
        "sessions": sessions,
        "helpers": helpers,
        "read": прочитано, "found": найдено, "unread": не_прочитаны,
        "instructions": {"reads": len(чтения), "bytes": байт},
        # Служебные команды ведущего на одну задачу: вызовы инструментов
        # плагина из главной сессии, делённые на задачи прогона.
        "lead": {"service_commands": sum(s.get("service_commands", 0) for s in sessions),
                 "tasks": задач_в_прогоне(project),
                 "per_task": round(sum(s.get("service_commands", 0) for s in sessions)
                                   / задач_в_прогоне(project), 1)
                 if задач_в_прогоне(project) else None},
        "by_role": _свод(все, lambda s: s.get("role")),
        "by_model": _свод(все, lambda s: s.get("model")),
        "total": {
            "tokens": tot,
            "cost": sum(s["cost"] for s in все),
            "answers": sum(s["answers"] for s in все),
            "tool_calls": sum(s["tool_calls"] for s in все),
            "active_sec": sum(s["active_sec"] for s in sessions) or
                          sum(s["active_sec"] for s in helpers),
            "idle_sec": sum(s["idle_sec"] for s in sessions),
            "helpers_over_ceiling": sum(s["context"]["helpers_over_ceiling"]
                                        for s in все),
            "context_max": max((s["context"]["max"] for s in все), default=0),
            "cost_usd": None if без_цены or not все else
                        round(sum(s["cost_usd"] for s in все), 2),
        },
        "prices": {"date": таблица.get("date"), "check": таблица.get("check"),
                   "unpriced": без_цены} if таблица else None,
        "detail": f"журналов прочитано {прочитано} из {найдено}: ведущий {len(sessions)}, "
                  f"помощников {len(helpers)}",
    }


def _hours(sec: int) -> str:
    h, m = divmod(round(sec / 60), 60)
    return f"{h} ч {m} мин" if h else f"{m} мин"


def _k(n: int) -> str:
    return f"{n / 1000:.0f}к" if n >= 1000 else str(n)


def human(v: dict) -> str:
    """Отчёт человеческими словами: что израсходовано и что это значит."""
    if v["status"] == "unknown":
        return v["detail"]
    t = v["total"]
    tok = t["tokens"]
    work = tok["out"]
    reread = tok["cache_read"]
    entry = tok["cache_write"]
    lines = [
        f"Сессий измерено: {len(v['sessions'])} · ответов помощников: {t['answers']}",
        f"Написано ответов: {_k(work)} · перечитано из памяти: {_k(reread)} · "
        f"вход в новые контексты: {_k(entry)}",
        f"Сравнимая цена прогона: {_k(t['cost'])} условных единиц "
        "(написанное дороже перечитанного в пятьдесят раз)",
        f"Самый длинный разговор: {_k(t['context_max'])} · помощников, "
        f"перешагнувших свой потолок {_k(CONTEXT_CEILING)}: "
        f"{t['helpers_over_ceiling']}",
        f"Работа шла {_hours(t['active_sec'])}, ждали друг друга "
        f"{_hours(t['idle_sec'])}",
    ]
    прочитано = v.get("read", len(v.get("sessions") or []))
    найдено = v.get("found", прочитано)
    lines.insert(0, f"Журналов прочитано {прочитано} из {найдено}"
                    + (" — НЕ ВСЕ: цена ниже настоящей" if прочитано < найдено else ""))
    ведущий = v.get("lead") or {}
    if ведущий.get("per_task") is not None:
        lines.append(f"Служебных команд ведущего: {ведущий['service_commands']}, "
                     f"на одну задачу {ведущий['per_task']}")
    инстр = v.get("instructions") or {}
    if инстр.get("reads"):
        lines.append(f"Инструкций прочитано: {инстр['reads']} раз, {_k(инстр['bytes'])} байт")
    цены = v.get("prices") or {}
    if t.get("cost_usd") is not None:
        lines.append(f"В деньгах по ценам на {цены.get('date')}: ${t['cost_usd']} "
                     f"({цены.get('check')})")
    elif цены:
        lines.append(f"В деньгах не посчитано: у журналов без известной модели "
                     f"({len(цены.get('unpriced') or [])}) цены нет")
    for роль, z in list((v.get("by_role") or {}).items())[:6]:
        lines.append(f"  {роль}: {_k(z['cost'])} единиц, журналов {z['journals']}")
    for модель, z in list((v.get("by_model") or {}).items())[:4]:
        lines.append(f"  модель {модель}: {_k(z['cost'])} единиц")
    if reread > work * 20:
        lines.append("Перечитывание сильно больше написанного — это цена длинных "
                     "контекстов: работа идёт поверх всего сказанного раньше.")
    return "\n".join(lines)


# Проверка паузы — одна копия на все инструменты, в host.py (W8.S2).
sys.path.insert(0, str(Path(__file__).resolve().parent))
from host import halt_if_paused  # noqa: E402,F401


def main() -> int:
    halt_if_paused()
    argv = sys.argv[1:]
    plain = [a for a in argv if not a.startswith("--")]
    if not plain:
        print("вызов: measure_run.py <каталог проекта> [--json] [--last N]",
              file=sys.stderr)
        return 3
    project = Path(plain[0])
    if not project.is_dir():
        print(f"НЕ УДАЛОСЬ: нет каталога {project}", file=sys.stderr)
        return 3
    try:
        last = int(argv[argv.index("--last") + 1]) if "--last" in argv else 0
    except (ValueError, IndexError):
        print("НЕ УДАЛОСЬ: --last ждёт число", file=sys.stderr)
        return 3

    v = measure(project, last)
    if "--json" in argv:
        print(json.dumps(v, ensure_ascii=False, indent=1))
    else:
        print(human(v))
    return {"pass": 0, "fail": 1}.get(v["status"], 2)


if __name__ == "__main__":
    sys.exit(main())
