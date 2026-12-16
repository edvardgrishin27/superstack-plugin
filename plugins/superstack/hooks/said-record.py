#!/usr/bin/env python3
"""SUPERSTACK — пишет слова человека в журнал его реплик (`tools/said.py`).

События: UserPromptSubmit (сообщение в чате) и PostToolUse инструмента
вопросов (ответ, выбранный человеком). Хук всегда выходит нулём и ничего не
печатает: журнал не имеет права мешать человеку писать.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def позвали_здесь(корень: Path) -> bool:
    """Пишем только там, где SUPERSTACK позвали: отметка в реестре `projects`
    (`tools/enable.py`, тот же поиск с вложенностью и симлинками). Хуки
    объявлены глобально: без гейта журнал собирал бы слова человека из
    любого его проекта на машине."""
    import enable
    return enable.enabled_for(корень) is not None


def папка_прогона(событие: dict) -> "Path | None":
    """Папка прогона: от `cwd` (после `cd` — уже вложенной) вверх до первой
    `.superstack`, иначе от корня сеанса. Журнал ключуется этой папкой, а не
    `cwd`: иначе слова, сказанные из подпапки, не нашлись бы при сверке."""
    for начало in (событие.get("cwd"), os.environ.get("CLAUDE_PROJECT_DIR"), os.getcwd()):
        if not начало:
            continue
        p = Path(начало).resolve()
        for q in (p, *p.parents):
            if (q / ".superstack").is_dir():
                return q if позвали_здесь(q) else None
    return None


def main() -> int:
    if os.environ.get("SUPERSTACK_DISABLE") == "1":
        return 0
    try:
        событие = json.loads(sys.stdin.read() or "{}") if not sys.stdin.isatty() else {}
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
        import host
        host.по_событию(событие)
        корень = папка_прогона(событие if isinstance(событие, dict) else {})
        if корень is None:
            return 0
        import said
        said.record({**событие, "cwd": str(корень)})
    except Exception:  # noqa: BLE001 — журнал не роняет разговор
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
