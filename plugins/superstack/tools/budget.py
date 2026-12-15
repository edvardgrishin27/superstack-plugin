#!/usr/bin/env python3
"""SUPERSTACK — бюджет прогона и цена человеку (волна 7, шаг 7).

До «да» на план человек слышит ожидаемую цену: по прошлым замерам прогонов
того же яруса (сколько задач). Замеров нет — так и сказано: «первая стройка
такого размера, цену назову в конце». Выдуманная цена хуже никакой.

Потолок прогона лежит в состоянии (`budget`, в условных единицах замера) —
по умолчанию полтора медианных прошлых прогона яруса. Его видит код, а не
человек: на потолке ход у человека одной фразой — «стройка дошла до
оговорённого расхода, продолжать?». Человек слышит время и одну фразу о
расходе лимита (решение владельца №4: не доллары и не единицы).

Прошлые прогоны — `<состояние>/runs.jsonl` вне проекта: ярус, задачи, цена в
единицах, минуты работы. Пишет его `record` в конце прогона.

  python3 budget.py estimate <корень>   ожидаемая цена; ставит потолок
  python3 budget.py check <корень>      код 1 — потолок пройден: спроси человека
  python3 budget.py record <корень>     записать замер этого прогона
  [--json]

  код 0 — сказано или записано; 1 — потолок пройден; 2 — мерить нечем;
  3 — ошибка вызова.
"""
from __future__ import annotations

import json
import os
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import crew  # noqa: E402
import measure_run  # noqa: E402
import state_fields  # noqa: E402
# Где лежат данные на этом хосте, знает прослойка среды (W8.S2).
sys.path.insert(0, str(Path(__file__).resolve().parent))
import host  # noqa: E402

ЗАПАС = 1.5
ПЕРВАЯ = "первая стройка такого размера, цену назову в конце"
НА_ПОТОЛКЕ = "стройка дошла до оговорённого расхода, продолжать?"


def _состояние() -> Path:
    return Path(os.environ.get("SUPERSTACK_STATE_DIR")
                or host.данные())


def _state(root: Path) -> dict:
    try:
        return json.loads((root / ".superstack" / "state.json").read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def ярус(root: Path) -> "tuple[str | None, int]":
    st = _state(root)
    n = sum(len(w) for w in (st.get("waves") or {}).values() if isinstance(w, list))
    return crew.tier_of(n), n


def прошлые(т: "str | None") -> list:
    try:
        строки = (_состояние() / "runs.jsonl").read_text("utf-8").splitlines()
    except OSError:
        return []
    out = []
    for s in строки:
        try:
            z = json.loads(s)
        except ValueError:
            continue
        if isinstance(z, dict) and z.get("tier") == т and isinstance(z.get("cost"), (int, float)):
            out.append(z)
    return out


def _время(минут: float) -> str:
    ч, м = divmod(round(минут), 60)
    return f"около {ч} ч {м} мин" if ч else f"около {м} мин"


def оценка(root: Path) -> dict:
    т, n = ярус(root)
    было = прошлые(т)
    if not было:
        return {"tier": т, "tasks": n, "known": False, "line": ПЕРВАЯ}
    цена = statistics.median(z["cost"] for z in было)
    минут = statistics.median(z.get("minutes") or 0 for z in было)
    потолок = round(цена * ЗАПАС)
    state_fields.записать_поле(root / ".superstack" / "state.json", "budget", потолок)
    return {"tier": т, "tasks": n, "known": True, "runs": len(было), "cost": цена,
            "budget": потолок,
            "line": f"по {len(было)} прошлым стройкам такого размера: {_время(минут)} работы; "
                    "расход лимита — как у них, если пойдёт заметно больше, я спрошу"}


def проверка(root: Path) -> dict:
    потолок = _state(root).get("budget")
    if not isinstance(потолок, int) or потолок <= 0:
        return {"status": "none", "line": "потолка нет: это первая стройка такого размера"}
    з = measure_run.measure(root)
    if з["status"] == "unknown":
        return {"status": "unknown", "line": "расход не измерен: " + з.get("detail", "журналов нет")}
    расход = з["total"]["cost"]
    if расход >= потолок:
        return {"status": "over", "spent": расход, "budget": потолок, "line": НА_ПОТОЛКЕ}
    return {"status": "ok", "spent": расход, "budget": потолок,
            "line": f"расход в пределах оговорённого ({round(100 * расход / потолок)}%)"}


def записать(root: Path) -> dict:
    т, n = ярус(root)
    з = measure_run.measure(root)
    if з["status"] == "unknown" or not т:
        return {"written": False, "line": "записывать нечего: нет замера или плана"}
    z = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "tier": т,
         "tasks": n, "cost": з["total"]["cost"], "cost_usd": з["total"].get("cost_usd"),
         "minutes": round(з["total"]["active_sec"] / 60, 1)}
    f = _состояние() / "runs.jsonl"
    f.parent.mkdir(parents=True, exist_ok=True)
    with f.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(z, ensure_ascii=False) + "\n")
    return {"written": True, **z,
            "line": f"стройка шла {_время(z['minutes'])}; замер записан для следующих оценок"}


def main(argv: list) -> int:
    plain = [a for a in argv if not a.startswith("--")]
    if len(plain) != 2 or plain[0] not in ("estimate", "check", "record") \
            or not Path(plain[1]).is_dir():
        print("вызов: budget.py estimate|check|record <корень> [--json]", file=sys.stderr)
        return 3
    root = Path(plain[1]).resolve()
    v = {"estimate": оценка, "check": проверка, "record": записать}[plain[0]](root)
    print(json.dumps(v, ensure_ascii=False) if "--json" in argv else v["line"])
    if plain[0] == "check":
        return {"over": 1, "unknown": 2}.get(v["status"], 0)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
