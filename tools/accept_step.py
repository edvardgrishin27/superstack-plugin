#!/usr/bin/env python3
"""Приёмка шага одной строкой (волна 6, шаг 4).

Строитель и проверяющий раньше читали вывод тысячи тестов, чтобы понять,
принят ли шаг. Решение считается, а не читается: весь набор, поломки шага (по
карте «поломка → тесты» — минуты, а не часы) и быстрая планка. На выходе одна
строка и код. Полной планки шаг не ждёт: её ждёт волна (`accept_wave.py`).

  python3 tools/accept_step.py <шаг> [--json]

  Шаг W6.S4 принят
  Шаг W6.S4 не принят: <первая причина>
  Шаг W6.S4 не измерен: <почему>

  код 0 — принят; 1 — не принят; 2 — не измерено (нет шага в списке волн,
  дерево держит чужой прогон); 3 — ошибка вызова.

Команды и пути подменяются теми же переменными окружения, что у приёмки
волны (`SUPERSTACK_ACCEPT_*`): одна механика, два масштаба.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import accept_wave as aw  # noqa: E402


def load_step(шаг: str) -> tuple:
    """(поломки, тесты) шага. Список волн — тот же, что у приёмки волны."""
    p = aw.waves_path()
    try:
        if aw.os.environ.get("SUPERSTACK_ACCEPT_WAVES") or p.is_file():
            data = json.loads(p.read_text("utf-8"))
        else:
            import registry
            data = registry.чисто(registry.прочитать(aw.ROOT, "волны"))
    except Exception as e:  # noqa: BLE001 — нечитаемый список: не измерено
        raise aw.Stop(2, f"список волн не прочитан: {e}")
    rec = data.get(шаг)
    if not isinstance(rec, dict):
        raise aw.Stop(2, f"шага {шаг} нет в списке волн")
    muts = list(dict.fromkeys(rec.get("mutations") or []))
    if not muts:
        raise aw.Stop(1, f"у шага {шаг} нет ни одной поломки")
    return muts, list(dict.fromkeys(rec.get("tests") or []))


def accept(шаг: str) -> tuple:
    try:
        muts, tests = load_step(шаг)
        aw.check_tests_exist(tests)
        беда = aw.foreign_run()
        if беда:
            raise aw.Stop(2, беда)
        aw.pytest_is_green()
        aw.mutations_are_caught(muts)
        aw.quick_is_clean()
    except aw.Stop as s:
        слово = "не измерен" if s.code == 2 else "не принят"
        return s.code, f"Шаг {шаг} {слово}: {s.why}"
    return 0, f"Шаг {шаг} принят"


def main(argv: list) -> int:
    шаги = [a for a in argv if not a.startswith("--")]
    if len(шаги) != 1 or not re.fullmatch(r"W\d+\.S\d+[a-z]?", шаги[0]) or \
            set(a for a in argv if a.startswith("--")) - {"--json"}:
        print("вызов: accept_step.py <шаг, например W6.S4> [--json]", file=sys.stderr)
        return 3
    код, строка = accept(шаги[0])
    print(json.dumps({"code": код, "step": шаги[0], "line": строка}, ensure_ascii=False)
          if "--json" in argv else строка)
    return код


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
