"""Согласие на план настоящими инструментами: проект отмечен (`enable.py`),
хук пишет реплику человека,
`said.py` отмечает показ плана и записывает «да». Журнал — во временной
папке состояния, в дом человека тест не пишет."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from paths import PKG

СЛОВА = "да, план годится"


def среда(env: dict) -> dict:
    """Та же среда с папкой состояния во временном месте, если её нет."""
    if not env.get("SUPERSTACK_STATE_DIR"):
        env = {**env, "SUPERSTACK_STATE_DIR": tempfile.mkdtemp(prefix="said-state-")}
    return env


def согласиться(корень: Path, env: dict, слова: str = СЛОВА) -> None:
    def пуск(путь, *a, вход=None):
        r = subprocess.run([sys.executable, str(путь), *map(str, a)], input=вход,
                           capture_output=True, text=True, env=env, timeout=60)
        assert r.returncode == 0, r.stderr
    # Хук пишет только там, где систему позвали: отметка — настоящим enable.py.
    пуск(PKG / "tools" / "enable.py", корень)
    пуск(PKG / "tools" / "said.py", "plan-shown", корень)
    пуск(PKG / "hooks" / "said-record.py", вход=json.dumps(
        {"hook_event_name": "UserPromptSubmit", "prompt": слова, "cwd": str(корень)},
        ensure_ascii=False))
    пуск(PKG / "tools" / "said.py", "plan-ok", корень, слова)
