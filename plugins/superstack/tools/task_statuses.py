#!/usr/bin/env python3
"""SUPERSTACK — следующий шаг по статусу возврата и долг заглушек задачи.

Вынесено из `task_return.py`, чтобы тот остался про сдачу. Здесь: что делать,
когда строитель вернул не «сделано» (передача, нужен контекст, отказ), и что
записать в долг, когда в его файлах остались заглушки.

  HANDOFF        — счётчик передач растёт в записи задачи, промпт
                   продолжения собирает код (`.superstack/prompt-<id>.txt`);
                   «сдано» не ставится никогда;
  NEEDS_CONTEXT  — задача возвращается в план с причиной;
  BLOCKED        — пакет из раздела «Зависимости» спеки: дозапрос с правом его
                   поставить; пакет вне раздела: вопрос о правке спеки;
                   другое: ступень ремонта «отказ».
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atomic_store  # noqa: E402
import contract  # noqa: E402
import env_check  # noqa: E402
import page_check  # noqa: E402
import progress  # noqa: E402

HERE = Path(__file__).resolve().parent
_ПАКЕТ = re.compile(r"пакет|package|зависимост|npm|pip\b", re.I)
_ЗАГЛУШКА_ТРЕБОВАНИЯ = re.compile(r"(R[\w.]*\d)\s+placeholder", re.I)


def _текст(f: Path) -> str:
    try:
        return f.read_text("utf-8")
    except OSError:
        return ""


def промпт(root: Path, data: dict, task: dict) -> str:
    """Обычный промпт задачи — тем же `handoff.build`, что и в первый раз."""
    import handoff
    спека = _текст(root / ".superstack" / "spec.md")
    дизайн = str(data.get("design_dir") or "").strip()
    каталог = (Path(дизайн) if Path(дизайн).is_absolute() else root / дизайн) if дизайн else None
    return handoff.build(data, task, _текст(root / ".superstack" / "interfaces.md"),
                         handoff.extract_sections(спека, task.get("spec_sections") or []),
                         data.get("test_cmd") or "", [], каталог,
                         env_check.зависимости(спека))


def _записать_промпт(root: Path, tid: str, текст: str) -> Path:
    f = root / ".superstack" / f"prompt-{tid}.txt"
    atomic_store.записать(f, текст)
    return f


def следующий_шаг(root: Path, путь: Path, data: dict, task: dict, статус: str,
                  поля: dict) -> list:
    """Строки для ведущего; состояние меняется только там, где это шаг."""
    tid = task["id"]
    if статус == contract.HANDOFF:
        import state_fields
        n = state_fields.передача(путь, tid)
        текст = (промпт(root, progress.load(путь), task).rstrip()
                 + "\n\n## Продолжение\n\nПрошлый строитель передал работу:\n"
                 f"> {поля.get('HANDOFF') or поля.get('CONCERNS') or ''}\n\n"
                 f"Его файлы: {поля.get('FILES') or '—'}. Начни с них, не переписывай.\n")
        f = _записать_промпт(root, tid, текст)
        return [f"передача {n}: задача не сдана, промпт продолжения — {f}"]
    if статус == contract.NEEDS_CONTEXT:
        причины = [x.strip() for x in re.split(r"[;\n]", поля.get("BLOCKERS") or "") if x.strip()]
        subprocess.run([sys.executable, str(HERE / "progress.py"), "task", str(путь), tid,
                        task.get("name") or tid, "--status", progress.WAITING],
                       capture_output=True, encoding="utf-8", errors="replace")
        with progress._Lock(путь):
            d = progress.load(путь)
            for t in (x for w in d["waves"].values() for x in w if x.get("id") == tid):
                t["blockers"] = причины
            progress.save(путь, d)
        return ["нужен контекст: задача вернулась в план — " + "; ".join(причины or ["—"])]
    блок = поля.get("BLOCKERS") or ""
    спека = _текст(root / ".superstack" / "spec.md")
    пакеты = (env_check.зависимости(спека) or {}).get("packages") or []
    названные = [п for п in пакеты if re.search(r"(?<![\w-])" + re.escape(п) + r"(?![\w-])", блок)]
    if названные:
        import handoff
        import handoff_repair
        текст = handoff_repair.собрать(
            "дозапрос", "поставь пакет из раздела «Зависимости» спеки: " + ", ".join(названные)
            + ". Других пакетов не ставь", "", task, data.get("test_cmd") or "",
            handoff.RETURN_CONTRACT)
        f = _записать_промпт(root, tid, текст)
        return [f"отказ по пакету из спеки: дозапрос собран — {f}"]
    if _ПАКЕТ.search(блок):
        return ["нужен пакет, которого нет в спеке: спроси человека, дописать ли его в "
                "раздел «Зависимости»; сам пакет не ставь"]
    return [f"отказ: {блок[:160]}",
            f'review.py repair .superstack/review-{tid}.json --kind отказ --reason "{блок[:160]}"']


def _манифест(root: Path) -> Path:
    return root / ".superstack" / "manifest.json"


def заглушки_против_манифеста(root: Path, поля: dict) -> list:
    """Контракт заявил заглушку, а требование уже «сделано» — расхождение."""
    ids = _ЗАГЛУШКА_ТРЕБОВАНИЯ.findall(поля.get("REQUIREMENTS") or "")
    if not ids or not _манифест(root).is_file():
        return []
    import manifest as mf
    data = mf.load(_манифест(root))
    плохо = [rid for rid in ids if (mf.find(data, rid) or {}).get("status") == mf.DONE]
    return [f"контракт называет заглушкой {rid}, а в манифесте оно уже сделано: "
            "одно из двух неправда" for rid in плохо]


def заглушки_в_манифест(root: Path, поля: dict) -> list:
    """Требования, которые контракт назвал заглушкой, — статусом в манифест."""
    ids = _ЗАГЛУШКА_ТРЕБОВАНИЯ.findall(поля.get("REQUIREMENTS") or "")
    if not ids or not _манифест(root).is_file():
        return []
    out = []
    for rid in ids:
        r = subprocess.run([sys.executable, str(HERE / "manifest.py"), "set",
                            str(_манифест(root)), rid, "placeholder"],
                           capture_output=True, encoding="utf-8", errors="replace")
        out.append(f"{rid}: заглушка записана в манифест" if r.returncode in (0, 1, 2)
                   else f"{rid}: в манифест не легло")
    return out


def долг_заглушек(root: Path, data: dict, файлы: list) -> dict:
    """Каждая заглушка в файлах задачи — строкой долга; ни одной — «смотрели»."""
    нашли = False
    for отн in файлы:
        for n, строка in enumerate(_текст(root / отн).splitlines(), 1):
            i = строка.find(page_check.PLACEHOLDER)
            if i >= 0:
                нашли = True
                data = progress.add_debt(data, "stub", f"{отн}:{n}: {строка[i:].strip()[:120]}")
    return data if нашли else progress.review_debt(data, "stub")
