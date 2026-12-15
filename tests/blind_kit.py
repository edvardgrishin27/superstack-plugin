#!/usr/bin/env python3
"""Папка прогона с манифестом и ответом судьи — для приёмки и ворот G4.

Зачем отдельный модуль. Тот же сценарий нужен трём наборам: пакету судьи,
записи вердикта и воротам G4. Каждый проверяет свой конец одной цепочки
«список слов → ответ судьи → запись → ворота», и склеенный руками словарь
`blind` её больше не воспроизводит: ворота такой словарь не принимают.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import at  # noqa: E402

ENV = {**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1",
       "PYTHONDONTWRITEBYTECODE": "1", "NO_COLOR": "1"}


def _модуль(имя: str, файл: str):
    spec = importlib.util.spec_from_file_location(имя, at("tools", файл))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[имя] = mod
    spec.loader.exec_module(mod)
    return mod


mf = _модуль("ss_kit_manifest", "manifest.py")
ответы = _модуль("ss_kit_blind_answer", "blind_answer.py")

БРИФ = "принимает заявки на ремонт техники и складывает их в Google-таблицу\n"


def манифест(root: Path, строки: list, бриф: str = БРИФ) -> Path:
    """Манифест в `.superstack/` настоящими функциями инструмента.

    `строки` — кортежи (id, вид, текст, статус); текст — цитата для
    `explicit` и `answer`, основание для остальных видов.
    """
    run = root / ".superstack"
    run.mkdir(parents=True, exist_ok=True)
    (run / "brief.md").write_text(бриф, encoding="utf-8")
    d = json.loads(json.dumps(mf.EMPTY))
    d["brief"] = "brief.md"
    d["brief_sha"] = mf.sha(run / "brief.md")
    for rid, вид, текст, статус in строки:
        if вид == mf.EXPLICIT:
            mf.add(d, rid, вид, quote=текст, brief_text=бриф)
        elif вид == mf.ANSWER:
            mf.add(d, rid, вид, quote=текст)
        elif вид in (mf.ADDITION, mf.DISCOVERED):
            mf.add(d, rid, вид, basis=текст, parent="R01")
        else:
            mf.add(d, rid, вид, basis=текст)
        if статус != mf.OPEN:
            mf.set_status(d, rid, статус)
    путь = run / "manifest.json"
    mf.save(путь, d)
    return путь


def инструмент(имя: str, *args: str) -> tuple:
    """(код, разобранный JSON или None, stderr)."""
    p = subprocess.run([sys.executable, str(at("tools", имя)), *args],
                       capture_output=True, text=True, timeout=120, env=ENV)
    try:
        v = json.loads(p.stdout)
    except ValueError:
        v = None
    return p.returncode, v, p.stderr


def список(root: Path) -> dict:
    """Выдать судье список слов человека — тем же путём, что и сборка пакета."""
    return ответы.выдать_список(root, ("explicit", "answer"))


def записать_ответ(root: Path, текст: str) -> Path:
    p = root / ".superstack" / "blind-answer.txt"
    p.write_text(текст, encoding="utf-8")
    return p


def записать_вердикт(root: Path, *флаги: str) -> tuple:
    return инструмент("blind_answer.py", "record", "--json", str(root), *флаги)


def ворота_g4(root: Path) -> tuple:
    return инструмент("gates.py", str(root / ".superstack" / "manifest.json"),
                      "--gate", "G4", "--json")


def g4_из(v: dict) -> dict:
    return [g for g in v["gates"] if g["gate"] == "G4"][0]


def заверить(папка: Path, blind: dict, общий: str = "то самое") -> dict:
    """Провести готовые вердикты через НАСТОЯЩИЙ разбор ответа судьи.

    Старые тесты ворот задают приёмку словарём. Ворота такой словарь больше
    не принимают, поэтому из него пишется ответ судьи по номерам, а запись
    строит инструмент. Словарь, который ответом не выражается (нет id, чужое
    слово, не список), возвращается как есть: его ловит проверка формы.
    """
    checked = blind.get("checked") if isinstance(blind, dict) else None
    if not isinstance(checked, list) or not checked:
        return blind
    if not all(isinstance(c, dict) and c.get("id")
               and c.get("verdict") in ответы.ВЕРДИКТЫ for c in checked):
        return blind
    ids = [c["id"] for c in checked]
    if len(set(ids)) != len(ids):
        return blind
    ключ = {n: c["id"] for n, c in enumerate(checked, 1)}
    текст = общий + "\n\n" + "".join(
        f"№{n} — {c['verdict']}\nдоказательство: {c.get('where') or 'видел сам'}\n"
        for n, c in enumerate(checked, 1))
    файл = папка / "blind-answer.txt"
    файл.write_text(текст, encoding="utf-8")
    запись = ответы.запись(текст, ключ, "", файл.resolve(), None)
    return {**blind, **запись}
