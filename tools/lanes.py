#!/usr/bin/env python3
"""Полосы шагов: какие шаги можно строить одновременно (волна 6, шаг 3).

Зачем. Шаги шли строго по одному: почти каждый дописывал три общих файла, и
две рабочие копии конфликтовали при слиянии. После разложения реестров по
каталогам (шаг 1) общего файла у шагов больше нет, кроме кода, который они
правят. Его шаг объявляет сам — списком `files` в своей записи волны
(`data/waves/<шаг>.json`) или в файле плана. Пересечение файлов — эти два шага
идут по одному; без пересечения — каждый в своей рабочей копии git со своим
замком планки (замок у планки на дерево, `.mutation-lock`).

Пересечение считается по путям: один и тот же файл, или каталог (с «/» на
конце), внутри которого лежит файл другого шага.

  python3 lanes.py <шаг,шаг,...>        шаги и их `files` — из data/waves/
  python3 lanes.py --plan <файл.json>   {"шаг": ["путь", ...], ...}
  [--json]

  код 0 — пересечений нет, все шаги можно строить одновременно;
  1 — есть пересечения: названы пары «по одному» и полосы — группы, которые
      можно строить разом, по порядку;
  2 — шаг не объявил файлов: судить не о чем, он идёт один;
  3 — ошибка вызова.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import registry  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def пересекаются(a: str, b: str) -> bool:
    a, b = a.strip().lstrip("./"), b.strip().lstrip("./")
    if a == b:
        return True
    for x, y in ((a, b), (b, a)):
        if x.endswith("/") and y.startswith(x):
            return True
    return False


def общие(fa: list, fb: list) -> list:
    return sorted({x for x in fa for y in fb if пересекаются(x, y)}
                  | {y for x in fa for y in fb if пересекаются(x, y)})


def полосы(шаги: dict) -> dict:
    """Пары «по одному», шаги без файлов и полосы по жадной раскраске в
    порядке шагов: каждый шаг — в первую полосу, где ни с кем не пересекается."""
    имена = list(шаги)
    пары = []
    for i, a in enumerate(имена):
        for b in имена[i + 1:]:
            if шаги[a] and шаги[b]:
                о = общие(шаги[a], шаги[b])
                if о:
                    пары.append({"steps": [a, b], "files": о})
    пусто = [s for s in имена if not шаги[s]]
    конфликт = {s: set() for s in имена}
    for p in пары:
        a, b = p["steps"]
        конфликт[a].add(b)
        конфликт[b].add(a)
    группы: list = []
    for s in имена:
        if s in пусто:
            группы.append([s])
            continue
        for g in группы:
            if g[0] not in пусто and not (set(g) & конфликт[s]):
                g.append(s)
                break
        else:
            группы.append([s])
    код = 2 if пусто else 1 if пары else 0
    return {"code": код, "pairs": пары, "undeclared": пусто, "lanes": группы}


def человеку(v: dict) -> str:
    строки = []
    for p in v["pairs"]:
        a, b = p["steps"]
        строки.append(f"эти два шага — по одному: {a} и {b} (общее: {', '.join(p['files'][:3])})")
    for s in v["undeclared"]:
        строки.append(f"{s} не объявил файлов — идёт один")
    for n, g in enumerate(v["lanes"], 1):
        строки.append(f"полоса {n}: {', '.join(g)}" + (" — одновременно" if len(g) > 1 else ""))
    return "\n".join(строки)


def main(argv: list) -> int:
    try:
        if "--plan" in argv:
            i = argv.index("--plan")
            шаги = json.loads(Path(argv[i + 1]).read_text("utf-8"))
        else:
            ids = [a for a in argv if not a.startswith("--")]
            if len(ids) != 1:
                raise ValueError("нужен список шагов через запятую")
            волны = registry.чисто(registry.прочитать(ROOT, "волны"))
            нет = [s for s in ids[0].split(",") if s not in волны]
            if нет:
                raise ValueError(f"нет таких шагов: {', '.join(нет)}")
            шаги = {s: волны[s].get("files") or [] for s in ids[0].split(",")}
        if not isinstance(шаги, dict) or not all(isinstance(v, list) for v in шаги.values()):
            raise ValueError("план — {шаг: [пути]}")
    except (IndexError, OSError, ValueError, registry.Сбой) as e:
        print(f"вызов: lanes.py <шаг,шаг> | --plan <файл.json> [--json] ({e})", file=sys.stderr)
        return 3
    v = полосы(шаги)
    print(json.dumps(v, ensure_ascii=False, indent=1) if "--json" in argv else человеку(v))
    return v["code"]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
