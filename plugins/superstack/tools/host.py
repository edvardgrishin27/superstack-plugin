#!/usr/bin/env python3
"""SUPERSTACK — прослойка среды: где лежат данные, журналы и флаг паузы.

Зачем отдельным модулем. Плагин живет на трех хостах: Claude Code, Codex и
Antigravity.
Пути к каталогу данных и к флагу паузы раньше собирались литералом
`Path.home() / ".claude" / ...` в каждом инструменте, а проверка паузы
стояла копией в 63 файлах. Вторая копия, поправленная иначе, уже однажды
пропускала тормоз. Теперь путь и проверка — здесь, одной копией, и новый
`Path.home()` вне этого файла ловит тест (число может только падать).

Хост определяется так, чтобы на Claude Code поведение не менялось до байта:
  · SUPERSTACK_HOST=claude|codex|antigravity|deepseek — явный выбор.
    Antigravity и DeepSeek Harness определяются только так: своей переменной
    хукам и оболочке агента они не дают (data/hosts/antigravity.json,
    data/hosts/deepseek.json), поэтому пакет для них ставит переменную сам —
    в команде каждого хука и каждой команде навыков (agy_package.py,
    dsh_package.py);
  · CODEX_THREAD_ID или CODEX_SESSION_ID — Codex, их он дает командам модели;
  · CLAUDECODE=1 — это Claude Code, он ставит переменную своим процессам;
  · иначе PLUGIN_ROOT без CLAUDECODE — Codex (data/hosts/codex.json:
    plugin-root-variable, проверено 2026-12-05);
  · иначе Claude Code.

На Codex, как и на DeepSeek Harness, каталог данных — `.superstack/host` в
папке проекта: песочница не пускает дальше проекта, а PLUGIN_DATA есть только
у хуков. Журналы сессий Codex в документации не
описаны (session-journals: «не проверено»), поэтому `журналы()` для Codex
отвечает None, и инструмент обязан сказать «не измерено», а не угадать.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

CLAUDE, CODEX, ANTIGRAVITY, DEEPSEEK = "claude", "codex", "antigravity", "deepseek"
ХОСТЫ = (CLAUDE, CODEX, ANTIGRAVITY, DEEPSEEK)
#: Каталог профиля хоста в домашней папке. DeepSeek Harness хранит свое в
#: $DSH_HOME, по умолчанию ~/.dsh (data/hosts/deepseek.json).
ПРОФИЛИ = {CLAUDE: ".claude", CODEX: ".codex", ANTIGRAVITY: ".gemini", DEEPSEEK: ".dsh"}


def хост(окружение: "dict | None" = None) -> str:
    env = os.environ if окружение is None else окружение
    явный = env.get("SUPERSTACK_HOST", "").strip().lower()
    if явный in ХОСТЫ:
        return явный
    # Командам модели Codex дает CODEX_THREAD_ID и CODEX_SESSION_ID, а не
    # PLUGIN_ROOT (живой прогон 16.12.2026, codex-cli 0.174). Проверка идет
    # раньше CLAUDECODE: Codex, запущенный из Claude Code, наследует его
    # переменную, и плагин считал себя в Claude Code.
    if env.get("CODEX_THREAD_ID") or env.get("CODEX_SESSION_ID"):
        return CODEX
    if env.get("CLAUDECODE") == "1":
        return CLAUDE
    if env.get("PLUGIN_ROOT"):
        return CODEX
    return CLAUDE


def профиль() -> Path:
    """Каталог профиля хоста: ~/.claude, ~/.codex или ~/.gemini."""
    return Path.home() / ПРОФИЛИ[хост()]


#: Папка из события хука (поле cwd). Хук на Codex и DeepSeek Harness узнает
#: проект по ней, а не по своей рабочей папке: хост зовет хук не обязательно
#: из папки проекта, а данные этих хостов живут в самом проекте.
HOOK_CWD = "SUPERSTACK_HOOK_CWD"


def по_событию(событие) -> None:
    """Запомнить папку из события хука (строка JSON или словарь)."""
    import json
    if isinstance(событие, str):
        try:
            событие = json.loads(событие or "{}")
        except ValueError:
            return
    папка = (событие or {}).get("cwd") if isinstance(событие, dict) else None
    if папка and Path(str(папка)).is_dir():
        os.environ[HOOK_CWD] = str(папка)


def _вверх_до_прогона(откуда: Path) -> "Path | None":
    for папка in (откуда, *откуда.parents):
        if (папка / ".superstack").is_dir():
            return папка
    return None


def вывод_в_utf8() -> None:
    """Вывод инструментов в UTF-8 на любой системе.

    Проверено на настоящей Windows 30.12.2026 (Python 3.12 и 3.14): вывод идет
    в кодировке системы, и первая русская буква роняла инструмент, а сторож
    «готово» молчал вместо ответа. Прослойку зовут все инструменты, поэтому
    место одно; `tests/test_utf8_everywhere.py` следит, что ее не обошли."""
    for поток in (sys.stdout, sys.stderr):
        кодировка = (getattr(поток, "encoding", "") or "").lower().replace("-", "")
        if кодировка != "utf8" and hasattr(поток, "reconfigure"):
            поток.reconfigure(encoding="utf-8", errors="replace")


вывод_в_utf8()


def вход_хука() -> str:
    """Событие хука со входа. Хост шлет UTF-8 всегда, а Python до 3.15 на
    Windows читал бы его в кодировке системы: русское «да» ложилось в журнал
    чужими буквами и не находилось никогда."""
    буфер = getattr(sys.stdin, "buffer", None)
    if буфер is None:
        return sys.stdin.read()
    return буфер.read().decode("utf-8-sig", errors="replace")


def _виндоус() -> bool:
    return os.name == "nt"


def запускаемое(команда) -> list:
    """Команда проекта в том виде, в каком ее запустит система.

    На Windows npm, npx, yarn и pnpm — это файлы `.cmd`, а запуск без оболочки
    ищет только `.exe`: проверка падала с кодом 127, хотя npm на месте. Полный
    путь подставляется только здесь, при запуске: в записях остается то, что
    объявил проект, иначе сверка со списком команд расходится."""
    команда = list(команда)
    if not команда or not _виндоус():
        return команда
    import shutil
    return [shutil.which(команда[0]) or команда[0], *команда[1:]]


def _корень_проекта() -> Path:
    """Папка проекта: первая папка с .superstack вверх от папки события хука,
    иначе CLAUDE_PROJECT_DIR (его ставит мост хуков), иначе первая папка с
    .superstack вверх от текущей, иначе текущая."""
    из_события = os.environ.get(HOOK_CWD)
    if из_события:
        return _вверх_до_прогона(Path(из_события)) or Path(из_события)
    явный = os.environ.get("CLAUDE_PROJECT_DIR")
    if явный:
        return Path(явный)
    здесь = Path.cwd()
    for папка in (здесь, *здесь.parents):
        if (папка / ".superstack").is_dir():
            return папка
    return здесь


#: Метка своей папки данных: отпечаток машины и пути проекта. Папка данных
#: на Codex и DeepSeek Harness лежит в проекте, и чужой репозиторий может
#: принести ее с собой: с журналом, где «человек» уже сказал «да», реестром
#: и паузой (проверка безопасности 16.12.2026). Чужая машина или чужой путь
#: дают другую метку, а подобрать отпечаток этой машины репозиторий не может.
МЕТКА = ".mine"


def _машина() -> str:
    """Отпечаток машины: номер установки Codex, иначе адрес сетевой карты."""
    try:
        return (Path.home() / ".codex" / "installation_id").read_text("utf-8").strip()
    except OSError:
        import uuid
        return str(uuid.getnode())


def _метка(путь: Path) -> str:
    """Отпечаток машины и проекта. Проект — папка над `.superstack/host` по
    имени, а не то, куда ведет ссылка: подложенная ссылка на папку данных
    другого проекта дала бы метку того проекта."""
    import hashlib
    # resolve() здесь нужен: хук и модель видят одну папку под разными
    # именами (/tmp и /private/tmp), и без него своя метка не сходилась бы.
    # Ссылку на месте .superstack и host ловит _своя() до этой строки.
    проект = str(Path(os.path.abspath(путь)).parent.parent.resolve())
    return hashlib.sha256(f"{_машина()}\0{проект}".encode("utf-8")).hexdigest()


def _своя(путь: Path) -> bool:
    # Ссылка вместо папки (или вместо .superstack) — чужая, куда бы ни вела.
    if путь.is_symlink() or путь.parent.is_symlink():
        return False
    try:
        return (путь / МЕТКА).read_text("utf-8").strip() == _метка(путь)
    except OSError:
        return False


def _в_карантин(путь: Path) -> Path:
    """Чужую папку данных не читать: отложить рядом и начать с чистой.
    Не вышло переложить — завести свою под именем по метке."""
    from datetime import datetime, timezone
    штамп = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if путь.parent.is_symlink():
        # Откладывается сама ссылка .superstack: переименование внутри нее
        # сдвинуло бы данные проекта, на который она ведет.
        try:
            путь.parent.rename(путь.parent.with_name(f".superstack.untrusted-{штамп}"))
            print(f"SUPERSTACK: {путь.parent} — ссылка, отложена как "
                  f".superstack.untrusted-{штамп}", file=sys.stderr)
            return путь
        except OSError:
            # Не вышло отложить — ни шагу через ссылку: своя папка рядом.
            return путь.parent.parent / (".superstack-host-" + _метка(путь)[:12])
    try:
        путь.rename(путь.with_name(f"host.untrusted-{штамп}"))
        print(f"SUPERSTACK: папка {путь} не с этой машины или не из этого "
              f"проекта, отложена как host.untrusted-{штамп}", file=sys.stderr)
        return путь
    except OSError:
        return путь.with_name("host-" + _метка(путь)[:12])


def данные(создать: bool = False, папка: "Path | None" = None) -> Path:
    """Каталог данных SUPERSTACK на этом хосте. `создать` — завести его в
    проекте, где прогона еще нет (так делает заведение проекта). `папка` —
    проект, который назвали: команду могли позвать из папки выше него."""
    if хост() in (DEEPSEEK, CODEX):
        # data/hosts/deepseek.json, sandbox: в режиме «запись в рабочей
        # области» песочница DeepSeek Harness не дает писать вне папки
        # проекта, и ~/.dsh/superstack не создается ни инструментами, ни
        # хуками. Данные живут в самом проекте.
        # Codex так же (живой прогон 16.12.2026): песочница workspace-write
        # не пускала в ~/.claude и ~/.codex, а PLUGIN_DATA есть только у
        # хуков, не у команд модели. Хуки и инструменты писали бы в разные
        # места, и журнал слов человека расходился бы с тем, что читает
        # проверка. Одно место на обоих — папка проекта.
        if папка is not None:
            папка = Path(папка).resolve()
        корень = (_вверх_до_прогона(папка) or папка) if папка else _корень_проекта()
        прогон = корень / ".superstack"
        путь = прогон / "host"
        if (путь.is_dir() or путь.is_symlink() or прогон.is_symlink()) and not _своя(путь):
            путь = _в_карантин(путь)
        # Папка рождается здесь и только с меткой: заведи ее кто-то другой
        # (реестр, журнал) без метки, следующий вызов счел бы ее чужой.
        # Слова человека, реестр и пауза не едут в снимки и чужой git:
        # папка сама себя исключает. Только там, где прогон уже есть или
        # проект заводят: папка в случайной рабочей папке (домашней) перехватила
        # бы поиск проекта вверх для всех проектов под ней.
        if (создать or прогон.is_dir()) and not путь.is_dir():
            try:
                путь.mkdir(parents=True)
                (путь / ".gitignore").write_text("*\n", "utf-8")
                (путь / МЕТКА).write_text(_метка(путь) + "\n", "utf-8")
            except OSError:
                pass
        return путь
    return профиль() / "superstack"


#: Где записано, над каким проектом идет чат. Чат часто открыт в папке ВЫШЕ
#: проекта, и вверх от нее проекта нет: слова человека терялись. Искать вниз
#: любой заведенный проект нельзя — «да» из чужого разговора сошло бы за
#: согласие. Поэтому связь по номеру чата, и ставит ее инструмент в тот
#: момент, когда спрашивает человека об этом проекте.
ЧАТЫ = "chats"
#: На Codex данные живут в проекте, и связь ищут под папкой чата. Недалеко:
#: хук зовут на каждое сообщение.
ГЛУБИНА, ПРЕДЕЛ_ПАПОК = 3, 1000
НЕ_ПРОЕКТЫ = {"node_modules", "venv", "dist", "build", "target", "vendor", "__pycache__"}


def _имя_чата(номер) -> str:
    """Номер чата, годный именем файла, или пустая строка."""
    import re
    номер = str(номер or "")
    return номер if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}", номер) else ""


def номер_чата() -> str:
    """Номер чата у команды модели: тот же, что приходит хуку в session_id.
    Codex дает CODEX_SESSION_ID и CODEX_THREAD_ID, Claude Code —
    CLAUDE_CODE_SESSION_ID (code.claude.com/docs/en/env-vars, 30.12.2026)."""
    for имя in ("CODEX_SESSION_ID", "CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID"):
        if чат := _имя_чата(os.environ.get(имя)):
            return чат
    return ""


def _данные_в_проекте() -> bool:
    return not os.environ.get("SUPERSTACK_STATE_DIR") and хост() in (CODEX, DEEPSEEK)


def связать_чат(папка: Path) -> None:
    """Запомнить: этот чат работает над этим проектом. Сбой записи молчит:
    без связи остается прежний поиск вверх."""
    чат = номер_чата()
    if not чат:
        return
    try:
        корень = _вверх_до_прогона(Path(папка).resolve())
        if корень is None:
            return
        дом = Path(os.environ.get("SUPERSTACK_STATE_DIR") or данные(папка=корень))
        if _данные_в_проекте() and not дом.is_dir():
            return      # папку данных с меткой заводит только данные()
        (дом / ЧАТЫ).mkdir(parents=True, exist_ok=True)
        (дом / ЧАТЫ / чат).write_text(str(корень) + "\n", encoding="utf-8")
    except OSError:
        return


def _папки_под(откуда: Path) -> list:
    """Папки под этой, вширь, с пределом. Домашнюю и все выше нее не обходим:
    там чужие проекты, а на macOS еще и запросы доступа к личным папкам."""
    import enable
    if enable.too_broad(откуда):
        return []
    все, слой = [], [откуда]
    for _ in range(ГЛУБИНА):
        дальше = []
        for папка in слой:
            try:
                with os.scandir(папка) as записи:
                    дальше += sorted(Path(z.path) for z in записи
                                     if z.is_dir(follow_symlinks=False)
                                     and not z.name.startswith(".")
                                     and z.name not in НЕ_ПРОЕКТЫ)
            except OSError:
                continue
            if len(все) + len(дальше) >= ПРЕДЕЛ_ПАПОК:
                return (все + дальше)[:ПРЕДЕЛ_ПАПОК]
        все, слой = все + дальше, дальше
    return все


def папка_чата(номер, откуда: Path) -> "Path | None":
    """Проект ниже папки чата, с которым этот чат связан, или None."""
    чат = _имя_чата(номер)
    if not чат:
        return None
    откуда = Path(откуда).resolve()
    if not _данные_в_проекте():
        дом = Path(os.environ.get("SUPERSTACK_STATE_DIR") or данные())
        try:
            p = Path((дом / ЧАТЫ / чат).read_text("utf-8").strip())
        except (OSError, ValueError):
            return None
        return p if откуда in p.parents and (p / ".superstack").is_dir() else None
    свежие = []
    for p in _папки_под(откуда):
        дом = p / ".superstack" / "host"
        try:
            когда = (дом / ЧАТЫ / чат).stat().st_mtime
        except OSError:
            continue
        if _своя(дом):
            свежие.append((когда, str(p)))
    return Path(max(свежие)[1]) if свежие else None


def флаг_паузы() -> Path:
    return данные() / "PAUSE"


def на_паузе() -> bool:
    return флаг_паузы().exists()


def журналы(слаг: str) -> "Path | None":
    """Каталог журналов сессий проекта. None — хост их не описывает.

    У Antigravity путь к журналу разговора есть (transcriptPath), но формат
    записей и расход токенов не описаны: читать его как журнал расхода нельзя.
    """
    if хост() in (CODEX, ANTIGRAVITY, DEEPSEEK):
        return None
    return профиль() / "projects" / слаг


def возможности() -> dict:
    """Файл возможностей хоста (data/hosts/<хост>.json), если он есть."""
    f = Path(__file__).resolve().parent.parent / "data" / "hosts" / f"{хост()}.json"
    try:
        import json
        return json.loads(f.read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def сторож_хода() -> bool:
    """Может ли хук конца хода держать ход на этом хосте.

    Claude Code — да, это его исходная схема. На другом хосте только то, что
    файл возможностей отметил «проверено»: без этого «готово» держит лишь
    инструмент сдачи, и об этом говорится, а не молчится.
    """
    if хост() == CLAUDE:
        return True
    return any(c.get("id") == "stop-guard" and c.get("status") == "проверено"
               for c in возможности().get("capabilities", []))


def halt_if_paused(флаг: "Path | None" = None) -> None:
    """Тормоз соблюдается, а не только попадает в отчёт.

    Каждый инструмент зовёт это ПЕРВЫМ действием и выходит с кодом 10, пока
    лежит флаг. SUPERSTACK_IGNORE_PAUSE=1 — только для тестов и замера.
    `флаг` передает только apply.py: его каталог состояния подменяют тесты
    отката, и тормоз обязан смотреть туда же, куда пишет откат.
    """
    if os.environ.get("SUPERSTACK_IGNORE_PAUSE") == "1":
        return
    flag = флаг or флаг_паузы()
    if not flag.exists():
        return
    try:
        since = flag.read_text(encoding="utf-8").strip()
    except Exception:
        since = ""
    print("ОСТАНОВЛЕНО: система на паузе" + (f" с {since}" if since else "")
          + f"\n  флаг: {flag}\n"
          "  снять: скажи «включи» или позови /stop — сама пауза не пройдёт",
          file=sys.stderr)
    raise SystemExit(10)


if __name__ == "__main__":
    print(f"хост: {хост()}\nданные: {данные()}\nпауза: {флаг_паузы()}"
          f" ({'стоит' if на_паузе() else 'нет'})")
