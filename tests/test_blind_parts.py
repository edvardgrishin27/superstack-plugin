#!/usr/bin/env python3
"""Слепая приёмка большой работы по частям.

Живой случай 30.12.2026: «в пакет на 200 000 знаков не вошли 49 файлов», и
проект крупнее предела не принимался никогда. Части снимают этот тупик, но
не имеют права ослабить приёмку: ни один файл не теряется, ни одна часть не
пропускается, а сомнение решается в сторону «нет»."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blind_kit as bkit  # noqa: E402
import run_start_kit as kit  # noqa: E402

ba = bkit._модуль("ss_parts_blind_accept", "blind_accept.py")
отв = bkit.ответы

СТРОКИ = [("R01", "explicit", "принимает заявки на ремонт техники", "done"),
          ("R02", "explicit", "складывает их в Google-таблицу", "done")]
КЛЮЧ = {1: "R01", 2: "R02"}


def файл(имя: str, знаков: int) -> tuple:
    шапка = f"diff --git a/{имя} b/{имя}\n--- a/{имя}\n+++ b/{имя}\n@@ -1 +1 @@\n"
    строк = знаков // 20
    return имя, шапка + "".join(f"+{имя[:6]:<6}{i:011d}\n" for i in range(строк))


def ответ(часть: dict, *вердикты: str, общий: str = "то самое", метка: str = "") -> str:
    return (f"{общий}\nчасть: {часть['n']} из {часть['of']}, метка "
            f"{метка or часть['mark']}\n\n"
            + "".join(f"№{n} — {в}\nдоказательство: видел {n}\n"
                      for n, в in enumerate(вердикты, 1)))


class Раскладка(unittest.TestCase):
    def test_каждый_файл_попал_ровно_в_одну_часть(self):
        shown = [файл(f"f{i:02d}.py", 45_000) for i in range(12)]
        части = ba.разложить(shown)
        self.assertGreater(len(части), 1)
        self.assertEqual([i for _, имена in части for i in имена], [p for p, _ in shown])
        self.assertEqual("".join(т for т, _ in части), "".join(t for _, t in shown))
        for тело, _ in части:
            self.assertLessEqual(len(тело), ba.MAX_DIFF)

    def test_файл_больше_предела_показан_весь_кусками(self):
        имя, text = файл("огромное.py", 500_000)
        части = ba.разложить([(имя, text)])
        self.assertGreaterEqual(len(части), 3)
        вместе = "".join(т for т, _ in части)
        for строка in text.splitlines():
            if строка.startswith("+огромн"):
                self.assertIn(строка, вместе)
        for n, (тело, имена) in enumerate(части, 1):
            self.assertLessEqual(len(тело), ba.MAX_DIFF)
            self.assertEqual(имена, [f"огромное.py (кусок {n} из {len(части)})"])
            self.assertTrue(тело.startswith("diff --git a/огромное.py"), "кусок без имени файла")

    def test_одна_строка_длиннее_предела_не_теряется(self):
        text = "diff --git a/д.json b/д.json\n+" + "я" * 450_000 + "Ю\n"
        части = ba.разложить([("д.json", text)])
        self.assertEqual(sum(т.count("я") for т, _ in части)
                         - sum(т.split("\n", 2)[1].count("я") for т, _ in части), 450_000)
        self.assertIn("Ю", части[-1][0])
        self.assertTrue(all(len(т) <= ba.MAX_DIFF for т, _ in части))


class БольшойПрогон(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.папка = kit.папка_продукта(self.tmp.name)
        kit.новое_хранилище(self.папка)
        bkit.манифест(self.папка, СТРОКИ)
        self.assertEqual(kit.начать(self.папка)[0], 0)
        self.run_dir = self.папка / ".superstack"

    def _большое(self, файлов: int = 5, лишнее: str = ""):
        for i in range(файлов):
            тело = "".join(f"строка_{i}_{k} = {k}\n" for k in range(5_000))
            kit.коммит(self.папка, f"часть{i}.py", тело + лишнее, f"таск {i}")

    def _собрать(self) -> tuple:
        код, v, err = kit.собрать(self.папка)
        self.assertIsNotNone(v, err)
        return код, v

    def _на_диск(self) -> str:
        """Как в прогоне: пакеты файлами, на экран короткая сводка."""
        import subprocess
        p = subprocess.run([sys.executable, str(bkit.at("tools", "blind_accept.py")),
                            "collect", str(self.папка), str(self.run_dir / "brief.md")],
                           capture_output=True, text=True, env=bkit.ENV, timeout=120)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def _части(self) -> list:
        return json.loads((self.run_dir / "blind-key.json").read_text("utf-8"))["parts"]

    def _ответить(self, ч: dict, *вердикты: str, **k):
        (self.run_dir / f"blind-answer-{ч['n']}.txt").write_text(ответ(ч, *вердикты, **k),
                                                                 encoding="utf-8")

    def _g4(self) -> dict:
        return bkit.g4_из(bkit.ворота_g4(self.папка)[1])

    def test_большая_работа_готова_к_приёмке_частями(self):
        self._большое()
        код, v = self._собрать()
        self.assertEqual((код, v["status"]), (0, "ready"), v["next"])
        self.assertGreater(len(v["packets"]), 1)
        показано = [f for п in v["packets"] for f in п["shown_files"]]
        self.assertEqual(sorted(показано), [f"часть{i}.py" for i in range(5)])
        for п in v["packets"]:
            self.assertEqual(п["request"], v["request"])
            self.assertEqual(len(п["words"]), 2, "у части нет слов человека")
            self.assertEqual(sorted(п["shown_files"] + п["other_files"]), sorted(показано))
        self.assertEqual(len({п["part"]["mark"] for п in v["packets"]}), len(v["packets"]))

    def test_части_ложатся_файлами_а_прежний_пакет_уходит(self):
        self.run_dir.joinpath("blind-packet.json").write_text("{}", encoding="utf-8")
        self.run_dir.joinpath("blind-packet-9.json").write_text("{}", encoding="utf-8")
        self._большое()
        экран = self._на_диск()
        n = len(self._части())
        self.assertEqual(sorted(p.name for p in self.run_dir.glob("blind-packet*.json")),
                         [f"blind-packet-{i}.json" for i in range(1, n + 1)])
        self.assertLess(len(экран), 1500)
        self.assertIn("blind-answer-N.txt", экран)

    def test_протечка_в_большой_работе_всё_так_же_провал(self):
        self._большое(лишнее="# критерий приёмки из плана\n")
        код, v = self._собрать()
        self.assertEqual((код, v["status"]), (1, "leaked"), v["next"])
        self.assertNotIn("packets", v)

    def test_слишком_много_частей_называет_виновника(self):
        было = ba.ПРЕДЕЛ_ЧАСТЕЙ
        self.addCleanup(setattr, ba, "ПРЕДЕЛ_ЧАСТЕЙ", было)
        ba.ПРЕДЕЛ_ЧАСТЕЙ = 1
        self._большое()
        v = ba.collect(self.папка, bkit.БРИФ)
        self.assertEqual(v["status"], "unknown")
        self.assertNotIn("packets", v)
        self.assertIn("часть0.py", v["next"])

    def test_все_части_сошлись_и_ворота_зелёные(self):
        self._большое()
        self._на_диск()
        части = self._части()
        for ч in части:
            self._ответить(ч, "реализовано" if ч["n"] == 1 else "не в этой части",
                           "реализовано" if ч["n"] == len(части) else "не в этой части")
        код, v, err = bkit.записать_вердикт(self.папка)
        self.assertEqual(код, 0, err)
        self.assertEqual({c["id"]: c["verdict"] for c in v["checked"]},
                         {"R01": "реализовано", "R02": "реализовано"})
        g = self._g4()
        self.assertEqual(g["status"], "pass", g["detail"])

    def test_без_ответа_на_часть_вердикта_нет(self):
        self._большое()
        self._на_диск()
        части = self._части()
        for ч in части[:-1]:
            self._ответить(ч, "реализовано", "реализовано")
        код, v, _ = bkit.записать_вердикт(self.папка)
        self.assertEqual(код, 2)
        self.assertIn(f"на части: {len(части)}", v["next"])
        self.assertNotEqual(self._g4()["status"], "pass")

    def test_ответ_соседа_и_ответ_прошлой_сборки_не_принимаются(self):
        self._большое()
        self._на_диск()
        части = self._части()
        for ч in части:
            self._ответить(ч, "реализовано", "реализовано")
        сосед = (self.run_dir / "blind-answer-1.txt").read_text("utf-8")
        (self.run_dir / "blind-answer-2.txt").write_text(сосед, encoding="utf-8")
        код, v, _ = bkit.записать_вердикт(self.папка)
        self.assertEqual(код, 2)
        self.assertTrue(any(u.startswith("часть 2:") for u in v["unparsed"]), v["unparsed"])
        self.assertNotEqual(self._g4()["status"], "pass")
        # Код поправили и собрали заново: старые ответы больше не про эту работу.
        self._ответить(части[1], "реализовано", "реализовано")
        self.assertEqual(bkit.записать_вердикт(self.папка)[0], 0)
        kit.коммит(self.папка, "часть0.py", "переписано = 1\n" * 9_000, "правка")
        self._на_диск()
        self.assertEqual(bkit.записать_вердикт(self.папка)[0], 2)

    def test_убранная_из_записи_часть_гасит_ворота(self):
        self._большое()
        self._на_диск()
        for ч in self._части():
            self._ответить(ч, "реализовано", "реализовано")
        self.assertEqual(bkit.записать_вердикт(self.папка)[0], 0)
        путь = self.run_dir / "manifest.json"
        d = json.loads(путь.read_text("utf-8"))
        d["blind"]["parts"].pop()
        путь.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        g = self._g4()
        self.assertEqual(g["status"], "unknown", g["detail"])
        self.assertIn("не все части", g["detail"])

    def test_изменённый_ответ_части_гасит_ворота(self):
        self._большое()
        self._на_диск()
        for ч in self._части():
            self._ответить(ч, "реализовано", "реализовано")
        self.assertEqual(bkit.записать_вердикт(self.папка)[0], 0)
        with open(self.run_dir / "blind-answer-2.txt", "a", encoding="utf-8") as f:
            f.write("\nправка после разбора\n")
        self.assertIn("изменился после разбора", self._g4()["detail"])

    def test_маленькая_работа_после_большой_снова_одним_пакетом(self):
        self._большое()
        self._на_диск()
        for i in range(5):
            kit.коммит(self.папка, f"часть{i}.py", "x = 1\n", "сжали")
        self._на_диск()
        self.assertEqual([p.name for p in self.run_dir.glob("blind-packet*.json")],
                         ["blind-packet.json"])
        self.assertNotIn("parts", json.loads(
            (self.run_dir / "blind-key.json").read_text("utf-8")))


class Сведение(unittest.TestCase):
    Ч = [{"n": n, "of": 3, "mark": f"{n}" * 8} for n in (1, 2, 3)]

    def _свести(self, *строки) -> dict:
        return отв.свести([отв.разобрать(ответ(ч, *в), КЛЮЧ, "", ч)
                           for ч, в in zip(self.Ч, строки)], КЛЮЧ)

    def test_берётся_худший_вердикт(self):
        v = self._свести(("реализовано", "реализовано"), ("частично", "нет"),
                         ("реализовано", "частично"))
        self.assertEqual([c["verdict"] for c in v["checked"]], ["частично", "нет"])
        self.assertEqual(v["checked"][0]["where"], "часть 2: видел 1")

    def test_никто_не_нашёл_значит_нет(self):
        v = self._свести(*[("реализовано", "не в этой части")] * 3)
        self.assertEqual(v["checked"][1]["verdict"], "нет")
        self.assertEqual(v["unparsed"], [])

    def test_общий_вердикт_не_приукрашен(self):
        def общий(*в):
            return отв.свести([{"overall": x, "checked": [], "undisclosed": [],
                                "extras": [], "unparsed": []} for x in в], {})["overall"]
        self.assertEqual(общий("то самое", "то самое"), "то самое")
        self.assertEqual(общий("то самое", "частично"), "частично")
        self.assertEqual(общий("то самое", "не то"), "не то")
        self.assertIsNone(общий("то самое", None))

    def test_в_приёмке_целиком_не_в_этой_части_не_принимается(self):
        v = отв.разобрать("то самое\n№1 — реализовано\n№2 — не в этой части\n", КЛЮЧ)
        self.assertTrue(any("№2" in u for u in v["unparsed"]), v["unparsed"])

    def test_приёмщик_знает_правила_части(self):
        for слово in ("`часть: <n> из <of>, метка <mark>`", "не в этой части", "other_files"):
            self.assertIn(слово, bkit.at("agents", "blind-acceptance.md").read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
