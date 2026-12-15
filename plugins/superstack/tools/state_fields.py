#!/usr/bin/env python3
"""SUPERSTACK — узкие команды, которые меняют состояние проекта.

Зачем отдельный файл. Запись хода работ (tools/progress.py) подошла к
границе длины файла, а новые команды состояния всё равно нужны. Они живут
здесь и пишут только через `progress.load` и `progress.save` под тем же
замком: способ записи состояния остаётся один.

  python3 state_fields.py unfixed <файл-состояния> <поломка словами> <попыток>
  python3 state_fields.py resolve <файл-состояния>

unfixed — «не починилось по ходу работы». Пишет её проверка на закрытии
хода, когда отпускает красное: на потолке попыток или на нетронутом дереве.
Открытая запись той же поломки не дублируется — у неё обновляются попытки и
время. resolve закрывает все открытые записи: зовут его зелёный прогон на
закрытии хода и сдача прогона после своей зелёной проверки. Отчёт
показывает открытые записи отдельным разделом.

  python3 state_fields.py set <файл-состояния> <имя> <значение>

set — поле состояния из закрытого списка ПОЛЯ: команда тестов, команда и
адрес запуска, папка дизайна, есть ли у продукта интерфейс, экраны. Имя вне
списка — код 3: опечатка в имени иначе заводила бы поле, которое никто не
читает, и «записал» означало бы «потерял». `has_ui` и `screens` — данные
(JSON), остальное — строка.

Точка начала прогона (`run_start`) тоже живёт здесь. Её пишет
`checkpoint.py <папка> start`: git-часть — снимок чужих правок и sha —
делает он, запись под замком и правило «повторный вызов точку не меняет» —
этот файл. Читают её слепая приёмка и покрытие правок: от неё, а не от
последнего сохранения, они считают работу прогона.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import progress  # noqa: E402

#: Полный sha коммита или дерева. Сокращённый не годится: через месяц в
#: том же хранилище он может стать неоднозначным.
_SHA = re.compile(r"[0-9a-f]{40}")


def точка_начала(path: Path) -> tuple:
    """(точка, причина). Точки нет — (None, ""); файл битый — (None, фраза).

    Битый файл не выдаётся за «точки нет»: это разные утверждения, и
    человеку говорится, какое из них правда.
    """
    try:
        data = progress.load(path)
    except progress.atomic_store.ФайлПовреждён as e:
        return None, str(e)
    точка = data.get("run_start")
    if not isinstance(точка, dict) or not _SHA.fullmatch(str(точка.get("sha") or "")):
        return None, ""
    return точка, ""


def нужна_новая_точка(старая: "dict | None", заново: bool) -> bool:
    """Единственное правило: точка пишется один раз на прогон.

    Повторный вызов — это продолжение того же прогона. Сдвинь точку здесь, и
    приёмка снова увидит хвост работы вместо всей работы. Новая точка — только
    по явной просьбе начать сначала.
    """
    return заново or not старая


def записать_точку(path: Path, sha: str, вид: str, заново: bool) -> tuple:
    """(точка, записана ли). Под тем же замком, что и вся запись состояния."""
    with progress._Lock(path):
        data = progress.load(path)
        старая = data.get("run_start")
        if not нужна_новая_точка(старая, заново):
            return старая, False
        точка = {"sha": sha, "kind": вид,
                 "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        progress.save(path, {**data, "run_start": точка})
    return точка, True

#: Поля состояния, которые пишут фазы и инструменты. Список закрытый: каждое
#: имя здесь кто-то читает (`handoff.py` — `test_cmd`, `launch.py` —
#: `launch_cmd` и `launch_url`, снимки и дизайн — остальные).
ПОЛЯ = ("test_cmd", "launch_cmd", "launch_url", "design_dir", "has_ui",
        "screens", "design_mode", "budget")

#: Режим дизайна, который можно записать. Один: «картинками» — человек принёс
#: дизайн скриншотами, сверять числа не с чем. Пишется только вместе с тем,
#: что именно принесли (`--brought`): режим без этого — отговорка, а не факт.
РЕЖИМЫ_ДИЗАЙНА = ("картинками",)

#: Поля-данные и их тип. Строка «false» в `has_ui` читалась бы как правда:
#: непустая строка истинна, и продукт без интерфейса ждал бы дизайна.
ПОЛЯ_ДАННЫЕ = {"has_ui": bool, "screens": list, "budget": int}


def значение_поля(имя: str, текст: str):
    """Значение поля из командной строки. Неверное — ValueError с причиной."""
    if имя not in ПОЛЯ:
        raise ValueError(f"поля «{имя}» нет в списке: {', '.join(ПОЛЯ)}")
    тип = ПОЛЯ_ДАННЫЕ.get(имя)
    if тип is None:
        if not текст.strip():
            raise ValueError(f"пустое значение поля «{имя}»")
        return текст.strip()
    try:
        v = json.loads(текст)
    except ValueError:
        raise ValueError(f"поле «{имя}» ждёт JSON, а не «{текст}»")
    if not isinstance(v, тип):
        raise ValueError(f"поле «{имя}» ждёт {тип.__name__}")
    return v


def записать_поле(path: Path, имя: str, значение) -> None:
    """Одно поле состояния — под тем же замком, что и вся запись хода."""
    with progress._Lock(path):
        data = progress.load(path)
        progress.save(path, {**data, имя: значение})


def передача(path: Path, tid: str) -> int:
    """Счётчик передач задачи +1. Хранится в записи задачи: контракту нужно
    знать, какая это передача, а сам возврат о прошлых не знает."""
    with progress._Lock(path):
        data = progress.load(path)
        задача = next((t for w in data["waves"].values() for t in w
                       if t.get("id") == tid), None)
        if задача is None:
            raise ValueError(f"задачи {tid} нет")
        задача["handoffs"] = int(задача.get("handoffs") or 0) + 1
        progress.save(path, data)
        return задача["handoffs"]


def _сейчас() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def записать_непочиненное(path: Path, что: str, попыток: int) -> None:
    """Запись «не починилось»: открытая той же поломки обновляется, а не
    повторяется. Закрытая не воскресает — та же поломка позже это новая
    запись."""
    with progress._Lock(path):
        data = progress.load(path)
        записи = [dict(z) for z in data.get("unfixed") or [] if isinstance(z, dict)]
        открытая = next((i for i, z in enumerate(записи)
                         if z.get("what") == что and not z.get("resolved")), None)
        запись = {"what": что, "attempts": попыток, "at": _сейчас(),
                  "resolved": None}
        if открытая is None:
            записи.append(запись)
        else:
            записи[открытая] = запись
        progress.save(path, {**data, "unfixed": записи})


def открытые_непочиненные(data: dict) -> list:
    return [z for z in data.get("unfixed") or []
            if isinstance(z, dict) and not z.get("resolved")]


def закрыть_непочиненное(path: Path) -> int:
    """Закрыть открытые записи. Нечего закрывать — файл не трогается: лишняя
    запись состояния сделала бы итог сдачи устаревшим без новой работы."""
    with progress._Lock(path):
        data = progress.load(path)
        if not открытые_непочиненные(data):
            return 0
        когда = _сейчас()
        записи = [z if not isinstance(z, dict) or z.get("resolved")
                  else {**z, "resolved": когда}
                  for z in data.get("unfixed") or []]
        progress.save(path, {**data, "unfixed": записи})
        return len(открытые_непочиненные(data))


ВЫЗОВ = ("вызов: state_fields.py set <файл-состояния> <имя> <значение>\n"
         "       state_fields.py set <файл-состояния> design_mode картинками --brought \"<что принёс>\"\n"
         "       state_fields.py handoff <файл-состояния> <id задачи>\n"
         "       state_fields.py unfixed <файл-состояния> <поломка словами> <попыток>\n"
         "       state_fields.py resolve <файл-состояния>")


def main() -> int:
    progress.halt_if_paused()
    argv = sys.argv[1:]
    if len(argv) == 6 and argv[0] == "set" and argv[2] == "design_mode" \
            and argv[4] == "--brought":
        if argv[3] not in РЕЖИМЫ_ДИЗАЙНА or not argv[5].strip():
            print("НЕ УДАЛОСЬ: режим дизайна — " + ", ".join(РЕЖИМЫ_ДИЗАЙНА)
                  + ", и после --brought нужно, что принёс человек", file=sys.stderr)
            return 3
        записать_поле(Path(argv[1]), "design_mode",
                      {"mode": argv[3], "brought": argv[5].strip()})
        return 0
    if len(argv) == 4 and argv[0] == "set" and argv[2] == "design_mode":
        print("НЕ УДАЛОСЬ: режим дизайна пишется только с --brought "
              "\"<что принёс человек>\"", file=sys.stderr)
        return 3
    if len(argv) == 4 and argv[0] == "set":
        try:
            v = значение_поля(argv[2], argv[3])
        except ValueError as e:
            print(f"НЕ УДАЛОСЬ: {e}", file=sys.stderr)
            return 3
        записать_поле(Path(argv[1]), argv[2], v)
        return 0
    if len(argv) == 3 and argv[0] == "handoff":
        try:
            print(передача(Path(argv[1]), argv[2]))
        except ValueError as e:
            print(f"НЕ УДАЛОСЬ: {e}", file=sys.stderr)
            return 3
        return 0
    if len(argv) == 2 and argv[0] == "resolve":
        закрыть_непочиненное(Path(argv[1]))
        return 0
    if (len(argv) == 4 and argv[0] == "unfixed" and argv[2].strip()
            and argv[3].isdigit()):
        записать_непочиненное(Path(argv[1]), argv[2].strip(), int(argv[3]))
        return 0
    print(ВЫЗОВ, file=sys.stderr)
    return 3


if __name__ == "__main__":
    # Повреждённый файл — одна фраза и код 5, а не трассировка.
    sys.exit(progress.atomic_store.запустить(main))
