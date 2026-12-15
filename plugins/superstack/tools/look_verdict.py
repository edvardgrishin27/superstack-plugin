#!/usr/bin/env python3
"""SUPERSTACK — вердикт независимого судьи вида, разобранный кодом.

Зачем. Свой вид смотрел ведущий, то есть та же модель, что вела сборку:
критерия провала не было, следа тоже. Шаблонный интерфейс проходил до показа,
а человек без вкуса нажимал «устраивает». Теперь вид оценивает отдельный
агент `view-judge` по закрытому списку признаков шаблона, его ответ разбирает
этот инструмент, а ворота не пускают дальше без вердикта нужной формы.

  look_verdict.py pack <корень>
      собрать `.superstack/look-pack/`: копии снимков, brief.txt (слова
      человека о виде), direction.txt, signs.txt. Больше ничего;
  look_verdict.py parse <ответ.txt> --shots <папка> --out <вердикт.json>
      разобрать ответ: по строке на каждый признак, место обязательно при
      «есть»; проза, пропуск, чужой id, лишняя строка — код 1;
  look_verdict.py check <корень>
      ворота: 0 — вердикт есть, форма верна, снимки те же, находок нет или
      они приняты человеком; 1 — вердикта нет, форма неверна, снимки
      устарели или есть нерешённые находки; 2 — снимков нет;
  look_verdict.py accept <корень> "<цитата человека>"
      принять находки как есть — только словами человека из журнала его
      реплик. Журнала реплик пока нет — код 2.

  код 3 — ошибка вызова.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atomic_store  # noqa: E402
import design_pull  # noqa: E402

OK, RED, NOTHING, CALL = 0, 1, 2, 3
ПРИЗНАКИ = Path(__file__).resolve().parent.parent / "data" / "template-signs.json"
СНИМКИ = Path(".superstack") / "shots"
ПАКЕТ = Path(".superstack") / "look-pack"
ВЕРДИКТ = Path(".superstack") / "look-verdict.json"
КРУГИ = Path(".superstack") / "look-rounds.json"
ПРИНЯТО = Path(".superstack") / "look-accepted.json"
#: На каком круге ход уходит человеку: дальше «чини» не помогает.
КРУГ_ЧЕЛОВЕКУ = 3

_СТРОКА = re.compile(r"^ПРИЗНАК\s+(\S+)\s*\|\s*СНИМОК\s+([0-9a-f]{12})\s*\|\s*МЕСТО\s*(.*?)\s*"
                     r"\|\s*ОТВЕТ\s+(есть|нет)\s*$")


def признаки() -> list:
    return json.loads(ПРИЗНАКИ.read_text("utf-8"))["signs"]


def отпечаток(f: Path) -> str:
    return hashlib.sha256(f.read_bytes()).hexdigest()[:12]


def снимки(папка: Path) -> dict:
    """Имя снимка → первые 12 знаков отпечатка."""
    return {f.name: отпечаток(f) for f in sorted(Path(папка).glob("*.png"))}


def _загрузить(f: Path, пусто):
    try:
        return json.loads(f.read_text("utf-8"))
    except (OSError, ValueError):
        return пусто


def pack(root: Path) -> int:
    есть = снимки(root / СНИМКИ)
    if not есть:
        print("судить нечего: снимков страниц нет", file=sys.stderr)
        return NOTHING
    пакет = root / ПАКЕТ
    if пакет.is_dir():
        shutil.rmtree(пакет)
    пакет.mkdir(parents=True)
    for имя in есть:
        shutil.copy(root / СНИМКИ / имя, пакет / имя)
    намерение = design_pull.намерение(root / ".superstack" / "design") or {}
    слова = " ".join(x for x in (намерение.get("reference"), намерение.get("words")) if x)
    (пакет / "brief.txt").write_text((слова or "ориентир не записан") + "\n", "utf-8")
    (пакет / "direction.txt").write_text((намерение.get("direction") or "не выбрано") + "\n",
                                         "utf-8")
    строки = [f"{п['id']} | {п['question']}" for п in признаки()]
    строки += ["", "Снимки:"] + [f"{имя} | {sha}" for имя, sha in есть.items()]
    (пакет / "signs.txt").write_text("\n".join(строки) + "\n", "utf-8")
    print(f"пакет судьи: {пакет}")
    return OK


def разобрать(текст: str, есть: dict) -> tuple:
    """(строки, ошибки). Ошибки — что не так с формой ответа."""
    ids = [п["id"] for п in признаки()]
    отпечатки = set(есть.values())
    строки, ошибки = {}, []
    for n, сырая in enumerate(текст.splitlines(), 1):
        if not сырая.strip():
            continue
        m = _СТРОКА.match(сырая.strip())
        if not m:
            ошибки.append(f"строка {n} не по форме: «{сырая.strip()[:60]}»")
            continue
        pid, sha, место, ответ = m.groups()
        if pid not in ids:
            ошибки.append(f"строка {n}: чужой признак «{pid}»")
        elif pid in строки:
            ошибки.append(f"строка {n}: признак «{pid}» второй раз")
        elif sha not in отпечатки:
            ошибки.append(f"строка {n}: снимка с отпечатком {sha} нет")
        elif ответ == "есть" and not место:
            ошибки.append(f"строка {n}: «есть» без места — исправлять нечего")
        else:
            строки[pid] = {"sign": pid, "shot": sha, "place": место, "answer": ответ}
    ошибки += [f"нет ответа на признак «{pid}»" for pid in ids if pid not in строки]
    return [строки[pid] for pid in ids if pid in строки], ошибки


def parse(ответ: Path, папка: Path, выход: Path) -> int:
    есть = снимки(папка)
    if not есть:
        print("судить нечего: снимков нет", file=sys.stderr)
        return NOTHING
    строки, ошибки = разобрать(ответ.read_text("utf-8"), есть)
    if ошибки:
        for о in ошибки:
            print(f"ответ не принят: {о}", file=sys.stderr)
        return RED
    когда = datetime.now(timezone.utc).isoformat(timespec="seconds")
    atomic_store.записать_json(выход, {"at": когда, "shots": есть, "rows": строки})
    круги = выход.parent / КРУГИ.name
    журнал = _загрузить(круги, [])
    журнал.append({"at": когда, "findings": sum(1 for r in строки if r["answer"] == "есть")})
    atomic_store.записать_json(круги, журнал)
    print(f"вердикт записан: признаков {len(строки)}")
    return OK


def находки(вердикт: dict) -> list:
    return [r for r in вердикт.get("rows") or [] if r.get("answer") == "есть"]


def _исправить(pid: str) -> str:
    return next((п["fix"] for п in признаки() if п["id"] == pid), "")


def check(root: Path) -> dict:
    есть = снимки(root / СНИМКИ)
    if not есть:
        return {"code": NOTHING, "lines": ["судить нечего: снимков страниц нет"]}
    вердикт = _загрузить(root / ВЕРДИКТ, None)
    if not isinstance(вердикт, dict):
        return {"code": RED, "lines": ["вид ещё не оценил независимый судья"]}
    _, ошибки = разобрать("\n".join(
        f"ПРИЗНАК {r['sign']} | СНИМОК {r['shot']} | МЕСТО {r['place']} | ОТВЕТ {r['answer']}"
        for r in вердикт.get("rows") or []), есть)
    if ошибки:
        return {"code": RED, "lines": ["вердикт не той формы: " + ошибки[0]]}
    if вердикт.get("shots") != есть:
        return {"code": RED, "lines": ["снимки поменялись после вердикта: судить заново"]}
    плохо = находки(вердикт)
    if not плохо:
        return {"code": OK, "lines": ["вид посмотрел независимый судья: признаков шаблона нет"]}
    строки = [f"{r['sign']}: {r['place']} — {_исправить(r['sign'])}" for r in плохо]
    принято = _загрузить(root / ПРИНЯТО, {})
    if принято.get("verdict_at") == вердикт.get("at"):
        return {"code": OK, "findings": плохо, "lines": [
            "вид посмотрел независимый судья; человек принял находки как есть"] + строки}
    круг = len(_загрузить(root / КРУГИ, []))
    if круг >= КРУГ_ЧЕЛОВЕКУ:
        return {"code": RED, "findings": плохо, "to_human": True, "lines": [
            f"нашёл мест: {len(плохо)}, довести или принять как есть?"] + строки}
    return {"code": RED, "findings": плохо, "lines": [
        f"круг {круг}: находок {len(плохо)}, отдай строителю в починку"] + строки}


def accept(root: Path, цитата: str) -> int:
    """Принять находки — только словами человека из журнала его реплик."""
    try:
        import said
    except ImportError:
        print("принять без слов человека пока нечем: журнала его реплик нет",
              file=sys.stderr)
        return NOTHING
    if not цитата.strip() or not said.has(root, цитата):
        print("такой фразы человека в журнале нет: принять нельзя", file=sys.stderr)
        return RED
    вердикт = _загрузить(root / ВЕРДИКТ, {})
    atomic_store.записать_json(root / ПРИНЯТО, {
        "verdict_at": вердикт.get("at"), "quote": цитата,
        "accepted": [r["sign"] for r in находки(вердикт)]})
    return OK


def main(argv: list) -> int:
    if len(argv) == 2 and argv[0] == "pack":
        return pack(Path(argv[1]))
    if len(argv) == 6 and argv[0] == "parse" and argv[2] == "--shots" and argv[4] == "--out":
        return parse(Path(argv[1]), Path(argv[3]), Path(argv[5]))
    if len(argv) in (2, 3) and argv[0] == "check":
        итог = check(Path(argv[1]))
        print(json.dumps(итог, ensure_ascii=False) if "--json" in argv
              else "\n".join(итог["lines"]))
        return итог["code"]
    if len(argv) == 3 and argv[0] == "accept":
        return accept(Path(argv[1]), argv[2])
    print("вызов: look_verdict.py pack|parse|check|accept …", file=sys.stderr)
    return CALL


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
