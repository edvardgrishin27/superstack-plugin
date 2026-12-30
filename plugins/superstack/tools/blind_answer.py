#!/usr/bin/env python3
"""SUPERSTACK — ответ слепого судьи переводится в запись манифеста кодом.

Зачем отдельный инструмент. Раньше судья отвечал прозой, а поле `blind` в
манифесте заполняла та же модель, что строила, — ручной правкой файла, мимо
замка. Ворота G4 сравнивали манифест с этой записью и не могли отличить
вердикт судьи от того, что автор хотел в нём прочитать. Модель, которой
судья сказал «нет», могла вписать «реализовано», и ворота зеленели.

Теперь цепочка такая:

  1. СПИСОК. Сборка пакета берёт из манифеста дословные слова человека —
     цитаты брифа и ответы на вопросы — и нумерует их с 1. Судья видит номер
     и слова, без идентификаторов и статусов. Номер → идентификатор лежит в
     `.superstack/blind-key.json` вместе с отпечатком брифа; судья его не
     получает.
  2. ОТВЕТ. Судья отвечает по номерам: `№2 — нет`, ниже `доказательство: …`.
     Ответ целиком сохраняется файлом `.superstack/blind-answer.txt`.
  3. ЗАПИСЬ. `record` разбирает файл, переводит номера по ключу и сам пишет
     `blind` под замком манифеста — с отпечатком файла ответа.

Большая работа приходит ЧАСТЯМИ, у каждой свой судья и свой файл ответа
(`blind-answer-1.txt`, `-2`, …). Сводит их код по правилам без догадок: из
разных вердиктов берётся худший, номер, который все судьи назвали «не в этой
части», — это «нет», а без ответа хотя бы на одну часть вердикта нет вовсе.
В ответе стоит метка части из пакета: ответ на прошлую сборку или
скопированный с соседней части не засчитывается.

Что код не сопоставил, то не угадывается: номер не из ключа, номер дважды,
слово вердикта не из трёх, номер без ответа, «нет в списке» — всё это
попадает в `unparsed` поимённо, и ворота G4 гаснут.

Чего код НЕ гарантирует, сказано прямо: что файл ответа написал судья.
Поддельный файл ответа он не отличит. Он гарантирует только, что запись в
манифесте пришла из этого файла, а не из правки руками.

  python3 blind_answer.py record [--json] <папка> [--answer файл] [--manifest файл]

  код 0 — записано и разобрано целиком, 2 — приёмка не вынесла вердикт
  (неразобранное названо) или записывать не с чем, 3 — вызов
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atomic_store  # noqa: E402
import manifest as mf  # noqa: E402

КЛЮЧ = ".superstack/blind-key.json"
ОТВЕТ = ".superstack/blind-answer.txt"
ОТВЕТ_ЧАСТИ = ".superstack/blind-answer-{n}.txt"
МАНИФЕСТ = ".superstack/manifest.json"

#: Слова вердикта по части просьбы — те же три, что читают ворота G4.
ВЕРДИКТЫ = ("реализовано", "частично", "нет")
#: Слово судьи одной части: её изменения этого номера не касаются. В приёмке
#: целиком оно не принимается — там спрятаться не за что.
НЕ_ЗДЕСЬ = "не в этой части"
#: Вердикт первой строки — по всей работе целиком.
ОБЩИЕ = ("то самое", "не то", "частично")

#: Откуда слова — судье это нужно: ответов на вопросы в брифе нет.
_ИСТОЧНИК = {mf.EXPLICIT: "просьба", mf.ANSWER: "ответ на вопрос"}

_СТРОКА_НОМЕРА = re.compile(r"^\s*[-*•]?\s*\**\s*№\s*(\d+)\s*\**\s*[—–-]+\s*(.*?)\s*$")
_ЧАСТЬ = re.compile(r"^\s*[-*•]?\s*[*`]*\s*часть\s*:?\s*(\d+)\s+из\s+(\d+)\s*[,;—–-]*\s*"
                    r"метка\s*:?\s*[*`«\"]*([0-9a-f]{8})[*`»\"]*\s*\.?\s*$", re.I)
_НОМЕР = re.compile(r"^\s*[-*•]?\s*\**\s*№")
_ДОКАЗАТЕЛЬСТВО = re.compile(r"^\s*[-*•]?\s*доказательство\s*:\s*(.*?)\s*$", re.I)
_НЕТ_В_СПИСКЕ = re.compile(r"^\s*[-*•]?\s*нет в списке\s*:\s*(.*?)\s*$", re.I)
_ЗАГОЛОВОК = re.compile(r"^\s*(?:#{1,6}\s+(.+?)|\*\*(.+?)\*\*:?)\s*$")
_ПУНКТ = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")

#: Блоки ответа, которые код находит по заголовку.
_БЛОКИ = (("не смог", "undisclosed"), ("сверх просьбы", "extras"))
#: Пустой блок пишут словом — это не пункт, а его отсутствие.
_ПУСТО = {"нет", "—", "-", "ничего", "пусто", "нет такого"}


def _чисто(s: str) -> str:
    """Слово без оформления: звёздочек, кавычек, точки на конце."""
    return s.strip().strip("*`«»\"'").strip().rstrip(".!").strip().lower()


def список(data: dict, виды: tuple) -> list:
    """Строки манифеста со словами человека, по порядку, номера с 1."""
    строки = [r for r in data.get("requirements") or []
              if r.get("kind") in виды and (r.get("quote") or "").strip()]
    return [{"n": n, "id": r["id"], "quote": r["quote"],
             "source": _ИСТОЧНИК.get(r["kind"], "просьба")}
            for n, r in enumerate(строки, 1)]


def выдать_список(root: Path, виды: tuple) -> dict:
    """Список для судьи (без идентификаторов) и ключ рядом, судье не данный.

    Вопрос интервью рядом с ответом не ставится: узлы интервью со строками
    `G##` манифеста не связаны, и найти вопрос значило бы угадать его.
    """
    путь = root / МАНИФЕСТ
    if not путь.is_file():
        return {"words": [], "words_note": "требования не записаны — судья "
                                           "делит просьбу на части сам"}
    try:
        data = mf.load(путь)
    except atomic_store.ФайлПовреждён as e:
        return {"words": [], "words_note": f"требования не прочитаны: {e}"}
    строки = список(data, виды)
    atomic_store.записать_json(root / КЛЮЧ, {
        "schema": "superstack.blind-key.v1",
        "brief_sha": data.get("brief_sha"),
        "key": {str(s["n"]): s["id"] for s in строки},
        "quotes": {str(s["n"]): s["quote"] for s in строки}}, indent=1)
    return {"words": [{"n": s["n"], "quote": s["quote"], "source": s["source"]}
                      for s in строки], "words_note": ""}


def записать_части(root: Path, части: list) -> None:
    """Сколько частей и какие у них метки — рядом с ключом номеров."""
    путь = root / КЛЮЧ
    if not путь.is_file():
        return      # требования не записаны: ключа нет, записывать вердикт не с чем
    atomic_store.записать_json(путь, {**json.loads(путь.read_text("utf-8")),
                                      "parts": части}, indent=1)


def _блок(заголовок: str) -> str:
    низ = заголовок.lower()
    return next((поле for слово, поле in _БЛОКИ if слово in низ), "other")


def _общий(строки: list, unparsed: list) -> tuple:
    """(вердикт первой строки или None, номер строки, с которой идёт разбор)."""
    i = next((n for n, s in enumerate(строки) if s.strip()), len(строки))
    первая = строки[i] if i < len(строки) else ""
    слово = _чисто(первая)
    if слово in ОБЩИЕ:
        return слово, i + 1
    unparsed.append(f"первая строка не вердикт из «{' · '.join(ОБЩИЕ)}»: "
                    f"«{первая.strip()[:80]}»")
    return None, i + 1


def _нет_в_списке(цитата: str, бриф: str) -> str:
    if бриф and mf.quote_is_in_brief(цитата, бриф)[0]:
        return (f"часть просьбы «{цитата}» есть в брифе, а строки в списке "
                "требований у неё нет")
    return f"судья назвал часть просьбы вне списка: «{цитата}»"


def _не_та_часть(строки: list, часть: dict) -> str:
    """Почему ответ не относится к этой части — или пустая строка."""
    названы = [(int(m.group(1)), int(m.group(2)), m.group(3).lower())
               for s in строки if (m := _ЧАСТЬ.match(s))]
    if названы == [(часть["n"], часть["of"], часть["mark"])]:
        return ""
    return ("ответ не подтверждает, что он про эту часть: нужна ровно одна строка "
            f"«часть: {часть['n']} из {часть['of']}, метка {часть['mark']}» из пакета")


def разобрать(текст: str, ключ: dict, бриф: str = "",
              часть: "dict | None" = None) -> dict:
    """Ответ судьи → вердикты по идентификаторам. Один разборщик на всех.

    `ключ` — {номер: идентификатор}. Сопоставление идёт по НОМЕРУ из строки
    ответа, а не по месту строки: судья вправе переставить части.
    """
    строки = текст.splitlines()
    unparsed: list = []
    слова = ВЕРДИКТЫ + ((НЕ_ЗДЕСЬ,) if часть else ())
    общий, начало = _общий(строки, unparsed)
    if часть and (почему := _не_та_часть(строки, часть)):
        unparsed.append(почему)
    оценки: list = []
    блоки = {"undisclosed": [], "extras": [], "other": []}
    блок, последняя, встречены = None, None, set()
    for s in строки[начало:]:
        if (m := _ЗАГОЛОВОК.match(s)) and not _НОМЕР.match(s):
            блок, последняя = _блок(m.group(1) or m.group(2)), None
            continue
        if блок is not None:
            пункт = _ПУНКТ.sub("", s).strip()
            if пункт and _чисто(пункт) not in _ПУСТО:
                блоки[блок].append(пункт)
            continue
        if (m := _ДОКАЗАТЕЛЬСТВО.match(s)) and последняя is not None:
            последняя["where"] = m.group(1)
            последняя = None
            continue
        if m := _НЕТ_В_СПИСКЕ.match(s):
            unparsed.append(_нет_в_списке(m.group(1), бриф))
            continue
        m = _СТРОКА_НОМЕРА.match(s)
        if m is None:
            if _НОМЕР.match(s):
                unparsed.append(f"строка не разобрана: «{s.strip()[:80]}»")
            continue
        номер, слово = int(m.group(1)), _чисто(m.group(2))
        последняя = None
        rid = ключ.get(номер)
        if rid is None:
            unparsed.append(f"№{номер}: такого номера в списке не было")
            continue
        if номер in встречены:
            unparsed.append(f"№{номер} оценён дважды — какой вердикт брать, "
                            "неизвестно")
            continue
        встречены.add(номер)
        if слово not in слова:
            unparsed.append(f"№{номер}: вердикт «{m.group(2)[:40]}» не из "
                            + " / ".join(слова))
            continue
        последняя = {"id": rid, "verdict": слово, "where": ""}
        оценки.append(последняя)
    for номер in sorted(set(ключ) - встречены):
        unparsed.append(f"№{номер}: судья не ответил")
    return {"overall": общий, "checked": оценки,
            "undisclosed": блоки["undisclosed"], "extras": блоки["extras"],
            "unparsed": unparsed}


def свести(разборы: list, ключ: dict) -> dict:
    """Ответы по частям → один вердикт. Правила осторожные и без догадок.

    Худший из вердиктов, а не лучший: судья, увидевший недоделку, видел её, а
    довольный сосед мог её не застать. Никто не нашёл — «нет»: иначе требование,
    которого не сделали вовсе, проходило бы между частями молча.
    """
    checked = []
    for _, rid in sorted(ключ.items()):
        голоса = [(n, c) for n, р in enumerate(разборы, 1) for c in р["checked"]
                  if c["id"] == rid and c["verdict"] != НЕ_ЗДЕСЬ]
        if not голоса:
            checked.append({"id": rid, "verdict": "нет",
                            "where": "ни в одной части этого не нашли"})
            continue
        худший = max((c["verdict"] for _, c in голоса), key=ВЕРДИКТЫ.index)
        checked.append({"id": rid, "verdict": худший, "where": "; ".join(
            f"часть {n}: {c['where']}" for n, c in голоса if c["verdict"] == худший)})
    общие = [р["overall"] for р in разборы]
    общий = (None if None in общие else "не то" if "не то" in общие
             else "то самое" if set(общие) == {"то самое"} else "частично")
    return {"overall": общий, "checked": checked,
            **{поле: [f"часть {n}: {x}" for n, р in enumerate(разборы, 1) for x in р[поле]]
               for поле in ("undisclosed", "extras", "unparsed")}}


def ключ_из(сырой: dict) -> dict:
    """{«1»: «R01»} из файла → {1: «R01»}. Нечисловой номер — не номер."""
    return {int(n): rid for n, rid in (сырой or {}).items() if str(n).isdigit()}


def запись(текст: str, ключ: dict, бриф: str, файл_ответа: Path,
           манифест: "Path | None") -> dict:
    """Поле `blind` целиком — из ответа судьи и ключа, ничего сверх них."""
    разбор = разобрать(текст, ключ, бриф)
    где = (os.path.relpath(файл_ответа.resolve(), манифест.resolve().parent)
           if манифест is not None else str(файл_ответа))
    return {**разбор, "answer_file": где, "answer_sha": mf.sha(файл_ответа),
            "key": {str(n): rid for n, rid in sorted(ключ.items())}}


def запись_частей(части: list, ключ: dict, бриф: str, root: Path,
                  манифест: Path) -> dict:
    """Поле `blind` из ответов на все части; отпечаток — у каждого файла."""
    разборы, следы = [], []
    for ч in части:
        файл = root / ОТВЕТ_ЧАСТИ.format(n=ч["n"])
        разборы.append(разобрать(файл.read_text("utf-8", errors="replace"), ключ, бриф, ч))
        следы.append({**ч, "answer_sha": mf.sha(файл), "answer_file": os.path.relpath(
            файл.resolve(), манифест.resolve().parent)})
    return {**свести(разборы, ключ), "parts": следы,
            "key": {str(n): rid for n, rid in sorted(ключ.items())}}


def _нет_ответов(части: list, root: Path) -> list:
    return [ч["n"] for ч in части
            if not (root / ОТВЕТ_ЧАСТИ.format(n=ч["n"])).is_file()]


def _бриф(data: dict, манифест: Path) -> str:
    p = mf.brief_path(data, манифест)
    return p.read_text("utf-8", errors="replace") if p and p.is_file() else ""


def record(root: Path, манифест: Path, ответ: Path) -> tuple:
    """(код, итог). Пишет `blind` под замком манифеста — как его команды."""
    try:
        сырой = json.loads((root / КЛЮЧ).read_text("utf-8"))
    except (OSError, ValueError):
        сырой = {}
    части = сырой.get("parts") or []
    if нет := _нет_ответов(части, root):
        return 2, {"next": f"работу судят по частям, их {len(части)}, а ответов нет "
                           f"на части: {', '.join(map(str, нет))} — отдай каждую своему "
                           "агенту blind-acceptance и сохрани ответ целиком в "
                           + ОТВЕТ_ЧАСТИ.format(n="N")}
    if not части and not ответ.is_file():
        return 2, {"next": f"ответа судьи нет: {ответ} — сохрани его файлом "
                           "целиком, как он пришёл"}
    if not сырой:
        return 2, {"next": "списка для судьи не собрано — сначала "
                           "blind_accept.py collect"}
    with atomic_store.Lock(манифест):
        data = mf.load(манифест)
        if сырой.get("brief_sha") != data.get("brief_sha"):
            return 2, {"next": "список для судьи собран под другой бриф — "
                               "номера могут значить другое; собери пакет заново"}
        ключ, бриф = ключ_из(сырой.get("key")), _бриф(data, манифест)
        blind = (запись_частей(части, ключ, бриф, root, манифест) if части
                 else запись(ответ.read_text("utf-8", errors="replace"), ключ, бриф,
                             ответ, манифест))
        data["blind"] = blind
        mf.save(манифест, data)
    if blind["unparsed"]:
        return 2, {**blind, "next": "приёмка не вынесла вердикт: "
                                    + "; ".join(blind["unparsed"][:4])}
    return 0, {**blind, "next": "вердикт записан; дальше ворота G4"}


def human(код: int, v: dict) -> str:
    строки = ["ВЕРДИКТ ЗАПИСАН" if код == 0 else "ВЕРДИКТА НЕТ"]
    for c in v.get("checked") or []:
        строки.append(f"  {c['id']}: {c['verdict']} — {c['where']}")
    for u in v.get("unparsed") or []:
        строки.append(f"  ! не разобрано: {u}")
    for q in v.get("undisclosed") or []:
        строки.append(f"  ? не проверено: {q}")
    строки.append(f"  дальше: {v['next']}")
    return "\n".join(строки)


# Проверка паузы — одна копия на все инструменты, в host.py (W8.S2).
sys.path.insert(0, str(Path(__file__).resolve().parent))
from host import halt_if_paused  # noqa: E402,F401


def _флаг(argv: list, имя: str) -> "str | None":
    return argv[argv.index(имя) + 1] if имя in argv[:-1] else None


def main() -> int:
    halt_if_paused()
    argv = sys.argv[1:]
    тихо = "--json" in argv
    plain, skip = [], False
    for a in argv:
        if skip:
            skip = False
        elif a in ("--answer", "--manifest"):
            skip = True
        elif a != "--json":
            plain.append(a)
    if len(plain) != 2 or plain[0] != "record" or not Path(plain[1]).is_dir():
        print("вызов: blind_answer.py record [--json] <папка> [--answer файл] "
              "[--manifest файл]", file=sys.stderr)
        return 3
    root = Path(plain[1])
    манифест = Path(_флаг(argv, "--manifest") or root / МАНИФЕСТ)
    if not манифест.is_file():
        print(f"НЕ УДАЛОСЬ: нет файла требований — {манифест}", file=sys.stderr)
        return 3
    код, v = record(root, манифест, Path(_флаг(argv, "--answer") or root / ОТВЕТ))
    if not тихо:
        print(human(код, v), file=sys.stderr)
    print(json.dumps(v, ensure_ascii=False, indent=1))
    return код


if __name__ == "__main__":
    sys.exit(atomic_store.запустить(main))
