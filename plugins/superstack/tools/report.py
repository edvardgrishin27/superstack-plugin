#!/usr/bin/env python3
"""SUPERSTACK — финальный отчёт прогона. Из файлов, а не по памяти.

Зачем это код.

К последней фазе контекст ведущего самый загрязнённый за прогон: в нём осели
восемь возвратов, три ревью и десяток починок. Отчёт, написанный по памяти,
получается пересказом впечатлений — и первым из него выпадает то, что человеку
нужнее всего: чего НЕ сделали.

Здесь отчёт собирается из того, что лежит на диске: состояние частей, манифест
требований, вердикт слепой приёмки, находки ревью. Ничего не додумывается: чего
в файлах нет, того нет и в отчёте.

Правила, ради которых стоило писать инструмент:

  · ПЕРВАЯ СТРОКА — вердикт сдачи из `.superstack/result.json`, который пишет
    tools/close_run.py. «Готово.» печатается только при вердикте `ready`;
    при `not_all` — «Сделано не всё:» и первая причина; без итога — «Сдача
    не проводилась». Отчёт сам ничего готовым не объявляет.
  · ЧТО ПРИНЯТО ПРИЁМКОЙ — только слова человека, которые слепой судья
    признал «реализовано». Части работы, доказанные машиной, идут отдельным
    разделом «Что проверено машиной»: доказанное тестом и принятое
    человеком — разные утверждения.
  · «Со слов помощника» идёт отдельной строкой и другим словом.
  · ЧТО ЖДЁТ ЧЕЛОВЕКА — раньше похвал. Заглушки, пустые настройки и открытые
    вопросы приёмки собраны в один список: это единственное, что он должен
    сделать сам.
  · ЧЕГО НЕ ПРОВЕРИЛИ — отдельным разделом. «Не нашли» и «не смогли проверить»
    разные утверждения, и второе нельзя прятать в первое.
  · КАК ОТКРЫТЬ — последним. Прогон, кончившийся текстом, оставляет человека
    с описанием того, чего он ни разу не видел: за весь прогон продукт живьём
    поднимали только помощники, а ему давали ссылки на служебные страницы.

  python3 report.py <каталог .superstack> [--json]

  код 0 — отчёт собран, 2 — прогона нет, 3 — ошибка вызова
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

# memory_file.py лежит в той же папке инструментов, но при импорте из теста
# (spec_from_file_location) каталог скрипта в sys.path не попадает — тогда
# «import memory_file» упал бы там, где при обычном запуске работает.
# Импорт НЕ оборачивается в `except`: молча выключенное чтение памяти сказало
# бы «команды запуска не записаны» над файлом, в котором они записаны.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import derive_phase  # noqa: E402
import lang as языки  # noqa: E402
import task_commits  # noqa: E402
import memory_file  # noqa: E402
import progress  # noqa: E402

PROVEN, CLAIMED = "proven", "claimed"

#: Единственное слово судьи, после которого часть просьбы считается принятой.
ПРИНЯТО = "реализовано"

#: Статусы строк, которые в работу не вошли: отложено с причиной и снято
#: словами человека. Эти строки отчёт обязан назвать, а не промолчать.
НЕ_ВОШЛО = ("deferred", "dropped")

#: Вид долга «решения, принятые за человека»: свой раздел, а не строка в списке
#: того, что ждёт человека.
ВИД_РЕШЕНИЙ = "assumption"

#: Виды долга, которые что-то просят у человека. Решения за него сюда не
#: входят: это уже сделано, ему нужно лишь о них знать.
ЖДЁТ_ВИДЫ = ("stub", "env")

#: Раздел памяти проекта, в который фаза 7 кладёт проверенные команды.
РАЗДЕЛ_КОМАНД = "Команды"

#: По этим словам команда узнаётся как «этим оно поднимается». Список короткий
#: нарочно: названная не та строка хуже честного «не видно, какая запускает» —
#: человек выполнит её, ничего не увидит и решит, что не работает продукт.
ПУСК = ("dev", "start", "serve", "runserver", "preview", " up")

#: Признаки того, что открывать это будут в браузере.
ВЕБ = ("npm", "pnpm", "yarn", "bun", "vite", "next", "nuxt", "serve", "http",
       "runserver", "uvicorn", "gunicorn", "flask", "rails", "django",
       "streamlit", "hugo", "astro", "localhost")

#: Пустое место в таблице команд. Скелет памяти проекта кладёт туда строку
#: «— | заполняется, когда команда впервые отработала», и живой прогон принял
#: этот прочерк за команду: человеку показали тире и стрелку «эта строка
#: поднимает построенное», указывающую на тире. Подтверждение без содержимого —
#: тот же класс поломки, что «успешно» раньше проверки.
ПУСТО = set(" \t-–—|.·*_")

#: Порт берётся ТОЛЬКО оттуда, где он написан буквами. Подставить общеизвестное
#: умолчание («у npm ведь 3000») значит выдать догадку за адрес — и человек
#: упрётся в пустую страницу, считая, что смотрит на нашу работу.
_ПОРТ = re.compile(
    r"(?i)(?:--port[ =]|\bport=|localhost:|0\.0\.0\.0:|127\.0\.0\.1:)(\d{2,5})\b")


def _load(p: Path, default=None):
    try:
        return json.loads(p.read_text("utf-8"))
    except (OSError, ValueError):
        return default if default is not None else {}


def принятое(reqs: list, blind: dict) -> list:
    """Слова человека, которые слепой судья признал сделанными, — по порядку."""
    слова = {r.get("id"): r.get("quote") or r.get("basis") or r.get("id")
             for r in reqs if isinstance(r, dict)}
    checked = blind.get("checked") if isinstance(blind, dict) else None
    return [слова.get(c.get("id"), c.get("id")) for c in (checked or [])
            if isinstance(c, dict) and c.get("verdict") == ПРИНЯТО]


def первая_строка(итог: "dict | None", я: str = языки.RU) -> str:
    """Вердикт сдачи одной строкой. Её же получает уведомление.

    Без действующего итога слова «готово» нет: решать его некому, кроме
    инструмента сдачи, а он не вызывался или итог устарел.
    """
    if not итог:
        return языки.t("report_not_closed", я)
    причины = итог.get("reasons") or []
    if итог.get("verdict") == "ready" and not причины:
        return языки.t("close_head_ready", я)
    первая = (причины[0].get("text") if причины and isinstance(причины[0], dict)
              else "") or "?"
    if итог.get("verdict") == "accepted":
        # Красное, принятое словами человека: «готово» не звучит, звучат его
        # слова и то, что осталось красным, — разрешение не стирает причину.
        return языки.t("close_head_accepted", я, words=итог.get("human_words") or "",
                       reason=первая)
    ключ = "close_head_unknown" if итог.get("verdict") == "unknown" else "close_head_not_all"
    return языки.t(ключ, я, reason=первая)


def _роли() -> list:
    try:
        import prices
        return prices.роли()
    except Exception:  # noqa: BLE001 — нет подписей помощников: строки нет
        return []


def gather(run: Path) -> dict:
    state = _load(run / "state.json")
    manifest = _load(run / "manifest.json")
    tasks = [t for w in (state.get("waves") or {}).values() for t in w]
    # «Доказано», чей коммит ушел из истории, в отчете стоит «со слов»
    # (task_commits.py): работы, которой в проекте нет, отчет не обещает.
    пропали = task_commits.пропавшие(run.resolve().parent, tasks,
                                     task_commits.прогон_из(state))
    tasks = task_commits.снять(tasks, пропали)
    reqs = manifest.get("requirements") or []
    blind = manifest.get("blind") or {}

    findings = []
    for f in sorted(run.glob("review-*.json")):
        findings.extend(_load(f).get("findings") or [])

    return {
        "итог": derive_phase.итог_в_силе(run),
        "принято": принятое(reqs, blind),
        "проверено": [t for t in tasks if t.get("status") == PROVEN],
        "со_слов": [t for t in tasks if t.get("status") == CLAIMED],
        "не_закрыто": [t for t in tasks
                       if t.get("status") not in (PROVEN, CLAIMED)],
        "требования": reqs,
        "приёмка": blind,
        "находки": findings,
        "долг": state.get("debt") or {},
        "долг_смотрели": state.get("debt_reviewed") or {},
        # Задачи, которые шли не на выбранной модели: выбор «не доехал».
        "пропали": пропали,
        "другая_модель": sorted({str(з.get("task")) for з in state.get("model_routing") or []
                                 if isinstance(з, dict) and з.get("ran_ok") is False}),
        "не_починилось": state.get("unfixed") or [],
        # Язык человека читается ОТТУДА ЖЕ, откуда этап: одна запись прогона,
        # сделанная в фазе 0. Своя догадка по тексту требований разошлась бы
        # с панелью, и человек получил бы экран на одном языке и отчёт на
        # другом.
        "язык": языки.from_state(state),
        # Папка прогона лежит В КОРНЕ проекта, память проекта — рядом с ней.
        "запуск": {**launch(run.resolve().parent, языки.from_state(state)),
                   "подъём": _load(run / "launch.json"),
                   "проверенные": memory_file.проверенные(run.resolve().parent)},
        "этап": (state.get("phase") or {}).get("name", ""),
        "снимки": снимки(run.resolve().parent),
        "роли": _роли(),
        "судья": судья(run.resolve().parent),
        "дизайн_картинками": (state.get("design_mode")
                              if isinstance(state.get("design_mode"), dict) else None),
    }


def снимки(root: Path) -> "dict | None":
    """Сверка снимков страниц против текущих исходников.

    Импорт внутри: `shots` через `launch` сам читает этот модуль, и импорт
    сверху замкнул бы их друг на друга. Сверка не снимает и браузер не
    поднимает: отчёт только называет то, что лежит.
    """
    try:
        import shots
        return shots.сверить(root)
    except Exception as e:  # отчёт не падает из-за чужой поломки
        return {"code": 1, "lines": [f"снимки не прочитаны: {e}"], "files": []}


def судья(root: Path) -> "dict | None":
    """Вердикт судьи вида, если он записан. Слово «дизайн проверен» здесь не
    звучит: судья смотрел вид, а не сверял его с досками."""
    if not (root / ".superstack" / "look-verdict.json").is_file():
        return None
    try:
        import look_verdict
        return look_verdict.check(root)
    except Exception as e:  # отчёт не падает из-за чужой поломки
        return {"code": 1, "lines": [f"вердикт судьи не прочитан: {e}"]}


def как_выглядит(сверка: "dict | None", язык: str = языки.RU) -> list:
    """Блок снимков: строки сверки и пути к картинкам, без команд.

    Продукту без страниц блок не нужен. «Нет браузера» печатается: смотреть
    требовалось, и человеку говорят, что это не сделано.
    """
    if not сверка or (сверка.get("code") == 2 and сверка.get("reason") != "no_browser"):
        return []
    return ([языки.t("report_looks_head", язык)]
            + [f"  {x}" for x in сверка.get("lines") or []]
            + [f"  {x}" for x in сверка.get("files") or []])


def _пусто(s: str) -> bool:
    """Строка, в которой нет ни одного знака команды: прочерк, точки, черта."""
    return not s or set(s) <= ПУСТО


def _команды(body: str) -> list:
    """Команды из тела раздела: сначала то, что в обратных кавычках."""
    got = [c.strip() for c in re.findall(r"`([^`\n]+)`", body)]
    if got:
        return [c for c in got if not _пусто(c)]
    out = []
    for ln in body.splitlines():
        s = ln.strip().strip("|").strip()
        if _пусто(s) or s.lower().startswith("команда"):
            continue
        out.append(s.split("|")[0].strip())
    return [c for c in out if not _пусто(c)]


def launch(root: Path, язык: str = языки.RU) -> dict:
    """Чем человек откроет построенное и по какому адресу.

    Раздел команд читается ТЕМ ЖЕ инструментом, который его туда пишет.
    Свой разбор того же файла разошёлся бы с ним молча — и отчёт сказал бы
    «команды запуска не записаны» над файлом, где они лежат.
    """
    try:
        body = memory_file.get_section(root, РАЗДЕЛ_КОМАНД)["body"]
    except OSError as e:
        # Узко и вслух: нечитаемая память — это «не смог посмотреть», а не
        # «команд нет», и последний шаг прогона не имеет права падать из-за
        # чужого файла, до которого не дотянулись.
        return {"command": None, "address": None,
                "missing": языки.t("launch_memory_unreadable", язык,
                                   error=e.strerror or e),
                "next": языки.t("launch_next_name_it", язык)}
    команды = _команды(body)
    выбор = next((c for c in команды if any(h in c.lower() for h in ПУСК)), None)
    if выбор is None and len(команды) == 1:
        выбор = команды[0]
    if выбор is None:
        # Раздела нет, он пуст или в нём один прочерк — это ОДИН случай:
        # открывать нечем. Разделять их значило бы объяснять человеку
        # устройство нашего файла вместо ответа на его вопрос.
        нет = not команды
        return {"command": None, "address": None,
                "missing": языки.t("launch_missing_none" if нет
                                   else "launch_missing_unclear", язык),
                "next": языки.t("launch_next_ask" if нет
                                else "launch_next_ask_which", язык)}
    порт = _ПОРТ.search(выбор)
    if порт:
        адрес = f"http://localhost:{порт.group(1)}"
    elif any(w in выбор.lower() for w in ВЕБ):
        адрес = языки.t("launch_address_self", язык)
    else:
        адрес = None
    return {"command": выбор, "address": адрес, "missing": None, "next": None}


#: Причины, по которым подъём не удался, — ключи фраз для человека.
ПРИЧИНЫ_ПОДЪЁМА = ("no_command", "died", "no_answer", "exit")


def как_открыть(пуск: dict, язык: str = языки.RU) -> list:
    """Последние строки отчёта: вход в продукт, а не его описание.

    Команду человеку отчёт не называет вообще (решение владельца №13 отменяет
    прежнее «единственное место, где человеку дают команду»): выполнить её
    ему нечем, терминала у него нет. Продукт поднимает и открывает
    `launch.py --keep`; отчёт говорит, открыл ли, и по какому адресу.
    """
    out = [языки.t("report_how_head", язык)]
    подъём = пуск.get("подъём") or {}
    if подъём.get("ok") and подъём.get("url"):
        return out + ["  " + языки.t("launch_opened", язык, address=подъём["url"])]
    if подъём and подъём.get("reason") in ПРИЧИНЫ_ПОДЪЁМА:
        return out + ["  " + языки.t("launch_failed_" + подъём["reason"], язык)]
    if not пуск.get("command"):
        # Ни стрелки, ни прочерка: строка «эта строка поднимает построенное»
        # над пустым местом — это подтверждение без содержимого, и человек
        # уходит выполнять то, чего ему не дали.
        строка = пуск.get("missing") or языки.t("report_command_unnamed", язык)
        след = пуск.get("next")
        return out + [f"  {строка} — {след}" if след else f"  {строка}"]
    # Команда записана, но этим прогоном продукт не поднимали. Без записи в
    # журнале она к тому же стоит в памяти со слов — так и сказано.
    z = (пуск.get("проверенные") or {}).get(пуск["command"]) or {}
    строка = языки.t("launch_not_opened" if z.get("ok") else "launch_unverified",
                     язык)
    return out + [f"  {строка} — {языки.t('launch_next_open', язык)}"]


def gather_manifest_rows(run: Path) -> list:
    """Строки требований из манифеста прогона — для тех, кому не нужен весь сбор."""
    return _load(run / "manifest.json").get("requirements") or []


def _слова(r: dict) -> str:
    return r.get("quote") or r.get("basis") or r.get("id") or "?"


def ждёт(reqs: list, debt: dict, я: str = языки.RU) -> list:
    """Что от человека нужно прямо сейчас: заглушки, пустые места, настройки.

    Подпись вида берётся из словаря: склеенный без подписи список не отличает
    «нужен твой ключ» от «я решил за тебя».
    """
    out = [r.get("basis") or r.get("quote") or r.get("id") for r in reqs
           if r.get("status") in ("placeholder", "open")]
    for вид in ЖДЁТ_ВИДЫ:
        out += [языки.t(f"report_debt_ask_{вид}", я, text=x)
                for x in (debt or {}).get(вид) or []]
    return out


def не_вошло(reqs: list, я: str) -> list:
    out = []
    for r in reqs:
        if r.get("status") == "dropped":
            out.append(f"{_слова(r)} — "
                       + языки.t("report_dropped_by", я, said=r.get("said", "")))
        elif r.get("status") in НЕ_ВОШЛО:
            причина = r.get("reason")
            out.append(f"{_слова(r)} — " + (
                языки.t("report_deferred_why", я, reason=причина) if причина
                else языки.t("report_deferred_no_reason", я)))
    return out


def не_проверено(d: dict, я: str) -> list:
    """Серые исходы: причины «не смог проверить», пробелы судьи, долг без взгляда."""
    out = [p.get("text") for p in (d.get("итог") or {}).get("reasons") or []
           if isinstance(p, dict) and p.get("kind") == "unknown" and p.get("text")]
    out += [str(q) for q in (d["приёмка"].get("undisclosed") or [])]
    out += [языки.t("report_other_model", я, task=tid) for tid in d.get("другая_модель") or []]
    out += [языки.t("report_commit_lost", я, name=п["name"], sha=п["commit"][:10])
            for п in d.get("пропали") or []]
    смотрели, долг = d.get("долг_смотрели") or {}, d.get("долг") or {}
    for вид in progress.DEBT_KINDS:
        if not (смотрели.get(вид) or долг.get(вид)):
            out.append(языки.t("report_nobody_checked", я, what=языки.t(
                f"report_debt_none_{вид}", я)))
    return out


def не_починилось(d: dict, я: str) -> list:
    """Что проверка отпустила красным по ходу работы и что потом не зеленело.

    Пишет это проверка на закрытии хода (tools/state_fields.py unfixed);
    закрытые зелёным прогоном записи сюда не идут.
    """
    return [языки.t("report_unfixed_line", я, what=z.get("what") or "?",
                    n=z.get("attempts") or "?")
            for z in d.get("не_починилось") or []
            if isinstance(z, dict) and not z.get("resolved")]


def разделы(d: dict, я: str) -> list:
    """Разделы «чего нет, что сверх, что решено за него» — пары (заголовок, строки).

    Каждый читается с диска; пустой раздел в отчёт не попадает.
    """
    reqs = [r for r in d["требования"] if isinstance(r, dict)]
    живые = [r for r in reqs if r.get("status") not in НЕ_ВОШЛО]
    сверх = [f"{_слова(r)} — " + языки.t("report_extra_in_code" if r.get("status")
                                         == "done" else "report_extra_not_in_code", я)
             for r in живые if r.get("kind") == "addition"]
    не_по_плану = [_слова(r) for r in живые if r.get("kind") == "discovered"]
    решено = [f"{i}. {x}" for i, x in
              enumerate((d["долг"] or {}).get(ВИД_РЕШЕНИЙ) or [], 1)]
    def точки(строки: list) -> list:
        return [f"· {x}" for x in строки]

    return [(языки.t("report_not_included_head", я), точки(не_вошло(reqs, я))),
            (языки.t("report_extras_head", я), точки(сверх)),
            (языки.t("report_deviations_head", я), точки(не_по_плану)),
            (языки.t("report_decisions_head", я), решено),
            (языки.t("report_unchecked_head", я), точки(не_проверено(d, я))),
            (языки.t("report_unfixed_head", я), точки(не_починилось(d, я)))]


def human(d: dict) -> str:
    """Отчёт словами, которые понимает человек без опыта в коде."""
    out = []
    # Язык прогона, а не язык этого файла: надписи собираются по ключам, и
    # ключ, которого нет, роняет отчёт здесь — а не показывает человеку
    # пустой заголовок, который никто не заметит.
    я = d.get("язык") or языки.RU
    total = len(d["проверено"]) + len(d["со_слов"]) + len(d["не_закрыто"])
    out.append(первая_строка(d.get("итог"), я))
    out.append("")
    out.append(языки.t("report_accepted_head", я))
    for слова in d.get("принято") or []:
        out.append(f"  ✓ {слова}")
    if not d.get("принято"):
        out.append("  " + языки.t("report_nothing_accepted", я))
    out.append("")
    out.append(языки.t("report_done_head", я))
    if d["проверено"]:
        for t in d["проверено"]:
            out.append(f"  ✓ {t['name']} — "
                       + языки.t("report_proven_by_machine", я))
    else:
        out.append("  " + языки.t("report_nothing_proven", я))
    if d["со_слов"]:
        out.append("")
        out.append(языки.t("report_claimed_head", я))
        for t in d["со_слов"]:
            out.append(f"  · {t['name']}")

    ask = ждёт(d["требования"], d["долг"], я)
    # Оговорки строителя при «сделано с оговорками» — это тоже то, что ждёт
    # человека: сделано не совсем так, как просили, и он должен это знать.
    ask += [языки.t("report_concern", я, name=t.get("name", ""), text=t["concerns"])
            for t in d["проверено"] + d["со_слов"] + d["не_закрыто"] if t.get("concerns")]
    пуск = d.get("запуск") or {}
    if пуск.get("missing"):
        ask.append(f"{пуск['missing']} — " + языки.t("report_no_way_in", я))
    if ask:
        out.append("")
        out.append(языки.t("report_ask_head", я))
        for a in ask:
            out.append(f"  → {a}")

    for head, строки in разделы(d, я):
        if строки:
            out.append("")
            out.append(head)
            out.extend(f"  {x}" for x in строки)

    checked = d["приёмка"].get("checked") or []
    if checked:
        out.append("")
        out.append(языки.t("report_blind_head", я))
        for c in checked:
            out.append(f"  {c.get('verdict', '?')}: {c.get('where', '')}")

    # Закрытые находки в отчёт не идут: список, где половина строк уже
    # неверна, теряет доверие целиком — проверено на первом же живом отчёте,
    # где из одиннадцати строк открытыми были шесть.
    blocking = [f for f in d["находки"]
                if f.get("blocking") and not f.get("closed")]
    fixed = [f for f in d["находки"] if f.get("closed")]
    if blocking:
        out.append("")
        out.append(языки.t("report_open_head", я))
        for f in blocking:
            out.append(f"  ! {f.get('what', '')}")

    if fixed:
        out.append("")
        out.append(языки.t("report_fixed_head", я))
        for f in fixed:
            out.append(f"  ✓ {f.get('what', '')[:90]}")
            out.append("      " + языки.t("report_fixed_with", я)
                       + f" {f.get('closed', '')[:100]}")

    out.append("")
    out.append(языки.t("report_totals", я, total=total,
                       proven=len(d["проверено"])))
    # Кто на какой модели — из подписей помощников, одной строкой: смену
    # модели роли решает владелец, и решать её надо, видя, кто где работал.
    роли = d.get("роли") or []
    if роли:
        out.append(языки.t("report_roles", я, roles=", ".join(
            f"{r['role']} — {r['model']}" for r in роли)))

    вид = как_выглядит(d.get("снимки"), я)
    if d.get("судья"):
        вид = (вид or [языки.t("report_looks_head", я)]) + [
            f"  {x}" for x in d["судья"].get("lines") or []]
    картинками = d.get("дизайн_картинками")
    if картинками:
        # Режим не делает дизайн проверенным: человек должен знать, что
        # цвета и шрифты держатся на слове, а не на сверке с досками.
        вид = (вид or [языки.t("report_looks_head", я)]) + [
            "  " + языки.t("report_design_pictures", я,
                           brought=картинками.get("brought", ""))]
    if вид:
        out.append("")
        out.extend(вид)

    out.append("")
    out.extend(как_открыть(пуск, я))
    return "\n".join(out)


# Проверка паузы — одна копия на все инструменты, в host.py (W8.S2).
sys.path.insert(0, str(Path(__file__).resolve().parent))
from host import halt_if_paused  # noqa: E402,F401


def main() -> int:
    halt_if_paused()
    argv = sys.argv[1:]
    plain = [a for a in argv if not a.startswith("--")]
    if not plain:
        print("вызов: report.py <каталог .superstack> [--json]", file=sys.stderr)
        return 3
    run = Path(plain[0])
    if not (run / "state.json").is_file():
        print(f"НЕ УДАЛОСЬ: в {run} нет состояния прогона", file=sys.stderr)
        return 2
    d = gather(run)
    if "--json" in argv:
        print(json.dumps(d, ensure_ascii=False, indent=1))
    else:
        print(human(d))
    return 0


if __name__ == "__main__":
    sys.exit(main())
