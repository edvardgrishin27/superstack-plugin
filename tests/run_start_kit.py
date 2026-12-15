#!/usr/bin/env python3
"""Настоящий временный git для сценария «начало прогона → коммиты → пакет».

Зачем отдельный модуль. Тот же сценарий нужен трём наборам сразу — снимкам,
слепой приёмке и покрытию правок, — и каждый проверяет свой конец одной
цепочки. Склеенный из строк diff этот сценарий не воспроизводит: дефект жил
именно в том, ОТ ЧЕГО собиралась разница, а это видно только в настоящем
хранилище с настоящими коммитами.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import at  # noqa: E402

ENV = {**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1"}

#: Дерево без единого файла. Его знает любой git, даже в пустом хранилище.
ПУСТОЕ_ДЕРЕВО = "4b825dc642cb6e" "b9a060e54bf8d6" "9288fbee4904"


def git(root: Path, *a: str) -> str:
    p = subprocess.run(["git", *a], cwd=str(root), capture_output=True,
                       text=True, timeout=60)
    if p.returncode != 0:
        raise AssertionError(f"git {' '.join(a)}: {p.stderr.strip()}")
    return p.stdout.strip()


def новое_хранилище(root: Path) -> None:
    """git init с локальным именем: настройки машины тест не трогает."""
    git(root, "init", "-q")
    git(root, "config", "user.email", "тест@local")
    git(root, "config", "user.name", "тест")
    git(root, "config", "commit.gpgsign", "false")


def записать(root: Path, путь: str, текст: str) -> None:
    p = root / путь
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(текст, encoding="utf-8")


def коммит(root: Path, путь: str, текст: str, подпись: str) -> str:
    """Коммит одного файла — так возвращает таск фаза работы."""
    записать(root, путь, текст)
    git(root, "add", "--", путь)
    git(root, "commit", "-qm", подпись)
    return git(root, "rev-parse", "HEAD")


def инструмент(имя: str, *args: str) -> tuple:
    """(код, разобранный JSON или None, stderr)."""
    p = subprocess.run([sys.executable, str(at("tools", имя)), *args],
                       capture_output=True, text=True, timeout=120, env=ENV)
    try:
        v = json.loads(p.stdout)
    except ValueError:
        v = None
    return p.returncode, v, p.stderr


def начать(root: Path, *флаги: str) -> tuple:
    return инструмент("checkpoint.py", str(root), "start", *флаги, "--json")


def папка_продукта(tmp: str) -> Path:
    """Папка продукта ВНУТРИ временного каталога: рядом с ней лежит просьба,
    и сам файл просьбы в изменения работы не попадает."""
    root = Path(tmp) / "продукт"
    root.mkdir()
    return root


def собрать(root: Path, просьба: str = "сделай страницу входа") -> tuple:
    файл = root.parent / "просьба.txt"
    файл.write_text(просьба, encoding="utf-8")
    return инструмент("blind_accept.py", "collect", "--json", str(root),
                      str(файл))


def точка(root: Path) -> "dict | None":
    p = root / ".superstack" / "state.json"
    if not p.is_file():
        return None
    return json.loads(p.read_text("utf-8")).get("run_start")
