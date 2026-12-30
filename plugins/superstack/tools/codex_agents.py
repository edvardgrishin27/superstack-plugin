#!/usr/bin/env python3
"""SUPERSTACK — помощники для Codex из тех же файлов agents/*.md.

Зачем скриптом. На Codex свои помощники — TOML-файлы в ~/.codex/agents/ или в
.codex/agents/ проекта (data/hosts/codex.json: subagent-declaration), а пакет
плагина их не везет. Переписанный руками второй экземпляр строителя или
приемщика разъедется с первым на первой же правке, и на двух хостах будут
работать два разных приемщика. Поэтому TOML строится из agents/*.md, а
расхождение с построенным — код 1.

Что переносится: name, description (обязательны), текст роли целиком в
developer_instructions. Чего нет:
  · модели. Тиры у нас — модели Claude, на Codex они другие, сопоставления
    нет, поэтому помощник наследует модель главного (subagent-model);
    model_route.py на Codex так и говорит: «неизвестно»;
  · списка инструментов. Поле ограничения инструментов у помощника Codex в
    документации хоста не названо, и выдумывать его нельзя. Ограничение
    приемщика «только читать» на Codex держит его текст роли, не хост.

  python3 codex_agents.py build <каталог>   записать TOML (по умолчанию .codex/agents)
  python3 codex_agents.py check <каталог>   сверить: 0 — совпадает, 1 — разошлось
  python3 codex_agents.py show              напечатать без записи

  код 0 — готово, 1 — разошлось, 3 — ошибка вызова
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import host  # noqa: E402,F401 — вывод в UTF-8 на любой системе

AGENTS = Path(__file__).resolve().parent.parent / "agents"
ПРОПУЩЕНО = ("model", "tools")


def frontmatter(текст: str) -> tuple:
    if not текст.startswith("---\n"):
        raise ValueError("нет шапки --- в начале файла")
    шапка, тело = текст[4:].split("\n---\n", 1)
    поля = {}
    for строка in шапка.splitlines():
        if ":" in строка:
            k, v = строка.split(":", 1)
            поля[k.strip()] = v.strip()
    return поля, тело.lstrip("\n")


def строка_toml(s: str) -> str:
    """Многострочная базовая строка TOML с экранированием."""
    s = s.replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
    return '"""\n' + s + '"""'


def одна_строка(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def toml(md: Path) -> tuple:
    поля, тело = frontmatter(md.read_text("utf-8"))
    for нужно in ("name", "description"):
        if not поля.get(нужно):
            raise ValueError(f"{md.name}: нет поля {нужно}")
    пропуск = ", ".join(f"{k}: {поля[k]}" for k in ПРОПУЩЕНО if k in поля)
    текст = (f"# Построено tools/codex_agents.py из agents/{md.name}. Не править руками.\n"
             + (f"# Не перенесено на Codex: {пропуск} (см. codex_agents.py).\n" if пропуск else "")
             + f"name = {одна_строка(поля['name'])}\n"
             + f"description = {одна_строка(поля['description'])}\n"
             + f"developer_instructions = {строка_toml(тело)}\n")
    return поля["name"] + ".toml", текст


def все() -> dict:
    return dict(toml(md) for md in sorted(AGENTS.glob("*.md")))


def main() -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from host import halt_if_paused
    halt_if_paused()
    argv = sys.argv[1:]
    if not argv or argv[0] not in ("build", "check", "show"):
        print("вызов: codex_agents.py build|check [каталог] | show", file=sys.stderr)
        return 3
    try:
        файлы = все()
    except (OSError, ValueError) as e:
        print(f"НЕ УДАЛОСЬ: {e}", file=sys.stderr)
        return 3
    if argv[0] == "show":
        for имя, текст in файлы.items():
            print(f"### {имя}\n{текст}")
        return 0
    куда = Path(argv[1]) if len(argv) > 1 else Path(".codex") / "agents"
    if argv[0] == "build":
        куда.mkdir(parents=True, exist_ok=True)
        for имя, текст in файлы.items():
            (куда / имя).write_text(текст, encoding="utf-8")
        print(f"помощники для Codex: {len(файлы)} в {куда}")
        return 0
    разошлось = [имя for имя, текст in файлы.items()
                 if not (куда / имя).is_file()
                 or (куда / имя).read_text("utf-8") != текст]
    if разошлось:
        print(f"РАЗОШЛОСЬ с agents/*.md: {', '.join(разошлось)} — "
              f"пересобери: codex_agents.py build {куда}", file=sys.stderr)
        return 1
    print(f"помощники для Codex совпадают с agents/*.md ({len(файлы)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
