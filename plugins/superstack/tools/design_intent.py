#!/usr/bin/env python3
"""SUPERSTACK — ориентир человека и выбранное направление дизайна на диске.

Зачем. Ориентир («как linear.app») и выбранное направление оставались в
переписке. Строитель их не видел, и через два таска дизайн мерили уже не
словами человека, а пересказом. Теперь их пишет один узкий инструмент в
каталог дизайна, гейт дизайна без этой записи не зелёный, а передача
строителю вкладывает цитату ориентира в каждый таск.

  python3 design_intent.py <каталог> --reference "<дословно>" \\
      --direction "<выбранное>" [--words "<слова человека>"]

Пишет `<каталог>/intent.json`. Ориентир идёт как есть, без правки: пересказ
и есть место, где «строго, как linear.app» становится «минимализм».

  код 0 — записано; код 3 — пустой ориентир или направление, нет каталога.
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atomic_store  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import host  # noqa: E402,F401 — вывод в UTF-8 на любой системе

ФАЙЛ = "intent.json"


def записать(каталог: Path, ориентир: str, направление: str, слова: str = "") -> int:
    if not ориентир.strip():
        print("НЕ ЗАПИСАНО: пустой ориентир (--reference): без слов человека "
              "дизайн мерить нечем", file=sys.stderr)
        return 3
    if not направление.strip():
        print("НЕ ЗАПИСАНО: не названо направление (--direction): человек его "
              "выбрал, и строитель должен знать какое", file=sys.stderr)
        return 3
    каталог = Path(каталог)
    if not каталог.is_dir():
        print(f"НЕ ЗАПИСАНО: нет каталога {каталог}", file=sys.stderr)
        print(f"  заведи его и повтори тот же вызов: mkdir -p {каталог}",
              file=sys.stderr)
        return 3
    atomic_store.записать_json(каталог / ФАЙЛ, {
        "reference": ориентир, "direction": направление.strip(),
        "words": слова, "when": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    print(f"записано: {каталог / ФАЙЛ}")
    return 0


def _флаг(argv: list, имя: str) -> "str | None":
    if имя in argv:
        i = argv.index(имя)
        return argv[i + 1] if i + 1 < len(argv) else ""
    return None


def main(argv: list) -> int:
    known = {"--reference", "--direction", "--words"}
    plain = [a for i, a in enumerate(argv)
             if not a.startswith("--") and not (i and argv[i - 1] in known)]
    stray = [a for a in argv if a.startswith("--") and a not in known]
    if len(plain) != 1 or stray or _флаг(argv, "--reference") is None \
            or _флаг(argv, "--direction") is None:
        print("вызов: design_intent.py <каталог> --reference \"<дословно>\" "
              "--direction \"<выбранное>\" [--words \"<слова>\"]\n  пример: design_intent.py "
              ".superstack/design --reference \"как linear.app\" --direction "
              "\"строгое, плотное\"", file=sys.stderr)
        return 3
    return записать(Path(plain[0]), _флаг(argv, "--reference"),
                    _флаг(argv, "--direction"), _флаг(argv, "--words") or "")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
