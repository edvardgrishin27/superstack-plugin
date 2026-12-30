#!/usr/bin/env python3
"""SUPERSTACK — сдача прогона: одно место, где решается слово «готово».

Зачем это код. До сдачи отчёт собирался при любом состоянии проверок, а
раздел «готово» строился из отметок частей работы. Запрет говорить «готово»,
не пройдя приёмку, стоял только словами в инструкции — и проходился
утверждением.

Здесь за один вызов:

  1. проверка проекта (`verify.py`) — ровно один раз; её итог берётся из
     записи, которую она сама оставляет (`.superstack/verify-last.json`);
  2. ворота G1-G4 над требованиями и состоянием (`gates.run`) — сдача их
     зовёт, а не копирует;
  3. планка проекта (`bar.py`) — с результатом пункта 1 вместо встроенных
     ворот проверки: набор тестов второй раз не идёт;
  4. у каждой живой строки требований конечный статус. Слова человека
     (`explicit`, `answer`): `done` с вердиктом судьи «реализовано», либо
     `placeholder`, либо `deferred`. Строки без слов человека (`implied`,
     `addition`, `discovered`): `done` без вердикта — судья их не видел, —
     либо `placeholder`, либо `deferred`. `open`, `in-spec`, `in-ticket` —
     причина отказа;
  5. ни одной части работы, не доказанной проверкой.

Все причины отказа — одним списком, у каждой код и фраза простым языком.
Итог пишется в `.superstack/result.json`: по нему отчёт выбирает первую
строку, уведомление — текст, а вывод этапа — конец прогона. Итог действует,
пока состояние прогона не новее его.

Обходного флага нет. Красное не сдаётся. Принять красное можно только словами
человека, найденными в журнале его реплик (`said.py`, решение владельца №14):
тогда вердикт «принято», код 1, отчёт начинается его словами, а «готово» не
звучит. Выдуманная цитата — отказ, итог не меняется.

  python3 close_run.py <папка проекта> [--json] [--accept-quote "<его слова>"]

  код 0 — готово, 1 — сделано не всё, 2 — измерить не смог, 3 — ошибка вызова
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import atomic_store  # noqa: E402
import bar  # noqa: E402
import derive_phase  # noqa: E402
import gate_record  # noqa: E402
import gates  # noqa: E402
import lang as языки  # noqa: E402
import manifest as mf  # noqa: E402
import progress  # noqa: E402
import report  # noqa: E402
import state_fields  # noqa: E402

#: Проверка проекта. Отдельным именем — чтобы тест мог посчитать её вызовы.
VERIFY = HERE / "verify.py"

#: Единственный флаг. Флага «сдать красное» нет и не будет без журнала слов.
ФЛАГИ = ("--json", "--accept-quote")

READY, NOT_ALL, UNKNOWN, ACCEPTED = "ready", "not_all", "unknown", "accepted"
КОДЫ = {READY: 0, NOT_ALL: 1, UNKNOWN: 2, ACCEPTED: 1}

#: Статусы строки, у которых путь от просьбы до конца не пройден.
НЕ_КОНЕЦ = (mf.OPEN, mf.IN_SPEC, mf.IN_TICKET)
#: Части работы, которые проверка ещё не подтвердила.
НЕ_ДОКАЗАНО = (progress.CLAIMED, progress.RUNNING, progress.WAITING)


def _сейчас() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _причина(код: str, вид: str, я: str, ключ: str = "", **поля) -> dict:
    текст = языки.t(ключ or f"close_why_{код}", я, **поля)
    return {"code": код, "kind": вид, "text": текст,
            **{k: v for k, v in поля.items() if k in ("gate", "id", "status")}}


def проверить_проект(root: Path) -> dict:
    """Один прогон проверки. Код — из её собственной записи, если она свежая."""
    начало = _сейчас()
    try:
        p = subprocess.run([sys.executable, str(VERIFY), "--json", str(root)],
                           cwd=str(root), capture_output=True, encoding="utf-8", errors="replace",
                           timeout=bar.TIMEOUT,
                           env={**os.environ, "NO_COLOR": "1"})
        код = p.returncode
    except (OSError, subprocess.TimeoutExpired):
        код = None
    try:
        запись = json.loads((root / ".superstack" / gate_record.ИМЯ)
                            .read_text("utf-8"))
    except (OSError, ValueError):
        запись = None
    if (isinstance(запись, dict) and type(запись.get("exit_code")) is int
            and str(запись.get("updated") or "") >= начало):
        код = запись["exit_code"]
    статус = {0: "pass", 1: "fail"}.get(код, "unknown")
    return {"status": статус, "code": код}


def _ворота_проверки(g: dict, проверено: dict) -> dict:
    """Встроенные ворота проверки — результатом уже сделанного прогона."""
    return {"gate": g.get("name") or "без имени", "why": g.get("why", ""),
            "status": проверено["status"],
            "detail": f"результат проверки этой сдачи (код {проверено['code']})"}


def планка(root: Path, проверено: dict) -> dict:
    """Планка проекта без второго прогона проверки."""
    spec, путь, отказ = bar.load_bar(root)
    if spec is None:
        return {"status": "unknown", "detail": отказ, "gates": [],
                "missing": путь is None}
    if not spec.get("gates"):
        return bar.run(root, spec)
    итог = []
    for g in spec["gates"]:
        if g.get("builtin") == "verify":
            итог.append(_ворота_проверки(g, проверено))
            continue
        итог.append(bar.run_gate(root, g))
    return bar.verdict(итог)


def причины_ворот(ворота: dict, я: str) -> list:
    out = []
    for g in ворота["gates"]:
        if g["status"] == gates.PASS:
            continue
        что = языки.t(f"close_gate_{g['gate']}", я)
        if g["status"] == gates.FAIL:
            out.append(_причина("gate_red", NOT_ALL, я, what=что, gate=g["gate"]))
        else:
            out.append(_причина("gate_unmeasured", UNKNOWN, я, what=что,
                                gate=g["gate"]))
    for b in ворота["manifest_broken"]:
        out.append(_причина("requirements_broken", NOT_ALL, я, detail=b))
    for u in ворота["manifest_unmeasured"]:
        out.append(_причина("requirements_unmeasured", UNKNOWN, я, detail=u))
    return out


def причины_строк(data: dict, я: str) -> list:
    """Конечный статус у каждой живой строки — не только у готовых."""
    blind = data.get("blind") if isinstance(data.get("blind"), dict) else {}
    вердикты = {c.get("id"): c.get("verdict") for c in (blind.get("checked") or [])
                if isinstance(c, dict)}
    out = []
    for r in data["requirements"]:
        if r["status"] == mf.DROPPED:
            continue
        слова = r.get("quote") or r.get("basis") or r["id"]
        if r["status"] in НЕ_КОНЕЦ:
            out.append(_причина("row_open", NOT_ALL, я, words=слова,
                                id=r["id"], status=r["status"]))
            continue
        if r["status"] != mf.DONE:
            continue
        # Судья видел только слова человека; требовать его вердикт по
        # остальному значит снова звать автора вписать его самому.
        if r.get("kind") not in gates.СУДИМЫЕ:
            continue
        if вердикты.get(r["id"]) != gates.BUILT:
            out.append(_причина("row_not_accepted", NOT_ALL, я, words=слова,
                                id=r["id"]))
    return out


def причины_частей(state: dict, я: str) -> list:
    return [_причина("task_unproven", NOT_ALL, я, name=t.get("name") or t.get("id"),
                     id=t.get("id"), status=t.get("status"))
            for w in (state.get("waves") or {}).values() for t in w
            if t.get("status") in НЕ_ДОКАЗАНО]


def _прочитать(путь: Path, чтение) -> tuple:
    try:
        return чтение(путь), ""
    except atomic_store.ФайлПовреждён as e:
        return None, str(e)


def сдать(root: Path, принять: "str | None" = None) -> dict:
    """Сдача целиком: проверки, причины, файл итога. Возвращает итог."""
    run = root / ".superstack"
    state, беда = _прочитать(run / "state.json", progress.load)
    я = языки.from_state(state or {})
    причины = []
    if беда:
        причины.append(_причина("broken_file", UNKNOWN, я, error=беда))
    проверено = проверить_проект(root)
    if проверено["status"] == "pass" and not беда and (run / "state.json").is_file():
        # Зелёная проверка сдачи закрывает «не починилось по ходу работы» —
        # до записи итога, чтобы итог был не старше состояния.
        state_fields.закрыть_непочиненное(run / "state.json")
    if проверено["status"] == "fail":
        причины.append(_причина("verify_red", NOT_ALL, я, code=проверено["code"]))
    elif проверено["status"] != "pass":
        причины.append(_причина("verify_unmeasured", UNKNOWN, я,
                                code=проверено["code"]))

    путь = run / "manifest.json"
    ворота = None
    if not путь.is_file():
        причины.append(_причина("no_manifest", UNKNOWN, я))
    else:
        data, беда = _прочитать(путь, mf.load)
        if беда:
            причины.append(_причина("broken_file", UNKNOWN, я, error=беда))
        else:
            ворота = gates.run(data, путь, state, None)
            причины += причины_ворот(ворота, я)
            причины += причины_строк(data, я)

    итог_планки = планка(root, проверено)
    if итог_планки["status"] != "pass":
        имена = ", ".join(g["gate"] for g in итог_планки.get("gates", [])
                          if g["status"] != "pass")
        if итог_планки.get("missing"):
            причины.append(_причина("bar_missing", UNKNOWN, я))
        elif итог_планки["status"] == "fail":
            причины.append(_причина("bar_red", NOT_ALL, я, names=имена))
        else:
            причины.append(_причина("bar_unmeasured", UNKNOWN, я,
                                    names=имена or итог_планки.get("detail", "")))
    причины += причины_частей(state or {}, я)

    виды = {p["kind"] for p in причины}
    вердикт = NOT_ALL if NOT_ALL in виды else UNKNOWN if UNKNOWN in виды else READY
    if принять and вердикт != READY:
        вердикт = ACCEPTED
    итог = {"schema": "superstack.result.v1", "verdict": вердикт,
            "exit_code": КОДЫ[вердикт],
            "run_start": (state or {}).get("run_start"), "reasons": причины,
            "checks": {"verify": проверено,
                       "gates": {g["gate"]: g["status"]
                                 for g in (ворота or {}).get("gates", [])},
                       "bar": {"status": итог_планки["status"],
                               "detail": итог_планки.get("detail", "")}},
            "human_words": принять if вердикт == ACCEPTED else None}
    второе = ("close_notice_ready" if вердикт == READY else "close_notice_more")
    итог["notice"] = [report.первая_строка(итог, я),
                      языки.t(второе, я, n=len(причины))]
    итог["at"] = _сейчас()
    atomic_store.записать_json(run / derive_phase.ИТОГ, итог, indent=1)
    return итог


def human(итог: dict) -> str:
    строки = [итог["notice"][0]]
    строки += [f"  · {p['text']}" for p in итог["reasons"]]
    return "\n".join(строки)


# Проверка паузы — одна копия на все инструменты, в host.py (W8.S2).
sys.path.insert(0, str(Path(__file__).resolve().parent))
from host import halt_if_paused  # noqa: E402,F401


def main() -> int:
    halt_if_paused()
    argv = sys.argv[1:]
    чужие = [a for a in argv if a.startswith("--") and a not in ФЛАГИ]
    принять = None
    if "--accept-quote" in argv:
        i = argv.index("--accept-quote")
        принять = argv[i + 1] if i + 1 < len(argv) else ""
        argv = argv[:i] + argv[i + 2:]
    plain = [a for a in argv if not a.startswith("--")]
    if чужие or len(plain) != 1 or принять == "":
        print("вызов: close_run.py <папка проекта> [--json] [--accept-quote \"<слова>\"]",
              file=sys.stderr)
        return 3
    root = Path(plain[0]).expanduser().resolve()
    if not root.is_dir():
        print(f"НЕ УДАЛОСЬ: нет каталога {root}", file=sys.stderr)
        return 3
    if not (root / ".superstack").is_dir():
        print(f"НЕ УДАЛОСЬ: в {root} нет папки прогона — сдавать нечего",
              file=sys.stderr)
        return 2
    if принять is not None:
        import said
        if not said.has(root, принять):
            # Итог не трогается: выдуманная цитата не меняет ни слова.
            print(f"НЕ ПРИНЯТО: {said.НЕТ}", file=sys.stderr)
            return 1
    итог = сдать(root, принять)
    if "--json" not in argv:
        print(human(итог), file=sys.stderr)
    print(json.dumps(итог, ensure_ascii=False, indent=1))
    return итог["exit_code"]


if __name__ == "__main__":
    sys.exit(atomic_store.запустить(main))
