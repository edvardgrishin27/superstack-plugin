#!/usr/bin/env python3
"""Сквозной прогон: настоящие инструменты плагина подряд, без модели.

Тесты шагов проверяют каждый инструмент своими фикстурами. Разрыв между
инструментами они не видят: один пишет файл под одним именем, другой читает
под другим, и оба теста зелёные. Здесь инструменты зовутся процессами, во
временной папке, в том порядке, в каком их зовёт человек. Стадии каждой
волны лежат в своём файле `chain_stages/waveN.py`.

  python3 tools/chain_run.py [--plugin <папка плагина>] [--host claude|codex|antigravity] [--keep]

С `--host codex` (W8.S7) окружение то, какое дает Codex по своей документации
(data/hosts/codex.json): PLUGIN_ROOT и PLUGIN_DATA вместо подмены каталога
состояния, хуки получают общие поля входа Codex. Модели нет и здесь: это не
живой прогон на Codex, а проверка, что ядро не держится за Claude Code.

  код 0 — все стадии дали ожидаемый итог, 1 — сорвалась стадия (названа
  первой фразой вывода), 3 — ошибка вызова.
"""
from __future__ import annotations

import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WAVES = ("wave1", "wave2", "wave3", "wave4", "wave5", "wave6", "wave7")
STAGE_TIMEOUT = 300
HOSTS = ("claude", "codex", "antigravity")


class Ctx:
    """Временный «компьютер человека»: домашняя папка, состояние, проект."""

    def __init__(self, plugin: Path, base: Path, host: str = "claude"):
        self.host = host
        self.plugin = plugin
        self.tools = plugin / "tools"
        self.hooks = plugin / "hooks"
        self.home = base / "home"
        # На Antigravity каталог данных — тот, что найдет прослойка хоста сама
        # (~/.gemini/superstack): переменной для него хост не дает.
        self.state = (self.home / ".gemini" / "superstack" if host == "antigravity"
                      else base / "state")
        self.proj = self.home / "proj"
        (self.proj / "tests").mkdir(parents=True)
        self.state.mkdir(parents=True)
        (self.proj / "tests" / "conftest.py").write_text("", "utf-8")
        (self.proj / "tests" / "test_ok.py").write_text(
            "def test_ok():\n    assert 1 == 1\n", "utf-8")
        (self.proj / "app.py").write_text("x = 1\n", "utf-8")

    def env(self) -> dict:
        e = {k: v for k, v in os.environ.items()
             if not k.startswith(("SUPERSTACK_", "CLAUDE", "PLUGIN_"))}
        e.update(HOME=str(self.home), PYTHONDONTWRITEBYTECODE="1")
        if self.host == "codex":
            # Каталог состояния не подменяется: его обязана найти сама прослойка
            # хоста по PLUGIN_DATA, как найдет на живом Codex.
            e.update(PLUGIN_ROOT=str(self.plugin), PLUGIN_DATA=str(self.state),
                     CLAUDE_PLUGIN_ROOT=str(self.plugin), CLAUDE_PLUGIN_DATA=str(self.state))
        elif self.host == "antigravity":
            e.update(SUPERSTACK_HOST="antigravity")
        else:
            e.update(SUPERSTACK_STATE_DIR=str(self.state))
        return e

    def run(self, script: Path, *args: str, stdin: str = "",
            cwd: "Path | None" = None, extra_env: "dict | None" = None):
        env = {**self.env(), **(extra_env or {})}
        return subprocess.run([sys.executable, str(script), *args],
                              input=stdin, capture_output=True, text=True,
                              cwd=str(cwd or self.proj), env=env,
                              timeout=STAGE_TIMEOUT)

    def tool(self, name: str, *args: str, **kw):
        return self.run(self.tools / f"{name}.py", *args, **kw)

    def hook(self, событие: str, значение: str, вход: dict, cwd: Path) -> list:
        """Хуки так, как их зовёт хост: все команды `hooks.json` под событием,
        чей `matcher` подходит к значению. Расхождение события и хука здесь
        видно, а в тесте одного файла — нет."""
        if self.host == "antigravity":
            return self._мост(событие, значение, вход, cwd)
        реестр = json.loads((self.hooks / "hooks.json").read_text("utf-8"))["hooks"]
        if self.host == "codex":
            # Общие поля входа хука на Codex (data/hosts/codex.json: hook-input).
            вход = {"session_id": "chain", "transcript_path": None, "cwd": str(cwd),
                    "hook_event_name": событие, "model": "codex-chain", **вход}
        итог = []
        for запись in реестр.get(событие, []):
            m = запись.get("matcher") or ""
            if m not in ("", "*") and not re.fullmatch(m, значение):
                continue
            for h in запись.get("hooks", []):
                cmd = h["command"].replace("${CLAUDE_PLUGIN_ROOT}", str(self.plugin))
                итог.append(subprocess.run(
                    cmd.replace("python3 ", f'"{sys.executable}" ', 1), shell=True,
                    input=json.dumps(вход, ensure_ascii=False), capture_output=True,
                    text=True, cwd=str(cwd), env=self.env(), timeout=60))
        return итог

    def _мост(self, событие: str, значение: str, вход: dict, cwd: Path) -> list:
        """Хук так, как его зовет Antigravity: через мост пакета, из корня пакета.

        Реплики человека Antigravity дает полем lastUserInput (PreInvocation),
        сжатия разговора и продолжения сессии у него нет — эти зовы пустые.
        """
        if событие == "UserPromptSubmit":
            свое, поля = "PreInvocation", {"lastUserInput": вход.get("prompt", ""),
                                           "invocationNum": 1, "initialNumSteps": 0}
        elif событие == "SessionStart" and значение in ("", "startup"):
            свое, поля = "SessionStart", {}
        elif событие == "Stop":
            свое, поля = "Stop", {"continuationActive": bool(вход.get("stop_hook_active")),
                                  "fullyIdle": True, "terminationReason": "NO_TOOL_CALL"}
        else:
            return []
        общий = {"conversationId": f"chain-{cwd}", "workspacePaths": [str(cwd)], "cwd": str(cwd),
                 "transcriptPath": "", "artifactDirectoryPath": "", "modelName": "chain",
                 "hookEventName": свое, "lastUserInput": ""}
        return [subprocess.run(
            [sys.executable, str(self.hooks / "agy_bridge.py"), свое],
            input=json.dumps({**общий, **поля}, ensure_ascii=False), capture_output=True,
            text=True, cwd=str(self.plugin), env=self.env(), timeout=200)]

    def согласие(self, p: Path, слова: str = "да, план годится") -> bool:
        """«Да» на план тем путём, каким оно приходит от человека: отметка
        проекта, показ плана, его реплика через хук, согласие по его словам."""
        шаги = [self.tool("enable", str(p), cwd=p), self.tool("said", "plan-shown", str(p), cwd=p)]
        шаги += self.hook("UserPromptSubmit", "", {"hook_event_name": "UserPromptSubmit",
                                                    "prompt": слова, "cwd": str(p)}, p)
        шаги.append(self.tool("said", "plan-ok", str(p), слова, cwd=p))
        return all(r.returncode == 0 for r in шаги)


def main(argv: list) -> int:
    plugin, keep, host, i = ROOT / "plugins" / "superstack", False, "claude", 0
    while i < len(argv):
        if argv[i] == "--keep":
            keep = True
        elif argv[i] == "--host" and i + 1 < len(argv) and argv[i + 1] in HOSTS:
            i += 1
            host = argv[i]
        elif argv[i] == "--plugin" and i + 1 < len(argv):
            i += 1
            plugin = Path(argv[i])
        else:
            print("вызов: chain_run.py [--plugin <папка плагина>] [--host claude|codex|antigravity] [--keep]",
                  file=sys.stderr)
            return 3
        i += 1
    if not (plugin / "tools").is_dir():
        print(f"НЕ УДАЛОСЬ: нет папки плагина — {plugin}", file=sys.stderr)
        return 3
    sys.path.insert(0, str(ROOT / "tools"))
    stages = []
    for w in WAVES:
        stages += importlib.import_module(f"chain_stages.{w}").STAGES
    base = Path(tempfile.mkdtemp(prefix="chain-")).resolve()
    try:
        ctx = Ctx(plugin.resolve(), base, host)
        for name, fn in stages:
            try:
                why = fn(ctx)
            except Exception as e:  # noqa: BLE001 — сбой стадии есть её итог
                why = f"{type(e).__name__}: {e}"
            if why:
                print(f"сорвалась стадия «{name}»: {why}")
                return 1
            print(f"стадия «{name}»: ок")
        print(f"цепочка прошла: стадий {len(stages)}, хост {host}")
        return 0
    finally:
        if keep:
            print(f"папка прогона оставлена: {base}")
        else:
            shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
