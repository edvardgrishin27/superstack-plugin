#!/usr/bin/env python3
"""SUPERSTACK — задача вернулась: контракт, зона, свой прогон, коммит зоны.

Зачем. После возврата строителя ведущий выполнял шаги словами: «контракт →
interfaces.md → манифест → ревью → полный прогон → коммит». Файл возврата он
писал сам, слово «доказано» ставил по своему же числу, и в истории проекта
человека не оставалось следа задач. Теперь это одна команда, и «доказано»
ставится только после прогона, который она гоняет сама.

  python3 task_return.py <корень> --begin
      перед волной: записать `.superstack/turn-base.json` — вершину истории и
      файлы, которые человек уже правил. Точку начала прогона не трогает:
      пакет слепой приёмки строится от неё, а не отсюда;
  python3 task_return.py <корень> <id> [--return <файл>]
      сдать задачу: контракт из журнала строителя (или из файла, тогда с
      пометкой «со слов ведущего») → файлы только из зоны → свой прогон
      verify.py → «доказано» по его записи → коммит только файлов зоны.

  код 0 — сдано (с коммитом или с пометкой, почему без него);
  код 1 — контракт нарушен, статус не сдаёт, файл вне зоны, тесты красные;
  код 2 — тестов нет; код 3 — ошибка вызова.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atomic_store  # noqa: E402
import contract  # noqa: E402
import progress  # noqa: E402
import stall  # noqa: E402
import task_commits  # noqa: E402
import task_statuses as statuses  # noqa: E402

OK, RED, NOTHING, CALL = 0, 1, 2, 3
HERE = Path(__file__).resolve().parent
БАЗА = Path(".superstack") / "turn-base.json"
СДАЮТ = (contract.DONE, contract.CONCERNS)


def _git(root: Path, *a: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *a], capture_output=True, encoding="utf-8", errors="replace")


def репозиторий(root: Path) -> "Path | None":
    r = _git(root, "rev-parse", "--show-toplevel")
    return Path(r.stdout.strip()).resolve() if r.returncode == 0 and r.stdout.strip() else None


def _хэш(f: Path) -> "str | None":
    try:
        return hashlib.sha256(f.read_bytes()).hexdigest()
    except OSError:
        return None


def грязные(root: Path) -> dict:
    """Изменённые и новые файлы относительно истории: путь от корня → хэш."""
    верх = репозиторий(root)
    if верх is None:
        return {}
    r = _git(root, "status", "--porcelain", "-uall", "-z", "--no-renames")
    out, корень = {}, root.resolve()
    for запись in r.stdout.split("\0"):
        if len(запись) < 4:
            continue
        путь = (верх / запись[3:]).resolve()
        try:
            отн = путь.relative_to(корень).as_posix()
        except ValueError:
            continue
        out[отн] = _хэш(путь)
    return out


def begin(root: Path) -> int:
    """База волны: вершина истории и чужие правки до начала."""
    верх = репозиторий(root)
    вершина = _git(root, "rev-parse", "HEAD").stdout.strip() if верх else ""
    atomic_store.записать_json(root / БАЗА, {
        "git": верх is not None, "head": вершина or None, "dirty": грязные(root)})
    print("база волны записана" + ("" if верх else ": истории нет, коммитов не будет"))
    return OK


def контракт_из_журнала(root: Path, tid: str) -> "str | None":
    """Последний блок контракта строителя этой задачи, из его журнала."""
    метка = f"# Таск {tid}"
    for f in sorted(stall.подагенты(root), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            строки = [json.loads(s) for s in f.read_text("utf-8", errors="replace").splitlines()
                      if s.strip()]
        except ValueError:
            continue
        тексты = [(o.get("message") or {}, _текст(o)) for o in строки if isinstance(o, dict)]
        первая = next((т for м, т in тексты if м.get("role") == "user" and т), "")
        if метка not in первая:
            continue
        ответы = [т for м, т in тексты if м.get("role") == "assistant" and "STATUS:" in т]
        if ответы:
            return ответы[-1]
    return None


def _текст(o: dict) -> str:
    содержимое = (o.get("message") or {}).get("content")
    if isinstance(содержимое, str):
        return содержимое
    return "\n".join(б.get("text", "") for б in содержимое or []
                     if isinstance(б, dict) and б.get("type") == "text")


def _в_зоне(путь: str, зона: list) -> bool:
    for z in зона:
        z = str(z).strip().lstrip("./").rstrip("/")
        if z and (путь == z or путь.startswith(z + "/")):
            return True
    return False


def зона(root: Path, data: dict, task: dict) -> dict:
    """Что изменено с начала волны и чьё оно: своё, вне зоны, смешанное."""
    база = json.loads((root / БАЗА).read_text("utf-8")) if (root / БАЗА).is_file() else {}
    до = база.get("dirty") or {}
    сейчас = грязные(root)
    изменено = [п for п, h in сейчас.items() if до.get(п, "нет") != h]
    чужие_зоны = [z for t in progress_rows(data) if t.get("status") == progress.RUNNING
                  and t.get("id") != task["id"] for z in t.get("zone") or []]
    своё, вне, смешано = [], [], []
    for п in sorted(изменено):
        if п.startswith(".superstack/"):
            continue
        if _в_зоне(п, task.get("zone") or []):
            (смешано if п in до else своё).append(п)
        elif not _в_зоне(п, чужие_зоны):
            вне.append(п)
    return {"своё": своё, "вне": вне, "смешано": смешано, "git": репозиторий(root) is not None}


def progress_rows(data: dict) -> list:
    return [t for w in (data.get("waves") or {}).values() for t in w]


def прогон(root: Path) -> dict:
    """Свой прогон проверок. Число от вызывающего не принимается нигде."""
    r = subprocess.run([sys.executable, str(HERE / "verify.py"), "--json", str(root)],
                       capture_output=True, encoding="utf-8", errors="replace")
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {"status": "fail", "detail": (r.stderr or "прогон не разобран")[-300:]}


def коммит(root: Path, tid: str, имя: str, пути: list, требования: "list | None" = None,
           прогон: str = "") -> tuple:
    """(хэш, причина без коммита). Пометки в сообщении — для task_commits.py."""
    if not пути:
        return None, "изменений в зоне нет"
    a = _git(root, "add", "--", *пути)
    if a.returncode != 0:
        return None, (a.stderr.strip().splitlines() or ["git add не прошёл"])[-1]
    c = _git(root, "commit", "-q", "-m", f"Задача {tid}: {имя}",
             "-m", task_commits.пометки(tid, list(требования or []), прогон), "--", *пути)
    if c.returncode != 0:
        return None, (c.stderr.strip().splitlines() or ["коммит не вышел"])[-1]
    return _git(root, "rev-parse", "HEAD").stdout.strip(), ""


def сдать(root: Path, tid: str, файл: "Path | None") -> tuple:
    """(код, строки). Состояние меняется только на зелёном пути."""
    путь = root / ".superstack" / "state.json"
    data = progress.load(путь)
    task = next((t for t in progress_rows(data) if t.get("id") == tid), None)
    if task is None:
        return CALL, [f"задачи {tid} нет в ходе работ"]
    строки = []
    текст = контракт_из_журнала(root, tid)
    if текст is None and файл is not None:
        текст = файл.read_text("utf-8")
        строки.append("контракт со слов ведущего: журнала строителя не нашёл")
    if текст is None:
        return RED, ["контракта нет: ни журнала строителя, ни файла возврата"]
    передач = int(task.get("handoffs") or 0)
    к = contract.check(текст, task=tid, handoffs=передач)
    поля = к["contract"]
    статус = (поля.get("STATUS") or " ").split()[0] if поля.get("STATUS") else ""
    if статус == contract.HANDOFF and передач >= contract.MAX_HANDOFFS:
        return RED, строки + [
            f"передача {передач + 1}-я: задача не помещается и в три захода, она "
            "нарезана неверно. Спроси человека, как её разрезать: notify.py . --text "
            "\"нужен твой ответ: задача не помещается, режем её на части?\""]
    if к["status"] == "fail" or "STATUS" not in поля:
        return RED, строки + ["контракт не годен: " + "; ".join(к["broken"] or [к["detail"]])]
    if статус not in СДАЮТ:
        return RED, строки + statuses.следующий_шаг(root, путь, data, task, статус, поля)
    заглушки_в_манифесте = statuses.заглушки_против_манифеста(root, поля)
    if заглушки_в_манифесте:
        return RED, строки + заглушки_в_манифесте
    з = зона(root, data, task)
    if з["вне"]:
        return RED, строки + [f"файл вне зоны: {п}" for п in з["вне"]]
    v = прогон(root)
    if v.get("status") == "absent":
        return NOTHING, строки + [
            "тестов нет: доказывать нечем",
            "заведи тест, который гейт увидит: package.json со скриптом test "
            "(\"test\": \"node --test tests/\") и файл tests/*.test.js; Python — "
            "tests/test_*.py. Проверь: verify.py . — должен дать ПРОШЛО; потом "
            "повтори task_return"]
    if v.get("status") != "pass":
        причина = str(v.get("detail") or v.get("next") or "тесты красные").splitlines()[0][:200]
        return RED, строки + [f"тесты красные: {причина}",
                              f'review.py repair .superstack/review-{tid}.json --kind недоделка '
                              f'--reason "{причина}"']
    r = subprocess.run([sys.executable, str(HERE / "progress.py"), "task", str(путь), tid,
                        task.get("name") or tid, "--status", progress.PROVEN],
                       capture_output=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        return RED, строки + ["«доказано» не записано: " + r.stderr.strip()[-200:]]
    # Смешанное с правками человека в коммит не идёт вовсе: откатить потом
    # задачу значило бы откатить и его работу.
    if not з["git"]:
        хэш, почему = None, "истории нет"
    elif з["смешано"]:
        хэш, почему = None, "смешано с твоими правками: " + ", ".join(з["смешано"])
    else:
        хэш, почему = коммит(root, tid, task.get("name") or tid, з["своё"],
                             task.get("requirements"), task_commits.прогон_из(data))
    with progress._Lock(путь):
        d = progress.load(путь)
        for t in progress_rows(d):
            if t.get("id") == tid:
                t.update({"commit": хэш} if хэш else {"commit_note": почему})
                if статус == contract.CONCERNS and поля.get("CONCERNS"):
                    t["concerns"] = поля["CONCERNS"]
                статус_сейчас = t.get("status")
        # Заглушки в файлах задачи — долг: отчёт назовёт их человеку, даже
        # если продукт — бот, и страницы, где их можно увидеть, нет.
        d = statuses.долг_заглушек(root, d, з["своё"] + з["смешано"])
        progress.save(путь, d)
    строки += statuses.заглушки_в_манифест(root, поля)
    if статус_сейчас != progress.PROVEN:
        # Без истории запись проверки не к чему привязать: «доказано» не
        # ставится, и это говорится, а не прячется за кодом 0.
        строки.append("«доказано» не поставлено: проверку не к чему привязать, "
                      "задача записана со слов")
    return OK, строки + ([f"сдано, коммит {хэш[:10]}"] if хэш else [f"сдано без коммита: {почему}"])


def main(argv: list) -> int:
    progress.halt_if_paused()
    if len(argv) == 2 and argv[1] == "--begin" and Path(argv[0]).is_dir():
        return begin(Path(argv[0]))
    файл = None
    if "--return" in argv:
        i = argv.index("--return")
        if i + 1 >= len(argv):
            print("вызов: после --return нужен файл", file=sys.stderr)
            return CALL
        файл = Path(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
    if len(argv) != 2 or not Path(argv[0]).is_dir():
        print("вызов: task_return.py <корень> --begin | <корень> <id> [--return <файл>]",
              file=sys.stderr)
        return CALL
    код, строки = сдать(Path(argv[0]), argv[1], файл)
    print("\n".join(строки), file=sys.stderr if код else sys.stdout)
    return код


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
