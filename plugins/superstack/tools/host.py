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
  · CLAUDECODE=1 — это Claude Code, он ставит переменную своим процессам;
  · иначе PLUGIN_ROOT без CLAUDECODE — Codex (data/hosts/codex.json:
    plugin-root-variable, проверено 2026-12-05);
  · иначе Claude Code.

На Codex каталог данных — PLUGIN_DATA (тот же файл: «каталог для записи»),
а без него ~/.codex/superstack. Журналы сессий Codex в документации не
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
    if env.get("CLAUDECODE") == "1":
        return CLAUDE
    if env.get("PLUGIN_ROOT"):
        return CODEX
    return CLAUDE


def профиль() -> Path:
    """Каталог профиля хоста: ~/.claude, ~/.codex или ~/.gemini."""
    return Path.home() / ПРОФИЛИ[хост()]


def _корень_проекта() -> Path:
    """Папка проекта: CLAUDE_PROJECT_DIR (его ставит мост хуков), иначе первая
    папка с .superstack вверх от текущей, иначе текущая."""
    явный = os.environ.get("CLAUDE_PROJECT_DIR")
    if явный:
        return Path(явный)
    здесь = Path.cwd()
    for папка in (здесь, *здесь.parents):
        if (папка / ".superstack").is_dir():
            return папка
    return здесь


def данные() -> Path:
    """Каталог данных SUPERSTACK на этом хосте."""
    if хост() == DEEPSEEK:
        # data/hosts/deepseek.json, sandbox: в режиме «запись в рабочей
        # области» песочница DeepSeek Harness не дает писать вне папки
        # проекта, и ~/.dsh/superstack не создается ни инструментами, ни
        # хуками. Данные живут в самом проекте.
        прогон = _корень_проекта() / ".superstack"
        путь = прогон / "host"
        # Слова человека, реестр и пауза не едут в снимки и чужой git:
        # папка сама себя исключает. Только если прогон в проекте уже есть.
        if прогон.is_dir() and not (путь / ".gitignore").exists():
            try:
                путь.mkdir(exist_ok=True)
                (путь / ".gitignore").write_text("*\n", "utf-8")
            except OSError:
                pass
        return путь
    if хост() == CODEX:
        свой = os.environ.get("PLUGIN_DATA")
        if свой:
            return Path(свой)
    return профиль() / "superstack"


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
