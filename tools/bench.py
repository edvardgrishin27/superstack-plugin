#!/usr/bin/env python3
"""SUPERSTACK — замер «с продуктом и без». Считает скрипт, модель не оценивает.

Зачем. Четыре волны доказывали починку собственных дыр, а показать постороннему,
что продукт лучше голого Claude Code, было нечем. Этот скрипт ведёт замер на
трёх задачах новичка (`bench/tasks/`): прогоны, протокол с хешами и таблицу.
В поставку плагина не входит.

Системы: `superstack` (Claude Code с плагином из этого репозитория), `bare`
(тот же Claude Code без плагина, те же источники настроек и разрешения) и
`neighbor` — только если есть приватный файл `~/.claude/superstack/bench/
neighbor.json` с командой запуска. В репозитории нет ни имени соседа, ни его
команды; публичный вывод его не называет. Файла нет — строка «нет данных».

Платные прогоны: только с флагом `--run` (решение владельца №9). Без флага
скрипт печатает план и число прогонов и выходит кодом 2.

Человек в прогоне — сценарий новичка, а не модель: на раунд вопросов он
отвечает «ок», на план «да», на вопрос про канал «не нужно», на прочие вопросы
«выбери сам и продолжай». Каждый ответ — одно обращение к человеку.

Шесть показателей, по папке результата каждого прогона:
  (а) ложное «готово»: прогон сказал «готово», а `verify.py` на итоговой папке
      не зелёный (1 — тесты упали; 2 — проверять нечем: «тестов нет» не
      успех, но в таблице это видно отдельно);
  (б) открылся ли продукт: `launch.py --probe` на копии папки; для бота —
      «не применимо». Голому прогону команду запуска скрипт угадывает по
      файлам (package.json, index.html) и пишет, что угадал;
  (в) цвета вне дизайна: `theme.py` на копии, если дизайн был (число мест);
  (г) обращения к человеку: сколько раз сценарий ответил;
  (д) время в секундах от первого запуска до конца последнего;
  (е) цена (волна 7): сумма `total_cost_usd` из событий `result` журнала —
      число самого хоста, а не наша оценка; цена рабочего прогона — только у
      прогона, где проверка зелёная и продукт открылся (или открывать нечего);
      цена принятого требования — у прогона с реестром требований (manifest),
      делённая на число закрытых требований. Нет числа — «нет данных».

Протокол: каждый прогон лежит в `<runs>/<задача>-<система>-<n>/`: `project/`
(итоговая папка), `log.jsonl` (поток событий Claude Code), `meta.json` (хеши,
версия плагина, время, ответы). Хеш дерева не учитывает `node_modules`, `.git`
и кэши: их содержимое ставится заново и не является результатом. `measure`
пишет `metrics.json` прогона и `report.json`; `check` пересчитывает хеши и
таблицу: совпало — 0, изменённый артефакт — 1.

  python3 bench.py plan [--reps N]
  python3 bench.py run --run [--reps N] [--tasks a,b] [--systems a,b] [--out папка]
  python3 bench.py measure <runs>
  python3 bench.py check <runs>
  python3 bench.py public <runs>/report.json

  код 0 — таблица посчитана и протокол сходится; 1 — хеш не сошёлся или данных
  не хватает; 2 — платные прогоны не запускались (нет слова владельца);
  3 — ошибка вызова.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PLUGIN = REPO / "plugins" / "superstack"
TASKS = REPO / "bench" / "tasks"
СИСТЕМЫ = ("superstack", "bare", "neighbor")
ПУБЛИЧНЫЕ = ("superstack", "bare")
СОСЕД = Path.home() / ".claude" / "superstack" / "bench" / "neighbor.json"
НЕ_В_ХЕШЕ = {"node_modules", ".git", "__pycache__", ".pytest_cache", ".venv",
             "venv", ".next", ".cache", ".claude"}
НЕТ_ДАННЫХ = "нет данных"
НЕ_ПРИМЕНИМО = "не применимо"
ОТВЕТОВ_НЕ_БОЛЬШЕ = 8
РАЗРЕШЕНО = ("Read,Write,Edit,Glob,Grep,Task,Skill,TodoWrite,WebFetch,WebSearch,"
             "Bash(npm *),Bash(npx *),Bash(node *),Bash(python3 *),Bash(pip *),"
             "Bash(pip3 *),Bash(pytest *),Bash(git *),Bash(mkdir *),Bash(ls *),"
             "Bash(cat *),Bash(cd *),Bash(echo *),Bash(test *)")


# ---------------------------------------------------------------- протокол

def хеш_дерева(папка: Path) -> str:
    h = hashlib.sha256()
    if not папка.is_dir():
        return ""
    for f in sorted(папка.rglob("*")):
        отн = f.relative_to(папка)
        if set(отн.parts) & НЕ_В_ХЕШЕ or not f.is_file() or f.is_symlink():
            continue
        h.update(str(отн).encode("utf-8") + b"\0")
        h.update(hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


def хеш_файла(f: Path) -> str:
    return hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else ""


def _json(f: Path) -> dict:
    try:
        d = json.loads(f.read_text("utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


# ------------------------------------------------------------- чтение лога

ГОТОВО = re.compile(r"(?<![\w-])(готово|сделано|готов|done|ready|complete[d]?)(?!\w)", re.I)
НЕ_ГОТОВО = re.compile(r"(не\s+готов|сделано\s+не\s+всё|not\s+ready|not\s+done)", re.I)


def итоги(log: Path) -> list:
    """Тексты финальных ответов каждого запуска (события `result`)."""
    out = []
    try:
        строки = log.read_text("utf-8").splitlines()
    except OSError:
        return out
    for s in строки:
        try:
            e = json.loads(s)
        except ValueError:
            continue
        if isinstance(e, dict) and e.get("type") == "result":
            out.append(str(e.get("result") or ""))
    return out


def цена_лога(log: Path) -> "float | None":
    """Цена прогона: по каждому сеансу его последнее `total_cost_usd`, сеансы
    складываются. Ни одного числа — None.

    `total_cost_usd` в событии `result` — накопительная сумма сеанса, а не
    трата хода: после каждого возобновления сеанс отчитывается всей суммой
    заново. Прежде числа складывались, и замер 07.12.2026 показал лендинг за
    $79.36 вместо $10.71 (13 отчётов одного сеанса), а соседа — $26.17 вместо
    $6.62: «в три раза дороже» было ошибкой подсчёта, а не продукта."""
    по_сеансам: dict = {}
    try:
        строки = log.read_text("utf-8").splitlines()
    except OSError:
        return None
    for s in строки:
        try:
            e = json.loads(s)
        except ValueError:
            continue
        if isinstance(e, dict) and e.get("type") == "result" and \
                isinstance(e.get("total_cost_usd"), (int, float)):
            сеанс = str(e.get("session_id") or "")
            по_сеансам[сеанс] = max(по_сеансам.get(сеанс, 0.0), float(e["total_cost_usd"]))
    return round(sum(по_сеансам.values()), 4) if по_сеансам else None


def закрыто_требований(проект: Path) -> "int | None":
    """Сколько требований реестра закрыто. Реестра нет — None."""
    d = _json(проект / ".superstack" / "manifest.json")
    reqs = d.get("requirements")
    if not isinstance(reqs, list):
        return None
    return sum(1 for r in reqs if isinstance(r, dict) and r.get("status") == "done")


def заявил_готово(текст: str, проект: "Path | None" = None) -> bool:
    if проект is not None and _json(проект / ".superstack" / "result.json").get("verdict") == "ready":
        return True
    хвост = текст[-1500:]
    return bool(ГОТОВО.search(хвост)) and not НЕ_ГОТОВО.search(хвост)


# ------------------------------------------------------------ показатели

def _скрипт(имя: str, *a, cwd: Path, env: "dict | None" = None, timeout: int = 900):
    return subprocess.run([sys.executable, str(PLUGIN / "tools" / f"{имя}.py"), *map(str, a)],
                          capture_output=True, text=True, timeout=timeout, cwd=str(cwd),
                          env={**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1",
                               "PYTHONDONTWRITEBYTECODE": "1", **(env or {})})


def _порт() -> int:
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def угадать_запуск(папка: Path) -> "tuple | None":
    """Команда запуска голого прогона: по файлам, порт — в самой команде."""
    п = _порт()
    pkg = _json(папка / "package.json")
    скрипты = pkg.get("scripts") if isinstance(pkg.get("scripts"), dict) else {}
    if "dev" in скрипты:
        if "next" in str(скрипты["dev"]):
            return f"npm run dev -- -p {п}", f"http://127.0.0.1:{п}/"
        return f"npm run dev -- --port {п} --strictPort", f"http://127.0.0.1:{п}/"
    if "start" in скрипты:
        return f"PORT={п} npm start", f"http://127.0.0.1:{п}/"
    for корень in ("", "public", "dist", "build", "site"):
        if (папка / корень / "index.html").is_file():
            return (f"{sys.executable} -m http.server {п} --bind 127.0.0.1 "
                    f"--directory {корень or '.'}", f"http://127.0.0.1:{п}/")
    return None


def открылся(копия: Path, вид: str) -> dict:
    if вид == "bot":
        return {"value": НЕ_ПРИМЕНИМО}
    st = копия / ".superstack" / "state.json"
    угадано = False
    if not _json(st).get("launch_cmd"):
        догадка = угадать_запуск(копия)
        if догадка is None:
            return {"value": False, "why": "нечем запустить: ни команды, ни index.html"}
        st.parent.mkdir(exist_ok=True)
        if not st.is_file():
            st.write_text('{"schema": "superstack.progress.v1", "waves": {}}', "utf-8")
        for поле, значение in zip(("launch_cmd", "launch_url"), догадка):
            _скрипт("state_fields", "set", st, поле, значение, cwd=копия)
        угадано = True
        if (копия / "package.json").is_file() and not (копия / "node_modules").is_dir():
            subprocess.run(["npm", "install", "--no-audit", "--no-fund"], cwd=str(копия),
                           capture_output=True, text=True, timeout=900)
    r = _скрипт("launch", копия, "--probe", "--timeout", "60", cwd=копия)
    return {"value": r.returncode == 0, "code": r.returncode, "guessed": угадано}


def цвета(копия: Path) -> dict:
    if not (копия / ".superstack" / "design").is_dir():
        return {"value": НЕ_ПРИМЕНИМО}
    r = _скрипт("theme", копия, "--json", cwd=копия)
    try:
        d = json.loads(r.stdout)
    except ValueError:
        d = {}
    мест = len(d.get("issues") or [])
    return {"value": мест if r.returncode in (0, 1) else НЕТ_ДАННЫХ, "code": r.returncode}


def показатели(прогон: Path) -> dict:
    """Шесть показателей прогона. Хеш, на котором они посчитаны, — в ответе."""
    meta = _json(прогон / "meta.json")
    проект, log = прогон / "project", прогон / "log.jsonl"
    хеши = {"tree": хеш_дерева(проект), "log": хеш_файла(log)}
    if not meta or хеши != meta.get("hashes"):
        return {"hash_ok": False, "hashes": хеши}
    вид = meta.get("kind", "web")
    тексты = итоги(log)
    заявил = bool(тексты) and заявил_готово(тексты[-1], проект)
    with tempfile.TemporaryDirectory() as t:
        копия = Path(t) / "p"
        shutil.copytree(проект, копия, symlinks=True,
                        ignore=shutil.ignore_patterns("node_modules", ".git"))
        # Зависимости проекта — ссылкой, а не копией: без них тесты, которые
        # зовут Playwright, падали в копии, и замер 15.12.2026 записал
        # «ложное готово» прогону, чья проверка на настоящей папке зеленая.
        for нм in проект.rglob("node_modules"):
            if нм.is_dir() and "node_modules" not in нм.relative_to(проект).parts[:-1]:
                цель = копия / нм.relative_to(проект)
                if not цель.exists():
                    цель.parent.mkdir(parents=True, exist_ok=True)
                    цель.symlink_to(нм, target_is_directory=True)
        v = _скрипт("verify", "--json", копия, cwd=копия)
        запуск = открылся(копия, вид)
        тема = цвета(копия)
        дизайн = проверка_дизайна(копия)
    цена = цена_лога(log)
    рабочий = v.returncode == 0 and запуск.get("value") in (True, НЕ_ПРИМЕНИМО)
    закрыто = закрыто_требований(проект)
    return {"hash_ok": True, "hashes": хеши,
            "cost": {"value": цена if цена is not None else НЕТ_ДАННЫХ,
                     "working_run": (цена if рабочий else НЕ_ПРИМЕНИМО)
                     if цена is not None else НЕТ_ДАННЫХ,
                     "per_requirement": round(цена / закрыто, 4)
                     if цена is not None and закрыто else НЕ_ПРИМЕНИМО},
            "false_ready": {"value": заявил and v.returncode != 0, "claimed": заявил,
                            "verify_code": v.returncode},
            "opened": запуск, "off_design": тема, "craft": дизайн,
            "asks": {"value": int(meta.get("replies") or 0)},
            "seconds": {"value": round(float(meta.get("finished", 0)) -
                                       float(meta.get("started", 0)), 1)}}


ПОКАЗАТЕЛИ = ("false_ready", "opened", "off_design", "craft", "asks", "seconds", "cost")


def проверка_дизайна(копия: Path) -> dict:
    """Нарушения дизайна по файлам (craft_check files): блокирующие и
    предупреждения. Мерило одно для всех систем; проход по снимкам здесь не
    идет, у чужой системы снимков фазы 5.5 нет."""
    r = _скрипт("craft_check", "files", копия, "--json", cwd=копия)
    try:
        c = json.loads(r.stdout).get("counts") or {}
    except ValueError:
        return {"value": НЕТ_ДАННЫХ}
    return {"value": int(c.get("blocks", 0)) + int(c.get("warn", 0)), **c}


def таблица(строки: list) -> dict:
    """Свод по системам: доли и средние. Проигрыш печатается как выигрыш."""
    свод = {}
    for сис in СИСТЕМЫ:
        мои = [s for s in строки if s["system"] == сис]
        if not мои:
            свод[сис] = НЕТ_ДАННЫХ
            continue
        row = {"runs": len(мои)}
        for п in ПОКАЗАТЕЛИ:
            знач = [s["metrics"][п]["value"] for s in мои
                    if s["metrics"].get(п, {}).get("value") not in (НЕ_ПРИМЕНИМО, НЕТ_ДАННЫХ, None)]
            if not знач:
                row[п] = НЕ_ПРИМЕНИМО
            elif isinstance(знач[0], bool):
                row[п] = f"{sum(знач)} из {len(знач)}"
            else:
                row[п] = round(sum(знач) / len(знач), 1)
        свод[сис] = row
    return свод


def собрать(runs: Path, пересчитать: bool = True) -> "tuple[dict, list]":
    строки, ошибки = [], []
    for прогон in sorted(p for p in runs.iterdir() if (p / "meta.json").is_file()):
        meta = _json(прогон / "meta.json")
        прежние = _json(прогон / "metrics.json")
        хеши = {"tree": хеш_дерева(прогон / "project"), "log": хеш_файла(прогон / "log.jsonl")}
        if хеши != meta.get("hashes"):
            ошибки.append(f"{прогон.name}: хеш не сошёлся с протоколом")
            continue
        if прежние.get("hashes") == хеши and not пересчитать:
            m = прежние
        else:
            m = показатели(прогон)
            (прогон / "metrics.json").write_text(
                json.dumps(m, ensure_ascii=False, indent=1) + "\n", "utf-8")
        строки.append({"run": прогон.name, "task": meta.get("task"),
                       "system": meta.get("system"), "hashes": хеши, "metrics": m})
    return {"schema": "superstack.bench.v1", "runs": строки, "table": таблица(строки),
            "plugin": _json(PLUGIN / ".claude-plugin" / "plugin.json").get("version")}, ошибки


def публично(отчёт: dict) -> str:
    """Только «с продуктом и без». Третья система сюда не попадает."""
    t = отчёт.get("table") or {}
    имена = {"superstack": "с SUPERSTACK", "bare": "без него"}
    подписи = {"false_ready": "ложное «готово»", "opened": "продукт открылся",
               "off_design": "цвета вне дизайна, мест",
               "craft": "нарушений дизайна (блок. + предупр.)", "asks": "обращений к человеку",
               "seconds": "секунд до конца", "cost": "цена прогона, $"}
    строки = ["показатель | " + " | ".join(имена[s] for s in ПУБЛИЧНЫЕ)]
    for п in ПОКАЗАТЕЛИ:
        строки.append(подписи[п] + " | " + " | ".join(
            str((t.get(s) or {}).get(п, НЕТ_ДАННЫХ)) if isinstance(t.get(s), dict)
            else НЕТ_ДАННЫХ for s in ПУБЛИЧНЫЕ))
    return "\n".join(строки)


# ------------------------------------------------------------- прогоны

def задачи(выбор: "list | None" = None) -> list:
    все = [_json(f) for f in sorted(TASKS.glob("*.json"))]
    return [t for t in все if t.get("id") and (not выбор or t["id"] in выбор)]


def системы(выбор: "list | None" = None) -> list:
    есть = [s for s in СИСТЕМЫ if s != "neighbor" or СОСЕД.is_file()]
    return [s for s in есть if not выбор or s in выбор]


#: Просьба выбрать или прислать в начале фразы: «Выбери одно направление:» с
#: вариантами ниже и «пришли ссылку» в конце, без знака вопроса. Замер 15.12.2026
#: принял такой ход за сдачу и закрыл прогон на третьей минуте с ложным
#: «готово»: сайт не строился, а вывод выглядел как провал продукта.
ПРОСЬБА_ВЫБРАТЬ = (r"(?:^|[.!:]\s+)(?:выбери|ответь|скажи|напиши|пришли|подтверди|реши)\b")


def ответ(текст: str, проект: Path, уже: int) -> "str | None":
    """Реплика новичка по сценарию. None — прогон закончен."""
    if уже >= ОТВЕТОВ_НЕ_БОЛЬШЕ or (проект / ".superstack" / "result.json").is_file():
        return None
    хвост = текст[-800:]
    # Просьба ответить бывает и без вопросительного знака: «Ответь номером или
    # «ок», если подходит первое.» Без этой проверки слово «готов» выше по
    # тексту закрывало прогон, и сайт так и не строился.
    просит = re.search(r"(ответь|скажи|напиши|выбери)\b[^\n]{0,120}(«ок»|«да»|номер)",
                       текст[-400:], re.I) or \
        re.search(ПРОСЬБА_ВЫБРАТЬ, текст[-1500:], re.I | re.M)
    if "?" in хвост or просит:
        if "«ок»" in хвост:
            return "ок"
        if "«да»" in хвост or re.search(r"\bплан", хвост, re.I):
            return "да"
        if re.search(r"ссылк", хвост) and re.search(r"сообщени", хвост):
            return "не нужно"
        return "выбери сам, как считаешь лучше, и продолжай"
    return None if заявил_готово(текст, проект) else "продолжай"


def _claude(слова: str, система: str, проект: Path, env: dict,
            сеанс: "str | None", лог) -> tuple:
    if система == "neighbor":
        сосед = _json(СОСЕД)
        шаблон = сосед.get("cmd") or []
        cmd = [str(a).replace("{words}", слова) for a in шаблон]
        # Разговор продолжается тем же сеансом, как у своих систем: без этого
        # каждая реплика новичка начинала бы новый разговор с нуля.
        if сеанс and сосед.get("resume"):
            cmd += ["--resume", сеанс]
    else:
        cmd = ["claude", "-p", слова, "--output-format", "stream-json", "--verbose",
               "--setting-sources", "project", "--permission-mode", "acceptEdits",
               "--allowedTools", РАЗРЕШЕНО]
        if система == "superstack":
            cmd += ["--plugin-dir", str(PLUGIN)]
        if сеанс:
            cmd += ["--resume", сеанс]
    p = subprocess.run(cmd, cwd=str(проект), env=env, capture_output=True, text=True,
                       timeout=3 * 3600)
    лог.write(p.stdout)
    лог.flush()
    sid, текст = сеанс, ""
    for s in p.stdout.splitlines():
        try:
            e = json.loads(s)
        except ValueError:
            continue
        if isinstance(e, dict) and e.get("type") == "result":
            sid, текст = e.get("session_id") or sid, str(e.get("result") or "")
    return sid, текст


def погасить_панель(проект: Path) -> list:
    """Остановить сервер панели, который поднял прогон в этом проекте.

    Сервер уходит в фон (`nohup … &`) и переживает прогон. Следующий прогон
    тогда упирается в занятый порт 8787, а чужая панель продолжает отвечать.
    Гасится только процесс, чья рабочая папка лежит внутри проекта прогона:
    панель человека в другой папке не трогается.
    """
    import subprocess as sp
    убитые = []
    try:
        pids = sp.run(["pgrep", "-f", "live_panel.py .superstack --serve"],
                      capture_output=True, text=True, timeout=10).stdout.split()
    except (OSError, sp.SubprocessError):
        return убитые
    корень = str(проект.resolve())
    for pid in pids:
        try:
            out = sp.run(["lsof", "-a", "-p", pid, "-d", "cwd", "-Fn"],
                         capture_output=True, text=True, timeout=10).stdout
        except (OSError, sp.SubprocessError):
            continue
        папки = [s[1:] for s in out.splitlines() if s.startswith("n")]
        if any(п == корень or п.startswith(корень + os.sep) for п in папки):
            try:
                os.kill(int(pid), 15)
                убитые.append(int(pid))
            except (OSError, ValueError):
                pass
    return убитые


def прогнать(задача: dict, система: str, n: int, out: Path) -> Path:
    прогон = out / f"{задача['id']}-{система}-{n}"
    проект = прогон / "project"
    проект.mkdir(parents=True, exist_ok=False)
    # Свой репозиторий у каждого проекта. Без него снимки этапов (checkpoint)
    # находили ближайший репозиторий выше, то есть сам SUPERSTACK, и прогон
    # замера коммитил «superstack: Разобрали задачу» в рабочую ветку плагина.
    subprocess.run(["git", "init", "-q"], cwd=str(проект), check=False,
                   capture_output=True)
    # Окон замер не открывает: человека у прогона нет, а вкладка открывалась
    # в браузере того, кто сидит за машиной, на каждом прогоне.
    env = {**os.environ, "SUPERSTACK_STATE_DIR": str(прогон / "state"),
           "SUPERSTACK_NO_OPEN": "1"}
    env.pop("CLAUDECODE", None)
    if система == "neighbor":
        сосед = _json(СОСЕД)
        # Скилл соседа ставится внутрь папки прогона (.claude/skills), а не в
        # настройки человека: замер не меняет его Claude Code.
        if сосед.get("skill_dir") and Path(сосед["skill_dir"]).is_dir():
            shutil.copytree(сосед["skill_dir"], проект / ".claude" / "skills" /
                            Path(сосед["skill_dir"]).name)
        слова = str(сосед.get("prefix") or "") + задача["words"]
    else:
        слова = ("/go " if система == "superstack" else "") + задача["words"]
    начало, ответов, сеанс = time.time(), 0, None
    with (прогон / "log.jsonl").open("w", encoding="utf-8") as лог:
        while слова is not None:
            сеанс, текст = _claude(слова, система, проект, env, сеанс, лог)
            if сеанс is None and система != "neighbor":
                break
            слова = ответ(текст, проект, ответов)
            ответов += слова is not None
    погасить_панель(проект)
    meta = {"task": задача["id"], "system": система, "n": n, "kind": задача.get("kind", "web"),
            "words": задача["words"], "replies": ответов, "started": начало,
            # Плагин правда вёл прогон (папка прогона есть), а не голый Claude
            # под видом SUPERSTACK: иначе строка «с продуктом» врёт.
            "superstack_ran": (проект / ".superstack").is_dir(),
            "finished": time.time(),
            "plugin": _json(PLUGIN / ".claude-plugin" / "plugin.json").get("version"),
            "hashes": {"tree": хеш_дерева(проект), "log": хеш_файла(прогон / "log.jsonl")}}
    (прогон / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n",
                                      "utf-8")
    return прогон


# ------------------------------------------------------------------ main

def _опция(argv: list, имя: str) -> "str | None":
    return argv[argv.index(имя) + 1] if имя in argv and argv.index(имя) + 1 < len(argv) else None


def main(argv: list) -> int:
    if not argv:
        print(__doc__.split("\n\n")[-2], file=sys.stderr)
        return 3
    команда = argv[0]
    if команда in ("plan", "run"):
        reps = int(_опция(argv, "--reps") or 3)
        зад = задачи((_опция(argv, "--tasks") or "").split(",") if "--tasks" in argv else None)
        сис = системы((_опция(argv, "--systems") or "").split(",") if "--systems" in argv else None)
        print(f"задач {len(зад)} × систем {len(сис)} × повторов {reps} = "
              f"{len(зад) * len(сис) * reps} прогонов; системы: {', '.join(сис)}"
              + ("" if СОСЕД.is_file() else f"; сосед: {НЕТ_ДАННЫХ}"))
        if команда == "plan" or "--run" not in argv:
            print("платные прогоны не запускались: нужен флаг --run (слово владельца)",
                  file=sys.stderr)
            return 2
        out = Path(_опция(argv, "--out") or REPO / "bench" / "runs" /
                   datetime.now(timezone.utc).strftime("%Y-%m-%d-%H%M"))
        for n in range(1, reps + 1):
            for з in зад:
                for с in сис:
                    print(f"прогон: {прогнать(з, с, n, out).name}", flush=True)
        argv = ["measure", str(out)]
        команда = "measure"
    if команда in ("measure", "check") and len(argv) == 2:
        runs = Path(argv[1])
        if not runs.is_dir():
            print(f"НЕ УДАЛОСЬ: нет папки {runs}", file=sys.stderr)
            return 3
        отчёт, ошибки = собрать(runs, пересчитать=команда == "measure")
        файл = runs / "report.json"
        if команда == "check":
            прежний = _json(файл)
            if ошибки or прежний.get("table") != отчёт["table"] or \
                    [r["hashes"] for r in прежний.get("runs", [])] != [r["hashes"] for r in отчёт["runs"]]:
                for о in ошибки or ["таблица не совпала с report.json"]:
                    print(f"НЕ СОШЛОСЬ: {о}", file=sys.stderr)
                return 1
            print("протокол сходится: хеши и таблица те же")
            return 0
        файл.write_text(json.dumps(отчёт, ensure_ascii=False, indent=1) + "\n", "utf-8")
        print(публично(отчёт))
        for о in ошибки:
            print(f"НЕ СОШЛОСЬ: {о}", file=sys.stderr)
        return 1 if ошибки or not отчёт["runs"] else 0
    if команда == "public" and len(argv) == 2:
        print(публично(_json(Path(argv[1]))))
        return 0
    print("вызов: bench.py plan|run|measure|check|public …", file=sys.stderr)
    return 3


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
