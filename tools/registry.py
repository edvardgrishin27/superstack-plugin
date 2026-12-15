#!/usr/bin/env python3
"""Общие списки проверки — каталогами, а не одним файлом (волна 6, шаг 1).

Зачем. Реестр поломок, карта плана и список волн жили тремя файлами, и почти
каждый шаг дописывал все три. Два шага в двух рабочих копиях правили одну и ту
же строку конца списка — слияние конфликтовало, и шаги шли строго по одному.
Теперь у каждого шага или области свой файл в каталоге; два шага не трогают
один файл.

  tests/mutations/   <шаг или область>.json  {"mutations": [...]}
  data/plan-coverage/<шаг или слой>.json     {"mechanisms": [...]}
  data/waves/        W<N>.json               {"W<N>.S1": {...}, ...}
  _meta.json в каталоге — поля верхнего уровня (схема, «зачем», отметка сверки).

Чтение строгое, потому что из этих списков планка выводит вердикт:
  · id поломки или механизма в двух файлах — сбой (иначе вторая запись молча
    заменяет первую, и поломка считается проверенной дважды или ни разу);
  · файл каталога, который не прочитан (не `.json`, не разобран, не того вида),
    — сбой; файл, который git знает в каталоге, а чтение его не увидело, —
    тоже сбой: список, прочитанный наполовину, хуже отсутствующего;
  · шаг волны в двух файлах — сбой.
Каталога нет, а старый файл есть — читается старый файл (фикстуры тестов и
чужие деревья старого вида).

  python3 registry.py check [корень]      код 0 — все три читаются; 1 — сбой
  python3 registry.py split [корень]      разложить старые файлы по каталогам
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

ВИДЫ = {
    "мутации": ("tests/mutations", "tests/mutations.json", "mutations"),
    "карта": ("data/plan-coverage", "data/plan-coverage.json", "mechanisms"),
    "волны": ("data/waves", "data/waves.json", None),
}
МЕТА = "_meta.json"


class Сбой(Exception):
    """Список прочитан не целиком или противоречит сам себе."""


def место(корень: Path, вид: str) -> Path:
    """Каталог, если он есть, иначе старый файл."""
    каталог, файл, _ = ВИДЫ[вид]
    d = Path(корень) / каталог
    return d if d.is_dir() else Path(корень) / файл


def _git_файлы(корень: Path, каталог: str) -> "set | None":
    try:
        r = subprocess.run(["git", "-C", str(корень), "ls-files", "-z", "--", каталог],
                           capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    return {p for p in r.stdout.split("\0") if p}


def прочитать(корень: Path, вид: str) -> dict:
    """Весь список одним словарём — того же вида, что прежний файл.

    Ключ `_files` — какие файлы прочитаны (относительно корня)."""
    каталог, файл, ключ = ВИДЫ[вид]
    корень = Path(корень)
    d = корень / каталог
    if not d.is_dir():
        f = корень / файл
        try:
            data = json.loads(f.read_text("utf-8"))
        except OSError as e:
            raise Сбой(f"нет {файл}: {e}")
        except ValueError as e:
            raise Сбой(f"{файл} не разобран: {e}")
        if not isinstance(data, dict) or (ключ and not isinstance(data.get(ключ), list)):
            raise Сбой(f"{файл} не того вида")
        return {**data, "_files": [файл]}
    итог: dict = {ключ: []} if ключ else {}
    откуда: dict = {}
    прочитано = []
    for f in sorted(d.iterdir()):
        отн = f.relative_to(корень).as_posix()
        if f.is_dir() or f.suffix != ".json":
            raise Сбой(f"файл каталога не прочитан: {отн} (нужен .json)")
        try:
            data = json.loads(f.read_text("utf-8"))
        except (OSError, ValueError) as e:
            raise Сбой(f"файл каталога не разобран: {отн}: {e}")
        if not isinstance(data, dict):
            raise Сбой(f"файл каталога не того вида: {отн}")
        прочитано.append(отн)
        if f.name == МЕТА:
            for k, v in data.items():
                if k == ключ:
                    raise Сбой(f"{отн}: записи «{ключ}» в {МЕТА} не кладутся")
                итог[k] = v
            continue
        if ключ:
            записи = data.get(ключ)
            if not isinstance(записи, list) or set(data) - {ключ}:
                raise Сбой(f"файл каталога не того вида: {отн} (нужно только «{ключ}»)")
            for z in записи:
                id_ = z.get("id") if isinstance(z, dict) else None
                if not id_:
                    raise Сбой(f"{отн}: запись без id")
                if id_ in откуда:
                    raise Сбой(f"id «{id_}» в двух файлах: {откуда[id_]} и {отн}")
                откуда[id_] = отн
                итог[ключ].append(z)
        else:
            for k, v in data.items():
                if k in откуда:
                    raise Сбой(f"шаг «{k}» в двух файлах: {откуда[k]} и {отн}")
                откуда[k] = отн
                итог[k] = v
    git = _git_файлы(корень, каталог)
    if git is not None:
        мимо = sorted(git - set(прочитано))
        if мимо:
            raise Сбой(f"git знает файл каталога, а чтение его не увидело: {', '.join(мимо)}")
    итог["_files"] = прочитано
    return итог


def чисто(data: dict) -> dict:
    return {k: v for k, v in data.items() if k != "_files"}


def файл_шага(корень: Path, вид: str, шаг: str) -> Path:
    """Куда шаг кладёт свои записи: свой файл, общий не трогается."""
    if not re.fullmatch(r"[A-Za-z0-9._-]+", шаг):
        raise Сбой(f"имя файла шага из «{шаг}» не собрать")
    return Path(корень) / ВИДЫ[вид][0] / f"{шаг}.json"


def _писать(f: Path, data: dict) -> None:
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", "utf-8")


def разложить(корень: Path) -> dict:
    """Старые файлы → каталоги. Поломки и механизмы — по шагу из списка волн
    (у механизма шаг — префикс W<N> в id), остальные — по области id."""
    корень = Path(корень)
    волны = json.loads((корень / "data" / "waves.json").read_text("utf-8"))
    шаг_поломки = {m: s for s, w in волны.items() for m in w.get("mutations", [])}
    итог = {}
    m = json.loads((корень / "tests" / "mutations.json").read_text("utf-8"))
    по_файлам: dict = {}
    for z in m["mutations"]:
        имя = шаг_поломки.get(z["id"]) or z["id"].split(".")[0]
        по_файлам.setdefault(имя, []).append(z)
    for имя, записи in по_файлам.items():
        _писать(корень / "tests" / "mutations" / f"{имя}.json", {"mutations": записи})
    _писать(корень / "tests" / "mutations" / МЕТА, {k: v for k, v in m.items() if k != "mutations"})
    итог["мутации"] = len(по_файлам)
    c = json.loads((корень / "data" / "plan-coverage.json").read_text("utf-8"))
    по_файлам = {}
    for z in c["mechanisms"]:
        волна = re.match(r"(W\d+)\.", z["id"])
        имя = волна.group(1) if волна else re.sub(r"[^A-Za-z0-9]+", "-", z["id"].split(".")[0])
        по_файлам.setdefault(имя, []).append(z)
    for имя, записи in по_файлам.items():
        _писать(корень / "data" / "plan-coverage" / f"{имя}.json", {"mechanisms": записи})
    _писать(корень / "data" / "plan-coverage" / МЕТА,
            {k: v for k, v in c.items() if k != "mechanisms"})
    итог["карта"] = len(по_файлам)
    по_волнам: dict = {}
    for s, w in волны.items():
        по_волнам.setdefault(s.split(".")[0], {})[s] = w
    for имя, записи in по_волнам.items():
        _писать(корень / "data" / "waves" / f"{имя}.json", записи)
    итог["волны"] = len(по_волнам)
    for _, файл, _ in ВИДЫ.values():
        (корень / файл).unlink()
    return итог


def main(argv: list) -> int:
    if not argv or argv[0] not in ("check", "split"):
        print("вызов: registry.py check|split [корень]", file=sys.stderr)
        return 3
    корень = Path(argv[1]) if len(argv) > 1 else ROOT
    if argv[0] == "split":
        print(json.dumps(разложить(корень), ensure_ascii=False))
        return 0
    плохо = 0
    for вид in ВИДЫ:
        try:
            d = прочитать(корень, вид)
            ключ = ВИДЫ[вид][2]
            print(f"{вид}: файлов {len(d['_files'])}, записей "
                  f"{len(d[ключ]) if ключ else len(d) - 1}")
        except Сбой as e:
            print(f"{вид}: СБОЙ: {e}", file=sys.stderr)
            плохо = 1
    return плохо


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
