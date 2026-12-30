#!/usr/bin/env python3
"""SUPERSTACK — четыре гейта над манифестом. Проходятся кодом, не словами.

Зачем это код, а не пункт в инструкции.

Гейт, описанный прозой — «зайди в фазу, заведи субагента, убедись, что нет
незакрытых строк», — проходится утверждением: модель говорит «проверил», и
ничто этого не опровергает. Ровно
эта дыра описана в нашем же плане про `/goal`: оценщик не вызывает инструменты
и удовлетворяется тем, что агент СКАЗАЛ.

Здесь каждый гейт — функция с кодом возврата, и каждый умеет три ответа, а не
два. «Не смог проверить» отделено от «прошло» намеренно: гейт, у которого
незапущенная проверка неотличима от чистой, работает ровно наоборот своему
назначению — он выдаёт неведение за порядок.

  G1  после брифинга   нерешённого без записанной причины не осталось
  G2  после спеки      ноль `open` — И независимая сверка покрытия ЗАПИСАНА
  G3  после плана      прямая и обратная трассируемость требование ↔ таск
  G4  на приёмке       слепая приёмка прошла, и манифест с ней НЕ РАСХОДИТСЯ

Про G2 отдельно. Половина гейта, которая работает, — вторая: спеку писал ты,
поэтому ты не видишь того, чего не написал. Требование, потерянное при
написании, помечается `in-spec` тем же прочтением, которое его потеряло.
Поэтому `coverage: null` — это ПРОВАЛ, а не пустой успех.

Про G4 отдельно. Расхождение слепой приёмки с манифестом — не провал прогона,
а его работа. Провал — оставить манифест утверждающим то, что независимая
проверка отрицает. Поэтому гейт красный, пока они не сойдутся: сойтись можно
и понизив строку до `placeholder`, но не умолчав.

Умолчать можно и НЕ ОЦЕНИВ. Строка, объявленная готовой, а приёмкой не
тронутая, раньше выпадала из сверки целиком — вердикта нет, сравнивать не с
чем, идём дальше. Это ровно та дыра, против которой заведена слепая приёмка,
поэтому теперь вердикт обязателен по каждой готовой строке, а результат,
который читается не весь, гасит гейт в «не проверено».

  python3 gates.py <манифест.json> [--gate G1|G2|G3|G4] [--tasks состояние.json]

  код 0 — прошли, 1 — красное, 2 — не проверено, 3 — ошибка вызова
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("_gates_manifest", HERE / "manifest.py")
mf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mf)
_spec_b = importlib.util.spec_from_file_location("_gates_blind_answer",
                                                 HERE / "blind_answer.py")
ответы = importlib.util.module_from_spec(_spec_b)
_spec_b.loader.exec_module(ответы)

PASS, FAIL, UNKNOWN = "pass", "fail", "unknown"

#: Вердикты слепой приёмки. Читаются от независимого проверяющего, который
#: видел бриф и репозиторий и НЕ видел ни спеки, ни манифеста.
BUILT, PARTIAL, ABSENT = "реализовано", "частично", "нет"

#: Набор целиком. Вердикт вне него — не «нейтральный», а НЕРАЗОБРАННЫЙ: он не
#: совпадал ни с одной веткой сверки и потому проходил молча, как будто
#: проверяющий не нашёл ничего. Набор назван отдельно, чтобы «допустимо» было
#: одним местом, а не тремя сравнениями, разъезжающимися при первой правке.
VERDICTS = (BUILT, PARTIAL, ABSENT)

#: Виды строк, у которых есть слова человека. Только их судья видит в списке
#: и только по ним молчание приёмки считается расхождением. Подразумеваемое,
#: добавка и находка сборки — слова автора: судить их вслепую не по чему.
СУДИМЫЕ = (mf.EXPLICIT, mf.ANSWER)

#: Начало отказа, когда запись приёмки не выводится из ответа судьи.
НЕ_ИЗ_ОТВЕТА = "запись приёмки не прошла через разбор ответа судьи"


def _live(data: dict) -> list:
    return [r for r in data["requirements"] if r["status"] != mf.DROPPED]


def gate_g1(data: dict, tasks: dict = None, base: Path = None) -> dict:
    """Ни одного требования, нерешённого МОЛЧА.

    Самый дешёвый из четырёх и единственный, который ловит недоспрошенное:
    строка, оставшаяся без причины после брифинга, — это вопрос, который никто
    не задал, и он всплывёт при сборке решением наугад.
    """
    if not data["requirements"]:
        return {"status": UNKNOWN, "detail": "требований нет — бриф не разобран"}
    # `open` САМ ПО СЕБЕ не провал, и это не послабление, а условие
    # выполнимости. Гейт стоит после брифинга, а раскладывает требования по
    # разделам спека — следующая фаза. Требуя ноль `open`, гейт нельзя было бы
    # пройти в том месте, где он стоит: пришлось бы писать спеку до гейта,
    # который её разрешает. Найдено сквозным прогоном — юнит-тесты его не
    # видели, потому что в них статусы расставлены руками.
    #
    # Провал — это `open` БЕЗ записанной причины: молчаливо нерешённое.
    # Причина отличает «спросили и подтвердили» от «не дошли руки», а без
    # неё эти два состояния выглядят одинаково.
    mute = [r["id"] for r in data["requirements"]
            if r["status"] == mf.OPEN
            and not ((r.get("reason") or "") + (r.get("basis") or "")).strip()]
    if mute:
        return {"status": FAIL,
                "detail": f"нерешённых без причины: {len(mute)} — "
                          + ", ".join(mute[:8]),
                "rows": mute}
    still = sum(1 for r in data["requirements"] if r["status"] == mf.OPEN)
    return {"status": PASS,
            "detail": f"решение есть у всех {len(data['requirements'])}"
                      + (f"; {still} ждут спеки с записанной причиной" if still else "")}


def gate_g2(data: dict, tasks: dict = None, base: Path = None) -> dict:
    """Спека покрывает всё — и это подтвердил НЕ ТОТ, кто её писал.

    Две половины, и вторая — та, ради которой гейт существует. Первая
    проверяет твоё же прочтение твоей же спеки: требование, которое ты
    прочитал как покрытое, получит `in-spec` от того самого прочтения,
    которое его и потеряло.
    """
    mine = gate_g1(data)
    if mine["status"] != PASS:
        return {**mine, "half": "своя"}

    # Есть ли у продукта интерфейс, решается здесь один раз и записывается
    # (`state_fields.py set … has_ui true|false`), а не словом модели по ходу:
    # от этого признака зависят фаза дизайна, снимки и гейт дизайна у тасков.
    if tasks is not None and not isinstance(tasks.get("has_ui"), bool):
        return {"status": FAIL, "half": "своя",
                "detail": "не объявлено, есть ли у продукта интерфейс: запиши "
                          "ответ человека через state_fields.py set "
                          ".superstack/state.json has_ui true|false"}

    not_placed = [r["id"] for r in _live(data)
                  if r["status"] not in (mf.IN_SPEC, mf.IN_TICKET, mf.DONE,
                                         mf.PLACEHOLDER, mf.DEFERRED)]
    if not_placed:
        return {"status": FAIL, "half": "своя",
                "detail": "не разложено по спеке: " + ", ".join(not_placed[:8])}

    cov = data.get("coverage")
    if cov is None:
        return {"status": FAIL, "half": "независимая",
                "detail": "независимая сверка покрытия НЕ ЗАПУСКАЛАСЬ — "
                          "спеку читал только тот, кто её писал; "
                          "незапущенная проверка не то же самое, что чистая"}
    if not isinstance(cov, dict) or "found" not in cov:
        return {"status": UNKNOWN, "half": "независимая",
                "detail": "результат сверки не разобран — ожидается "
                          "{found, fixed, deferred}"}
    unresolved = cov.get("found", 0) - cov.get("fixed", 0) - cov.get("deferred", 0)
    if unresolved > 0:
        return {"status": FAIL, "half": "независимая",
                "detail": f"сверка нашла {cov['found']}, закрыто "
                          f"{cov.get('fixed', 0)}, отложено {cov.get('deferred', 0)} — "
                          f"{unresolved} висит без решения"}
    return {"status": PASS,
            "detail": f"{len(_live(data))} живых требований разложены; "
                      f"независимая сверка: найдено {cov['found']}, всё закрыто"}


def _task_rows(tasks: dict) -> list:
    if not tasks:
        return []
    return [t for w in (tasks.get("waves") or {}).values() for t in w]


def gate_g3(data: dict, tasks: dict = None, base: Path = None) -> dict:
    """Трассируемость в ОБЕ стороны, и обратная важнее.

    Прямая ловит требование, которое никто не построит. Обратная ловит работу,
    которую никто не заказывал, — и это дороже: невостребованный таск съедает
    контекст, путает приёмку и не имеет владельца.
    """
    if tasks is None:
        return {"status": UNKNOWN,
                "detail": "состояние стройки не передано (--tasks) — "
                          "сверять требования не с чем"}
    rows = _task_rows(tasks)
    if not rows:
        return {"status": UNKNOWN, "detail": "тасков нет — план не нарезан"}

    need = [r["id"] for r in _live(data)
            if r["status"] in (mf.IN_SPEC, mf.IN_TICKET, mf.DONE, mf.PLACEHOLDER)]
    covered = {rid for t in rows for rid in (t.get("requirements") or [])}

    forward = [rid for rid in need if rid not in covered]
    backward = [t["id"] for t in rows if not (t.get("requirements") or [])]
    unknown_ids = sorted({rid for t in rows for rid in (t.get("requirements") or [])
                          if mf.find(data, rid) is None})

    bad = []
    if forward:
        bad.append(f"требований без таска: {', '.join(forward[:8])}")
    if backward:
        bad.append(f"тасков без требования: {', '.join(backward[:8])} — "
                   "это работа, которую никто не заказывал")
    if unknown_ids:
        bad.append(f"таски ссылаются на несуществующие требования: "
                   f"{', '.join(unknown_ids[:8])}")
    if bad:
        return {"status": FAIL, "detail": "; ".join(bad),
                "forward": forward, "backward": backward, "unknown": unknown_ids}
    return {"status": PASS,
            "detail": f"{len(need)} требований покрыты {len(rows)} тасками, "
                      "лишних тасков нет"}


def _checked(blind) -> list:
    """Записи приёмки, про которые известно, чьи они, — в порядке появления.

    ФОРМУ этих записей проверяет `blind_unparsed`, и до неё расхождения не
    считаются вовсе. Здесь остаётся только терпимость к мусору: сверка не
    имеет права падать на чужом файле, а «упало» и «расхождений нет» обязаны
    выглядеть по-разному.
    """
    rows = blind.get("checked") if isinstance(blind, dict) else None
    if not isinstance(rows, list):
        return []
    return [c for c in rows if isinstance(c, dict) and c.get("id")]


def blind_unparsed(data: dict) -> list:
    """Что в результате слепой приёмки НЕ РАЗОБРАНО — поимённо.

    Неразобранное — не «нейтральное» и не «чистое». Запись без `id` молча
    выбрасывалась фильтром, и приёмка становилась КОРОЧЕ, чем была: расхождения
    считались по остатку, полным который никто не объявлял. Вердикт, которого
    не существует, не совпадал ни с одной веткой сверки — и проходил так же.

    Поэтому неразобранное гасит гейт ЦЕЛИКОМ, а не по одной строке: чужой
    результат, прочитанный не весь, ничего не доказывает и про ту часть,
    которая прочиталась.
    """
    blind = data.get("blind")
    checked = blind.get("checked") if isinstance(blind, dict) else None
    if not isinstance(checked, list):
        return ["приёмка записана не списком — ожидается "
                "[{id, verdict, where}]"]
    out, встречены = [], set()
    for n, c in enumerate(checked, 1):
        if not isinstance(c, dict):
            out.append(f"запись {n} записана не строкой вида "
                       "{id, verdict, where}")
            continue
        rid = c.get("id") or ""
        имя = rid or f"запись {n}"
        if not rid:
            out.append(f"запись {n} без id — непонятно, чей это вердикт")
        elif rid in встречены:
            out.append(f"{rid} оценён дважды — какой из вердиктов брать, "
                       "неизвестно")
        встречены.add(rid)
        if c.get("verdict") not in VERDICTS:
            out.append(f"{имя}: вердикт «{c.get('verdict')}» не из набора "
                       + " / ".join(VERDICTS))
    return out


def drift(data: dict) -> list:
    """Где манифест и слепая приёмка говорят разное — молчание в том числе.

    Считается ЗДЕСЬ, а не берётся из отчёта проверяющего: расхождение,
    которое надо не забыть переписать в отчёт, однажды не перепишут.

    Молчание приёмки — тоже расхождение, и самое дорогое. Требование,
    объявленное готовым, а независимой проверкой не оценённое вовсе, раньше
    просто выпадало из сверки: вердикта нет — сравнивать не с чем — идём
    дальше. Проходило ровно то, ради чего приёмка и заведена: манифест
    утверждает готовность, подтверждения со стороны нет ни одного, все четыре
    гейта зелёные, и по такому манифесту пишется отчёт человеку.
    """
    blind = data.get("blind") or {}
    seen = {}
    for c in _checked(blind):
        seen.setdefault(c["id"], c)
    out = []
    for r in data["requirements"]:
        v = seen.get(r["id"])
        if v is None:
            # Полнота спрашивается ПО ВЫПОЛНЕННЫМ. Строку, которую манифест
            # готовой не объявлял, приёмка оценивать не обязана: требовать
            # вердикт по всему подряд значит требовать приёмку того, что ещё
            # не построено, — и гейт станет непроходимым там, где он стоит.
            if r["status"] != mf.DONE:
                continue
            # Молчание судьи требуется только там, где он видел слова
            # человека. Строки без них ему не показаны вовсе, и требовать по
            # ним вердикт значит снова звать автора вписать его самому.
            if r.get("kind") not in СУДИМЫЕ:
                continue
            out.append({"id": r["id"], "manifest": r["status"], "blind": "—",
                        "why": "манифест утверждает готовность, независимая "
                               "проверка её не выносила"})
            continue
        verdict = v.get("verdict")
        if r["status"] == mf.DONE and verdict in (PARTIAL, ABSENT):
            out.append({"id": r["id"], "manifest": r["status"], "blind": verdict,
                        "why": "манифест утверждает готовность, независимая "
                               "проверка её не находит"})
        elif r["status"] in (mf.DROPPED, mf.DEFERRED) and verdict == BUILT:
            out.append({"id": r["id"], "manifest": r["status"], "blind": verdict,
                        "why": "построено то, что было снято или отложено"})
    for c in _checked(blind):
        if c.get("verdict") == BUILT and mf.find(data, c.get("id", "")) is None:
            out.append({"id": c.get("id"), "manifest": "—", "blind": BUILT,
                        "why": "построено то, чего нет в манифесте"})
    return out


def не_судились(data: dict) -> list:
    """Готовые строки без слов человека: вслепую их никто не судил."""
    return [r["id"] for r in data["requirements"]
            if r["status"] == mf.DONE and r.get("kind") not in СУДИМЫЕ]


def _файл_ответа(blind: dict, base: "Path | None") -> Path:
    p = Path(str(blind.get("answer_file") or ""))
    return p if p.is_absolute() or base is None else Path(base).parent / p


def _след_цел(след: dict, base: "Path | None") -> str:
    """Почему файлу ответа нельзя верить — или пустая строка."""
    if not след.get("answer_sha") or not след.get("answer_file"):
        return "в записи нет отпечатка ответа судьи — её вписали руками"
    p = _файл_ответа(след, base)
    if not p.is_file():
        return f"файла ответа судьи нет: {p}"
    if mf.sha(p) != след["answer_sha"]:
        return "файл ответа судьи изменился после разбора"
    return ""


def _части_целы(части) -> str:
    """Записаны ли ВСЕ части. Убранная часть — это непроверенная работа."""
    if not isinstance(части, list) or not all(isinstance(ч, dict) for ч in части):
        return "части приёмки записаны не списком"
    всего = {ч.get("of") for ч in части}
    if всего != {len(части)} or [ч.get("n") for ч in части] != list(range(1, len(части) + 1)):
        return "записаны не все части приёмки"
    return ""


def происхождение(blind: dict, data: dict, base: "Path | None") -> tuple:
    """(почему запись не выведена из ответа судьи или '', неразобранное).

    Ответ разбирается ЗАНОВО тем же разборщиком, что писал запись. Отпечаток
    файла отвечает за то, что файл не меняли; повторный разбор — за то, что
    запись в манифесте не правили после него. Поддельный файл ответа код не
    отличит: это ограничение названо, а не закрыто.
    """
    части = blind.get("parts")
    if части is not None and (почему := _части_целы(части)):
        return почему, []
    следы = части or [blind]
    for след in следы:
        if почему := _след_цел(след, base):
            return почему, []
    бриф = ""
    if base is not None and (bp := mf.brief_path(data, Path(base))) and bp.is_file():
        бриф = bp.read_text("utf-8", errors="replace")
    ключ = ответы.ключ_из(blind.get("key"))
    разборы = [ответы.разобрать(_файл_ответа(с, base).read_text("utf-8", errors="replace"),
                                ключ, бриф, с if части else None) for с in следы]
    заново = ответы.свести(разборы, ключ) if части else разборы[0]
    было = sorted((c.get("id"), c.get("verdict")) for c in _checked(blind))
    стало = sorted((c["id"], c["verdict"]) for c in заново["checked"])
    if было != стало or заново["overall"] != blind.get("overall"):
        return "вердикты в манифесте не совпадают с ответом судьи", []
    return "", заново["unparsed"]


def gate_g4(data: dict, tasks: dict = None, base: Path = None) -> dict:
    """Слепая приёмка прошла, и манифест с ней не расходится.

    Расхождение — не провал прогона, а его работа: ради этого приёмка и
    слепая. Провал — оставить манифест утверждающим то, что независимая
    проверка отрицает, потому что дальше по нему пишется отчёт человеку.

    Сойтись можно в обе стороны: починить сборку либо честно понизить строку.
    Чего нельзя — умолчать. Умолчать можно было и НЕ ОЦЕНИВ: строка, которой
    приёмка не касалась, выпадала из сверки и проходила гейт молча.
    """
    blind = data.get("blind")
    if blind is None:
        return {"status": FAIL,
                "detail": "слепая приёмка НЕ ЗАПУСКАЛАСЬ — всё до сих пор "
                          "сверялось со спекой, то есть с твоим же пересказом "
                          "просьбы"}
    if not isinstance(blind, dict) or not blind.get("checked"):
        сырое = (blind.get("unparsed") if isinstance(blind, dict) else None) or []
        return {"status": UNKNOWN, "unparsed": сырое,
                "detail": "результат приёмки не разобран — ожидается "
                          "{checked: [{id, verdict, where}]}"
                          + (": " + "; ".join(сырое[:4]) if сырое else "")}
    сырое = blind_unparsed(data)
    if сырое:
        return {"status": UNKNOWN, "unparsed": сырое,
                "detail": "результат приёмки прочитан не весь, а непрочитанное "
                          "не считается ни проверенным, ни чистым: "
                          + "; ".join(сырое[:4])
                          + " — дальше: привести приёмку к виду «id требования "
                            "и одно слово из трёх» и пройти гейт заново"}
    # Ручная запись больше не принимается: вердикт судьи и то, что автор
    # хотел бы в нём прочитать, иначе неотличимы.
    подлог, неразобрано = происхождение(blind, data, base)
    if подлог:
        return {"status": UNKNOWN,
                "detail": f"{НЕ_ИЗ_ОТВЕТА}: {подлог} — дальше: сохранить ответ "
                          "судьи файлом и записать его командой record"}
    if неразобрано:
        return {"status": UNKNOWN, "unparsed": неразобрано,
                "detail": "приёмка не вынесла вердикт: "
                          + "; ".join(неразобрано[:4])}
    вне = не_судились(data)
    хвост = ("; не судились вслепую: " + ", ".join(вне)) if вне else ""
    d = drift(data)
    if d:
        return {"status": FAIL, "drift": d, "not_judged": вне,
                "detail": f"манифест расходится со слепой приёмкой в {len(d)}: "
                          + "; ".join(f"{x['id']} — {x['why']}" for x in d[:4])
                          + хвост}
    return {"status": PASS, "not_judged": вне,
            "detail": f"приёмка сверила {len(blind['checked'])} требований, "
                      "расхождений с манифестом нет" + хвост}


GATES = [("G1", gate_g1), ("G2", gate_g2), ("G3", gate_g3), ("G4", gate_g4)]

#: Что делать, когда гейт красный. Диагноз без следующего шага заставляет
#: искать его заново каждый раз — а ищут его те, кто и так уже застрял.
NEXT = {
    "G1": "закрыть оставшиеся вопросы брифинга либо пометить строки placeholder. "
          "По каждой строке R##: manifest.py set .superstack/manifest.json R01 "
          "in-spec --where \"spec §2\"  или  ... R01 placeholder --why \"почему "
          "пока без решения\"; ответ человека на вопрос брифинга: add ... G01 "
          "--answer \"его слова дословно\"",
    "G2": "запустить независимую сверку покрытия: субагенту дать ТОЛЬКО бриф и "
          "спеку — ни манифеста, ни разговора — и записать её итог в coverage: "
          "manifest.py coverage .superstack/manifest.json --found 3 --fixed 3 "
          "--deferred 0 --by \"субагент, только бриф и спека\"",
    "G3": "дописать требования в таски либо срезать таск, не служащий ничему",
    "G4": "получить вердикт слепой приёмки по КАЖДОЙ строке, которую манифест "
          "объявил готовой, и свести манифест с этими вердиктами — починив "
          "сборку или честно понизив строку",
}


def run(data: dict, base: Path, tasks: dict = None, only: str = None) -> dict:
    a = mf.audit(data, base)
    out = []
    for name, fn in GATES:
        if only and name != only:
            # Незапущенные ворота ОСТАЮТСЯ в отчёте: исчезнув, они превращают
            # частичный прогон в неотличимый от полного.
            out.append({"gate": name, "status": "skipped",
                        "detail": "одни ворота (--gate): не проверялось"})
            continue
        try:
            out.append({"gate": name, **fn(data, tasks, base)})
        except Exception as e:  # noqa: BLE001
            out.append({"gate": name, "status": UNKNOWN,
                        "detail": f"ворота не отработали: {e}"})
    red = [g for g in out if g["status"] == FAIL]
    grey = [g for g in out if g["status"] in (UNKNOWN, "skipped")]
    return {
        "gates": out,
        "manifest_broken": a["broken"],
        "manifest_unmeasured": a["unmeasured"],
        "passed": not red and not grey and not a["broken"] and not a["unmeasured"],
        "next": (NEXT.get(red[0]["gate"], "") if red
                 else (a["broken"] or a["unmeasured"] or [""])[0] if (a["broken"] or a["unmeasured"])
                 else ""),
    }


def human(v: dict) -> str:
    mark = {PASS: "прошло", FAIL: "КРАСНОЕ", UNKNOWN: "не проверено",
            "skipped": "пропущено"}
    lines = ["ГЕЙТЫ ВЗЯТЫ" if v["passed"] else "ГЕЙТЫ НЕ ВЗЯТЫ"]
    for g in v["gates"]:
        lines.append(f"  {g['gate']}  {mark.get(g['status'], g['status']):<13} {g['detail']}")
    for b in v["manifest_broken"]:
        lines.append(f"  ! манифест: {b}")
    for u in v["manifest_unmeasured"]:
        lines.append(f"  ? манифест: {u}")
    if v["next"]:
        lines.append(f"  дальше: {v['next']}")
    return "\n".join(lines)


# Проверка паузы — одна копия на все инструменты, в host.py (W8.S2).
sys.path.insert(0, str(Path(__file__).resolve().parent))
from host import halt_if_paused  # noqa: E402,F401


def main() -> int:
    halt_if_paused()
    argv = sys.argv[1:]
    # Позиционные вычленяются С УЧЁТОМ того, что у флага бывает значение:
    # наивный отсев «всё, что не начинается с --» оставлял `G1` от `--gate G1`
    # позиционным, и инструмент отвечал подсказкой по вызову на каждый вызов
    # с флагом. Поймано первым же живым запуском, не рассуждением.
    TAKES_VALUE = {"--gate", "--tasks"}
    plain, skip = [], False
    for i, a in enumerate(argv):
        if skip:
            skip = False
            continue
        if a in TAKES_VALUE:
            skip = True
        elif not a.startswith("--"):
            plain.append(a)
    if len(plain) != 1:
        print("вызов: gates.py <манифест.json> [--gate G1..G4] [--tasks состояние.json]",
              file=sys.stderr)
        return 3
    path = Path(plain[0])
    only = None
    if "--gate" in argv:
        i = argv.index("--gate")
        if i + 1 >= len(argv) or argv[i + 1] not in {n for n, _ in GATES}:
            print("НЕ УДАЛОСЬ: --gate ожидает G1, G2, G3 или G4", file=sys.stderr)
            return 3
        only = argv[i + 1]

    tasks = None
    if "--tasks" in argv:
        i = argv.index("--tasks")
        if i + 1 < len(argv):
            tp = Path(argv[i + 1])
            try:
                tasks = json.loads(tp.read_text("utf-8"))
            except (OSError, ValueError) as e:
                print(f"НЕ УДАЛОСЬ: состояние стройки не прочитано: {e}",
                      file=sys.stderr)
                return 3

    v = run(mf.load(path), path, tasks, only)
    if "--json" not in argv:
        print(human(v), file=sys.stderr)
    print(json.dumps(v, ensure_ascii=False, indent=1))

    if any(g["status"] == FAIL for g in v["gates"]) or v["manifest_broken"]:
        return 1
    if v["passed"]:
        return 0
    return 2


if __name__ == "__main__":
    # Повреждённый файл — одна фраза и код 5, а не трассировка.
    sys.exit(mf.atomic_store.запустить(main))
