#!/usr/bin/env python3
"""Снимки папки продукта: у «верни как было» появляется адрес.

Дефект, ради которого написан инструмент. Сборка /go писала в папку продукта
код и страницы и не оставляла ни одной точки возврата: единственный откат в
системе возвращал настройки Claude Code, а вчерашний код возвращать было
нечем. На просьбу «верни как было» человек слышал «откатывать нечего».

Здесь заперта вся цепочка целиком, а не наличие файла: папка без хранилища
берётся под снимки, правка попадает в снимок, возврат к первому снимку
возвращает прежнее содержимое — И ПРИ ЭТОМ не уносит с собой более поздние
снимки. Последнее — не украшение: возврат, стирающий историю, отнимает адрес
у следующей просьбы «верни как было», и делает это молча.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import at  # noqa: E402
import run_start_kit as kit  # noqa: E402

ИНСТРУМЕНТ = at("tools", "checkpoint.py")


class Снимки(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.папка = Path(self.tmp.name)

    def _прогон(self, *args: str) -> tuple:
        p = subprocess.run([sys.executable, str(ИНСТРУМЕНТ), str(self.папка),
                            *args, "--json"],
                           capture_output=True, text=True, timeout=120)
        return p.returncode, json.loads(p.stdout)

    def _этапы(self) -> list:
        код, v = self._прогон("list")
        return [s["этап"] for s in v["снимки"]]

    def test_вернуть_как_было_имеет_адрес(self):
        """init заводит снимки, snap запоминает правку, back возвращает файл —
        и более поздний снимок после возврата остаётся на месте."""
        файл = self.папка / "страница.txt"
        файл.write_text("было\n", encoding="utf-8")

        код, v = self._прогон("init")
        self.assertEqual(код, 0, v["линия"])
        self.assertTrue((self.папка / ".git").is_dir(),
                        "папка не взята под снимки — возвращать не к чему")

        файл.write_text("стало\n", encoding="utf-8")
        код, v = self._прогон("snap", "Пишем код")
        self.assertEqual(код, 0, v["линия"])
        self.assertTrue(v["снято"], v["линия"])
        self.assertIn("Пишем код", self._этапы())

        код, v = self._прогон("back", "как было до начала")
        self.assertEqual(код, 0, v["линия"])
        self.assertEqual(файл.read_text(encoding="utf-8"), "было\n",
                         "возврат к снимку не вернул прежнее содержимое")
        self.assertIn("Пишем код", self._этапы(),
                      "возврат унёс с собой более поздний снимок: следующая "
                      "просьба «верни как было» осталась без адреса")

    # --- цель отката: снимок, возврат к которому что-то меняет ------------
    def _правка(self, текст: str):
        (self.папка / "страница.txt").write_text(текст, encoding="utf-8")

    def test_цель_отката_это_до_правки_а_не_последний_снимок(self):
        self._правка("v1\n")
        self._прогон("init")
        self._правка("v2\n")
        self._прогон("snap", "до правки: х")
        self._правка("v3\n")
        self._прогон("snap", "после правки: у")
        код, v = self._прогон("list")
        self.assertEqual(код, 0, v["линия"])
        self.assertEqual(v["последний"]["этап"], "после правки: у")
        self.assertEqual(v["цель_отката"]["этап"], "до правки: х",
                         "цель — самый свежий снимок, равный папке: «верни "
                         "как было» ничего не вернёт")

    def test_вторая_правка_подряд_цель_предыдущее_после(self):
        self._правка("v1\n")
        self._прогон("init")
        self._правка("v2\n")
        self._прогон("snap", "после правки: а")
        self._правка("v3\n")  # «до правки» не снят: дерево было чистым
        self._прогон("snap", "после правки: б")
        код, v = self._прогон("list")
        self.assertEqual(код, 0, v["линия"])
        self.assertEqual(v["цель_отката"]["этап"], "после правки: а")

    def test_только_равные_снимки_цели_нет(self):
        self._правка("v1\n")
        self._прогон("init")
        код, v = self._прогон("list")
        self.assertEqual(код, 0, v["линия"])
        self.assertTrue(v["снимки"])
        self.assertFalse(v.get("цель_отката"),
                         "цель названа, хотя все снимки равны папке")

    def test_возврат_к_равному_снимку_это_отказ(self):
        self._правка("v1\n")
        self._прогон("init")
        self._правка("v2\n")
        self._прогон("snap", "после правки: у")
        до = self._этапы()
        код, v = self._прогон("back", "после правки: у")
        self.assertEqual(код, 1, v["линия"])
        self.assertIn("возвращать некуда", v["линия"])
        self.assertEqual(self._этапы(), до,
                         "отказ оставил в истории лишние снимки")


class ТочкаНачалаПрогона(unittest.TestCase):
    """Точка, от которой приёмка и покрытие считают работу прогона.

    Дефект: к фазе приёмки почти вся работа уже лежала в последнем снимке, а
    разница собиралась от него. Судья видел хвост работы и не знал об этом.
    Точку начала не писал никто — в существующей папке заведение «ничего не
    меняло» и sha не возвращало.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.папка = kit.папка_продукта(self.tmp.name)
        kit.новое_хранилище(self.папка)

    def test_пустая_папка_начинается_с_пустого_дерева(self):
        код, v, err = kit.начать(self.папка)
        self.assertEqual(код, 0, err)
        т = kit.точка(self.папка)
        self.assertEqual(т["sha"], kit.ПУСТОЕ_ДЕРЕВО, т)
        self.assertEqual(т["kind"], "empty-tree")
        self.assertTrue(т["at"])

    def test_чужие_правки_снимаются_до_точки_и_в_пакет_не_попадают(self):
        kit.коммит(self.папка, "старое.py", "print(1)\n", "работа человека")
        kit.записать(self.папка, "старое.py", "print(1)\nprint(2)\n")
        kit.записать(self.папка, "черновик человека.txt", "его заметки\n")

        код, v, err = kit.начать(self.папка)
        self.assertEqual(код, 0, err)
        т = kit.точка(self.папка)
        self.assertEqual(т["kind"], "snapshot", т)
        self.assertEqual(т["sha"], kit.git(self.папка, "rev-parse", "HEAD"),
                         "точка не равна снимку чужих правок")

        kit.коммит(self.папка, "код.py", "def вход(): pass\n", "таск 1")
        код, v, err = kit.собрать(self.папка)
        self.assertEqual(код, 0, err)
        self.assertEqual(v["shown_files"], ["код.py"],
                         "несохранённая работа человека ушла судье как "
                         "работа прогона")

    def test_повторный_вызов_точку_не_меняет_а_fresh_меняет(self):
        kit.коммит(self.папка, "а.py", "x = 1\n", "было")
        self.assertEqual(kit.начать(self.папка)[0], 0)
        первая = kit.точка(self.папка)

        kit.коммит(self.папка, "б.py", "y = 2\n", "таск 1")
        код, v, err = kit.начать(self.папка)
        self.assertEqual(код, 0, err)
        self.assertEqual(kit.точка(self.папка)["sha"], первая["sha"],
                         "продолжение прогона сдвинуло точку начала: приёмка "
                         "увидела бы только хвост")
        self.assertFalse(v["записана"])

        код, v, err = kit.начать(self.папка, "--fresh")
        self.assertEqual(код, 0, err)
        новая = kit.точка(self.папка)["sha"]
        self.assertNotEqual(новая, первая["sha"], "--fresh точку не сменил")
        self.assertEqual(новая, kit.git(self.папка, "rev-parse", "HEAD"))

    def test_папка_без_снимков_точки_не_получает(self):
        голая = Path(self.tmp.name) / "голая"
        голая.mkdir()
        код, v, err = kit.начать(голая)
        self.assertEqual(код, 1, err)
        self.assertIsNone(kit.точка(голая))


if __name__ == "__main__":
    unittest.main()
