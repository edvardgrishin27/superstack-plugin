#!/usr/bin/env python3
"""SUPERSTACK — после сжатия и при продолжении сеанса: с какого места продолжать.

Проверено по документации хоста (раздел о событиях, SessionStart): значения
`matcher` — startup, resume, clear, compact, fork; на вход хук получает JSON с
`source` и `cwd`; строка `hookSpecificOutput.additionalContext` попадает в
контекст модели напоминанием в начале разговора.

На `resume` задачи «в работе» без живого строителя возвращаются в очередь. На
`compact` хук только подкладывает срез и ничего не пишет: сжатие идёт посреди
волны, строители ещё работают, и перевод их задач в очередь испортил бы то,
что видят панель, сторож и возврат волны.

Хук всегда выходит нулём: любая ошибка — пустой вывод, а не сломанный старт.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def позвали_здесь(корень: Path) -> bool:
    """Срез — только там, где SUPERSTACK позвали: отметка в реестре `projects`
    (`tools/enable.py`). Хук объявлен глобально, и без гейта он сбрасывал бы
    «в работе» и подкладывал срез в чужом проекте с похожей папкой."""
    import enable
    return enable.enabled_for(корень) is not None


def main() -> int:
    if os.environ.get("SUPERSTACK_DISABLE") == "1":
        return 0
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
        import host
        вход = json.loads(host.вход_хука() or "{}") if not sys.stdin.isatty() else {}
        повод = вход.get("source")
        if повод not in ("compact", "resume"):
            return 0
        корень = Path(вход.get("cwd") or os.getcwd()).resolve()
        if not (корень / ".superstack" / "state.json").is_file():
            return 0
        if not позвали_здесь(корень):
            return 0
        import resume
        итог = resume.brief(корень, reset=(повод == "resume"))
        if итог.get("text"):
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "SessionStart",
                "additionalContext": "SUPERSTACK: " + итог["text"]}}, ensure_ascii=False))
    except Exception:  # noqa: BLE001 — хук не роняет старт сеанса
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
