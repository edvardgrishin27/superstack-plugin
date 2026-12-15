#!/usr/bin/env python3
"""Быстрая проверка выпуска: минуты, а не дни.

Зачем. Выпуск ждал полную планку: каждая из тысячи поломок против всего
набора тестов. Она шла 12 часов и дважды оборвалась на пределе, и версия
0.15.0 так и не вышла. Полная планка теперь идёт раз в неделю на GitHub Actions и
выпуск не держит. Выпуск держат проверки, которые доказывают правку:

  1. запись версии в журнале и одна версия во всех пакетах;
  2. быстрая планка целиком: весь набор тестов, герметичность, проводка,
     правила, манифест, план, сверка, вес. Набор идёт параллельно
     (pytest-xdist), если он установлен;
  3. все поломки — в K копиях дерева, по карте «поломка → тест» (новая
     поломка — сначала тестами своего шага волны). С полной картой это минуты.
     Базовый прогон набора в копиях не повторяется: шаг 2 уже прогнал его на
     том же содержимом, и копия сверяет это по отпечатку дерева.

Поломка, выжившая в недельном прогоне, не отзывает выпуск: она идёт в
следующую версию.

  python3 tools/release_check.py <версия> [--base <git-ссылка>] [--copies K]
                                 [--workers N|auto]
  python3 tools/release_check.py --verified <версия>   есть ли проверка этого дерева

  --base по умолчанию — последний тег `v*` в этом хранилище (прошлый выпуск).

Итог одной строкой и код: 0 — выпуск проверен (вердикт записан для этого
дерева, выкладка его примет); 1 — нет (первая причина названа); 2 — не
измерено (дерево держит чужой прогон, база не найдена); 3 — ошибка вызова.
Ход и время каждого шага пишутся в `.gauntlet/release-<версия>.json`.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import accept_wave  # noqa: E402
import gauntlet  # noqa: E402
import registry  # noqa: E402

ВЕРСИЯ = re.compile(r"\d+\.\d+\.\d+")
#: Предел одного шага. Набор параллельно идёт около 5 минут; час — запас на
#: нагруженную машину, а не ожидаемое время.
ШАГ = 3600
#: Сколько копий по умолчанию: все ядра, кроме трёх — их оставляем человеку
#: за этой машиной.
КОПИЙ = max(2, min(12, (os.cpu_count() or 4) - 3))


class Стоп(Exception):
    def __init__(self, код: int, почему: str):
        super().__init__(почему)
        self.код, self.почему = код, почему


def _env(**more: str) -> dict:
    return {**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1", "NO_COLOR": "1",
            "PYTHONDONTWRITEBYTECODE": "1", **more}


def версия_пакета() -> str:
    p = ROOT / "plugins" / "superstack" / ".claude-plugin" / "plugin.json"
    return json.loads(p.read_text("utf-8")).get("version", "")


def журнал_и_пакеты(версия: str) -> None:
    import release
    if версия_пакета() != версия:
        raise Стоп(1, f"в пакете версия {версия_пакета()}, а проверяем {версия}: "
                      f"сначала tools/bump.py {версия}")
    try:
        выпуски = json.loads((ROOT / "data" / "releases.json").read_text("utf-8"))["releases"]
    except (OSError, ValueError, KeyError, TypeError):
        выпуски = []
    if not any(r.get("version") == версия and r.get("waves") for r in выпуски):
        raise Стоп(1, f"в data/releases.json нет волн выпуска {версия}: без записи "
                      "следующую волну не с чем сверять")
    try:
        release.проверить_запись(версия)
        release.пакеты_сошлись()
    except release.Стоп as s:
        raise Стоп(s.код, s.почему)


def база_по_умолчанию() -> str:
    r = subprocess.run(["git", "-C", str(ROOT), "describe", "--tags", "--abbrev=0",
                        "--match", "v*"], capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        raise Стоп(2, "прошлый выпуск не найден: нет тега v*; назови базу --base")
    return r.stdout.strip()


def _ворота(workers: str, *args: str) -> list:
    """Измеренные ворота из отчёта планки (пропущенные — не ответ)."""
    cmd = [sys.executable, str(ROOT / "tools" / "gauntlet.py"), *args, "--json"]
    try:
        p = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True,
                           timeout=ШАГ, env=_env(**{gauntlet.WORKERS_ENV: workers}))
    except subprocess.TimeoutExpired:
        raise Стоп(1, f"планка ({' '.join(args)}) не уложилась в {ШАГ // 60} мин")
    return [g for g in (accept_wave.json_of(p.stdout) or {}).get("gates") or []
            if g.get("status") != "skipped"]


def быстрая_планка(workers: str) -> list:
    """Все ворота, кроме мутаций, и все обязаны быть зелёными.

    Быстрый режим планки герметичность пропускает (`skipped`), поэтому она
    идёт отдельным прогоном — как и в приёмке волны долями."""
    ворота = [g for g in _ворота(workers, "--quick")
              if g.get("gate") not in ("мутации", "герметичность")]
    ворота += [g for g in _ворота(workers, "--gate", "герметичность")
               if g.get("gate") == "герметичность"]
    нужные = [n for n, _ in gauntlet.GATES if n != "мутации"]
    есть = {g.get("gate") for g in ворота}
    нет = [n for n in нужные if n not in есть]
    if нет:
        raise Стоп(1, f"ворота «{нет[0]}» не измерены")
    плохие = [g for g in ворота if g.get("status") != "pass"]
    if плохие:
        g = плохие[0]
        raise Стоп(1, f"ворота «{g.get('gate')}» — {g.get('status')}: "
                      f"{str(g.get('detail') or '')[:200]}")
    return ворота


def поломки_правки(база: str) -> tuple:
    """(id поломок, которых касается правка, сколько всего в реестре)."""
    muts = registry.прочитать(ROOT, "мутации")["mutations"]
    файлы = gauntlet.изменённые_файлы(ROOT, база)
    if файлы is None:
        raise Стоп(2, f"изменения с {база} не прочитаны: git не ответил")
    выбраны = gauntlet.по_изменениям(muts, файлы, gauntlet.карта_поломок(ROOT), ROOT)
    return [m["id"] for m in выбраны], len(muts)


#: Общий срок всех копий. Поломка без записи в карте гоняет весь набор, и
#: при первом выпуске после долгого перерыва таких десятки: 14.12.2026 предел
#: в 60 минут на копию оборвал проверку 0.16.0, и сделанное пропало.
СРОК_ПОЛОМОК = 4 * 3600


def разложить(ids: list, копий: int, карта: dict) -> list:
    """Куски по копиям. Поломки без карты (они дороже в разы) — поровну."""
    без_карты = [i for i in ids if i not in карта]
    по_карте = [i for i in ids if i in карта]
    порядок = без_карты + по_карте
    return [c for c in (порядок[j::копий] for j in range(копий)) if c]


def все_поломки() -> tuple:
    """(id всех зарегистрированных поломок, сколько их)."""
    muts = registry.прочитать(ROOT, "мутации")["mutations"]
    return [m["id"] for m in muts], len(muts)


def поломки_в_копиях(ids: list, копий: int, отпечаток: str, workers: str) -> int:
    """Поймано поломок. Любая выжившая или не измеренная — Стоп(1).

    Связи «поломка → тест», найденные в копиях, ложатся в карту настоящего
    дерева даже при отказе: карта не входит в отпечаток, а повтор проверки
    идёт по ней в разы быстрее."""
    if not ids:
        return 0
    куски = разложить(ids, копий, gauntlet.карта_поломок(ROOT))
    # Параллельность набора внутри копии делится между копиями: K копий по
    # N процессов не должны занять больше ядер, чем есть.
    внутри = workers if workers != "auto" else str(
        max(1, (os.cpu_count() or 4) // len(куски)))
    work = Path(tempfile.mkdtemp(prefix="superstack-выпуск-"))
    procs = []
    try:
        for j, кусок in enumerate(куски, 1):
            копия = work / f"копия-{j:02d}"
            accept_wave.copy_tree(копия)
            out = open(work / f"кусок-{j:02d}.json", "w+", encoding="utf-8")
            procs.append((кусок, out, subprocess.Popen(
                [sys.executable, str(копия / "tools" / "gauntlet.py"), "--gate",
                 "мутации", "--json", "--mutation", ",".join(кусок)],
                cwd=str(копия), stdin=subprocess.DEVNULL, stdout=out,
                stderr=subprocess.DEVNULL, text=True,
                env=_env(**{gauntlet.BASELINE_ENV: отпечаток,
                            gauntlet.WORKERS_ENV: внутри}))))
        срок = time.monotonic() + СРОК_ПОЛОМОК
        поймано, беды, готовы = 0, [], set()
        # Каждая копия разбирается, как только закончила, и её связи сразу
        # ложатся в карту: 14.12.2026 обрыв последней копии стёр всё, что
        # нашли одиннадцать законченных, — карта писалась только в конце.
        while len(готовы) < len(procs):
            for j, (кусок, out, p) in enumerate(procs):
                if j in готовы or p.poll() is None:
                    continue
                готовы.add(j)
                out.seek(0)
                g = accept_wave.gate_of(accept_wave.json_of(out.read()), "мутации")
                if g is None:
                    беды.append("поломки не измерены: нет ответа планки")
                    continue
                gauntlet.записать_карту(ROOT, g.get("map") or {})
                почему = accept_wave.caught_mutations(g, len(кусок))
                if почему:
                    беды.append(почему)
                поймано += int(g.get("caught") or 0)
                print(f"копия {j + 1} из {len(procs)} готова: поймано {g.get('caught')} "
                      f"из {len(кусок)}", file=sys.stderr, flush=True)
            if len(готовы) < len(procs):
                if time.monotonic() >= срок:
                    беды.append(f"поломки не уложились в {СРОК_ПОЛОМОК // 3600} ч")
                    break
                time.sleep(2)
        if беды:
            # Выжившая поломка важнее таймаута соседней копии: её и назвать.
            беды.sort(key=lambda b: not b.startswith("поломка выжила"))
            raise Стоп(1, беды[0])
        return поймано
    finally:
        for _, out, p in procs:
            if p.poll() is None:
                p.kill()
            out.close()
        import shutil
        shutil.rmtree(work, ignore_errors=True)


def итог_файл(версия: str) -> Path:
    return ROOT / ".gauntlet" / f"release-{версия}.json"


def проверить(версия: str, база: "str | None", копий: int, workers: str) -> tuple:
    """(код, строка, запись)."""
    t0 = time.monotonic()
    шаги: dict = {}
    запись = {"version": версия, "done": False}
    try:
        журнал_и_пакеты(версия)
        чужой = accept_wave.foreign_run()
        if чужой:
            raise Стоп(2, чужой)
        база = база or база_по_умолчанию()
        запись["base"] = база
        до = gauntlet.tree_fingerprint()
        t = time.monotonic()
        ворота = быстрая_планка(workers)
        шаги["быстрая планка"] = round(time.monotonic() - t)
        # Все поломки, а не только поломки правки: с полной картой «поломка →
        # тест» весь набор идёт минуты. Только выборка давала витрине строку
        # «поймано 239 из 1153» — на GitHub она читалась как 914 выживших
        # (выпуск 0.17.0, 15.12.2026). База остаётся в записи для сверки.
        ids, всего = все_поломки()
        t = time.monotonic()
        поймано = поломки_в_копиях(ids, копий, до, workers)
        шаги["поломки правки"] = round(time.monotonic() - t)
        if gauntlet.tree_fingerprint() != до:
            raise Стоп(1, "дерево правили во время проверки — итог не про это дерево")
        числа = {"registered": всего, "executed": len(ids), "caught": поймано}
        gauntlet._записать_вердикт(gauntlet.build_verdict(
            ворота + [{"gate": "мутации", "status": "pass"}], числа, до, "release"))
        запись.update(done=True, tree=до, mutations=числа)
        код, строка = 0, (f"Выпуск {версия} проверен за "
                          f"{(time.monotonic() - t0) / 60:.0f} мин: ворота зелёные, "
                          f"поломок поймано {поймано} из {len(ids)}")
    except Стоп as s:
        код, строка = s.код, f"Выпуск {версия} не проверен: {s.почему}"
        запись["why"] = s.почему
    запись.update(seconds=шаги, total_seconds=round(time.monotonic() - t0),
                  at=int(time.time()))
    return код, строка, запись


def записать(версия: str, запись: dict) -> None:
    f = итог_файл(версия)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f.name + ".tmp")
    tmp.write_text(json.dumps(запись, ensure_ascii=False, indent=1), "utf-8")
    tmp.replace(f)


def проверен(версия: str) -> "str | None":
    """Причина, по которой выпуск НЕ проверен для этого дерева, или None."""
    try:
        з = json.loads(итог_файл(версия).read_text("utf-8"))
    except (OSError, ValueError):
        return f"быстрой проверки выпуска {версия} нет: tools/release_check.py {версия}"
    if not з.get("done"):
        return f"быстрая проверка выпуска {версия} не прошла: {з.get('why', 'причины нет')}"
    if з.get("tree") != gauntlet.tree_fingerprint():
        return f"быстрая проверка выпуска {версия} снята с другого дерева: прогнать заново"
    return None


def _опция(argv: list, имя: str) -> "str | None":
    if имя in argv:
        i = argv.index(имя)
        return argv[i + 1] if i + 1 < len(argv) else ""
    return None


def main(argv: list) -> int:
    if "--verified" in argv:
        # Вопрос выкладки: есть ли зелёная проверка ИМЕННО этого дерева.
        версии = [a for a in argv if ВЕРСИЯ.fullmatch(a)]
        if len(версии) != 1:
            print("вызов: release_check.py --verified <версия>", file=sys.stderr)
            return 3
        почему = проверен(версии[0])
        print(почему or f"Выпуск {версии[0]} проверен на этом дереве")
        return 1 if почему else 0
    версии = [a for a in argv if ВЕРСИЯ.fullmatch(a)]
    база, копий, workers = _опция(argv, "--base"), _опция(argv, "--copies"), \
        _опция(argv, "--workers") or "auto"
    if len(версии) != 1 or база == "" or (копий is not None and not копий.isdigit()) \
            or not (workers == "auto" or workers.isdigit()):
        print("вызов: release_check.py <версия> [--base <ссылка>] [--copies K] "
              "[--workers N|auto]", file=sys.stderr)
        return 3
    код, строка, запись = проверить(версии[0], база, int(копий or КОПИЙ), workers)
    записать(версии[0], запись)
    print(строка)
    return код


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
