#!/usr/bin/env python3
"""SUPERSTACK — старт и возврат волны одной командой.

Зачем. Перед волной ведущий вручную звал выбор модели, передачу, сторожа;
статус «в работе» не ставила ни одна фаза. Панель всю стройку показывала
«План работ», проверки «гуськом» и «исполнитель пропал» молчали без отметок
старта, а дорогая модель включалась из-за чужих провалов.

  python3 wave.py start <корень> <id,id,…>
      сухой проход по каждой задаче (выбор модели без записи, сборка
      промпта); отказ любой — код 1, и состояние не тронуто ни на байт.
      Иначе: выбор модели с записью, «в работе» с отметкой старта, база
      волны (task_return --begin), снимок «Пишем код», промпты в
      `.superstack/prompt-<id>.txt`, один сторож на волну. Вывод — JSON с
      моделью, файлом промпта и зоной каждой задачи;
  python3 wave.py back <корень> <id,id,…>
      сторож снимается; время старта и модель каждой задачи берутся из
      журнала строителя; проверки «гуськом» и «пропал»; затем задачи сдаются
      по очереди через task_return.py. Код — худший из всех.

  код 0 — всё прошло; 1 — отказ или не доехало; 3 — ошибка вызова.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atomic_store  # noqa: E402
import crew  # noqa: E402
import model_route  # noqa: E402
import progress  # noqa: E402
import stall  # noqa: E402

OK, RED, CALL = 0, 1, 3
HERE = Path(__file__).resolve().parent


def _пуск(имя: str, *args, cwd: "Path | None" = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(HERE / f"{имя}.py"), *map(str, args)],
                          capture_output=True, encoding="utf-8", errors="replace", cwd=str(cwd) if cwd else None)


def _задачи(data: dict, ids: list) -> list:
    все = {t["id"]: t for t in crew.rows(data)}
    return [все.get(i) for i in ids]


def _передача(root: Path, state: Path, data: dict, tid: str) -> subprocess.CompletedProcess:
    run = root / ".superstack"
    args = [state, tid, "--interfaces", run / "interfaces.md", "--spec", run / "spec.md",
            "--test-cmd", data.get("test_cmd") or ""]
    if data.get("design_dir"):
        d = Path(data["design_dir"])
        args += ["--design", d if d.is_absolute() else root / d]
    return _пуск("handoff", *args, "--json", cwd=root)


def start(root: Path, ids: list) -> tuple:
    state = root / ".superstack" / "state.json"
    data = progress.load(state)
    задачи = _задачи(data, ids)
    отказы, промпты = [], {}
    for tid, t in zip(ids, задачи):
        if t is None:
            отказы.append({"id": tid, "why": "такой задачи нет в плане"})
            continue
        r = _пуск("model_route", state, tid, "--dry-run", "--json", cwd=root)
        if r.returncode == 3:
            отказы.append({"id": tid, "why": "модель не выбрана: " + r.stderr.strip()[-200:]})
            continue
        r = _передача(root, state, data, tid)
        if r.returncode != 0:
            отказы.append({"id": tid, "why": " ".join(r.stderr.split())[-300:]})
            continue
        промпты[tid] = json.loads(r.stdout)["prompt"]
    if отказы:
        # Ни одной записи до этой строки: волна из двух задач, где одна не
        # передаётся, не должна оставить вторую «в работе» без строителя.
        return RED, {"refused": отказы}
    вывод, заметки = [], []
    for tid, t in zip(ids, задачи):
        r = _пуск("model_route", state, tid, "--json", cwd=root)
        модель = (json.loads(r.stdout).get("tier") if r.stdout.strip() else None)
        _пуск("progress", "task", state, tid, t.get("name") or tid, "--status",
              progress.RUNNING, cwd=root)
        f = root / ".superstack" / f"prompt-{tid}.txt"
        atomic_store.записать(f, промпты[tid])
        вывод.append({"id": tid, "model": модель, "prompt_file": str(f),
                      "zone": t.get("zone") or []})
    _пуск("task_return", root, "--begin", cwd=root)
    if _пуск("checkpoint", root, "snap", "Пишем код", cwd=root).returncode != 0:
        заметки.append("снимок «Пишем код» не снят: вернуться к нему будет нельзя")
    пары = [a for x in вывод for z in x["zone"] for a in ("--task", f"{x['id']}={z}")]
    subprocess.Popen([sys.executable, str(HERE / "watchdog.py"), str(root), "--serve", *пары],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    time.sleep(0.5)
    if _пуск("watchdog", root, "--check", cwd=root).returncode != 0:
        заметки.append("сторож не встал: волна идёт без него")
    return OK, {"tasks": вывод, "notes": заметки}


def _журналы(root: Path) -> dict:
    """id задачи → самый свежий журнал её строителя."""
    out = {}
    for f in sorted(stall.подагенты(root), key=lambda p: p.stat().st_mtime):
        tid = stall.задача_журнала(f)
        if tid:
            out[tid] = f
    return out


def _сверить_модель(state: Path, tid: str, ran: str) -> bool:
    """Дописать исполненную модель к последнему выбору задачи. True — совпала."""
    with atomic_store.Lock(state):
        d = json.loads(state.read_text("utf-8"))
        выборы = [з for з in d.get(model_route.ЖУРНАЛ) or [] if з.get("task") == tid]
        if not выборы:
            return True
        совпала = str(выборы[-1].get("tier") or "") in ran.lower()
        выборы[-1].update(ran=ran, ran_ok=совпала)
        progress.save(state, d)
        return совпала


def back(root: Path, ids: list) -> tuple:
    state = root / ".superstack" / "state.json"
    строки, код = [], OK
    r = _пуск("watchdog", root, "--stop", cwd=root)
    if r.returncode == 1:
        код = RED
        строки.append("сторож видел застрявших за волну: " + r.stderr.strip()[-200:])
    журналы = _журналы(root)
    data = progress.load(state)
    вернулись = []
    for tid, t in zip(ids, _задачи(data, ids)):
        j = журналы.get(tid)
        if t is None or j is None:
            код = RED
            строки.append(f"{tid}: исполнитель пропал — журнала строителя нет")
            continue
        старт = stall.старт_журнала(j)
        if старт:
            _пуск("progress", "task", state, tid, t.get("name") or tid, "--status",
                  t.get("status") or progress.RUNNING, "--started", старт, cwd=root)
        ran = stall.модель_журнала(j)
        if ran and not _сверить_модель(state, tid, ran):
            код = RED
            строки.append(f"{tid}: не доехало — шла на другой модели ({ran})")
        вернулись.append(tid)
    data = progress.load(state)
    rows = [x for x in crew.rows(data) if x["id"] in ids]
    полёт = crew.serial_flight(rows, crew.declared_waves(data))
    if полёт.get("serial"):
        строки.append("волна летела гуськом, а не одним запуском")
    for tid in вернулись:
        r = _пуск("task_return", root, tid, cwd=root)
        код = max(код, r.returncode) if r.returncode != CALL else RED
        вывод = (r.stdout or r.stderr).strip().splitlines()
        строки.append(f"{tid}: " + (вывод[-1] if вывод else f"код {r.returncode}"))
    return код, {"lines": строки}


def main(argv: list) -> int:
    progress.halt_if_paused()
    if len(argv) != 3 or argv[0] not in ("start", "back") or not Path(argv[1]).is_dir():
        print("вызов: wave.py start|back <корень> <id,id,…>", file=sys.stderr)
        return CALL
    ids = [x.strip() for x in argv[2].split(",") if x.strip()]
    код, итог = (start if argv[0] == "start" else back)(Path(argv[1]).resolve(), ids)
    print(json.dumps({"code": код, **итог}, ensure_ascii=False, indent=1))
    return код


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
