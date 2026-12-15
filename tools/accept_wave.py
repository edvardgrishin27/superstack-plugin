#!/usr/bin/env python3
"""Приёмка волны одной строкой. Решает код, а не чтение вывода.

Раньше приёмку делала самая дорогая модель: читала вывод тысячи тестов и
ждала планку, которая идёт часами. Решение «принята» не требует суждения, оно
считается. Здесь оно и считается, а человеку (и модели-приёмщику) достаётся
одна строка и код возврата.

  python3 tools/accept_wave.py N [--json] [--merge <папка с долями>] [--full]
                                [--local [K]]

Шаги волны и их поломки читаются из каталога `data/waves/` (ключ — id шага).
По очереди, на первой же неудаче остановка:

  1. весь набор тестов (`pytest tests/ -q`) — код 0;
  2. выборка всех поломок волны: ничего не выжило, выполнено ровно столько,
     сколько названо, статус `partial` (выборка не бывает «взятой планкой»);
  3. быстрая планка (`--quick --json`): ни `fail`, ни `unknown`;
  4. итог полной планки, снятый С ЭТОГО ЖЕ дерева. Полная планка идёт часами
     и сама не запускается: флаг `--full` запускает её в фоне и сразу
     возвращает «ждёт». Итог ложится в `.gauntlet/accept-N.json` вместе с
     отпечатком дерева. Вместо этого можно дать `--merge`: итог свёл CI.
     `--local K` делает то же на этой машине долями: K копий дерева, по доле
     поломок в каждой, остальные ворота на исходном дереве, вердикт даёт
     сведение. Ход пишется в `.gauntlet/accept-N.log`, а «ждёт» называет,
     сколько долей и поломок уже готово.

Одна строка на выходе:

  Волна N принята
  Волна N не принята: <первая причина>
  Волна N ждёт полную планку

  `--fast` — приёмка на быстрых воротах (решение владельца 14.12.2026): весь
  набор, поломки волны и поломки правки с прошлого выпуска (тег `v*`) в
  копиях дерева, быстрая планка с герметичностью. Полная планка не ждётся:
  она идёт раз в неделю в CI. Набор параллельно, если стоит pytest-xdist.

  код 0 — принята; 1 — не принята; 2 — не измерено (полная планка ещё идёт
  или снята с другого дерева, нет `waves.json`, дерево держит чужой прогон);
  3 — ошибка вызова.

Слово «принята» печатается только при коде 0. Планку и её коды этот скрипт
читает, а не заменяет. Дерево во время фонового прогона не правят: планка
мутирует файлы. Чужой прогон на дереве скрипт видит по тому же замку, что и
планка, и называет одной фразой.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: Таймаут прогона набора и быстрой планки; полная планка таймаута не имеет.
STEP_TIMEOUT = 3600
FULL_TIMEOUT = 12 * 3600

#: Что не входит в отпечаток дерева: то, что меняется без правки кода.
SKIP_DIRS = {".git", ".gauntlet", "__pycache__", ".pytest_cache",
             ".mutation-backup"}
#: mutation-map.json пишет сама планка: карта «поломка → поймавшие тесты»
#: дописывается сведением долей в конце прогона. Считать ее правкой дерева
#: значило бы, что любой прогон, впервые записавший карту, сам себе выносит
#: «дерево правили во время прогона» (так было 5.12.2026: 953 из 953 поймано,
#: а итог отвергнут из-за своей же карты).
SKIP_FILES = {".mutation-lock", ".DS_Store", "mutation-map.json"}

ACCEPTED, REJECTED, WAIT = "accepted", "rejected", "wait"


class Stop(Exception):
    """Приёмка остановлена: код и причина одной фразой."""

    def __init__(self, code: int, why: str, wait: bool = False):
        super().__init__(why)
        self.code, self.why, self.wait = code, why, wait


# --------------------------------------------------------------------------
# пути и команды (подменяются переменными окружения — для тестов)
# --------------------------------------------------------------------------
def waves_path() -> Path:
    return Path(os.environ.get("SUPERSTACK_ACCEPT_WAVES")
                or ROOT / "data" / "waves.json")


def result_dir() -> Path:
    return Path(os.environ.get("SUPERSTACK_ACCEPT_DIR") or ROOT / ".gauntlet")


def command(kind: str, default: list) -> list:
    raw = os.environ.get("SUPERSTACK_ACCEPT_CMD_" + kind)
    if not raw:
        return default
    try:
        cmd = json.loads(raw)
    except ValueError:
        raise Stop(3, f"подмена команды {kind} не разобрана")
    if not (isinstance(cmd, list) and cmd and all(isinstance(x, str) for x in cmd)):
        raise Stop(3, f"подмена команды {kind} не список строк")
    return cmd


def gauntlet_cmd(*args: str) -> list:
    return [sys.executable, str(ROOT / "tools" / "gauntlet.py"), *args]


def sh(cmd: list, timeout: int) -> tuple:
    """(код, вывод). Прогон, который не состоялся, — код 124 или 127."""
    try:
        p = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True,
                           timeout=timeout,
                           env={**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1",
                                "NO_COLOR": "1", "PYTHONDONTWRITEBYTECODE": "1"})
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, "не завершилось вовремя"
    except OSError as e:
        return 127, str(e)


def json_of(out: str) -> "dict | None":
    """Первый объект JSON в выводе: планка печатает и текст, и объект."""
    start = out.find("{")
    while start != -1:
        try:
            d, _ = json.JSONDecoder().raw_decode(out[start:])
            if isinstance(d, dict):
                return d
        except ValueError:
            pass
        start = out.find("{", start + 1)
    return None


def gate_of(report: "dict | None", name: str) -> "dict | None":
    for g in (report or {}).get("gates") or []:
        if g.get("gate") == name:
            return g
    return None


# --------------------------------------------------------------------------
# отпечаток дерева
# --------------------------------------------------------------------------
def tree_fingerprint(root: Path = None) -> str:
    """Отпечаток всех файлов дерева. Любая правка даёт новый.

    Итог полной планки относится к тому дереву, с которого снят. Правка после
    прогона делает итог чужим: слово «принята» на нём было бы словами.
    """
    root = root or ROOT
    h = hashlib.sha256()
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            if name in SKIP_FILES or name.endswith(".pyc"):
                continue
            p = Path(dirpath) / name
            try:
                data = p.read_bytes()
            except OSError:
                continue
            h.update(str(p.relative_to(root)).encode("utf-8") + b"\0")
            h.update(hashlib.sha256(data).digest())
    return "sha256:" + h.hexdigest()


# --------------------------------------------------------------------------
# шаги волны
# --------------------------------------------------------------------------
def load_wave(n: int) -> tuple:
    """(id поломок без повторов, файлы тестов) волны N."""
    p = waves_path()
    try:
        if os.environ.get("SUPERSTACK_ACCEPT_WAVES") or p.is_file():
            data = json.loads(p.read_text("utf-8"))
        else:
            # Волна 6: список волн — каталог `data/waves/`, по файлу на волну.
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import registry
            data = registry.чисто(registry.прочитать(ROOT, "волны"))
            p = registry.место(ROOT, "волны")
    except (OSError, ValueError):
        raise Stop(2, f"нет читаемого {p.name}")
    except Exception as e:  # noqa: BLE001 — registry.Сбой: список прочитан не целиком
        raise Stop(2, f"список волн не прочитан: {e}")
    prefix = f"W{n}.S"
    steps = {k: v for k, v in data.items() if k.startswith(prefix)}
    if not steps:
        raise Stop(2, f"в {p.name} нет шагов волны {n}")
    muts, tests = [], []
    for rec in steps.values():
        muts += [m for m in rec.get("mutations") or [] if m not in muts]
        tests += [t for t in rec.get("tests") or [] if t not in tests]
    if not muts:
        raise Stop(1, f"у шагов волны {n} нет ни одной поломки")
    return muts, tests


def check_tests_exist(tests: list) -> None:
    gone = [t for t in tests if not (ROOT / t).is_file()]
    if gone:
        raise Stop(1, f"файл теста не найден: {gone[0]}")


# --------------------------------------------------------------------------
# замок
# --------------------------------------------------------------------------
def foreign_run() -> "str | None":
    """Чужой живой прогон на дереве, тем же замком, что держит планка."""
    spec = importlib.util.spec_from_file_location(
        "accept_wave_gauntlet", ROOT / "tools" / "gauntlet.py")
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    lock = os.environ.get("SUPERSTACK_ACCEPT_LOCK")
    if lock:
        g._lock = lambda: Path(lock)
    other = g._чужой_замок()
    if not other:
        return None
    return f"дерево держит чужой прогон ({other['кто']}), дождись его"


# --------------------------------------------------------------------------
# проверки по очереди
# --------------------------------------------------------------------------
def pytest_is_green() -> None:
    code, out = sh(command("PYTEST", [sys.executable, "-m", "pytest",
                                      "tests/", "-q"]), STEP_TIMEOUT)
    if code != 0:
        raise Stop(1, "тесты красные" if code not in (124, 127)
                   else "тесты не запустились")


def caught_mutations(gate: dict, expected: int) -> "str | None":
    """Причина, по которой выборка поломок не считается пойманной, или None.

    Пойманы, когда одновременно: ничего не выжило, выполнено ровно столько,
    сколько названо, статус `partial`. `fail` — поломка выжила; `unknown` —
    прогон не состоялся.
    """
    if gate.get("survived"):
        return f"поломка выжила: {gate['survived'][0].get('id', '?')}"
    if gate.get("status") != "partial":
        # «unknown» без причины ничего не объясняет: человек видел одно слово
        # статуса и шёл искать причину в выводе, который приёмка прятала.
        return (f"выборка поломок не пойманная (статус {gate.get('status')}): "
                f"{str(gate.get('detail') or 'причины нет')[:160]}")
    if gate.get("executed") != expected:
        return (f"выполнено поломок {gate.get('executed')} из {expected} "
                "названных")
    return None


def mutations_are_caught(ids: list) -> None:
    base = gauntlet_cmd("--gate", "мутации", "--json", "--mutation")
    code, out = sh(command("MUTATIONS", base) + [",".join(ids)], STEP_TIMEOUT)
    gate = gate_of(json_of(out), "мутации")
    if gate is None:
        raise Stop(1, "выборка поломок не измерена: нет ответа планки")
    why = caught_mutations(gate, len(ids))
    if why:
        raise Stop(1, why)


def quick_is_clean() -> None:
    code, out = sh(command("QUICK", gauntlet_cmd("--quick", "--json")),
                   STEP_TIMEOUT)
    report = json_of(out)
    if report is None:
        raise Stop(1, "быстрая планка не дала ответа")
    bad = [g for g in report.get("gates") or []
           if g.get("status") in ("fail", "unknown")]
    if bad:
        # Причина ворот печатается рядом со статусом: «unknown» без неё
        # отправлял человека читать вывод, которого приёмка не показывала.
        raise Stop(1, f"быстрая планка: {bad[0].get('gate')} — "
                   f"{bad[0].get('status')}: "
                   f"{str(bad[0].get('detail') or 'причины нет')[:160]}")


# --------------------------------------------------------------------------
# полная планка
# --------------------------------------------------------------------------
def result_file(n: int) -> Path:
    return result_dir() / f"accept-{n}.json"


def running_file(n: int) -> Path:
    return result_dir() / f"accept-{n}.running"


def pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def full_is_running(n: int) -> bool:
    try:
        pid = int(running_file(n).read_text("utf-8").split()[0])
    except (OSError, ValueError, IndexError):
        return False
    return pid_alive(pid)


def read_record(n: int) -> "dict | None":
    try:
        d = json.loads(result_file(n).read_text("utf-8"))
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) else None


def full_bar_state(rec: "dict | None", tree: str) -> str:
    """ACCEPTED, REJECTED или WAIT по итогу полной планки и дереву."""
    if rec is None:
        return WAIT
    if rec.get("tree") != tree:
        return WAIT
    return ACCEPTED if rec.get("done") is True else REJECTED


def start_full_in_background(n: int, local: "int | None" = None) -> None:
    """Запустить полную планку отдельным процессом и сразу вернуться.

    Вывод фонового прогона идёт в журнал `.gauntlet/accept-N.log`, а не в
    никуда: прежде планка шла 12 часов молча, и «ждёт» нельзя было отличить
    от «встало».
    """
    result_dir().mkdir(parents=True, exist_ok=True)
    how = ["--run-local", str(local)] if local else ["--run-full"]
    with open(log_file(n), "w", encoding="utf-8") as log:
        child = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), str(n), *how],
            cwd=str(ROOT), start_new_session=True, stdin=subprocess.DEVNULL,
            stdout=log, stderr=subprocess.STDOUT)
    running_file(n).write_text(f"{child.pid} {int(time.time())}\n", "utf-8")


def run_full_and_record(n: int) -> int:
    """Тело фонового процесса: прогнать планку, записать итог с отпечатком."""
    before = tree_fingerprint()
    code, out = sh(command("FULL", gauntlet_cmd("--json")), FULL_TIMEOUT)
    report = json_of(out) or {}
    after = tree_fingerprint()
    rec = {"wave": n, "done": bool(report.get("done")) and code == 0,
           "exit_code": code, "next": report.get("next", "нет ответа планки"),
           # Дерево правили во время прогона: итог не относится ни к одному.
           "tree": before if before == after else None,
           "at": int(time.time())}
    result_dir().mkdir(parents=True, exist_ok=True)
    tmp = result_dir() / f"accept-{n}.part"
    tmp.write_text(json.dumps(rec, ensure_ascii=False, indent=1), "utf-8")
    tmp.rename(result_file(n))
    try:
        running_file(n).unlink()
    except OSError:
        pass
    return 0


# --------------------------------------------------------------------------
# полная планка долями на этой машине
# --------------------------------------------------------------------------
#: Сколько долей по умолчанию. Полная планка идёт по одной поломке на одном
#: ядре: волна 1 заняла около 9 часов, волна 2 не уложилась и в 12 (прогон снят
#: по таймауту, итог «нет ответа планки»). Доли в ОДНОМ дереве всё равно шли
#: бы гуськом: замок `.mutation-lock` один на дерево. Поэтому каждая доля идёт
#: в своей одноразовой копии дерева, а вердикт выносит то же сведение, что и
#: в CI. Два ядра оставлены человеку: машина при этом его рабочая.
LOCAL_DEFAULT = max(2, min(12, (os.cpu_count() or 4) - 2))

#: Насколько уступать процессор: доли идут часами на рабочей машине человека.
LOCAL_NICE = 10

#: Как часто фоновая приёмка пишет ход в журнал.
LOCAL_TICK = 60


def shards_dir(n: int) -> Path:
    return result_dir() / f"accept-{n}-доли"


def log_file(n: int) -> Path:
    return result_dir() / f"accept-{n}.log"


def gate_names() -> list:
    """Имена всех ворот планки — из самой планки, а не списком здесь.

    Список, переписанный сюда руками, разошёлся бы с планкой при первых новых
    воротах, и приёмка долями приняла бы планку без них.
    """
    spec = importlib.util.spec_from_file_location(
        "accept_wave_gates", ROOT / "tools" / "gauntlet.py")
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    return [name for name, _ in g.GATES]


def copy_tree(dst: Path) -> None:
    """Одноразовая копия дерева для одной доли.

    Без того, что не относится к коду: истории git, итогов прошлых приёмок,
    кэшей и чужого замка. Замок из рабочего дерева, попав в копию, объявил бы
    её занятой, и доля отказалась бы мерить.
    """
    def skip(where, names):
        out = {n for n in names if n in SKIP_FILES or n.endswith(".pyc")}
        for n in names:
            p = Path(where) / n
            # `.git` у рабочей копии ветки — файл-указатель, его копия ничего
            # не весит; каталог `.git` основной копии — сотни мегабайт на долю.
            if n in SKIP_DIRS and (n != ".git" or p.is_dir()):
                out.add(n)
        return out
    shutil.copytree(ROOT, dst, ignore=skip, symlinks=True)
    # Карту «поломка → поймавшие тесты» отпечаток не считает (см. SKIP_FILES),
    # но доле она нужна: без нее каждая поломка гоняет весь набор тестов, и
    # планка идет часами вместо минут (так было 6.12.2026: 8 долей, 70 поломок
    # в час). Тест из карты не поймал поломку — доля сама гоняет весь набор,
    # поэтому карта ускоряет, но не ослабляет проверку.
    карта = ROOT / "data" / "mutation-map.json"
    if карта.is_file():
        (dst / "data").mkdir(parents=True, exist_ok=True)
        shutil.copy2(карта, dst / "data" / "mutation-map.json")


def gate_report(out: str) -> list:
    """Ворота из отчёта планки, которые действительно мерились.

    Быстрая планка перечисляет и пропущенные ворота (`skipped`): взять их как
    есть значило бы принять «не мерил» за ответ.
    """
    return [g for g in (json_of(out) or {}).get("gates") or []
            if g.get("status") != "skipped"]


def local_verdict(others: list, merge: "dict | None", names: list,
                  before: str, after: str) -> tuple:
    """(взята ли планка, причина одной фразой) для прогона долями.

    Планка взята, только когда ВСЕ её ворота зелёные: сведённые доли закрывают
    одни мутации, остальные ворота мерятся отдельно на исходном дереве. Сведение
    само по себе вердикта по планке не даёт — без остальных ворот это выборка.
    """
    if "мутации" not in names or len(names) < 2:
        # Пустой список ворот иначе проходит проверку ниже без единой итерации.
        return False, "список ворот планки не получен"
    if before != after:
        return False, "дерево правили во время прогона — итог не про это дерево"
    if (merge or {}).get("status") != "pass":
        detail = str((merge or {}).get("detail") or "нет ответа сведения")
        return False, f"мутации не сведены: {detail[:200]}"
    by_name = {g.get("gate"): g for g in others}
    for name in names:
        if name == "мутации":
            continue
        g = by_name.get(name)
        if g is None:
            return False, f"ворота «{name}» не измерены"
        if g.get("status") != "pass":
            return False, (f"ворота «{name}» — {g.get('status')}: "
                           f"{str(g.get('detail') or '')[:200]}")
    return True, "планка взята: доли сведены, остальные ворота зелёные"


def local_progress(n: int) -> "str | None":
    """Ход прогона долями одной строкой: сколько долей готово и сколько поломок.

    Раньше фоновая планка молчала часами: вывод уходил в никуда, и «ждёт» не
    отличалось от «встало».
    """
    files = sorted(shards_dir(n).glob("доля-*.json"))
    if not files:
        return None
    done = executed = 0
    total = None
    for f in files:
        try:
            d = json.loads(f.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        executed += int(d.get("executed") or 0)
        total = d.get("registry_total") or total
        done += d.get("status") not in (None, "running")
    of = len(files)
    line = f"долей готово {done} из {of}, поломок проверено {executed}"
    return line + (f" из {total}" if total else "")


def shard_cmd(copy: Path, i: int, k: int, progress: Path) -> list:
    base = [sys.executable, str(copy / "tools" / "gauntlet.py")]
    return command("SHARD", base) + [
        "--gate", "мутации", "--json", "--shard", f"{i}/{k}",
        "--progress", str(progress)]


def _nice() -> None:
    try:
        os.nice(LOCAL_NICE)
    except (AttributeError, OSError):
        pass


def run_local_and_record(n: int, k: int) -> int:
    """Тело фонового процесса: доли в копиях, остальные ворота, сведение, итог."""
    before = tree_fingerprint()
    out = shards_dir(n)
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="superstack-доли-"))
    env = {**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1", "NO_COLOR": "1",
           "PYTHONDONTWRITEBYTECODE": "1"}
    procs, others, merge, names = [], [], None, []
    try:
        for i in range(1, k + 1):
            copy = work / f"копия-{i:02d}"
            copy_tree(copy)
            procs.append(subprocess.Popen(
                shard_cmd(copy, i, k, out / f"доля-{i:02d}.json"),
                cwd=str(copy), env=env, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                preexec_fn=_nice if os.name == "posix" else None))
        print(f"запущено долей: {k}", flush=True)
        # Остальные ворота мерятся на исходном дереве, пока идут доли: им не
        # нужен замок копий, а мутации идут не здесь.
        quick = gate_report(sh(command("QUICK", gauntlet_cmd("--quick", "--json")),
                               STEP_TIMEOUT)[1])
        herm = gate_report(sh(command("HERMETIC", gauntlet_cmd(
            "--gate", "герметичность", "--json")), STEP_TIMEOUT)[1])
        others = [g for g in quick if g.get("gate") != "герметичность"] + \
            [g for g in herm if g.get("gate") == "герметичность"]
        print("остальные ворота: " + ", ".join(
            f"{g.get('gate')} {g.get('status')}" for g in others), flush=True)
        start = last = time.monotonic()
        while any(p.poll() is None for p in procs):
            if time.monotonic() - start > FULL_TIMEOUT:
                for p in procs:
                    p.kill()
                break
            time.sleep(1)
            # Проверка раз в секунду, запись в журнал раз в минуту: короткий
            # прогон не ждёт лишнюю минуту, а журнал не разрастается.
            if time.monotonic() - last >= LOCAL_TICK:
                last = time.monotonic()
                print(local_progress(n) or "доли ещё не отчитались", flush=True)
        report = out.parent / f"accept-{n}-другие.json"
        report.write_text(json.dumps({"gates": others}, ensure_ascii=False),
                          "utf-8")
        _, merged = sh(command("MERGE", gauntlet_cmd("--merge")) + [
            str(out), "--other-gates", str(report), "--json"], STEP_TIMEOUT)
        merge = json_of(merged)
        print(f"сведение: {(merge or {}).get('status')} — "
              f"{(merge or {}).get('detail')}", flush=True)
        names = gate_names()
    except Exception as e:  # noqa: BLE001 — сорванный прогон пишется итогом
        print(f"прогон долями сорвался: {type(e).__name__}: {e}", flush=True)
    finally:
        for p in procs:
            if p.poll() is None:
                p.kill()
        shutil.rmtree(work, ignore_errors=True)
    after = tree_fingerprint()
    done, why = local_verdict(others, merge, names, before, after)
    print(why, flush=True)
    rec = {"wave": n, "done": done, "exit_code": 0 if done else 1, "next": why,
           "tree": before if before == after else None, "at": int(time.time()),
           "source": "local", "shards": k}
    tmp = result_dir() / f"accept-{n}.part"
    tmp.write_text(json.dumps(rec, ensure_ascii=False, indent=1), "utf-8")
    tmp.rename(result_file(n))
    try:
        running_file(n).unlink()
    except OSError:
        pass
    return 0


def mutations_in_copies(ids: list, k: int) -> None:
    """Выборка поломок волны в K копиях дерева, по своему куску в каждой.

    Выборка шла гуськом в рабочем дереве: у волны 2 это 54 поломки, по
    полторы-две минуты на каждую, больше двух часов до того, как приёмка
    вообще дойдёт до полной планки. Куски не пересекаются и вместе дают всю
    выборку; каждый кусок обязан быть пойман целиком, тем же правилом, что и
    выборка в одном дереве.
    """
    chunks = [c for c in (ids[j::k] for j in range(k)) if c]
    work = Path(tempfile.mkdtemp(prefix="superstack-выборка-"))
    env = {**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1", "NO_COLOR": "1",
           "PYTHONDONTWRITEBYTECODE": "1"}
    procs = []
    try:
        for j, chunk in enumerate(chunks, 1):
            copy = work / f"копия-{j:02d}"
            copy_tree(copy)
            base = [sys.executable, str(copy / "tools" / "gauntlet.py"),
                    "--gate", "мутации", "--json", "--mutation"]
            procs.append((chunk, subprocess.Popen(
                command("MUTATIONS", base) + [",".join(chunk)], cwd=str(copy),
                env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True,
                preexec_fn=_nice if os.name == "posix" else None)))
        for chunk, p in procs:
            try:
                out = p.communicate(timeout=STEP_TIMEOUT)[0] or ""
            except subprocess.TimeoutExpired:
                raise Stop(1, "выборка поломок не измерена: не завершилась вовремя")
            gate = gate_of(json_of(out), "мутации")
            if gate is None:
                raise Stop(1, "выборка поломок не измерена: нет ответа планки")
            why = caught_mutations(gate, len(chunk))
            if why:
                raise Stop(1, why)
    finally:
        for _, p in procs:
            if p.poll() is None:
                p.kill()
        shutil.rmtree(work, ignore_errors=True)


def merged_full_bar(folder: str) -> str:
    """Итог полной планки по сведению долей, которое сделал CI."""
    base = gauntlet_cmd("--merge")
    code, out = sh(command("MERGE", base) + [folder], STEP_TIMEOUT)
    status = (json_of(out) or {}).get("status")
    if status == "pass":
        return ACCEPTED
    if status == "fail":
        raise Stop(1, "сведение долей не прошло")
    return WAIT


def full_bar(n: int, merge: "str | None", start: bool,
             local: "int | None" = None) -> str:
    if merge:
        return merged_full_bar(merge)
    state = full_bar_state(read_record(n), tree_fingerprint())
    if state == REJECTED:
        rec = read_record(n) or {}
        raise Stop(1, f"полная планка не взята: {rec.get('next', 'нет причины')}")
    if state == WAIT and (start or local) and not full_is_running(n):
        start_full_in_background(n, local)
    return state


# --------------------------------------------------------------------------
# общий порядок
# --------------------------------------------------------------------------
def waiting(n: int) -> str:
    """Строка «ждёт» с ходом прогона долями, если он есть."""
    ход = local_progress(n)
    return f"Волна {n} ждёт полную планку" + (f" ({ход})" if ход else "")


def accept_fast(n: int, copies: int) -> tuple:
    """(код, строка) приёмки на быстрых воротах. Минуты, а не часы."""
    import release_check
    t0 = time.monotonic()
    try:
        muts, tests = load_wave(n)
        check_tests_exist(tests)
        beda = foreign_run()
        if beda:
            raise Stop(2, beda)
        до = tree_of_gauntlet()
        try:
            release_check.быстрая_планка("auto")
            ids, _ = release_check.поломки_правки(release_check.база_по_умолчанию())
            ids += [m for m in muts if m not in ids]
            release_check.поломки_в_копиях(ids, copies, до, "auto")
        except release_check.Стоп as s:
            raise Stop(s.код, s.почему)
        if tree_of_gauntlet() != до:
            raise Stop(1, "дерево правили во время приёмки")
    except Stop as s:
        return s.code, f"Волна {n} не принята: {s.why}"
    return 0, (f"Волна {n} принята на быстрых воротах за "
               f"{(time.monotonic() - t0) / 60:.0f} мин: поломок проверено {len(ids)}")


def tree_of_gauntlet() -> str:
    spec = importlib.util.spec_from_file_location(
        "accept_wave_fp", ROOT / "tools" / "gauntlet.py")
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    return g.tree_fingerprint()


def accept(n: int, merge: "str | None", start: bool,
           local: "int | None" = None) -> tuple:
    """(код, строка)."""
    try:
        muts, tests = load_wave(n)
        check_tests_exist(tests)
        beda = foreign_run()
        if beda:
            raise Stop(2, beda)
        if full_is_running(n):
            return 2, waiting(n)
        pytest_is_green()
        if local:
            mutations_in_copies(muts, local)
        else:
            mutations_are_caught(muts)
        quick_is_clean()
        state = full_bar(n, merge, start, local)
    except Stop as s:
        return s.code, f"Волна {n} не принята: {s.why}"
    if state == ACCEPTED:
        return 0, f"Волна {n} принята"
    return 2, waiting(n)


def usage(why: str) -> int:
    print(f"НЕ УДАЛОСЬ: {why}. Вызов: accept_wave.py N [--json] "
          "[--merge <папка с долями>] [--full] [--local [K]]", file=sys.stderr)
    return 3


def main(argv: list) -> int:
    known = {"--json", "--merge", "--full", "--run-full", "--local",
             "--run-local", "--fast"}
    stray = [a for a in argv if a.startswith("--") and a not in known]
    if stray:
        return usage(f"неизвестный флаг {stray[0]}")
    merge, local, rest, i = None, None, [], 0
    while i < len(argv):
        a = argv[i]
        if a == "--merge":
            if i + 1 >= len(argv) or argv[i + 1].startswith("--"):
                return usage("после --merge нужна папка")
            merge, i = argv[i + 1], i + 2
            continue
        if a in ("--local", "--run-local"):
            nxt = argv[i + 1] if i + 1 < len(argv) else ""
            # Число долей идёт после номера волны: «2 --local 6». Цифра перед
            # номером волны была бы неотличима от самого номера.
            if rest and nxt.isdigit():
                local, i = int(nxt), i + 2
            elif a == "--run-local":
                return usage("после --run-local нужно число долей")
            else:
                local, i = LOCAL_DEFAULT, i + 1
            if not 1 <= local <= 64:
                return usage(f"долей не бывает {local}")
            continue
        if not a.startswith("--"):
            rest.append(a)
        i += 1
    if len(rest) != 1 or not rest[0].isdigit():
        return usage("нужен один номер волны")
    n = int(rest[0])
    if "--run-full" in argv:
        return run_full_and_record(n)
    if "--run-local" in argv:
        return run_local_and_record(n, local)
    if "--fast" in argv:
        sys.path.insert(0, str(ROOT / "tools"))
        import release_check
        code, line = accept_fast(n, local or release_check.КОПИЙ)
    else:
        code, line = accept(n, merge, "--full" in argv, local)
    if "--json" in argv:
        print(json.dumps({"wave": n, "code": code, "line": line},
                         ensure_ascii=False))
    else:
        print(line)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
