#!/usr/bin/env python3
"""SUPERSTACK — какой этап идёт СЕЙЧАС, по следам на диске.

Зачем это вычисляется, а не записывается.

Панель показывала этап, записанный отдельной командой. Команду можно забыть — и
её забывали дважды за один вечер: сначала помощник писал код, пока на экране
висел дизайн, потом проверки закончились, а экран час показывал «Проверяем».
Человек смотрел на панель и видел неправду, причём уверенную.

Записанный этап — это НАМЕРЕНИЕ того, кто вёл прогон. Следы на диске — ФАКТ.
Когда они расходятся, прав факт: бриф, спека, промпты, возвраты и состояние
задач появляются от работы, а не от намерения.

Порядок проверки идёт СВЕРХУ ВНИЗ, от позднего этапа к раннему, и побеждает
первый совпавший. Так пропущенный этап не ломает вывод: человек может принести
систему и не делать экраны отдельно — цепочка «каждый следующий после
предыдущего» на этом ломалась бы, а «самый поздний из начатых» нет.

  python3 derive_phase.py <каталог .superstack>          -> JSON
  python3 derive_phase.py <каталог .superstack> --name    -> только имя этапа

  код 0 — определено, 2 — нечего смотреть, 3 — ошибка вызова
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path

#: Держатели хода — те же слова, что и в progress.py. Расхождение поймает тест.
HUMAN, SYSTEM, EXECUTOR = "человек", "система", "исполнитель"
#: Основание и подпись законченного прогона: итог сдачи «готово» в силе.
ГОТОВО = "продукт собран и принят проверками"
ОТКРОЙ = "открой продукт по ссылке из отчёта"

#: Файл итога сдачи в папке прогона. Пишет его только tools/close_run.py.
ИТОГ = "result.json"

#: Вердикты, которые умеет сдача. Файл с другим словом — не итог.
ВЕРДИКТЫ_СДАЧИ = ("ready", "not_all", "unknown", "accepted")


def _tasks(state: dict) -> list:
    return [t for w in (state.get("waves") or {}).values() for t in w]


def _has(run: Path, pattern: str) -> bool:
    return any(run.glob(pattern))


def read_state(run: Path) -> dict:
    try:
        return json.loads((run / "state.json").read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def _время(s) -> "datetime | None":
    try:
        t = datetime.fromisoformat(str(s))
    except ValueError:
        return None
    return t if t.tzinfo is not None else None


def итог_в_силе(run: Path) -> "dict | None":
    """Итог сдачи, если он ещё говорит о нынешнем состоянии; иначе None.

    Итог действует, пока он не старее отметки `updated` в состоянии. Любая
    запись состояния после сдачи — это новая работа: прогон снова идёт, и
    прежний вердикт о нём уже ничего не утверждает. Итог без времени или с
    чужим словом вердикта не действует вовсе: «не знаю, когда сдавали»
    читается как «не сдавали».
    """
    try:
        итог = json.loads((run / ИТОГ).read_text("utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(итог, dict) or итог.get("verdict") not in ВЕРДИКТЫ_СДАЧИ:
        return None
    сдано = _время(итог.get("at"))
    if сдано is None:
        return None
    изменено = _время(read_state(run).get("updated"))
    if изменено is not None and сдано < изменено:
        return None
    return итог


def facts(run: Path) -> dict:
    """Наблюдаемые следы. Отдельной функцией, чтобы их можно было показать.

    Вывод без оснований — это оракул: он либо угадал, либо нет, и проверить
    нечем. С основаниями человек видит, ПОЧЕМУ система решила именно так, и
    ошибка вывода становится заметной, а не просто неверной.
    """
    state = read_state(run)
    ts = _tasks(state)
    return {
        "бриф": _has(run, "*-brief.md"),
        "разбор": (run / "premortem.json").is_file(),
        "вопросов без ответа": без_ответа(run),
        "спека": (run / "spec.md").is_file(),
        **дизайн(run, state),
        "посмотрели": (run / "shots" / "index.json").is_file(),
        "задачи": bool(ts),
        "в работе": sum(1 for t in ts if t.get("status") == "running"),
        "возвраты": sum(1 for _ in run.glob("return-*.txt")),
        "проверено": sum(1 for t in ts if t.get("status") == "proven"),
        "всего задач": len(ts),
        "приёмка": (run / "acceptance.json").is_file(),
        # Конец прогона — действующий итог сдачи. Файлы отчёта остались
        # запасным признаком для прогонов, начатых до сдачи.
        "отчёт": (итог_в_силе(run) is not None or (run / "report.html").is_file()
                  or (run / "REPORT.md").is_file()),
        "блокирующая находка": _blocking(run),
    }


#: Доска дизайн-системы узнаётся по имени; остальные доски — экраны.
_СИСТЕМНАЯ = ("system", "систем", "tokens")


def каталог_дизайна(run: Path, state: dict) -> Path:
    """Каталог дизайна: объявленный в состоянии или `.superstack/design`."""
    заявлен = str(state.get("design_dir") or "").strip()
    if not заявлен:
        return run / "design"
    p = Path(заявлен)
    return p if p.is_absolute() else run.parent / p


def дизайн(run: Path, state: dict) -> dict:
    """Этапы дизайна по файлам основного пути: доски, токены, отметка.

    Раньше этап выводился из `design/SYSTEM.md` и `design/SCREENS.md`, которых
    не создаёт никто, и панель не видела дизайна, лежащего на диске. Отметку
    и её свежесть читает тот же `design_pull`, что и гейт: второй читатель
    разошёлся бы с ним молча.
    """
    каталог = каталог_дизайна(run, state)
    доски = sorted(f.name for f in каталог.glob("*.dc.html")) if каталог.is_dir() else []
    система = bool(доски) and (каталог / "tokens.json").is_file()
    принят = False
    if система:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import design_pull
        отм = design_pull.отметка(каталог) or {}
        принят = (отм.get("откуда") in design_pull.ОТКУДА
                  and not design_pull.правились_после(каталог))
    системные = [д for д in доски if any(x in д.lower() for x in _СИСТЕМНАЯ)]
    return {
        "дизайн-система": система or (run / "design-brief.json").is_file(),
        "система принесена": система,
        "дизайн принят": принят,
        "экраны": bool(системные) and len(доски) > len(системные),
    }


def посмотрели(run: Path) -> "str | None":
    """Что показали снимки, словами; снимков нет — None.

    Читается оглавление снимков и вердикт по отрисованной странице
    (`page_probe.вердикт`, тот же, что у `shots.py`). Свежесть против
    исходников здесь не сверяется: это вопрос фазы 5.5, а панель только
    называет, что лежит.
    """
    try:
        огл = json.loads((run / "shots" / "index.json").read_text("utf-8"))
    except (OSError, ValueError):
        return None
    if огл.get("failed") or not огл.get("shots"):
        return "снимков нет"
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import page_probe
    провалы = page_probe.вердикт([{**(z.get("probe") or {}), "screen": z.get("screen"),
                                   "width": z.get("width")}
                                  for z in огл["shots"] if z.get("probe")])
    if провалы:
        return f"страница не годится: причин {len(провалы)}"
    return "все экраны сняты, страница годится"


def _blocking(run: Path) -> bool:
    """Есть ли находка ревью, которая не пускает дальше.

    Это единственный признак, ради которого читаются чужие файлы: он переводит
    ход на человека, а «ход на человеке» — самое дорогое состояние панели.
    Молчащая блокировка означает, что все ждут друг друга.
    """
    for f in run.glob("review-*.json"):
        try:
            d = json.loads(f.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        # Закрытая находка ход человеку не передаёт: она уже починена, и
        # «нужен ты» на экране становится ложной тревогой — самой дорогой из
        # возможных, потому что после пары таких панель перестают читать.
        if any(x.get("blocking") and not x.get("closed")
               for x in d.get("findings", [])):
            return True
    return False


def без_ответа(run: Path) -> int:
    """Сколько вопросов текущего круга разбора ждут ответа человека.

    Без этого разбор с открытыми вопросами показывался как «работаю я»: в
    чате висят три вопроса, человек ждет систему, система ждет человека, и
    панель говорит ему, что ход не его.
    """
    try:
        d = json.loads((run / "interview.json").read_text("utf-8"))
    except (OSError, ValueError):
        return 0
    круг = set((d.get("round") or {}).get("ids") or [])
    return sum(1 for q in d.get("nodes") or []
               if q.get("id") in круг and not str(q.get("answer") or "").strip())


def derive(run: Path) -> dict:
    """Этап и держатель хода — из фактов, с перечислением оснований."""
    f = facts(run)

    # Сверху вниз: побеждает самый поздний начатый этап.
    if f["отчёт"]:
        # Итог сдачи «готово» в силе: работа кончилась, ход у человека —
        # открыть продукт. Без этого законченный прогон через сутки висел на
        # панели как «работаю я · давно не менялось».
        if (итог_в_силе(run) or {}).get("verdict") == "ready":
            return _say("Отчёт", HUMAN, f, ГОТОВО)
        return _say("Отчёт", SYSTEM, f, "отчёт написан")
    if (f["задачи"] and f["проверено"] == f["всего задач"] and f["посмотрели"]
            and not f["приёмка"] and not f["блокирующая находка"]):
        return _say("Посмотрели", SYSTEM, f, посмотрели(run) or "снимков нет")
    if f["задачи"] and f["проверено"] == f["всего задач"]:
        who = HUMAN if f["блокирующая находка"] else SYSTEM
        return _say("Приёмка", who, f, "все части проверены")
    if f["приёмка"]:
        return _say("Приёмка", HUMAN, f, "приёмка началась")
    if f["в работе"]:
        return _say("Пишем код", EXECUTOR, f,
                    f"частей в работе: {f['в работе']}")
    if f["возвраты"] and f["задачи"]:
        # Никто не пишет, но не всё доказано — идут проверки. Ход на человеке,
        # если проверка уже упёрлась в находку: дальше решает он.
        who = HUMAN if f["блокирующая находка"] else SYSTEM
        return _say("Проверяем", who, f,
                    f"помощники вернули работу ({f['возвраты']}), доказано "
                    f"{f['проверено']} из {f['всего задач']}")
    if f["задачи"]:
        return _say("План работ", SYSTEM, f, "работа разбита на части")
    # Ход на системе, только когда человек принял доски: до отметки это его
    # очередь смотреть и править холст, и оба иначе ждали бы друг друга.
    if f["экраны"]:
        return _say("Дизайн экранов", SYSTEM if f["дизайн принят"] else HUMAN, f,
                    "экраны на досках, дизайн принят человеком" if f["дизайн принят"]
                    else "экраны на досках, ждём, что ты их посмотришь и примешь")
    if f["дизайн-система"]:
        if f["дизайн принят"]:
            return _say("Дизайн-система", SYSTEM, f, "дизайн принят человеком")
        return _say("Дизайн-система", HUMAN, f,
                    "доски есть, ждём, что ты их посмотришь и примешь"
                    if f["система принесена"]
                    else "промпт собран, ждём систему от тебя")
    if f["спека"]:
        return _say("Описали, что строим", SYSTEM, f, "спека написана")
    if f["вопросов без ответа"]:
        return _say("Разобрали задачу", HUMAN, f,
                    f"жду ответа на вопросы в чате: {f['вопросов без ответа']}")
    if f["разбор"]:
        return _say("Разобрали задачу", SYSTEM, f, "разбор записан")
    if f["бриф"]:
        return _say("Записали просьбу", SYSTEM, f, "просьба записана")
    return _say("Записали просьбу", HUMAN, f, "следов работы ещё нет")


def этап(run: Path) -> dict:
    """Этап для человека: имя и держатель — вычисленные, подпись — записанная.

    Один ответ на «какой сейчас этап» для панели и для /what. Раньше панель
    брала вычисленное, а /what записанное, и они расходились: экран говорил,
    что ход у системы, а ответ на «где я» — что ждут человека. Записанное
    даёт только подпись и время начала, и только когда имя совпало.
    """
    state = read_state(run)
    got = derive(run)
    was = state.get("phase") or {}
    # Без холста Claude Design (Antigravity, DeepSeek Harness, Codex) дизайн
    # приходит файлами в папку design, и выводу его не видно: панель
    # откатывала записанный этап дизайна назад к «Описали, что строим», а
    # ход отдавала системе, хотя ждали человека. Записанный этап дизайна
    # принимается, если спека есть, а в папке дизайна лежат файлы.
    if (got["name"] == "Описали, что строим"
            and was.get("name") in ("Дизайн-система", "Дизайн экранов")
            and was.get("owner") in (HUMAN, SYSTEM)):
        папка = каталог_дизайна(run, state)
        if папка.is_dir() and any(f.is_file() for f in папка.rglob("*")):
            got = _say(was["name"], was["owner"], got["facts"],
                       "дизайн собирается файлами в папке дизайна")
    same = was.get("name") == got["name"]
    # Ожидание человека из фактов видно не всегда: «да» на план, взгляд на
    # макеты без холста. Если этап тот же, а записано, что ждут человека,
    # панель не пишет «работаю я», пока агент сам ждет ответа.
    владелец = HUMAN if same and was.get("owner") == HUMAN else got["owner"]
    # У законченного прогона подпись одна: что сделать человеку сейчас.
    подпись = ОТКРОЙ if got["why"] == ГОТОВО else (was.get("detail", "") if same else "")
    return {"name": got["name"], "owner": владелец,
            "detail": подпись,
            "why": got["why"], "since": was.get("since") if same else None,
            "facts": got["facts"]}


def _say(name: str, owner: str, f: dict, why: str) -> dict:
    return {"name": name, "owner": owner, "why": why,
            "facts": {k: v for k, v in f.items() if v}}


# Проверка паузы — одна копия на все инструменты, в host.py (W8.S2).
sys.path.insert(0, str(Path(__file__).resolve().parent))
from host import halt_if_paused  # noqa: E402,F401


def main() -> int:
    halt_if_paused()
    argv = sys.argv[1:]
    plain = [a for a in argv if not a.startswith("--")]
    if not plain:
        print("вызов: derive_phase.py <каталог .superstack> [--name]",
              file=sys.stderr)
        return 3
    run = Path(plain[0]).resolve()
    if not run.is_dir():
        print(f"НЕ УДАЛОСЬ: нет каталога {run}", file=sys.stderr)
        return 3
    got = derive(run)
    if "--name" in argv:
        print(got["name"])
    else:
        print(json.dumps(got, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
