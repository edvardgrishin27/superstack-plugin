#!/usr/bin/env python3
"""Выпуск одной командой (волна 6, шаг 6).

Зачем. Версия 0.13.0 вышла с красной удалённой сборкой: выкладка прогоняла
тесты у себя и сверяла опубликованное, но сборку на выложенном коммите не
ждала. Тег стоял, люди ставили, а сборка была красной. Здесь тег ставится
только на коммит, чья удалённая сборка закончилась зелёной.

Порядок выпуска:
  1. запись версии в журнале изменений для человека
     (`plugins/superstack/CHANGELOG.md`, раздел `## <версия>`): без неё выпуска
     нет (шаг 7);
  2. версия во всех манифестах (`bump.py`, до проверки) и быстрая проверка
     выпуска на этом дереве (`release_check.py`): без неё выкладки нет;
  3. выкладка в публичное дерево (`sync_public.py <каталог> --push`) — только
     по слову владельца: выкладка публична, она его решение;
  4. ожидание удалённой сборки на выложенном коммите (проверки коммита через
     `gh`): красная, незаконченная к сроку или отсутствующая — код 1, тега нет;
  5. зелёная — тег `v<версия>` с его словами в подписи, и тег выкладывается.

  python3 tools/release.py plan <версия> --public <каталог>
  python3 tools/release.py go <версия> --public <каталог> --owner "<его слова>"
                           [--wait-minutes 60]
  python3 tools/release.py wait --public <каталог> [--sha <коммит>] [--wait-minutes N]

  код 0 — выпущено (тег стоит) или сборка зелёная; 1 — выпуска нет (причина
  названа); 2 — только план, слова владельца нет; 3 — ошибка вызова.

Команды подменяются для тестов: SUPERSTACK_RELEASE_CMD_CHECK, _SYNC, _GH
(JSON-список), SUPERSTACK_RELEASE_POLL (секунды между опросами).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ЖУРНАЛ = REPO / "plugins" / "superstack" / "CHANGELOG.md"
ВЕРСИЯ = re.compile(r"\d+\.\d+\.\d+")


class Стоп(Exception):
    def __init__(self, код: int, почему: str):
        super().__init__(почему)
        self.код, self.почему = код, почему


def _cmd(вид: str, умолчание: list) -> list:
    raw = os.environ.get(f"SUPERSTACK_RELEASE_CMD_{вид}")
    return json.loads(raw) if raw else умолчание


def _sh(cmd: list, cwd: "Path | None" = None, timeout: int = 3600) -> tuple:
    try:
        p = subprocess.run(cmd, cwd=str(cwd or REPO), capture_output=True, text=True,
                           timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, "не завершилось вовремя"
    except OSError as e:
        return 127, str(e)


def запись(версия: str, журнал: Path = ЖУРНАЛ) -> list:
    """Строки записи журнала для версии: от `## <версия>` до следующего `## `."""
    try:
        строки = журнал.read_text("utf-8").splitlines()
    except OSError:
        return []
    out, внутри = [], False
    for s in строки:
        if s.startswith("## "):
            if внутри:
                break
            внутри = s[3:].split()[0:1] == [версия]
            continue
        if внутри and s.strip().startswith("- "):
            out.append(s.strip()[2:])
    return out


def проверить_запись(версия: str, журнал: Path = ЖУРНАЛ) -> None:
    """Шаг 7: три-пять строк «что изменилось для тебя», без жаргона."""
    строки = запись(версия, журнал)
    if not строки:
        raise Стоп(1, f"в журнале изменений нет записи для {версия}: без неё не выкладываем")
    if not 3 <= len(строки) <= 5:
        raise Стоп(1, f"в записи {версия} строк {len(строки)}, нужно от трёх до пяти")
    sys.path.insert(0, str(REPO / "plugins" / "superstack" / "tools"))
    import plain_ru
    for s in строки:
        жаргон = plain_ru.find_jargon(s)
        if жаргон:
            написано, _, лучше = жаргон[0]
            raise Стоп(1, f"в записи {версия} рабочее слово «{написано}» (лучше: {лучше}): «{s[:60]}»")


def адрес(public: Path) -> str:
    # Записанный адрес, а не переписанный (`insteadOf`): спрашиваем GitHub о
    # том хранилище, которое названо, а не о зеркале, куда уходит push.
    код, out = _sh(["git", "-C", str(public), "config", "--get", "remote.origin.url"])
    m = re.search(r"github\.com[:/]([^/]+/[^/.\s]+?)(?:\.git)?\s*$", out.strip()) if код == 0 else None
    if not m:
        raise Стоп(1, "адрес публичного хранилища на GitHub не прочитан")
    return m.group(1)


def сборка(slug: str, sha: str) -> tuple:
    """(состояние, подробность): green / red / pending / none."""
    код, out = _sh(_cmd("GH", ["gh", "api"]) + [f"repos/{slug}/commits/{sha}/check-runs",
                                                 "--paginate"], timeout=120)
    if код != 0:
        return "none", f"проверки коммита не прочитаны: {out.strip()[-160:]}"
    try:
        прогоны = json.loads(out).get("check_runs") or []
    except (ValueError, AttributeError):
        return "none", "ответ о проверках не разобран"
    if not прогоны:
        return "none", "на коммите ещё нет ни одной проверки"
    красные = [r["name"] for r in прогоны if r.get("status") == "completed"
               and r.get("conclusion") not in ("success", "neutral", "skipped")]
    if красные:
        return "red", "красные: " + ", ".join(красные[:5])
    идут = [r["name"] for r in прогоны if r.get("status") != "completed"]
    if идут:
        return "pending", "ещё идут: " + ", ".join(идут[:5])
    return "green", f"зелёных проверок {len(прогоны)}"


def ждать(slug: str, sha: str, минут: float) -> None:
    срок = time.monotonic() + минут * 60
    пауза = float(os.environ.get("SUPERSTACK_RELEASE_POLL") or 30)
    while True:
        сост, что = сборка(slug, sha)
        if сост == "green":
            return
        if сост == "red":
            raise Стоп(1, f"удалённая сборка на {sha[:8]} красная ({что}): тег не ставлю")
        if time.monotonic() >= срок:
            raise Стоп(1, f"удалённая сборка на {sha[:8]} не закончилась за {минут:g} мин "
                          f"({что}): тег не ставлю")
        time.sleep(пауза)


#: Два пакета из одного дерева (W8.S5): Claude Code читает
#: plugins/superstack/.claude-plugin/plugin.json и .claude-plugin/marketplace.json,
#: Codex — plugins/superstack/.codex-plugin/plugin.json и .agents/plugins/marketplace.json.
#: Каталог пакета один, поэтому состав совпадает сам; разойтись могут
#: манифесты и построенные для Codex помощники.
ПАКЕТ = REPO / "plugins" / "superstack"


def сверить_пакеты() -> list:
    """Причины, по которым два пакета разошлись. Пусто — сошлись."""
    беды = []
    def прочесть(p: Path) -> dict:
        try:
            return json.loads(p.read_text("utf-8"))
        except (OSError, ValueError) as e:
            беды.append(f"{p.relative_to(REPO)} не читается: {e}")
            return {}
    claude = прочесть(ПАКЕТ / ".claude-plugin" / "plugin.json")
    codex = прочесть(ПАКЕТ / ".codex-plugin" / "plugin.json")
    # Переносимый plugin.json в корне Codex предпочитает любому другому и
    # хуки из него не грузит (0.174, 0.178; проверено 16.12.2026 через
    # hooks/list). Плагин ставится, а проверки молча не работают.
    if (ПАКЕТ / "plugin.json").exists():
        беды.append("plugin.json в корне пакета отключает хуки на Codex")
    if not (ПАКЕТ / str(codex.get("hooks", "нет"))).is_file():
        беды.append("манифест Codex не называет файл, где лежат хуки")
    рынок_claude = прочесть(REPO / ".claude-plugin" / "marketplace.json")
    рынок_codex = прочесть(REPO / ".agents" / "plugins" / "marketplace.json")
    for поле in ("name", "version"):
        if claude.get(поле) != codex.get(поле):
            беды.append(f"{поле} разошлось: Claude Code {claude.get(поле)!r}, "
                        f"Codex {codex.get(поле)!r}")
    записи = [x for x in рынок_claude.get("plugins", []) if x.get("name") == claude.get("name")]
    if not записи or записи[0].get("version") != claude.get("version"):
        беды.append("запись маркетплейса Claude Code не совпала с пакетом по версии")
    путь = next((x.get("source", {}).get("path") for x in рынок_codex.get("plugins", [])
                 if x.get("name") == codex.get("name")), None)
    if not путь or (REPO / путь).resolve() != ПАКЕТ.resolve():
        беды.append(f"маркетплейс Codex ведет не в пакет: {путь!r}")
    код, out = _sh([sys.executable, str(ПАКЕТ / "tools" / "codex_agents.py"), "check",
                    str(ПАКЕТ / "hosts" / "codex" / "agents")])
    if код != 0:
        беды.append(f"помощники для Codex разошлись с agents/*.md: {out.strip()[-160:]}")
    # Пакет для Antigravity строится на машине человека (волна 9): здесь он
    # обязан собраться и нести ту же версию, иначе Antigravity поставит не то.
    with tempfile.TemporaryDirectory() as tmp:
        куда = Path(tmp) / "superstack"
        код, out = _sh([sys.executable, str(ПАКЕТ / "tools" / "agy_package.py"), "build", str(куда)])
        if код != 0:
            беды.append(f"пакет для Antigravity не собрался: {out.strip()[-160:]}")
        else:
            agy = прочесть(куда / "plugin.json")
            if agy.get("version") != claude.get("version"):
                беды.append(f"version разошлось: Antigravity {agy.get('version')!r}")
    return беды


def пакеты_сошлись() -> None:
    """Разошлись — выпуска нет, код 1: один хост получил бы не тот пакет."""
    беды = сверить_пакеты()
    if беды:
        raise Стоп(1, "пакеты для двух хостов разошлись: " + "; ".join(беды))


def go(версия: str, public: Path, владелец: str, минут: float) -> str:
    проверить_запись(версия)
    пакеты_сошлись()
    # Выпуск держит быстрая проверка (release_check.py), а не полная планка:
    # та идёт ночью в CI. Проверка снята с дерева, где версия уже поднята
    # (bump.py до проверки), поэтому здесь версию не поднимают, а сверяют,
    # что проверка была и снята именно с этого дерева.
    код, out = _sh(_cmd("CHECK", [sys.executable, str(REPO / "tools" / "release_check.py"),
                                  "--verified"]) + [версия])
    if код != 0:
        raise Стоп(1, out.strip()[-300:] or "быстрая проверка выпуска не подтверждена")
    код, out = _sh(_cmd("SYNC", [sys.executable, str(REPO / "tools" / "sync_public.py")])
                   + [str(public), "--push"])
    if код != 0:
        raise Стоп(1, f"выкладка не прошла: {out.strip()[-200:]}")
    код, sha = _sh(["git", "-C", str(public), "rev-parse", "HEAD"])
    sha = sha.strip()
    if код != 0 or not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise Стоп(1, "выложенный коммит не прочитан")
    ждать(адрес(public), sha, минут)
    тег = f"v{версия}"
    for cmd in (["git", "-C", str(public), "tag", "-a", тег, sha, "-m",
                 f"SUPERSTACK {версия}. Выложено по слову владельца: «{владелец}»"],
                ["git", "-C", str(public), "push", "origin", тег]):
        код, out = _sh(cmd)
        if код != 0:
            raise Стоп(1, f"тег {тег} не поставлен: {out.strip()[-200:]}")
    return f"Выпущено {версия}: сборка на {sha[:8]} зелёная, тег {тег} стоит"


def _опция(argv: list, имя: str) -> "str | None":
    return argv[argv.index(имя) + 1] if имя in argv and argv.index(имя) + 1 < len(argv) else None


def main(argv: list) -> int:
    команда = argv[0] if argv else ""
    public = _опция(argv, "--public")
    версии = [a for a in argv[1:] if ВЕРСИЯ.fullmatch(a)]
    if команда not in ("plan", "go", "wait") or not public or \
            (команда != "wait" and len(версии) != 1):
        print("вызов: release.py plan|go <версия> --public <каталог> [--owner \"<слова>\"] | "
              "wait --public <каталог> [--sha <коммит>]", file=sys.stderr)
        return 3
    public_p = Path(public)
    минут = float(_опция(argv, "--wait-minutes") or 60)
    try:
        if команда == "wait":
            sha = _опция(argv, "--sha") or _sh(["git", "-C", public, "rev-parse", "HEAD"])[1].strip()
            ждать(адрес(public_p), sha, минут)
            print(f"Сборка на {sha[:8]} зелёная")
            return 0
        версия = версии[0]
        if команда == "plan" or not (_опция(argv, "--owner") or "").strip():
            проверить_запись(версия)
            пакеты_сошлись()
            print(f"План выпуска {версия}: запись журнала есть; сверить быструю проверку, выложить в "
                  f"{public}, дождаться зелёной сборки, поставить тег v{версия}.")
            print("выкладки нет: нужно слово владельца (--owner \"<его слова>\")", file=sys.stderr)
            return 2
        print(go(версия, public_p, _опция(argv, "--owner"), минут))
        return 0
    except Стоп as s:
        print(f"Выпуска нет: {s.почему}")
        return s.код


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
