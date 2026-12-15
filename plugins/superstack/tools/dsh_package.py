#!/usr/bin/env python3
"""SUPERSTACK — пакет для DeepSeek Harness из того же дерева (волна 10).

У DeepSeek Harness нет плагинов в духе Claude Code: его плагин — npm-пакет
на Cordis (data/hosts/deepseek.json). Но в нем есть официальный мост
@deepseek-ai/dsh-hooks-claude-code: он исполняет hooks.json Claude Code на
своих точках (SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, Stop),
а навыки он сам ищет в папках из настройки customSkillDirs. Значит, своего
кода на TypeScript не нужно: нужен пакет, который этот мост и эти папки
поймут, и две строки в профиле.

  python3 dsh_package.py build <папка>   — собрать пакет
  python3 dsh_package.py check <папка>   — совпадает ли с исходником
  python3 dsh_package.py patch <папка> <дамп> — режим SUPERSTACK для cordis.patch.yml

Что делает сборка: инструменты, хуки и данные — копией; навыки — копией, где
путь к инструментам абсолютный и у каждого вызова SUPERSTACK_HOST=deepseek;
hooks.json — тот же, что у Claude Code, но команды с абсолютным путем и тем
же именем хоста. Помощники (agents/*.md) не переносятся: у DeepSeek Harness
это пресеты профиля, а не файлы, и роль помощника агент получает текстом.

  код 0 — собрано или совпадает, 1 — пакет разошелся, 3 — ошибка вызова.
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agy_package as база  # noqa: E402

ПАКЕТ = база.ПАКЕТ
ХОСТ = "SUPERSTACK_HOST=deepseek "
МЕТКА = ".superstack-build.json"


def хуки(куда: Path) -> dict:
    """hooks.json Claude Code с абсолютными путями и именем хоста."""
    исходный = json.loads((ПАКЕТ / "hooks" / "hooks.json").read_text("utf-8"))
    текст = json.dumps(исходный, ensure_ascii=False)
    текст = текст.replace('python3 \\"${CLAUDE_PLUGIN_ROOT}/', f'{ХОСТ}python3 \\"{куда}/')
    return json.loads(текст)


def собрать(куда: Path, адрес: "Path | None" = None) -> None:
    if база.опасно(куда):
        raise ValueError(f"папка пакета не может быть исходником, выше или внутри него: {куда}")
    адрес = адрес or куда
    if куда.exists():
        shutil.rmtree(куда)
    куда.mkdir(parents=True)
    for часть in база.КОПИЯ:
        if (ПАКЕТ / часть).is_dir():
            shutil.copytree(ПАКЕТ / часть, куда / часть, ignore=база.ЛИШНЕЕ)
    for файл in база.ФАЙЛЫ:
        if (ПАКЕТ / файл).is_file():
            shutil.copy2(ПАКЕТ / файл, куда / файл)
    for md in sorted((ПАКЕТ / "skills").rglob("*.md")):
        цель = куда / "skills" / md.relative_to(ПАКЕТ / "skills")
        цель.parent.mkdir(parents=True, exist_ok=True)
        цель.write_text(база.переписать(md.read_text("utf-8"), адрес, ХОСТ), "utf-8")
    (куда / "hooks.json").write_text(json.dumps(хуки(адрес), ensure_ascii=False, indent=2) + "\n",
                                     "utf-8")
    (куда / МЕТКА).write_text(json.dumps({"version": база.версия(), "source": str(ПАКЕТ)},
                                         ensure_ascii=False) + "\n", "utf-8")


def заплатка(куда: Path, дамп: str) -> str:
    """Строки для cordis.patch.yml профиля: режим SUPERSTACK с мостом хуков.

    Мост в корне профиля не слышит сессий: в настольном приложении они живут
    внутри режима (пресета), а события режима корню не видны. Поэтому мост
    ставится в отдельный режим — копию стандартного из собранной конфигурации
    этого же DeepSeek Harness (`dsh --profile <копия> --dump-config`) плюс одна
    строка моста. Стандартный режим человека не меняется. Строки пресета
    берутся из дампа, а не пишутся здесь: их состав меняется от версии к
    версии, и вписанная руками копия отстала бы молча.
    """
    строки = дамп.split("\n")
    try:
        начало = строки.index("- id: preset-standard")
    except ValueError:
        raise ValueError("в дампе нет режима preset-standard: это вывод --dump-config?")
    конец = next((i for i in range(начало + 1, len(строки))
                  if строки[i].startswith("- ")), len(строки))
    блок = [s for s in строки[начало:конец] if s.strip()]
    if блок[3].strip() != "id: standard" or not блок[4].strip().startswith("order:"):
        raise ValueError("режим preset-standard в дампе устроен иначе, чем ждем")
    блок[0] = "- id: preset-superstack"
    блок[3] = "    id: superstack"
    блок[4:5] = ["    order: 9", "    name: SUPERSTACK",
                 "    description: Стандартный режим и хуки SUPERSTACK (мост Claude Code)"]
    блок += ["      - id: superstack-hooks",
             "        name: '@deepseek-ai/dsh-hooks-claude-code'",
             "        config:",
             f"          configPath: '{куда / 'hooks.json'}'",
             f"          pluginRoot: '{куда}'"]
    return ("# SUPERSTACK: режим SUPERSTACK = стандартный режим + мост хуков Claude Code.\n"
            "- insert:\n" + "\n".join("    " + s for s in блок) + "\n")


def разошлось(куда: Path) -> list:
    import filecmp
    with tempfile.TemporaryDirectory() as tmp:
        эталон = Path(tmp) / "superstack"
        собрать(эталон, адрес=куда)
        итог = []

        def обойти(с, путь=""):
            итог.extend(f"{путь}{f}" for f in с.left_only + с.right_only + с.diff_files)
            for имя, под in с.subdirs.items():
                обойти(под, f"{путь}{имя}/")
        обойти(filecmp.dircmp(str(эталон), str(куда), ignore=["__pycache__", МЕТКА]))
        return sorted(f for f in итог if "__pycache__" not in f)


def main(argv: list) -> int:
    from host import halt_if_paused
    halt_if_paused()
    if argv[:1] == ["patch"] and len(argv) == 3:
        try:
            дамп = Path(argv[2]).read_text("utf-8")
            print(заплатка(Path(argv[1]).expanduser().resolve(), дамп), end="")
        except (OSError, ValueError) as e:
            print(f"НЕ УДАЛОСЬ: {e}", file=sys.stderr)
            return 3
        return 0
    if len(argv) != 2 or argv[0] not in ("build", "check"):
        print("вызов: dsh_package.py build|check <папка пакета> | "
              "patch <папка пакета> <дамп --dump-config>", file=sys.stderr)
        return 3
    куда = Path(argv[1]).expanduser().resolve()
    if база.опасно(куда):
        print("НЕ УДАЛОСЬ: папка пакета не может быть исходником, выше или внутри него",
              file=sys.stderr)
        return 3
    if argv[0] == "build":
        try:
            собрать(куда)
        except (OSError, ValueError) as e:
            print(f"НЕ УДАЛОСЬ: {e}", file=sys.stderr)
            return 3
        print(f"пакет для DeepSeek Harness собран: {куда}")
        return 0
    if not куда.is_dir():
        print(f"пакета нет: {куда}", file=sys.stderr)
        return 1
    разница = разошлось(куда)
    if разница:
        print("РАЗОШЛОСЬ с исходником: " + ", ".join(разница[:12]), file=sys.stderr)
        return 1
    print(f"пакет для DeepSeek Harness совпадает с исходником: {куда}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
