#!/usr/bin/env python3
"""SUPERSTACK — журнал слов человека: только сказанное им принимается его словами.

Зачем. Снять требование, принять ответ интервью, согласие на план и красный
прогон можно было любой строкой: «человек сказал» проверялось на непустоту.
Теперь слова человека сверяются с журналом его реплик, который пишет хук, а не
модель.

Проверено по документации хоста (раздел о событиях): текст сообщения человека
приходит в событие UserPromptSubmit полем `prompt`; ответ на вопрос из
инструмента вопросов приходит в PostToolUse с `tool_name` AskUserQuestion
(схема полей ответа в документации не описана: ответы читаются из `answers`
во входе и в выходе инструмента). Вопросы, заданные внутри помощника
(`agent_id` во входе), словами человека не считаются.

Журнал лежит ВНЕ папки проекта (`<состояние>/said/<имя проекта>.jsonl`): в
снимки проекта он не попадёт. Ключи вычищаются до записи тем же поиском, что
у снимков; на их месте — «[ключ убран]».

  said.py record                     (зовёт хук: событие на входе)
  said.py has <папка> "<цитата>" [--after plan]
  said.py plan-shown <папка>
  said.py plan-ok <папка> "<цитата>"

  код 0 — принято или найдено; 1 — таких слов в журнале нет; 3 — ошибка вызова.
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
# Где лежат данные на этом хосте, знает прослойка среды (W8.S2).
sys.path.insert(0, str(Path(__file__).resolve().parent))
import host  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))

OK, NO, CALL = 0, 1, 3
НЕТ = "таких слов в твоих сообщениях нет; спроси человека ещё раз"
ОГОВОРКА = ("ловлю выдуманное «да», но не «да», сказанное на другой вопрос: "
            "убедись, что он отвечал на план")


def журнал(папка: Path) -> Path:
    import stall
    корень = Path(os.environ.get("SUPERSTACK_STATE_DIR")
                  or host.данные())
    return корень / "said" / (stall.слаг(Path(папка)) + ".jsonl")


def _чисто(текст: str) -> str:
    """Ключи — вон до записи: журнал читают долго, а ключ живёт в нём вечно."""
    import checkpoint
    try:
        for _, значение in checkpoint._найти_ключи(текст):
            текст = текст.replace(значение, "[ключ убран]")
    except Exception:  # noqa: BLE001 — нечем искать ключи: не пишем вовсе
        return ""
    return текст


def _дописать(папка: Path, запись: dict) -> None:
    import atomic_store
    f = журнал(папка)
    f.parent.mkdir(parents=True, exist_ok=True)
    with atomic_store.Lock(f):
        прежнее = f.read_text("utf-8") if f.is_file() else ""
        atomic_store.записать(f, прежнее + json.dumps(
            {**запись, "at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
            ensure_ascii=False) + "\n")


def записи(папка: Path) -> list:
    try:
        строки = журнал(папка).read_text("utf-8").splitlines()
    except OSError:
        return []
    out = []
    for s in строки:
        try:
            out.append(json.loads(s))
        except ValueError:
            continue
    return out


def _норм(s: str) -> str:
    import manifest
    return manifest._norm(s).lower()


def has(папка: Path, цитата: str, after: "str | None" = None) -> bool:
    """Есть ли цитата в словах человека (после последней отметки `after`)."""
    ц = _норм(цитата)
    if not ц:
        return False
    зап = записи(папка)
    if after:
        метки = [i for i, z in enumerate(зап) if z.get("kind") == after]
        зап = зап[метки[-1] + 1:] if метки else []
    # Целыми словами: «да» не найдётся внутри «когда» или «надо».
    шаблон = re.compile(r"(?<!\w)" + re.escape(ц) + r"(?!\w)")
    return any(шаблон.search(_норм(z.get("text") or "")) for z in зап
               if z.get("kind") in ("user", "answer"))


def согласие(папка: Path) -> bool:
    """Записано ли «да» на последний показанный план."""
    виды = [z.get("kind") for z in записи(папка)]
    показан = max((i for i, k in enumerate(виды) if k == "plan"), default=-1)
    принят = max((i for i, k in enumerate(виды) if k == "plan-ok"), default=-1)
    return показан >= 0 and принят > показан


#: Конверты, которые хост сам кладет в поле prompt: это не слова человека.
КОНВЕРТЫ_ХОСТА = ("<task-notification>", "<system-reminder>", "<agent-message")


def record(событие: dict) -> None:
    папка = Path(событие.get("cwd") or os.getcwd())
    if событие.get("hook_event_name") == "UserPromptSubmit":
        # data/hosts/deepseek.json, prompt-hook-mixed: на DeepSeek Harness
        # этот хук получает весь шаг разом — напоминания оболочки, раунд
        # цели и ответ нашего же хука конца хода, все от имени человека.
        # Записать это его словами значило бы принять собственный текст
        # SUPERSTACK за согласие человека. Там слышны только ответы
        # инструмента вопросов.
        if host.хост() == host.DEEPSEEK:
            return
        текст = _чисто(str(событие.get("prompt") or ""))
        if текст.lstrip().startswith(КОНВЕРТЫ_ХОСТА):
            # Уведомление о фоновой задаче хост шлет тем же событием, что и
            # сообщение человека. Замер 15.12.2026: оно легло в журнал его
            # словами, а в нем была строка с выдуманным ником, и проверка
            # выдуманных фактов решила, что ник назвал человек.
            return
        if текст.strip():
            _дописать(папка, {"kind": "user", "text": текст})
        return
    if событие.get("tool_name") == "AskUserQuestion" and not событие.get("agent_id"):
        ответы = []
        for место in (событие.get("tool_input"), событие.get("tool_response")):
            if isinstance(место, dict) and isinstance(место.get("answers"), dict):
                ответы += [str(v) for v in место["answers"].values()]
        текст = _чисто(" | ".join(dict.fromkeys(ответы)))
        if текст.strip():
            _дописать(папка, {"kind": "answer", "text": текст})
        return
    # DeepSeek Harness (data/hosts/deepseek.json: ask-tool): инструмент
    # ask_user_question, ответ приходит текстом JSON {"answers": [{"selected":
    # [...], "custom": ...}]}; мост хуков отдает его в tool_response строкой.
    if событие.get("tool_name") == "ask_user_question":
        ответы = []
        ответ = событие.get("tool_response")
        if isinstance(ответ, str):
            try:
                ответ = json.loads(ответ)
            except ValueError:
                ответ = None
        for пункт in (ответ or {}).get("answers") or [] if isinstance(ответ, dict) else []:
            if isinstance(пункт, dict):
                ответы += [str(v) for v in пункт.get("selected") or []]
                if пункт.get("custom"):
                    ответы.append(str(пункт["custom"]))
        текст = _чисто(" | ".join(dict.fromkeys(ответы)))
        if текст.strip():
            _дописать(папка, {"kind": "answer", "text": текст})


def main(argv: list) -> int:
    if argv[:1] == ["record"]:
        record(json.loads(sys.stdin.read() or "{}"))
        return OK
    if len(argv) >= 3 and argv[0] == "has":
        after = argv[argv.index("--after") + 1] if "--after" in argv else None
        найдено = has(Path(argv[1]), argv[2], after)
        print("нашёл в словах человека" if найдено else НЕТ, file=sys.stdout if найдено else sys.stderr)
        return OK if найдено else NO
    if len(argv) == 2 and argv[0] == "plan-shown":
        _дописать(Path(argv[1]), {"kind": "plan"})
        print("отметил: план показан")
        return OK
    if len(argv) == 3 and argv[0] == "plan-ok":
        if not has(Path(argv[1]), argv[2], after="plan"):
            print(НЕТ + " после показа плана", file=sys.stderr)
            return NO
        _дописать(Path(argv[1]), {"kind": "plan-ok", "text": argv[2]})
        print("согласие на план записано. " + ОГОВОРКА)
        return OK
    print("вызов: said.py record | has <папка> \"<цитата>\" [--after plan] | "
          "plan-shown <папка> | plan-ok <папка> \"<цитата>\"", file=sys.stderr)
    return CALL


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
