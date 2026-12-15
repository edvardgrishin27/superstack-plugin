#!/usr/bin/env python3
"""SUPERSTACK — что нового: один раз после обновления плагина.

Человек обновил плагин и не знает, что поменялось: журнал изменений лежит в
пакете, но его никто не открывает. Здесь `/superstack` один раз говорит, что
нового в этой версии, — строками из `CHANGELOG.md` пакета, без жаргона (их
проверяет выпуск). Второй раз та же версия не повторяется.

Свежая установка — не обновление: версия запоминается молча, рассказывать
не о чем.

  python3 whats_new.py [--json]

  код 0 — сказано или говорить нечего; 3 — ошибка вызова.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
# Где лежат данные на этом хосте, знает прослойка среды (W8.S2).
sys.path.insert(0, str(Path(__file__).resolve().parent))
import host  # noqa: E402

ПАКЕТ = Path(__file__).resolve().parent.parent


def _состояние() -> Path:
    return Path(os.environ.get("SUPERSTACK_STATE_DIR")
                or host.данные())


def версия() -> str:
    try:
        return json.loads((ПАКЕТ / ".claude-plugin" / "plugin.json").read_text("utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        return ""


def запись(в: str) -> list:
    try:
        строки = (ПАКЕТ / "CHANGELOG.md").read_text("utf-8").splitlines()
    except OSError:
        return []
    out, внутри = [], False
    for s in строки:
        if s.startswith("## "):
            if внутри:
                break
            внутри = s[3:].split()[0:1] == [в]
        elif внутри and s.strip().startswith("- "):
            out.append(s.strip()[2:])
    return out


def что_нового() -> dict:
    в = версия()
    f = _состояние() / "seen-version"
    try:
        было = f.read_text("utf-8").strip()
    except OSError:
        было = None
    if not в or было == в:
        return {"version": в, "lines": []}
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(в + "\n", "utf-8")
    except OSError:
        pass
    # Свежая установка: рассказывать «что нового» не о чем, всё новое.
    return {"version": в, "lines": запись(в) if было is not None else [], "from": было}


def main(argv: list) -> int:
    if set(argv) - {"--json"}:
        print("вызов: whats_new.py [--json]", file=sys.stderr)
        return 3
    v = что_нового()
    if "--json" in argv:
        print(json.dumps(v, ensure_ascii=False))
    elif v["lines"]:
        print(f"Что нового в версии {v['version']}:")
        for s in v["lines"]:
            print(f"  · {s}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
