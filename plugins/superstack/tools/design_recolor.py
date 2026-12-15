#!/usr/bin/env python3
"""SUPERSTACK — смена цвета роли: доски, токены и отметка вместе.

Зачем. Просьба «измени цвет» через /change уходила прямо строителю. Он менял
цвет в коде, а доски и `tokens.json` оставались прежними: источник правды о
дизайне молча расходился с продуктом. Править один `tokens.json` тоже нельзя:
гейт требует, чтобы цвет роли встречался в досках, и чтобы доски не правились
после отметки. Поэтому смена цвета идёт одним путём: этим инструментом, до
строителя. Второго инструмента, который правит только токены, нет.

  python3 design_recolor.py <каталог> --role <роль> --to <цвет>

Что делает: прежнее значение роли заменяется новым во всех `*.dc.html` (в
любой записи того же цвета: `#ABC` и `#aabbcc` — один цвет) и в
`tokens.json`; отметка происхождения ставится «продиктован» с прежним
холстом; сразу гоняется гейт. Гейт красный (например, контраст) — файлы
возвращаются как были, причина называется.

  код 0 — перекрашено, гейт зелёный; код 1 — гейт отказал, всё возвращено,
  или отметки с холстом нет; код 3 — ошибка вызова.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atomic_store  # noqa: E402
import design_pull  # noqa: E402


def заменить_цвет(текст: str, было: str, стало: str) -> "tuple":
    """(новый текст, сколько замен). Сравнение по нормальной записи цвета."""
    цель = design_pull.нормальный(было)
    сколько = 0

    def _одна(m):
        nonlocal сколько
        if design_pull.нормальный(m.group(0)) == цель:
            сколько += 1
            return стало
        return m.group(0)

    for шаблон in (design_pull._HEX, design_pull._ФУНК):
        текст = шаблон.sub(_одна, текст)
    return текст, сколько


def перекрасить(каталог: Path, роль: str, цвет: str) -> dict:
    каталог = Path(каталог)
    роли = design_pull.РОЛИ + design_pull.НЕОБЯЗАТЕЛЬНЫЕ
    if роль not in роли:
        return {"код": 3, "почему": f"роли «{роль}» нет: есть " + ", ".join(роли)}
    if design_pull.яркость(цвет) is None:
        return {"код": 3, "почему": f"«{цвет}» не разобрать как цвет"}
    токены = design_pull._токены(каталог, None)
    отм = design_pull.отметка(каталог) or {}
    if токены is None or not isinstance(токены.get(роль), str):
        return {"код": 1, "почему": "нет tokens.json с этой ролью: перекрашивать нечего"}
    холст = str(отм.get("холст") or "").strip()
    if not холст:
        return {"код": 1, "почему": "нет отметки с холстом: неизвестно, какой "
                                   "дизайн утверждал человек"}
    было = токены[роль]
    файлы = sorted(каталог.glob("*.dc.html")) + [каталог / "tokens.json"]
    прежнее = {f: f.read_text("utf-8") for f in файлы}
    отметка_до = (каталог / "pulled.json").read_text("utf-8")
    замен = 0
    for f in файлы[:-1]:
        новое, n = заменить_цвет(прежнее[f], было, цвет)
        if n:
            atomic_store.записать(f, новое)
            замен += n
    atomic_store.записать_json(каталог / "tokens.json", {**токены, роль: цвет})
    design_pull.записать_отметку(каталог, "продиктован", холст)
    итог = design_pull.проверить(каталог)
    if итог["код"] != 0:
        # Возврат: доски и токены, затем отметка последней, чтобы доски не
        # оказались «правленными после отметки».
        for f, текст in прежнее.items():
            atomic_store.записать(f, текст)
        atomic_store.записать(каталог / "pulled.json", отметка_до)
        return {"код": 1, "почему": "; ".join(итог["отказы"])[:600],
                "было": было, "стало": цвет}
    return {"код": 0, "было": было, "стало": цвет, "замен": замен}


def main(argv: list) -> int:
    known = {"--role", "--to"}
    plain = [a for i, a in enumerate(argv)
             if not a.startswith("--") and not (i and argv[i - 1] in known)]
    if (len(plain) != 1 or "--role" not in argv or "--to" not in argv
            or argv.index("--role") + 1 >= len(argv) or argv.index("--to") + 1 >= len(argv)):
        print("вызов: design_recolor.py <каталог> --role <роль> --to <цвет>",
              file=sys.stderr)
        return 3
    итог = перекрасить(Path(plain[0]), argv[argv.index("--role") + 1],
                       argv[argv.index("--to") + 1])
    if "--json" in argv:
        print(json.dumps(итог, ensure_ascii=False))
    elif итог["код"] == 0:
        print(f"перекрашено: {итог['было']} → {итог['стало']}, замен в досках: {итог['замен']}")
    else:
        print(f"НЕ ПЕРЕКРАШЕНО: {итог['почему']}", file=sys.stderr)
    return итог["код"]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
