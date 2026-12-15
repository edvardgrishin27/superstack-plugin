#!/usr/bin/env python3
"""SUPERSTACK — с какого места продолжать после перерыва и после сжатия.

Зачем. Наутро стройка спрашивала «продолжить или сначала» и отправляла «к
панели», не называя места. После сжатия и при продолжении сеанса в контекст не
попадало ничего, а задача, оставшаяся «в работе», висела, пока её не замечал
сторож. Этап здесь не считается заново: его называет `what.py` тем же
прибором, что и панель (`derive_phase`).

  python3 resume.py brief <папка> [--reset] [--json]
      срез: этап, номер волны, задачи, вернувшиеся в очередь, и какой файл
      этапа перечитать. С `--reset` задачи «в работе», у которых нет живого
      журнала строителя или которые старше порога сторожа, возвращаются в
      очередь. Без `--reset` не пишет ничего;
  python3 resume.py copies [--remove]
      сколько места занимают старые копии разговоров перед сжатием; удаляет
      только с флагом, после «да» человека.

  коды brief: 0 — этап назван; 1 — записанный этап и этап по следам
  расходятся, названы оба; 2 — следов нет; 3 — ошибка вызова.
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import crew  # noqa: E402
import derive_phase  # noqa: E402
import progress  # noqa: E402
import stall  # noqa: E402
# Где лежат данные на этом хосте, знает прослойка среды (W8.S2).
sys.path.insert(0, str(Path(__file__).resolve().parent))
import host  # noqa: E402

OK, SPLIT, NOTHING, CALL = 0, 1, 2, 3

#: Какой файл этапа перечитать, чтобы продолжить с места.
ФАЙЛ_ЭТАПА = {
    "Записали просьбу": "0-завести.md", "Разобрали задачу": "1-понять.md",
    "Описали, что строим": "2-спека.md", "Дизайн-система": "direction.md",
    "Дизайн экранов": "direction.md", "План работ": "3-план.md",
    "Пишем код": "4-работа.md", "Проверяем": "5-верификация.md",
    "Посмотрели": "5.5-глазами.md", "Приёмка": "6-приёмка.md", "Отчёт": "8-отчёт.md",
}
ПРЕРВАНЫ = "прерваны; в зоне могли остаться правки"


def _живые(root: Path) -> set:
    """Задачи, у чьих строителей журнал менялся моложе порога сторожа."""
    порог = time.time() - crew.STALL_MINUTES * 60
    out = set()
    for f in stall.подагенты(root):
        try:
            if f.stat().st_mtime >= порог:
                tid = stall.задача_журнала(f)
                if tid:
                    out.add(tid)
        except OSError:
            continue
    return out


def _старше_порога(t: dict) -> bool:
    try:
        at = datetime.fromisoformat(str(t.get("started")))
    except ValueError:
        return True
    if at.tzinfo is None:
        return True
    return (datetime.now(timezone.utc) - at).total_seconds() >= crew.STALL_MINUTES * 60


def вернуть_в_очередь(root: Path) -> list:
    """Задачи «в работе» без живого строителя — в очередь. Пишет через progress."""
    путь = root / ".superstack" / "state.json"
    живые = _живые(root)
    with progress._Lock(путь):
        data = progress.load(путь)
        прерваны = [t for t in crew.rows(data) if t.get("status") == progress.RUNNING
                    and (t["id"] not in живые or _старше_порога(t))]
        for t in прерваны:
            data = progress.set_task(data, t["id"], t.get("name") or t["id"], None,
                                     progress.WAITING)
        if прерваны:
            progress.save(путь, data)
    return [t["id"] for t in прерваны]


def brief(root: Path, reset: bool = False) -> dict:
    run = root / ".superstack"
    if not run.is_dir():
        return {"code": NOTHING, "text": ""}
    import what
    ответ = what._состояние(root)
    этап = derive_phase.этап(run)
    if not этап.get("facts"):
        return {"code": NOTHING, "text": ""}
    data = progress.load(run / "state.json")
    записан = (data.get("phase") or {}).get("name")
    прерваны = вернуть_в_очередь(root) if reset else []
    волны = sorted({int(w) for w, lst in (data.get("waves") or {}).items()
                    if any(t.get("status") != progress.PROVEN for t in lst)})
    файл = ФАЙЛ_ЭТАПА.get(этап["name"])
    строки = [f"Стройка в этой папке уже идёт. {ответ.get('line', '')}".strip()]
    if волны:
        строки.append(f"Волна {волны[0]}.")
    if прерваны:
        строки.append(f"Вернулись в очередь: {', '.join(прерваны)} ({ПРЕРВАНЫ}).")
    if файл:
        строки.append(f"Перечитай skills/go/phases/{файл} и продолжи с этого места.")
    else:
        строки.append(f"Точный этап назвать не могу, последнее известное — {этап['name']}.")
    if ответ.get("next"):
        строки.append(f"Дальше: {ответ['next']}")
    код = OK
    if записан and записан != этап["name"]:
        код = SPLIT
        строки.append(f"Записан этап «{записан}», а по следам «{этап['name']}».")
    return {"code": код, "phase": этап["name"], "file": файл, "wave": волны[0] if волны else None,
            "reset": прерваны, "text": " ".join(строки)}


def _копии() -> list:
    каталог = Path(os.environ.get("SUPERSTACK_STATE_DIR")
                   or host.данные()) / "precompact"
    return [f for f in каталог.glob("*.jsonl")] if каталог.is_dir() else []


def copies(remove: bool) -> int:
    файлы = _копии()
    мб = sum(f.stat().st_size for f in файлы) / 1024 / 1024
    if not файлы:
        print("старых копий разговоров нет")
        return OK
    if not remove:
        print(f"лежат копии разговоров: {len(файлы)}, {мб:.0f} МБ. В них может быть "
              "личное. Убрать? Удалю только после твоего «да».")
        return OK
    for f in файлы:
        f.unlink()
    print(f"убрал копии разговоров: {len(файлы)}, {мб:.0f} МБ")
    return OK


def main(argv: list) -> int:
    if argv[:1] == ["copies"] and len(argv) <= 2 and (len(argv) == 1 or argv[1] == "--remove"):
        return copies("--remove" in argv)
    if argv[:1] == ["brief"] and len(argv) >= 2 and Path(argv[1]).is_dir():
        итог = brief(Path(argv[1]).resolve(), "--reset" in argv)
        print(json.dumps(итог, ensure_ascii=False) if "--json" in argv else итог["text"])
        return итог["code"]
    print("вызов: resume.py brief <папка> [--reset] [--json] | copies [--remove]",
          file=sys.stderr)
    return CALL


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
