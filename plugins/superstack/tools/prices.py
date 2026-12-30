#!/usr/bin/env python3
"""SUPERSTACK — цены моделей и модели ролей одной таблицей (волна 7, шаг 2).

Цены лежат в `data/prices.json` с датой, источником и пометкой «проверить
перед использованием»: они меняются, а число без даты выглядит вечным.
Таблицы нет или модель в ней не названа — цены нет, а не ноль: замер тогда
говорит в условных единицах, как раньше.

Модели ролей — не вторая таблица, а чтение подписей помощников
(`agents/*.md`, поле `model`): одно место правды. Сменить модель роли — решение
владельца (№3 второй части плана), этот файл её не меняет, только называет.

  python3 prices.py [--json]     цены с датой и модели ролей
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import host  # noqa: E402,F401 — вывод в UTF-8 на любой системе

ПАКЕТ = Path(__file__).resolve().parent.parent
ТАБЛИЦА = ПАКЕТ / "data" / "prices.json"
ВИДЫ = ("in", "cache_write", "cache_read", "out")


def загрузить(путь: Path = ТАБЛИЦА) -> dict:
    try:
        d = json.loads(путь.read_text("utf-8"))
        return d if isinstance(d.get("models"), dict) and d.get("date") else {}
    except (OSError, ValueError, AttributeError):
        return {}


def ключ(модель: "str | None", таблица: dict) -> "str | None":
    """Самое длинное имя из таблицы, которое есть в id модели:
    `claude-opus-5-5` → `opus-5-5`, а не `opus-5`."""
    if not модель:
        return None
    m = модель.lower().replace(".", "-")
    найдено = [k for k in таблица.get("models", {}) if re.search(rf"(?<![\w]){re.escape(k)}(?![\d])", m)
               or m.endswith(k)]
    return max(найдено, key=len) if найдено else None


def цена(токены: dict, модель: "str | None", таблица: "dict | None" = None) -> "float | None":
    """Доллары за журнал. Модели нет в таблице — None, не ноль."""
    таблица = таблица if таблица is not None else загрузить()
    k = ключ(модель, таблица)
    if not k:
        return None
    ставки = таблица["models"][k]
    return round(sum((токены.get(в) or 0) * ставки[в] for в in ВИДЫ) / 1_000_000, 4)


def роли(пакет: Path = ПАКЕТ) -> list:
    """[{role, model}] из подписей помощников."""
    out = []
    for f in sorted((пакет / "agents").glob("*.md")):
        текст = f.read_text("utf-8")
        шапка = текст.split("---")[1] if текст.startswith("---") else ""
        имя = re.search(r"(?m)^name:\s*(\S+)", шапка)
        модель = re.search(r"(?m)^model:\s*(\S+)", шапка)
        out.append({"role": имя.group(1) if имя else f.stem,
                    "model": модель.group(1) if модель else "как у ведущего"})
    return out


def main(argv: list) -> int:
    if set(argv) - {"--json"}:
        print("вызов: prices.py [--json]", file=sys.stderr)
        return 3
    т = загрузить()
    v = {"date": т.get("date"), "check": т.get("check"), "source": т.get("source"),
         "models": т.get("models"), "roles": роли()}
    if "--json" in argv:
        print(json.dumps(v, ensure_ascii=False, indent=1))
    else:
        print(f"цены на {v['date']} ({v['check']})" if v["date"] else "таблицы цен нет")
        for r in v["roles"]:
            print(f"  {r['role']}: {r['model']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
