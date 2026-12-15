#!/usr/bin/env python3
"""Новая волна не начинается, пока не вышла предыдущая (решение владельца 14.12.2026).

Три волны подряд (10, 11, 12) копились без выпуска, и выпуск разросся до
полной планки на 12 часов, которая так и не закончилась. Волна, начатая
раньше выпуска прежней, — шаг `W<N>.S*` в data/waves, когда волна N-1 не
записана ни в один выпуск data/releases.json."""
from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import REPO  # noqa: E402

sys.path.insert(0, str(REPO / "tools"))
import release_check  # noqa: E402

ШАГ = re.compile(r"^W(\d+)\.S")


def волны_в_работе(каталог: Path) -> set:
    return {int(m.group(1)) for f in каталог.glob("*.json")
            if (m := ШАГ.match(f.name))}


def нарушения(в_работе: set, выпуски: list) -> list:
    """Волны, начатые раньше выпуска предыдущей."""
    вышли = {w for r in выпуски for w in r.get("waves") or []}
    if not вышли:
        return []
    return sorted(w for w in в_работе if w > max(вышли) + 1)


class ПорядокВолн(unittest.TestCase):
    def выпуски(self) -> list:
        return json.loads((REPO / "data" / "releases.json").read_text("utf-8"))["releases"]

    def test_нет_волны_через_голову_выпуска(self):
        лишние = нарушения(волны_в_работе(REPO / "data" / "waves"), self.выпуски())
        self.assertEqual(лишние, [], f"волна {лишние} начата до выпуска предыдущей")

    def test_правило_ловит_забег(self):
        self.assertEqual(нарушения({12, 13, 14}, [{"waves": [12]}]), [14])
        self.assertEqual(нарушения({13}, [{"waves": [10, 11, 12]}]), [])

    def test_у_выпуска_пакета_есть_запись(self):
        """Проверка выпуска требует записи: без неё правило выше не с чем сверять."""
        версия = release_check.версия_пакета()
        self.assertIn(версия, [r["version"] for r in self.выпуски()],
                      f"версии {версия} нет в data/releases.json")


if __name__ == "__main__":
    unittest.main()
