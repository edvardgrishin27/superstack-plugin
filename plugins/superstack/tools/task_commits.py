#!/usr/bin/env python3
"""SUPERSTACK — «доказано» держится на коммите, который есть в истории.

Зачем. Задача получает «доказано» после своего прогона, и ее файлы уходят
коммитом (`task_return.py`). Дальше историю могут переписать: откат,
перебазирование, сброс ветки. Запись хода работ при этом остается прежней,
и панель с отчетом продолжают говорить «доказано» про работу, которой в
проекте уже нет. Так было у нас в прогоне бенча: коммиты прогона уехали в
чужую ветку, и ее пришлось откатывать руками.

Здесь сверка. Коммит задачи ищется в истории HEAD двумя способами:

  · по хэшу — коммит на месте;
  · по пометке в сообщении (`SUPERSTACK-Task`, `SUPERSTACK-Run`) — после
    перебазирования у коммита новый хэш, но пометка едет с ним. Это не
    пропажа, и ложной тревоги нет.

Не нашелся ни так, ни так — коммит пропал, и «доказано» снимается: панель и
отчет показывают задачу как «со слов». Записанный ход работ не трогается:
сверка только читает.

  python3 task_commits.py <корень> [--json]

  код 0 — все коммиты на месте, 1 — есть пропавшие, 2 — истории нет
  (проверить нечем), 3 — ошибка вызова.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ПОМЕТКА_ЗАДАЧИ = "SUPERSTACK-Task"
ПОМЕТКА_ТРЕБОВАНИЙ = "SUPERSTACK-Requirements"
ПОМЕТКА_ПРОГОНА = "SUPERSTACK-Run"
ДОКАЗАНО = "proven"


def пометки(tid: str, требования: list, прогон: str) -> str:
    """Хвост сообщения коммита задачи: по нему коммит находят после rebase."""
    строки = [f"{ПОМЕТКА_ЗАДАЧИ}: {tid}"]
    if требования:
        строки.append(f"{ПОМЕТКА_ТРЕБОВАНИЙ}: {', '.join(требования)}")
    if прогон:
        строки.append(f"{ПОМЕТКА_ПРОГОНА}: {прогон}")
    return "\n".join(строки)


def прогон_из(data: dict) -> str:
    """Метка прогона: начало его точки (run_start), коротко."""
    точка = data.get("run_start")
    return str(точка.get("sha") or "")[:12] if isinstance(точка, dict) else ""


def история(root: Path) -> "tuple | None":
    """(хэши в HEAD, {(задача, прогон)}). None — истории нет."""
    формат = ("%H%x1f%(trailers:key=" + ПОМЕТКА_ЗАДАЧИ + ",valueonly,separator=%x2C)"
              "%x1f%(trailers:key=" + ПОМЕТКА_ПРОГОНА + ",valueonly,separator=%x2C)")
    try:
        r = subprocess.run(["git", "-C", str(root), "log", "HEAD", f"--format={формат}"],
                           capture_output=True, encoding="utf-8", errors="replace", timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    хэши, помеченные = set(), set()
    for строка in r.stdout.splitlines():
        части = строка.split("\x1f")
        if len(части) != 3:
            continue
        хэши.add(части[0].strip())
        for tid in (s.strip() for s in части[1].split(",")):
            if tid:
                помеченные.add((tid, части[2].strip()))
    return хэши, помеченные


def пропавшие(root: Path, tasks: list, прогон: str = "") -> list:
    """Задачи «доказано», чьего коммита нет в истории HEAD ни по хэшу, ни по пометке."""
    свои = [t for t in tasks if t.get("status") == ДОКАЗАНО and t.get("commit")]
    if not свои:
        return []
    h = история(root)
    if h is None:
        return []
    хэши, помеченные = h
    итог = []
    for t in свои:
        if t["commit"] in хэши:
            continue
        if (str(t.get("id") or ""), прогон) in помеченные:
            continue        # перебазировали: хэш новый, пометка та же
        итог.append({"id": t.get("id"), "name": t.get("name") or t.get("id"),
                     "commit": t["commit"]})
    return итог


def снять(tasks: list, пропали: list) -> list:
    """Те же задачи, где пропавшие из «доказано» переведены в «со слов»."""
    ids = {п["id"] for п in пропали}
    return [{**t, "status": "claimed", "commit_lost": True} if t.get("id") in ids else t
            for t in tasks]


# Проверка паузы — одна копия на все инструменты, в host.py (W8.S2).
sys.path.insert(0, str(Path(__file__).resolve().parent))
from host import halt_if_paused  # noqa: E402,F401


def main(argv: list) -> int:
    halt_if_paused()
    plain = [a for a in argv if not a.startswith("--")]
    if len(plain) != 1 or not Path(plain[0]).is_dir():
        print("вызов: task_commits.py <корень> [--json]", file=sys.stderr)
        return 3
    root = Path(plain[0]).resolve()
    try:
        data = json.loads((root / ".superstack" / "state.json").read_text("utf-8"))
    except (OSError, ValueError):
        data = {}
    tasks = [t for w in (data.get("waves") or {}).values() for t in w]
    if история(root) is None:
        print("истории нет: сверять коммиты задач не с чем", file=sys.stderr)
        return 2
    пропали = пропавшие(root, tasks, прогон_из(data))
    if "--json" in argv:
        print(json.dumps({"lost": пропали}, ensure_ascii=False))
    elif пропали:
        for п in пропали:
            print(f"коммит задачи «{п['name']}» ({п['commit'][:10]}) пропал из истории: "
                  "«доказано» снято, проверь задачу заново")
    else:
        print("коммиты доказанных задач на месте")
    return 1 if пропали else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
