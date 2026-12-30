#!/usr/bin/env python3
"""SUPERSTACK — есть ли на компьютере то, на чём продукт запустится.

Зачем. Проверка «нечем запустить» стояла только после стройки. Новый проект
с одним пакетом упирался в первую же задачу: строителю нельзя ставить пакеты,
а без тестового пакета нет и команды тестов. Теперь раздел спеки
«Зависимости» читается кодом, программы проверяются до первой волны, а вторая
задача не уходит, пока пакеты из раздела не стоят.

Формат раздела в спеке (`.superstack/spec.md`):

  ## Зависимости
  Рантайм: node
  - react
  - vite

  python3 env_check.py runtime <корень>    программы из «Рантайм:» есть?
  python3 env_check.py packages <корень>   пакеты из списка стоят?

  код 0 — всё на месте; 1 — чего-то нет, названо; 2 — раздела нет или для
  такого вида пакетов проверки нет; 3 — ошибка вызова.
"""
from __future__ import annotations

import importlib.metadata
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import host  # noqa: E402,F401 — вывод в UTF-8 на любой системе

OK, MISSING, NOTHING, CALL = 0, 1, 2, 3
СПЕКА = Path(".superstack") / "spec.md"

#: Как назвать программу человеку и где её искать.
ПРОГРАММЫ = {"node": ("Node", ("node",)), "bun": ("Bun", ("bun",)),
             "python": ("Python", ("python3", "python")), "deno": ("Deno", ("deno",))}

_РАЗДЕЛ = re.compile(r"^##\s+Зависимости\s*$", re.M)


def зависимости(спека: str) -> "dict | None":
    """{"runtimes": [...], "packages": [...]} из раздела; раздела нет — None.

    Одна функция на всю систему: её же зовёт передача задачи строителю.
    """
    m = _РАЗДЕЛ.search(спека or "")
    if not m:
        return None
    тело = re.split(r"^##\s", спека[m.end():], maxsplit=1, flags=re.M)[0]
    рантаймы, пакеты = [], []
    for строка in тело.splitlines():
        с = строка.strip()
        if с.lower().startswith("рантайм:"):
            рантаймы += [x.strip().lower() for x in с.split(":", 1)[1].split(",") if x.strip()]
        elif с.startswith(("- ", "* ")):
            пакеты.append(с[2:].strip().strip("`"))
    return {"runtimes": рантаймы, "packages": [п for п in пакеты if п]}


def _спека(root: Path) -> str:
    try:
        return (Path(root) / СПЕКА).read_text("utf-8")
    except OSError:
        return ""


def runtime(root: Path) -> dict:
    з = зависимости(_спека(root))
    if not з or not з["runtimes"]:
        return {"code": NOTHING, "lines": ["программ для запуска в спеке не названо"]}
    нет = []
    for имя in з["runtimes"]:
        _, где = ПРОГРАММЫ.get(имя, (имя, (имя,)))
        if not any(shutil.which(x) for x in где):
            нет.append(ПРОГРАММЫ.get(имя, (имя.capitalize(),))[0])
    if нет:
        return {"code": MISSING, "missing": нет, "lines": [
            f"На компьютере нет программы {н}, без неё продукт не запустится. Установи "
            "её обычным установщиком и скажи мне, когда готово." for н in нет]}
    return {"code": OK, "lines": ["всё, на чём продукт запускается, на компьютере есть"]}


def _стоит(root: Path, вид: str, пакет: str) -> bool:
    if вид == "node":
        return (Path(root) / "node_modules" / пакет / "package.json").is_file()
    try:
        importlib.metadata.distribution(re.split(r"[<>=!~\[ ]", пакет)[0])
        return True
    except importlib.metadata.PackageNotFoundError:
        return False


def packages(root: Path) -> dict:
    з = зависимости(_спека(root))
    if not з or not з["packages"]:
        return {"code": NOTHING, "lines": ["пакетов в спеке не названо"]}
    рт = set(з["runtimes"])
    вид = "node" if рт & {"node", "bun", "deno"} else ("python" if "python" in рт else None)
    if вид is None:
        return {"code": NOTHING, "lines": ["для таких пакетов проверки нет"]}
    нет = [п for п in з["packages"] if not _стоит(root, вид, п)]
    if нет:
        return {"code": MISSING, "missing": нет,
                "lines": ["ещё не установлены пакеты: " + ", ".join(нет)]}
    return {"code": OK, "lines": ["пакеты из спеки установлены"]}


def main(argv: list) -> int:
    if len(argv) not in (2, 3) or argv[0] not in ("runtime", "packages") \
            or not Path(argv[1]).is_dir():
        print("вызов: env_check.py runtime|packages <корень> [--json]", file=sys.stderr)
        return CALL
    итог = (runtime if argv[0] == "runtime" else packages)(Path(argv[1]))
    print(json.dumps(итог, ensure_ascii=False) if "--json" in argv
          else "\n".join(итог["lines"]))
    return итог["code"]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
