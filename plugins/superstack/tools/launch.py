#!/usr/bin/env python3
"""SUPERSTACK — поднять продукт человека, дождаться ответа и открыть его.

Зачем это инструмент, а не строчка в отчёте. Раньше в конце прогона человек
получал команду запуска и стрелку «эта строка поднимает построенное». Выполнить
её он не может: терминала у него нет, слов вроде `npm run dev` он не знает.
Продукт поднимала модель руками, каждый раз по-своему, и никто не гасил то,
что она подняла. Теперь способ поднять продукт один на всю систему: этот файл.

  python3 launch.py <корень> [--keep | --probe] [--timeout N] [--json]

Команду и адрес инструмент читает из состояния проекта
(`.superstack/state.json`, поля `launch_cmd` и `launch_url`; пишет их
`state_fields.py set`). Адрес без `launch_url` берётся только из порта,
написанного в самой команде. Общеизвестный порт «по умолчанию» не
подставляется: догадка вместо адреса приводит человека на пустую страницу.

  --probe  (по умолчанию) поднять, дождаться ответа, погасить;
  --keep   поднять, дождаться ответа, открыть адрес человеку, оставить жить;
           номер процесса и время ложатся в `.superstack/launch.json`, и
           следующий вызов сперва гасит прежний процесс.

«Адрес ответил» значит: запрос по адресу получил ответ, любой ответ сервера,
в том числе страницу ошибки. Продукт без адреса (программа, скрипт)
запускается до конца в пределах таймаута.

  код 0 — адрес ответил (при --keep ещё и открыт); программа без адреса
          завершилась с кодом 0;
  код 1 — команды запуска в состоянии нет;
  код 2 — процесс поднялся, а адрес не ответил вовремя; процесс сразу умер;
          программа без адреса завершилась не нулём или не уложилась;
  код 3 — ошибка вызова.

Гашение идёт по ГРУППЕ процессов: команда запускается в своей группе, и
гасится вся группа, сначала мягко, потом жёстко. Один номер не годится:
`npm run dev` поднимает внуков, и сторож проверки уже признался, что их не
гасит. Гашение стоит в `finally`: ошибка во время ожидания не оставляет сироту.
"""
from __future__ import annotations

import contextlib
import json
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atomic_store  # noqa: E402
import live_panel  # noqa: E402
import memory_file  # noqa: E402
import progress  # noqa: E402
import report  # noqa: E402

OK, NO_COMMAND, NO_ANSWER, CALL = 0, 1, 2, 3

#: Сколько ждать ответа адреса. Первый запуск сайта на чужой машине (сборка,
#: прогрев) бывает долгим; дольше — уже не «поднимается», а «не поднялся».
TIMEOUT = 60
POLL = 0.25
ASK_TIMEOUT = 1.0

#: Сколько ждать после мягкого сигнала, прежде чем гасить жёстко.
SOFT_GRACE = 3.0

ФАЙЛ_ПОДЪЁМА = "launch.json"

#: Что делать при каждой причине, из-за которой продукт не поднялся. Голое
#: «no_command» отправляло читать исходник.
КАК_ЗАПИСАТЬ = ('python3 "{tools}/state_fields.py" set .superstack/state.json '
                'launch_cmd "{пример}"')
ЧТО_ДЕЛАТЬ = {
    "no_command": "не записано, как запустить продукт. Сайт из готовых файлов: "
                  + КАК_ЗАПИСАТЬ.format(
                      tools="<tools>",
                      пример="python3 -m http.server 8788 --bind 127.0.0.1 "
                             "--directory site")
                  + " (порт в команде -- и адрес http://localhost:8788 берётся "
                    "из неё сам; иначе добавь launch_url). Сервер с кодом: "
                    "команда запуска, например \"npm start\", и launch_url",
    "no_answer": "команда запущена, адрес не ответил за отведённое время: "
                 "проверь порт в launch_cmd и что команда не завершается сразу",
    "died": "команда запуска завершилась сама, не дав ответа: запусти её "
            "вручную и прочитай ошибку",
    "busy": "адрес отвечает ещё до запуска: его держит чужой процесс, и снимки "
            "показали бы не этот продукт. Возьми свободный порт в launch_cmd "
            "(и launch_url), команда должна сама поднимать сервер продукта",
}


def _состояние(root: Path) -> Path:
    return root / ".superstack" / "state.json"


def команда_и_адрес(root: Path) -> tuple:
    """(команда, адрес) из состояния. Адреса нет и в команде порта нет — None."""
    data = progress.load(_состояние(root))
    cmd = str(data.get("launch_cmd") or "").strip() or None
    url = str(data.get("launch_url") or "").strip() or None
    if cmd and not url:
        порт = report._ПОРТ.search(cmd)
        if порт:
            url = f"http://localhost:{порт.group(1)}"
    return cmd, url


def отвечает(url: str) -> bool:
    """Получил ли запрос по адресу хоть какой-то ответ сервера.

    Страница ошибки (404, 500) — тоже ответ: сервер поднялся и слушает, и
    человеку есть что показать. Отказ соединения и таймаут — ответа нет.
    """
    try:
        with urllib.request.urlopen(url, timeout=ASK_TIMEOUT):
            return True
    except urllib.error.HTTPError:
        return True
    except (OSError, ValueError):
        return False


def погасить(p: subprocess.Popen) -> None:
    """Погасить всю группу процесса: мягко, потом жёстко.

    Процесс запущен в новой группе, её номер равен его номеру. Гасить один
    номер значит оставить внуков: сервер разработки живёт в дочернем процессе
    своей обёртки, и порт остаётся занятым после «погасил».
    """
    if p.poll() is None or os.name == "posix":
        _сигнал_группе(p.pid, signal.SIGTERM)
    конец = time.monotonic() + SOFT_GRACE
    while p.poll() is None and time.monotonic() < конец:
        time.sleep(0.05)
    _сигнал_группе(p.pid, signal.SIGKILL if os.name == "posix" else signal.SIGTERM)
    try:
        p.wait(timeout=SOFT_GRACE)
    except subprocess.TimeoutExpired:
        pass


def _сигнал_группе(pgid: int, sig) -> None:
    try:
        if os.name == "posix":
            os.killpg(pgid, sig)
        else:
            os.kill(pgid, sig)
    except (ProcessLookupError, PermissionError, OSError):
        pass


def _поднять(root: Path, cmd: str) -> subprocess.Popen:
    return subprocess.Popen(
        cmd, shell=True, cwd=str(root), stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=(os.name == "posix"))


def дождаться(p: subprocess.Popen, url: "str | None", timeout: float) -> dict:
    """Итог ожидания: ok, вид, причина словами для журнала и время."""
    t0 = time.monotonic()
    while True:
        прошло = round(time.monotonic() - t0, 1)
        код = p.poll()
        if url:
            if отвечает(url):
                return {"ok": True, "kind": "сервер",
                        "result": f"адрес ответил за {прошло} с"}
            if код is not None:
                return {"ok": False, "kind": "сервер", "reason": "died",
                        "result": f"процесс завершился с кодом {код}"}
        elif код is not None:
            return {"ok": код == 0, "kind": "завершается", "exit_code": код,
                    "reason": None if код == 0 else "exit",
                    "result": f"код возврата {код}"}
        if прошло >= timeout:
            return {"ok": False, "kind": "сервер" if url else "завершается",
                    "reason": "no_answer",
                    "result": f"нет ответа за {timeout} с"}
        time.sleep(POLL)


@contextlib.contextmanager
def поднятый(root: Path, timeout: float = TIMEOUT):
    """Поднять продукт, отдать итог с адресом, погасить при выходе.

    Единственный способ поднять продукт для других инструментов (снимок
    страницы, проверка отрисованного): второй способ разошёлся бы с этим в
    гашении, и сирота остался бы именно там, где его никто не ищет.
    """
    root = Path(root)
    cmd, url = команда_и_адрес(root)
    if not cmd:
        yield {"ok": False, "reason": "no_command", "url": None, "cmd": None}
        return
    if url and отвечает(url):
        # Замер 15.12.2026: на порту 8788 десять дней жил чужой сервер, команда
        # запуска была заглушкой, и снимки, проверка дизайна и «продукт
        # открылся» мерили чужую страницу. Ответ до запуска — не наш ответ.
        yield {"ok": False, "reason": "busy", "url": url, "cmd": cmd,
               "result": "адрес отвечает до запуска"}
        return
    p = _поднять(root, cmd)
    try:
        итог = дождаться(p, url, timeout)
        if итог["ok"]:
            memory_file.записать_проверку(root, cmd, итог["kind"], итог["result"])
        yield {**итог, "url": url, "cmd": cmd, "pid": p.pid}
    finally:
        погасить(p)


def _файл_подъёма(root: Path) -> Path:
    return root / ".superstack" / ФАЙЛ_ПОДЪЁМА


def прежний(root: Path) -> "dict | None":
    try:
        d = json.loads(_файл_подъёма(root).read_text("utf-8"))
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) else None


def погасить_прежний(root: Path) -> None:
    """Прежний подъём с --keep гасится до нового: два сервера на одном порту
    дают человеку не ту страницу или отказ «порт занят»."""
    d = прежний(root) or {}
    pgid = d.get("pgid")
    if isinstance(pgid, int) and pgid > 0 and pgid != os.getpgrp():
        _сигнал_группе(pgid, signal.SIGTERM)
        time.sleep(0.5)
        _сигнал_группе(pgid, signal.SIGKILL if os.name == "posix" else signal.SIGTERM)


def _записать_подъём(root: Path, запись: dict) -> None:
    path = _файл_подъёма(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_store.записать_json(path, запись)


def keep(root: Path, timeout: float = TIMEOUT) -> dict:
    """Поднять, дождаться ответа, открыть человеку и оставить жить."""
    погасить_прежний(root)
    cmd, url = команда_и_адрес(root)
    когда = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if not cmd:
        итог = {"ok": False, "reason": "no_command", "url": None, "at": когда}
        _записать_подъём(root, итог)
        return итог
    if url and отвечает(url):
        итог = {"ok": False, "reason": "busy", "url": url, "at": когда,
                "result": "адрес отвечает до запуска"}
        _записать_подъём(root, итог)
        return итог
    p = _поднять(root, cmd)
    оставить = False
    try:
        итог = дождаться(p, url, timeout)
        if итог["ok"]:
            memory_file.записать_проверку(root, cmd, итог["kind"], итог["result"])
        открыто = None
        # Открывать только ПОСЛЕ ответа: открытое раньше окно показывает
        # человеку «не удаётся подключиться», и первым впечатлением о его
        # продукте становится ошибка.
        if итог["ok"] and url:
            открыто, _ = live_panel.open_in_browser(url)
            оставить = True
        запись = {**итог, "url": url, "at": когда, "opened": открыто}
        if оставить:
            запись.update(pid=p.pid, pgid=p.pid)
        _записать_подъём(root, запись)
        return запись
    finally:
        if not оставить:
            погасить(p)


def код(итог: dict) -> int:
    if итог.get("ok"):
        return OK
    return NO_COMMAND if итог.get("reason") == "no_command" else NO_ANSWER


def main() -> int:
    progress.halt_if_paused()
    argv = sys.argv[1:]
    known = {"--keep", "--probe", "--timeout", "--json"}
    stray = [a for a in argv if a.startswith("--") and a not in known]
    plain = [a for i, a in enumerate(argv)
             if not a.startswith("--") and not (i and argv[i - 1] == "--timeout")]
    if stray or len(plain) != 1 or ("--keep" in argv and "--probe" in argv):
        print("вызов: launch.py <корень> [--keep | --probe] [--timeout N] [--json]",
              file=sys.stderr)
        return CALL
    timeout = TIMEOUT
    if "--timeout" in argv:
        i = argv.index("--timeout")
        try:
            timeout = float(argv[i + 1])
        except (IndexError, ValueError):
            print("вызов: после --timeout нужно число секунд", file=sys.stderr)
            return CALL
    root = Path(plain[0])
    if not root.is_dir():
        print(f"вызов: нет папки {root}", file=sys.stderr)
        return CALL
    if "--keep" in argv:
        итог = keep(root, timeout)
    else:
        with поднятый(root, timeout) as подъём:
            итог = {k: v for k, v in подъём.items() if k != "pid"}
    if "--json" in argv:
        print(json.dumps(итог, ensure_ascii=False))
    else:
        print(итог.get("url") or итог.get("result") or итог.get("reason"))
        подсказка = ЧТО_ДЕЛАТЬ.get(итог.get("reason") or "")
        if подсказка and not итог.get("ok"):
            print("что делать: " + подсказка.replace(
                "<tools>", str(Path(__file__).resolve().parent)), file=sys.stderr)
    return код(итог)


if __name__ == "__main__":
    sys.exit(main())
