#!/usr/bin/env python3
"""SUPERSTACK — мост хуков Antigravity к хукам SUPERSTACK (волна 9).

Зачем. Хуки SUPERSTACK говорят на языке Claude Code: на вход `cwd`,
`session_id`, `hook_event_name`, на выход `{"decision": "block"}` или
`hookSpecificOutput.additionalContext`. У Antigravity свой язык
(data/hosts/antigravity.json): вход `conversationId`, `workspacePaths`,
`lastUserInput`, `continuationActive`; выход `{"decision": "continue"}` на
Stop и `injectSteps` на SessionStart. Переписывать каждый хук под второй язык
значило бы держать две копии проверки «готово». Мост переводит туда и обратно,
а сами хуки остаются одной копией.

Три события:
  · SessionStart  → first-run.py; его additionalContext → injectSteps;
  · PreInvocation → said-record.py: события на реплику человека у Antigravity
    нет, его последняя реплика приходит полем lastUserInput, а PreInvocation
    срабатывает перед каждым вызовом модели. Одна реплика пишется один раз;
  · Stop          → verify-gate.py; его block → {"decision": "continue"}.

Главное правило — мост всегда отвечает сам. Antigravity пропускает хук,
который упал или вышел не нулем (hook-fail-open). Упади мост молча на Stop —
агент остановится с «готово», которое никто не проверял. Поэтому любой сбой на
Stop держит ход с названной причиной, а повторный заход (continuationActive)
его отпускает: иначе сбой держал бы ход вечно.

  SUPERSTACK_HOST=antigravity python3 ./hooks/agy_bridge.py <событие>
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

КОРЕНЬ = Path(__file__).resolve().parent.parent
# Прослойка дает вход и вывод в UTF-8. Нет ее — мост все равно отвечает сам.
sys.path.insert(0, str(КОРЕНЬ / "tools"))
try:
    import host  # noqa: E402
except ImportError:
    host = None
ХУКИ = {"SessionStart": "first-run.py", "PreInvocation": "said-record.py",
        "Stop": "verify-gate.py"}
ВРЕМЯ = {"SessionStart": 10, "PreInvocation": 10, "Stop": 170}


def _каталог_работы(вход: dict) -> str:
    """Где работает агент: его cwd, иначе первая папка рабочей области."""
    cwd = вход.get("cwd")
    if cwd:
        return str(cwd)
    папки = вход.get("workspacePaths") or []
    return str(папки[0]) if папки else os.getcwd()


def по_claude(событие: str, вход: dict) -> dict:
    """Вход Antigravity → вход хука SUPERSTACK в его исходном виде."""
    общий = {"session_id": str(вход.get("conversationId") or ""),
             "transcript_path": "", "cwd": _каталог_работы(вход)}
    if событие == "SessionStart":
        return {**общий, "hook_event_name": "SessionStart", "source": "startup"}
    if событие == "PreInvocation":
        return {**общий, "hook_event_name": "UserPromptSubmit",
                "prompt": str(вход.get("lastUserInput") or "")}
    return {**общий, "hook_event_name": "Stop",
            "stop_hook_active": bool(вход.get("continuationActive"))}


def запустить(событие: str, вход: dict) -> "tuple[int, str, str]":
    скрипт = КОРЕНЬ / "hooks" / ХУКИ[событие]
    env = {**os.environ, "CLAUDE_PLUGIN_ROOT": str(КОРЕНЬ), "SUPERSTACK_HOST": "antigravity"}
    p = subprocess.run([sys.executable, str(скрипт)],
                       input=json.dumps(по_claude(событие, вход), ensure_ascii=False),
                       capture_output=True, encoding="utf-8", errors="replace", cwd=_каталог_работы(вход),
                       env=env, timeout=ВРЕМЯ[событие])
    return p.returncode, p.stdout, p.stderr


def _json(текст: str) -> dict:
    for строка in reversed((текст or "").strip().splitlines()):
        try:
            d = json.loads(строка)
        except ValueError:
            continue
        if isinstance(d, dict):
            return d
    return {}


def ответ_stop(код: int, out: str, err: str) -> dict:
    """Решение verify-gate → решение Antigravity на Stop."""
    d = _json(out)
    if d.get("decision") == "block":
        return {"decision": "continue", "reason": str(d.get("reason") or "")}
    # Код 2 здесь сбой, а не «держи ход»: verify-gate держит ход только JSON,
    # а код 2 отдает и упавший Python («нет файла»). Сбой обрабатывает main().
    if код != 0:
        raise RuntimeError(f"verify-gate вышел с кодом {код}: {err.strip()[-300:]}")
    return {}


def ответ_session(out: str) -> dict:
    текст = ((_json(out).get("hookSpecificOutput") or {}).get("additionalContext") or "")
    return {"injectSteps": [{"systemMessage": {"systemMessage": текст}}]} if текст else {}


def _метки() -> Path:
    sys.path.insert(0, str(КОРЕНЬ / "tools"))
    import host
    return host.данные() / "agy-said-last.json"


def _прочесть_метки() -> dict:
    try:
        d = json.loads(_метки().read_text("utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _записать_метки(d: dict) -> None:
    try:
        _метки().parent.mkdir(parents=True, exist_ok=True)
        _метки().write_text(json.dumps(d, ensure_ascii=False), "utf-8")
    except OSError:
        pass


def _уже_записано(вход: dict) -> bool:
    """Одна реплика — одна запись. PreInvocation бывает много на одну реплику:
    пока агент работает, lastUserInput прежний. Метка снимается, когда ход
    отпущен (Stop без «continue»): то же «да» на следующий план — уже новая
    реплика, и она обязана попасть в журнал."""
    разговор = str(вход.get("conversationId") or "")
    след = hashlib.sha256(str(вход.get("lastUserInput")).encode("utf-8")).hexdigest()
    метки = _прочесть_метки()
    if метки.get(разговор) == след:
        return True
    метки[разговор] = след
    _записать_метки(метки)
    return False


def _ход_отпущен(вход: dict) -> None:
    метки = _прочесть_метки()
    if метки.pop(str(вход.get("conversationId") or ""), None) is not None:
        _записать_метки(метки)


def мост(событие: str, вход: dict) -> dict:
    if событие == "Stop":
        код, out, err = запустить(событие, вход)
        ответ = ответ_stop(код, out, err)
        if not ответ:
            _ход_отпущен(вход)
        return ответ
    if событие == "SessionStart":
        _, out, _ = запустить(событие, вход)
        return ответ_session(out)
    if событие == "PreInvocation":
        if str(вход.get("lastUserInput") or "").strip() and not _уже_записано(вход):
            запустить(событие, вход)
        return {}
    return {}


def _вход() -> str:
    return host.вход_хука() if hasattr(host, "вход_хука") else sys.stdin.read()


def main() -> int:
    os.environ["SUPERSTACK_HOST"] = "antigravity"
    событие = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        вход = json.loads(_вход() or "{}")
    except ValueError:
        вход = {}
    if not isinstance(вход, dict):
        вход = {}
    try:
        ответ = мост(событие, вход) if событие in ХУКИ else {}
    except Exception as e:  # noqa: BLE001 — мост обязан ответить сам
        if событие == "Stop" and not вход.get("continuationActive"):
            ответ = {"decision": "continue",
                     "reason": f"SUPERSTACK: проверка конца хода не запустилась ({e}). "
                               "«Готово» не подтверждено: запусти проверку проекта "
                               "и назови человеку ее итог."}
        else:
            ответ = {}
    print(json.dumps(ответ, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
