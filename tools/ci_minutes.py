#!/usr/bin/env python3
"""Минуты прогона поломок — строкой в итог задания CI (волна 6, шаг 5).

Число минут пишет сама планка в отчёт ворот «мутации» или сведения. Здесь оно
только достаётся из вывода и печатается одной строкой: что проверено, сколько
по карте и сколько целым набором, сколько минут ушло.

  python3 tools/ci_minutes.py <вывод планки>     код 0 — строка напечатана;
                                                 1 — минут в выводе нет
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def отчёт(текст: str) -> "dict | None":
    """JSON отчёта: последний объект, начатый строкой «{» в начале строки."""
    строки = текст.splitlines()
    for i in range(len(строки) - 1, -1, -1):
        if строки[i].startswith("{"):
            try:
                return json.loads("\n".join(строки[i:]))
            except ValueError:
                continue
    return None


def мутации(d: dict) -> dict:
    for g in d.get("gates") or []:
        if g.get("gate") == "мутации":
            return g
    return d


def строка(d: dict) -> "str | None":
    m = мутации(d)
    if m.get("minutes") is None:
        return None
    карта = m.get("map_runs") or {}
    хвост = (f"; по карте {карта.get('by_map', 0)}, целиком {карта.get('full', 0)}"
             f" (+{карта.get('fallback_full', 0)} после части)" if карта else "")
    return (f"Поломки: выполнено {m.get('executed', '?')}, поймано {m.get('caught', '?')}, "
            f"минут {m['minutes']}{хвост}")


def main(argv: list) -> int:
    if len(argv) != 1:
        print("вызов: ci_minutes.py <вывод планки>", file=sys.stderr)
        return 3
    try:
        d = отчёт(Path(argv[0]).read_text("utf-8"))
    except OSError:
        d = None
    s = строка(d) if d else None
    print(s or "Поломки: минут в выводе нет")
    return 0 if s else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
