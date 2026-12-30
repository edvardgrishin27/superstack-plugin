#!/usr/bin/env python3
"""SUPERSTACK — пакет для Antigravity из того же дерева (волна 9).

Зачем сборка, а не второй каталог в репозитории. Antigravity читает пакет
из папки (data/hosts/antigravity.json: plugin-install, plugin-layout), и в
корне пакета у него свои agents/<имя>.md с другими полями (model: inherit,
flash_lite, flash, pro) и свой hooks.json другого вида. Положи мы рядом вторую
копию навыков и помощников — две копии разошлись бы при первой правке.
Поэтому пакет СТРОИТСЯ из исходного дерева на машине человека, в ту папку,
откуда его возьмет Antigravity:

  python3 agy_package.py build ~/.gemini/config/plugins/superstack
  python3 agy_package.py check <папка>   — пакет совпадает с исходником?

Что делает сборка:
  · инструменты, хуки и данные — копией;
  · навыки — копией, где $CLAUDE_PLUGIN_ROOT заменен абсолютным путем пакета,
    а каждый вызов инструмента получает SUPERSTACK_HOST=antigravity: путь к
    навыку и имя хоста Antigravity оболочке агента не сообщает (skill-scripts),
    и без этого команды навыков не нашли бы инструментов;
  · помощники — в формате Antigravity: name, description и model: inherit.
    Модель и список инструментов Claude не переносятся: моделей Claude там
    нет, а имена инструментов не перечислены (subagent-model, subagent-tools);
  · hooks.json — в виде Antigravity, каждое событие идет через hooks/agy_bridge.py;
  · plugin.json — схема Antigravity (additionalProperties: false).

  код 0 — собрано или совпадает, 1 — пакет разошелся с исходником, 3 — вызов.
"""
from __future__ import annotations

import filecmp
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import host  # noqa: E402,F401 — вывод в UTF-8 на любой системе

ПАКЕТ = Path(__file__).resolve().parent.parent
КОПИЯ = ("tools", "hooks", "data", "references", "rules", "licenses")
#: Отдельные файлы, которые едут в пакет как есть: атрибуция чужих правил
#: (NOTICE.md) обязана ехать вместе с кодом, который на них основан.
ФАЙЛЫ = ("NOTICE.md",)
ЛИШНЕЕ = shutil.ignore_patterns("__pycache__", "*.pyc", "hooks.json", "*.sh")
СХЕМА = "https://antigravity.google/schemas/v1/plugin.json"
ХОСТ = "SUPERSTACK_HOST=antigravity "
ХУКИ = {
    "superstack-session": ("SessionStart", 15),
    "superstack-said": ("PreInvocation", 15),
    "superstack-gate": ("Stop", 180),
}
МЕТКА = ".superstack-build.json"


def версия() -> str:
    return json.loads((ПАКЕТ / ".claude-plugin" / "plugin.json").read_text("utf-8"))["version"]


def манифест() -> dict:
    исходный = json.loads((ПАКЕТ / ".claude-plugin" / "plugin.json").read_text("utf-8"))
    return {"$schema": СХЕМА, "name": "superstack", "displayName": "SUPERSTACK",
            "description": исходный["description"], "version": версия(),
            "author": исходный.get("author", {}).get("name", ""),
            "license": исходный.get("license", "MIT"),
            "homepage": "https://github.com/edvardgrishin27/superstack-plugin"}


def хуки() -> dict:
    return {имя: {"enabled": True, событие: [{
        "type": "command",
        "command": f"{ХОСТ}python3 ./hooks/agy_bridge.py {событие}",
        "timeout": время}]} for имя, (событие, время) in ХУКИ.items()}


def переписать(текст: str, куда: Path, хост: str = ХОСТ) -> str:
    """Пути навыка — в абсолютный путь пакета, вызовы инструментов — с хостом."""
    путь = str(куда)
    текст = re.sub(r'python3 "(\$CLAUDE_PLUGIN_ROOT|\$\{CLAUDE_PLUGIN_ROOT\})/',
                   lambda m: f'{хост}python3 "{путь}/', текст)
    return текст.replace("${CLAUDE_PLUGIN_ROOT}", путь).replace("$CLAUDE_PLUGIN_ROOT", путь)


def шапка(текст: str) -> tuple:
    if not текст.startswith("---\n"):
        raise ValueError("нет шапки --- в начале файла")
    верх, тело = текст[4:].split("\n---\n", 1)
    поля = {}
    for строка in верх.splitlines():
        if ":" in строка:
            k, v = строка.split(":", 1)
            поля[k.strip()] = v.strip()
    return поля, тело.lstrip("\n")


def помощник(md: Path, куда: Path) -> str:
    поля, тело = шапка(md.read_text("utf-8"))
    for нужно in ("name", "description"):
        if not поля.get(нужно):
            raise ValueError(f"{md.name}: нет поля {нужно}")
    не_перенесено = ", ".join(f"{k}: {поля[k]}" for k in ("model", "tools") if k in поля)
    return ("---\n"
            f"name: {поля['name']}\n"
            f"description: {json.dumps(поля['description'], ensure_ascii=False)}\n"
            "model: inherit\n"
            + (f"# Не перенесено из agents/{md.name}: {не_перенесено}\n" if не_перенесено else "")
            + "---\n\n" + переписать(тело, куда))


def опасно(куда: Path) -> bool:
    """Сборка стирает папку назначения целиком. Исходник, папка над ним или
    папка внутри него — запрещены: иначе сборка сотрет сам плагин."""
    куда, исходник = куда.resolve(), ПАКЕТ.resolve()
    return куда == исходник or куда in исходник.parents or исходник in куда.parents


def собрать(куда: Path, адрес: "Path | None" = None) -> None:
    """Собрать пакет в `куда`. `адрес` — путь, который увидят навыки (для check)."""
    if опасно(куда):
        raise ValueError(f"папка пакета не может быть исходником, выше или внутри него: {куда}")
    адрес = адрес or куда
    if куда.exists():
        shutil.rmtree(куда)
    куда.mkdir(parents=True)
    for часть in КОПИЯ:
        if (ПАКЕТ / часть).is_dir():
            shutil.copytree(ПАКЕТ / часть, куда / часть, ignore=ЛИШНЕЕ)
    for файл in ФАЙЛЫ:
        if (ПАКЕТ / файл).is_file():
            shutil.copy2(ПАКЕТ / файл, куда / файл)
    for md in sorted((ПАКЕТ / "skills").rglob("*.md")):
        цель = куда / "skills" / md.relative_to(ПАКЕТ / "skills")
        цель.parent.mkdir(parents=True, exist_ok=True)
        цель.write_text(переписать(md.read_text("utf-8"), адрес), "utf-8")
    (куда / "agents").mkdir()
    for md in sorted((ПАКЕТ / "agents").glob("*.md")):
        (куда / "agents" / md.name).write_text(помощник(md, адрес), "utf-8")
    (куда / "plugin.json").write_text(json.dumps(манифест(), ensure_ascii=False, indent=2) + "\n", "utf-8")
    (куда / "hooks.json").write_text(json.dumps(хуки(), ensure_ascii=False, indent=2) + "\n", "utf-8")
    (куда / МЕТКА).write_text(json.dumps({"version": версия(), "source": str(ПАКЕТ)},
                                         ensure_ascii=False) + "\n", "utf-8")


def разошлось(куда: Path) -> list:
    """Файлы, в которых пакет в `куда` не совпал со свежей сборкой."""
    with tempfile.TemporaryDirectory() as tmp:
        эталон = Path(tmp) / "superstack"
        собрать(эталон, адрес=куда)
        итог = []

        def обойти(сравнение, путь=""):
            итог.extend(f"{путь}{f}" for f in сравнение.left_only + сравнение.right_only
                        + сравнение.diff_files)
            for имя, под in сравнение.subdirs.items():
                if имя != "__pycache__":
                    обойти(под, f"{путь}{имя}/")
        обойти(filecmp.dircmp(str(эталон), str(куда), ignore=["__pycache__", МЕТКА]))
        return sorted(f for f in итог if "__pycache__" not in f)


def main(argv: list) -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from host import halt_if_paused
    halt_if_paused()
    if len(argv) != 2 or argv[0] not in ("build", "check"):
        print("вызов: agy_package.py build|check <папка пакета>", file=sys.stderr)
        return 3
    куда = Path(argv[1]).expanduser().resolve()
    if опасно(куда):
        print("НЕ УДАЛОСЬ: папка пакета не может быть исходником, выше или внутри него",
              file=sys.stderr)
        return 3
    if argv[0] == "build":
        try:
            собрать(куда)
        except (OSError, ValueError) as e:
            print(f"НЕ УДАЛОСЬ: {e}", file=sys.stderr)
            return 3
        print(f"пакет для Antigravity собран: {куда}")
        return 0
    if not куда.is_dir():
        print(f"пакета нет: {куда}", file=sys.stderr)
        return 1
    разница = разошлось(куда)
    if разница:
        print("РАЗОШЛОСЬ с исходником: " + ", ".join(разница[:12])
              + f" — пересобери: agy_package.py build {куда}", file=sys.stderr)
        return 1
    print(f"пакет для Antigravity совпадает с исходником: {куда}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
