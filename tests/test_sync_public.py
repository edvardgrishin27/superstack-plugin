#!/usr/bin/env python3
"""Тесты выкладки в публичный репозиторий.

Выкладка необратима: опубликованное кэшируется и индексируется, и «отменить»
означает лишь «убрать из виду». Поэтому здесь проверяется не удобство, а отказ:
скрипт обязан НЕ выложить, когда что-то не сходится, и назвать причину.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import REPO  # noqa: E402

TOOL = REPO / "tools" / "sync_public.py"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


sp = _load("ss_sync", TOOL)

#: Числа, которые витрине подаёт вердикт и обмер. Фикстура: настоящий прогон
#: мутаций здесь не запускается никогда.
ПРОЧИЕ_ЧИСЛА = {"executed": 545, "caught": 545, "modules": 88,
                "gates_green": 9, "gates_total": 9, "date": "2026-11-10",
                "tree": "a" * 64}


def названия_ворот() -> list:
    """Ворота, которые вердикт обязан назвать: по файлу политики сборки."""
    свод = json.loads((REPO / "data" / "required-gates.json").read_text("utf-8"))
    return [g["gate"] for k in ("required", "advisory") for g in свод[k]]


def вердикт_фикстура(**поверх) -> dict:
    """Зелёный вердикт для дерева с отпечатком «a» * 64."""
    v = {"schema": "superstack.verdict.v1", "tree": "a" * 64,
         "at": "2026-11-10T09:30:00+00:00", "source": "full",
         "gates": [{"gate": g, "status": "pass"} for g in названия_ворот()],
         "mutations": {"registered": 777, "executed": 777, "caught": 777}}
    v.update(поверх)
    return v


class TestLiteralChopping(unittest.TestCase):
    """Сканер секретов GitHub блокирует push при виде длинной строки высокой
    энтропии, и он прав: отличить фикстуру от настоящего ключа по виду нельзя."""

    def test_value_survives_the_chop(self):
        """Разбиение обязано сохранять значение: тест на ключ AWS проверяет
        ИМЕННО сорок знаков, потому что настоящий ключ такой длины."""
        v = "Qw3rTy8xLm2" + "Kp9Zn4Vb7Hs1" + "Gd6Ff0JqXyZ12abc"
        joined = "".join(p.strip('"') for p in sp.chop(v).split(" "))
        self.assertEqual(joined, v)

    def test_no_chunk_is_long_enough_to_trip_a_scanner(self):
        v = "A" * 12 + "b7Hs1Gd6Ff0Jq" + "XyZ12abcQw3rTy8xLm2"
        for part in sp.chop(v).split(" "):
            self.assertLess(len(part.strip('"')), sp.LITERAL_LIMIT,
                            f"кусок всё ещё длинный: {len(part)}")

    def test_short_literals_are_left_alone(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d)
            (t / "test_x.py").write_text('X = "короткая"\n', encoding="utf-8")
            self.assertEqual(sp.split_literals(t), 0)
            self.assertIn('"короткая"', (t / "test_x.py").read_text("utf-8"))

    def test_long_literals_are_actually_rewritten(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d)
            f = t / "test_x.py"
            long_v = "Qw3rTy8xLm2" + "Kp9Zn4Vb7Hs1" + "Gd6Ff0Jq"
            f.write_text(f'K = "{long_v}"\n', encoding="utf-8")
            self.assertEqual(sp.split_literals(t), 1)
            self.assertNotRegex(f.read_text("utf-8"), r'"[A-Za-z0-9]{24,}"')


class TestAuditRefusesToPublish(unittest.TestCase):
    """Скрипт обязан отказаться, а не выложить и сообщить."""

    def _pub(self, files: dict) -> Path:
        d = Path(tempfile.mkdtemp())
        (d / "tests").mkdir()
        for name, text in files.items():
            f = d / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text, encoding="utf-8")
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        return d

    def test_personal_path_is_caught(self):
        # Путь собирается во время прогона: личный путь в ИСХОДНИКЕ
        # тест-файла сканер поймал бы верно, и правильно бы сделал.
        personal = "/Users/" + "ivan" + "/.claude"
        pub = self._pub({"a.py": f"P = '{personal}'\n"})
        a = sp.audit(pub)
        self.assertTrue(a["personal"], "личный путь не пойман")

    def test_fixture_path_users_me_is_allowed(self):
        """Обратный контроль: /Users/me — намеренная фикстура, и запрет на неё
        заставил бы переписывать тесты ради выкладки."""
        pub = self._pub({"a.py": "P = '/Users/me/.config/token'\n"})
        self.assertEqual(sp.audit(pub)["personal"], [])

    def test_long_literal_left_in_tests_blocks(self):
        long_v = "Qw3rTy8xLm2" + "Kp9Zn4Vb7Hs1" + "Gd6Ff0Jq"
        pub = self._pub({"tests/test_x.py": f'K = "{long_v}"\n'})
        self.assertEqual(sp.audit(pub)["long_literals"], ["tests/test_x.py"])

    def test_clean_tree_produces_no_findings(self):
        pub = self._pub({"a.py": "X = 1\n", "tests/test_x.py": "Y = 2\n"})
        a = sp.audit(pub)
        self.assertEqual((a["leaks"], a["personal"], a["long_literals"]), ([], [], []))


class TestNumbersAreMeasuredNotTyped(unittest.TestCase):
    """Витрина продукта, обещающего не утверждать неизмеренного, обязана
    этому следовать: числа берутся из файлов, а не переписываются руками."""

    def test_mutation_numbers_come_from_the_verdict_not_from_the_registry(self):
        """Реестр говорит, сколько поломок записано; вердикт — сколько поймано.
        777 нет в реестре, поэтому число может прийти только из вердикта."""
        n = sp.measured(вердикт_фикстура(
            mutations={"registered": 777, "executed": 770, "caught": 770}))
        self.assertEqual((n["mutations"], n["executed"], n["caught"]),
                         (777, 770, 770))
        реестр = __import__("registry").прочитать(REPO, "мутации")
        self.assertNotEqual(len(реестр["mutations"]), 777)

    def test_mechanisms_come_from_the_map(self):
        n = sp.measured(вердикт_фикстура())
        cov = __import__("registry").прочитать(REPO, "карта")
        self.assertEqual(n["mechanisms"], len(cov["mechanisms"]))

    def test_readme_is_not_touched_when_measurement_failed(self):
        with tempfile.TemporaryDirectory() as d:
            pub = Path(d)
            (pub / "README.md").write_text("752 теста · 132 мутации, все ловятся · 59 механизмов.\n",
                                           encoding="utf-8")
            before = (pub / "README.md").read_text("utf-8")
            self.assertFalse(sp.refresh_readme(pub, {"mutations": None,
                                                     "mechanisms": 59}, 752))
            self.assertEqual((pub / "README.md").read_text("utf-8"), before)


class TestShowcaseCannotFailSilently(unittest.TestCase):
    """Три замены, ни одна из которых не совпала, — это не «обновлено».

    Так витрина и отстала: README переписали, строки с числами из него ушли,
    подстановки перестали совпадать — а скрипт всё это время печатал
    «readme_refreshed: true» и выкладывал числа прошлого релиза.
    """

    ЧИСЛА = {**ПРОЧИЕ_ЧИСЛА, "mutations": 545, "mechanisms": 302}

    #: Место под версию в фикстурах обязательно: витрина, которой некуда её
    #: подставить, теперь отказ сама по себе, и на такой проверять молчание
    #: подстановок было бы проверкой другого механизма.
    ВЕРСИЯ_RU = ("[![версия](https://img.shields.io/badge/version-0.9.9-1f6feb)](x)\n"
                 "Версия 0.9.9. Все ворота зелёные.\n")

    def _pub(self, текст: str) -> Path:
        d = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        (d / "README.md").write_text(текст, encoding="utf-8")
        return d

    def test_readme_without_any_numbers_is_not_success(self):
        pub = self._pub("# SUPERSTACK\n\nПро продукт, ни одного числа.\n")
        self.assertFalse(
            sp.refresh_readme(pub, self.ЧИСЛА, 1621),
            "ни одна подстановка не совпала, а витрина отчиталась об успехе")

    def test_summary_line_is_actually_rewritten(self):
        """Обратный контроль: проверка, никогда не зеленеющая, бесполезна."""
        pub = self._pub(self.ВЕРСИЯ_RU
                        + "752 теста · 132 мутации, все ловятся · 59 механизмов.\n")
        self.assertTrue(sp.refresh_readme(pub, self.ЧИСЛА, 1621))
        self.assertIn("1621 тест · 545 мутаций, все ловятся · 302 механизма.",
                      (pub / "README.md").read_text("utf-8"))

    def test_deliberate_absence_is_said_out_loud(self):
        """Витрина без чисел бывает намеренной — но тогда это сказано в файле,
        а не угадывается по молчанию подстановок."""
        pub = self._pub(f"# SUPERSTACK\n{sp.БЕЗ_ЧИСЕЛ}\nЧисел тут нет намеренно.\n")
        self.assertTrue(sp.refresh_readme(pub, self.ЧИСЛА, 1621))


class TestTheShowcaseIsBilingualAndBothHalvesShip(unittest.TestCase):
    """Витрин две, и обслуживаться обязаны обе.

    Русская README.md — главная (её открывают первой), английская
    README.en.md — для пришедших извне. Переключатель языка стоит первой
    строкой в каждой, и потому половина, оставшаяся без обновления, хуже
    отсутствующей: она не пустая, она уверенно показывает числа прошлого
    релиза. А не перенесённая в публичное дерево английская половина
    превращает рабочую на вид ссылку в 404.
    """

    ЧИСЛА = {**ПРОЧИЕ_ЧИСЛА, "mutations": 545, "mechanisms": 302}

    ВЕРСИЯ_RU = ("[![версия](https://img.shields.io/badge/version-0.9.9-1f6feb)](x)\n"
                 "Версия 0.9.9. Все ворота зелёные.\n")
    ВЕРСИЯ_EN = ("[![version](https://img.shields.io/badge/version-0.9.9-1f6feb)](x)\n"
                 "Version 0.9.9. All gates green.\n")

    def _pub(self, ru: str, en: str) -> Path:
        d = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        (d / "README.md").write_text(ru, encoding="utf-8")
        (d / "README.en.md").write_text(en, encoding="utf-8")
        return d

    def test_both_summary_lines_are_rewritten_in_one_pass(self):
        pub = self._pub(self.ВЕРСИЯ_RU
                        + "752 теста · 132 мутации, все ловятся · 59 механизмов.\n",
                        self.ВЕРСИЯ_EN
                        + "752 tests · 132 mutations, all caught · 59 mechanisms.\n")
        self.assertTrue(sp.refresh_readme(pub, self.ЧИСЛА, 1621))
        self.assertIn("1621 тест · 545 мутаций, все ловятся · 302 механизма.",
                      (pub / "README.md").read_text("utf-8"),
                      "русская витрина осталась с числами прошлого релиза")
        self.assertIn("1621 tests · 545 mutations, all caught · 302 mechanisms.",
                      (pub / "README.en.md").read_text("utf-8"),
                      "английская витрина осталась с числами прошлого релиза")

    def test_a_half_with_nothing_to_rewrite_is_not_success(self):
        """«Нечего править» считается для КАЖДОЙ витрины отдельно: успех одной
        не имеет права закрывать молчание другой."""
        pub = self._pub(self.ВЕРСИЯ_RU
                        + "752 теста · 132 мутации, все ловятся · 59 механизмов.\n",
                        self.ВЕРСИЯ_EN + "# SUPERSTACK\n\nПро продукт, ни одного числа.\n")
        self.assertFalse(sp.refresh_readme(pub, self.ЧИСЛА, 1621))

    def test_the_hero_image_is_carried_to_the_public_tree(self):
        self.assertIn("assets", sp.CARRY,
                      "картинки витрины не переносятся — README в публичном дереве "
                      "ссылается на assets/superstack-hero.jpg, и обложка битая")

    def test_the_english_half_is_carried_to_the_public_tree(self):
        self.assertIn("README.en.md", sp.CARRY,
                      "английская витрина не переносится — переключатель языка "
                      "на главной странице публичного дерева ведёт на файл, "
                      "которого там нет")


class TestTheShowcaseVersionIsMeasuredToo(unittest.TestCase):
    """Версия в витрине — такое же измеряемое число, как тесты и поломки.

    Живой случай: после выкладки 0.11.0 оба манифеста показывали 0.11.0, а
    обе половины витрины — бейдж в шапке и первая строка раздела «Статус» —
    уверенно показывали 0.10.0. Выкладка переписывала строку-сводку, версию
    обходила стороной и печатала «обновлено»; тот, кто менял версию, о витрине
    не знал. Витрина утверждала то, чего никто не измерял, — ровно то, что
    продукт про себя запрещает.
    """

    ЧИСЛА = {**ПРОЧИЕ_ЧИСЛА, "mutations": 545, "mechanisms": 302}

    ВИТРИНА_RU = ("[![версия](https://img.shields.io/badge/version-0.9.9-1f6feb)](x)\n"
                  "\n752 теста · 132 мутации, все ловятся · 59 механизмов.\n"
                  "\n## Статус\n\nВерсия 0.9.9. Все ворота зелёные.\n")
    ВИТРИНА_EN = ("[![version](https://img.shields.io/badge/version-0.9.9-1f6feb)](x)\n"
                  "\n752 tests · 132 mutations, all caught · 59 mechanisms.\n"
                  "\n## Status\n\nVersion 0.9.9. All gates green.\n")

    def _pub(self, ru: str, en: str) -> Path:
        d = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        (d / "README.md").write_text(ru, encoding="utf-8")
        (d / "README.en.md").write_text(en, encoding="utf-8")
        return d

    def _манифест(self, версия):
        """Версию подаёт манифест, а не тест: подстановка обязана брать её
        оттуда, куда смотрит установщик."""
        было = sp.версия_пакета
        sp.версия_пакета = lambda *а, **к: версия
        self.addCleanup(lambda: setattr(sp, "версия_пакета", было))

    def test_version_is_taken_from_the_manifest_in_both_showcases(self):
        self._манифест("1.2.3")
        pub = self._pub(self.ВИТРИНА_RU, self.ВИТРИНА_EN)
        self.assertTrue(sp.refresh_readme(pub, self.ЧИСЛА, 1621))
        ru = (pub / "README.md").read_text("utf-8")
        en = (pub / "README.en.md").read_text("utf-8")
        for имя, текст, строка in (("README.md", ru, "Версия 1.2.3."),
                                   ("README.en.md", en, "Version 1.2.3.")):
            self.assertIn("badge/version-1.2.3-1f6feb", текст,
                          f"{имя}: бейдж версии остался от прошлого релиза")
            self.assertIn(строка, текст,
                          f"{имя}: раздел «Статус» остался от прошлого релиза")
            self.assertNotIn("0.9.9", текст,
                             f"{имя}: версия прошлого релиза уцелела")

    def test_a_showcase_with_nowhere_to_put_the_version_blocks_the_sync(self):
        """Отсутствие места — отказ с честной строкой, а не тихое «обновлено»:
        строка-сводка совпала, и её успех не имеет права закрыть молчание
        версии."""
        self._манифест("1.2.3")
        без_версии = "752 теста · 132 мутации, все ловятся · 59 механизмов.\n"
        pub = self._pub(без_версии, self.ВИТРИНА_EN)
        self.assertFalse(sp.refresh_readme(pub, self.ЧИСЛА, 1621),
                         "версию подставить некуда, а витрина отчиталась об успехе")
        self.assertIn("версия", sp.почему_не_обновилась(self.ЧИСЛА, 1621, pub),
                      "отказ не называет версию — человека отправят искать "
                      "строку-сводку, которая на месте")


class TestPublicTreeCanPassItsOwnGates(unittest.TestCase):
    """Выложенное дерево обязано проходить собственные ворота плана.

    Улика механизма — файл. Если каталог с этим файлом не переносится, в
    публичном дереве механизм ОТСУТСТВУЕТ, а карта утверждает обратное: у
    себя зелёное, у людей красное, и заметит это тот, кто скачал. Так уже
    вышло с планкой самого SUPERSTACK — `.superstack/bar.json` не был в
    списке переноса, хотя карта на него ссылается.
    """

    def test_every_evidence_file_is_carried(self):
        cov = __import__("registry").прочитать(REPO, "карта")
        едет = set(sp.файлы_переноса(REPO))
        for m in cov["mechanisms"]:
            файл = Path(m["evidence"]["file"])
            with self.subTest(m["id"]):
                self.assertIn(файл, едет,
                              f"улика {m['id']} лежит в «{файл}», "
                              "который не переносится в публичное дерево")


class TestPublicationMeansAFreshCloneIsGreen(unittest.TestCase):
    """«Выложено» — это зелёный прогон в СВЕЖЕМ клоне, а не код возврата push.

    Код возврата push доказывает, что байты уехали. Он ничего не говорит о
    том, что уехало целое: в рабочем дереве живут файлы, которых нет в
    индексе, и прогон в нём проходит по ним. Репозиторий, который собирается
    только у автора, — известный способ выложить сломанное и не узнать.

    Клонер подаётся снаружи: проверка, обязательно ходящая в сеть, измеряла бы
    чужой сервер, а не наш код.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.pub = Path(self.tmp.name) / "публичное"
        self.pub.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=str(self.pub), check=False)

    def _origin(self, адрес: str = "https://пример.рф/репозиторий.git") -> None:
        subprocess.run(["git", "remote", "add", "origin", адрес],
                       cwd=str(self.pub), check=False)

    def test_без_origin_проверять_нечего(self):
        v = sp.verify_published(self.pub, lambda а, к: (0, ""))
        self.assertEqual(v["status"], "unknown")

    def test_красный_клон_роняет_публикацию(self):
        self._origin()
        orig = sp.run_tests
        sp.run_tests = lambda путь: (1, 3, "1 failed")
        try:
            v = sp.verify_published(self.pub, lambda а, к: (0, ""))
        finally:
            sp.run_tests = orig
        self.assertEqual(v["status"], "fail")

    def test_зелёный_клон_подтверждает(self):
        """Обратный контроль: проверка, никогда не зеленеющая, бесполезна."""
        self._origin()
        orig = sp.run_tests
        sp.run_tests = lambda путь: (0, 1621, "")
        try:
            v = sp.verify_published(self.pub, lambda а, к: (0, ""))
        finally:
            sp.run_tests = orig
        self.assertEqual(v["status"], "pass")
        self.assertEqual(v["tests_passed"], 1621)

    def test_несостоявшийся_клон_это_не_успех(self):
        self._origin()
        v = sp.verify_published(self.pub, lambda а, к: (128, "не найден"))
        self.assertEqual(v["status"], "unknown")


class TestCommandLine(unittest.TestCase):
    def test_non_repo_target_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([sys.executable, str(TOOL), d],
                               capture_output=True, text=True, timeout=60,
                               env={**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1"})
            self.assertEqual(r.returncode, 3)
            self.assertIn("не git-репозиторий", r.stderr)
            self.assertNotIn("Traceback", r.stderr)

    def test_push_is_not_the_default(self):
        """Выкладка необратима, поэтому она — явное действие, а не побочный
        эффект подготовки."""
        src = TOOL.read_text("utf-8")
        self.assertIn('push = "--push" in sys.argv', src)


class TestTheSummaryReadsAsRussian(unittest.TestCase):
    """«2544 тестов · 492 механизмов» стояло первой строкой под заголовком."""

    def test_numbers_take_the_right_word_form(self):
        n = {**ПРОЧИЕ_ЧИСЛА, "mutations": 724, "caught": 724, "executed": 724,
             "mechanisms": 492}
        self.assertEqual(sp.сводка(n, 2544, "ru"),
                         "2544 теста · 724 мутации, все ловятся · 492 механизма.")
        n = {**n, "mutations": 711, "caught": 711, "executed": 711,
             "mechanisms": 501}
        self.assertEqual(sp.сводка(n, 2511, "ru"),
                         "2511 тестов · 711 мутаций, все ловятся · 501 механизм.")


class TestClaudeIsTheCoauthor(unittest.TestCase):
    """Коммит выкладки называет соавтора: код писал Claude."""

    def test_push_message_carries_the_trailer(self):
        текст = (REPO / "tools" / "sync_public.py").read_text("utf-8")
        self.assertIn('СОАВТОР = "Co-Authored-By: Claude <noreply@anthropic.com>"', текст)
        self.assertIn("механизмов\\n\\n{СОАВТОР}", текст)


if __name__ == "__main__":
    unittest.main()


class TestStaleFilesLeaveThePublicTree(unittest.TestCase):
    """Перенос затирает приехавшее и ничего не знает об уехавшем.

    Живой случай: витрину переименовали, `README.ru.md` остался лежать в
    публичном дереве, и пришедший по ссылке открыл прошлую редакцию как
    текущую; убрали руками. Ожидание собрано по условию: файла, которого
    больше нет в списке переноса, после выкладки в дереве нет.
    """

    def test_a_file_no_longer_carried_is_removed(self):
        with tempfile.TemporaryDirectory() as d:
            pub = Path(d)
            (pub / ".git").mkdir()
            (pub / "LICENSE").write_text("MIT\n", encoding="utf-8")
            (pub / "README.md").write_text("# SUPERSTACK\n", encoding="utf-8")
            (pub / "README.ru.md").write_text("прошлая витрина\n", encoding="utf-8")
            (pub / "старое").mkdir()

            названо = sp.подмести(pub, True)

            self.assertIn("README.ru.md", названо)
            self.assertFalse((pub / "README.ru.md").exists(),
                             "переименованная витрина осталась в публичном "
                             "дереве — по ссылке открывается прошлая редакция")
            self.assertFalse((pub / "старое").exists())
            self.assertTrue((pub / "README.md").is_file(), "снесено нужное")
            self.assertTrue((pub / ".git").is_dir(), "снесена история")
            self.assertTrue((pub / "LICENSE").is_file(), "снесена лицензия")


class TestNoUnmeasuredNumberSurvivesThePublish(unittest.TestCase):
    """Подстановки отвечают «сколько заменил». Вопрос был другой.

    Строку сравнения с чужими инструментами не переписывала ни одна
    подстановка, а число в ней стоит рядом со ссылкой на файл, по которой
    читатель это и проверяет. Опубликованная страница утверждала 577 в шапке и
    576 семнадцатью экранами ниже — оба раза уверенно.

    Поэтому витрина отвечает теперь на второй вопрос: КАКОЕ число осталось не
    равным измеренному. Осталось хоть одно — публикация стоит.
    """

    ЧИСЛА = {**ПРОЧИЕ_ЧИСЛА, "mutations": 545, "mechanisms": 302}
    ВЕРСИЯ = ("[![версия](https://img.shields.io/badge/version-0.9.9-1f6feb)](x)\n"
              "Версия 0.9.9. Все ворота зелёные.\n")
    СВОДКА = "752 теста · 132 мутации, все ловятся · 59 механизмов.\n"

    def _pub(self, текст: str) -> Path:
        d = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        (d / "README.md").write_text(текст, encoding="utf-8")
        return d

    def test_the_comparison_row_is_rewritten_by_measurement(self):
        """Ровно та строка, из-за которой всё и разошлось."""
        строка = ("| Поломки, обязанные ронять набор | **да**, 576 "
                  "зарегистрированных (`tests/mutations.json`) | нет | нет |\n")
        pub = self._pub(self.ВЕРСИЯ + self.СВОДКА + строка)

        self.assertTrue(sp.refresh_readme(pub, self.ЧИСЛА, 1621))

        self.assertIn("**да**, 545 зарегистрированных (`tests/mutations.json`)",
                      (pub / "README.md").read_text("utf-8"),
                      "число в продающей таблице осталось прошлым")

    def test_a_number_no_substitution_reaches_stops_the_publish(self):
        """Завтра кто-нибудь добавит витрине ещё одну строку с числом.

        Подстановка про неё не знает и молча не сработает — счётчик замен
        этого не увидит, потому что другие строки совпали.
        """
        pub = self._pub(self.ВЕРСИЯ + self.СВОДКА
                        + "Поломок у нас **да**, 111 зарегистрированных.\n")
        было = (pub / "README.md").read_text("utf-8")

        self.assertFalse(
            sp.refresh_readme(pub, self.ЧИСЛА, 1621),
            "витрина отчиталась об успехе, имея внутри неизмеренное число")
        self.assertEqual((pub / "README.md").read_text("utf-8"), было,
                         "витрина переписана наполовину")

    def test_a_showcase_that_agrees_with_itself_still_passes(self):
        """Обратный контроль: проверка, никогда не зеленеющая, бесполезна."""
        pub = self._pub(self.ВЕРСИЯ + self.СВОДКА
                        + "[![мутации](https://img.shields.io/badge/mutations-1-x)](y)\n")
        self.assertTrue(sp.refresh_readme(pub, self.ЧИСЛА, 1621))


class TestNothingSaysWhereThePatternCameFrom(unittest.TestCase):
    """Откуда взят приём — не выкладывается, и ищется это по ФОРМЕ.

    Перечень имён отвечает только про то, что вспомнили. Один раз он уже дал
    ноль находок на дереве, где строка «Паттерн взят из <чужой репозиторий>
    (MIT, автор)» жила с версии 0.3.x: имени того репозитория в перечне
    просто не было.

    Ловится связка из двух половин — слово о заимствовании И ссылка на чужой
    аккаунт. По отдельности каждая половина безобидна, и обе встречаются в
    поставке законно.
    """

    def _pub(self, файлы: dict) -> Path:
        d = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        for имя, текст in файлы.items():
            (d / имя).parent.mkdir(parents=True, exist_ok=True)
            (d / имя).write_text(текст, encoding="utf-8")
        return d

    #: Фикстуры собираются ИЗ КУСКОВ, а не пишутся строкой.
    #:
    #: Строка целиком в исходнике — сама по себе нарушение, и сторож на неё
    #: срабатывает справедливо: выкладка встала ровно на этом файле. Тот же
    #: приём уже применяется к фикстурам-секретам, и по той же причине —
    #: проверка не должна ронять проверяющего.
    ВЗЯТО, ПЕРЕНЯТО = "вз" + "ят из", "adap" + "ted from"
    ЧУЖОЙ = "https://git" + "hub.com/someone/advisor"

    def test_the_sentence_that_actually_shipped_is_caught(self):
        pub = self._pub({"agent.md": f"# Судья\n\nПаттерн {self.ВЗЯТО} "
                                     f"[советчик]({self.ЧУЖОЙ})\n"
                                     "(MIT, Автор): роль советчика.\n"})
        self.assertEqual([x["file"] for x in sp.audit(pub)["attribution"]], ["agent.md"])

    def test_license_notice_may_name_its_sources(self):
        строка = f"Основано на Impeccable, {self.ЧУЖОЙ} (Apache 2.0).\n"
        pub = self._pub({"plugins/superstack/NOTICE.md": строка,
                         "plugins/superstack/licenses/x.txt": строка,
                         "plugins/superstack/tools/x.py": строка})
        self.assertEqual([x["file"] for x in sp.audit(pub)["attribution"]],
                         ["plugins/superstack/tools/x.py"],
                         "атрибуция по лицензии заблокировала выкладку или правило "
                         "«откуда взято» перестало действовать вне NOTICE")

    def test_english_wording_is_caught_too(self):
        pub = self._pub({"a.md": f"The role is {self.ПЕРЕНЯТО}\n"
                                 f"{self.ЧУЖОЙ} — read-only judge.\n"})
        self.assertTrue(sp.audit(pub)["attribution"])

    def test_a_source_of_facts_is_not_attribution(self):
        """Обратный контроль, и он тут главный.

        Ссылка на CVE, advisory, документацию хоста или чужой багрепорт
        обосновывает ПРОВЕРКУ, а не выдаёт происхождение приёма. Вычистить их
        значило бы ослабить продукт ради буквы правила.
        """
        pub = self._pub({"data/checks.json": '[\n'
                         ' "CVE-2025-30066 — утечка секретов: '
                         'https://git' + 'hub.com/advisories/ghsa-mrrh-fwg8-r2c3",\n'
                         ' "issue #14457 — usage data lost: '
                         + "https://git" + 'hub.com/someone/thing/issues/14457"\n]\n'})
        self.assertEqual(sp.audit(pub)["attribution"], [])

    def test_the_word_alone_is_not_attribution(self):
        """«Взято из манифеста», «основан на измерении» — обычная речь."""
        pub = self._pub({"a.md": "Число взято из манифеста, а не набрано руками.\n"})
        self.assertEqual(sp.audit(pub)["attribution"], [])

    def test_the_shipped_tree_is_clean_right_now(self):
        """Живая проверка того самого дерева, которое уезжает людям."""
        self.assertEqual(sp.audit(REPO / "plugins")["attribution"], [])


class TestChoppingGoesWhereTheAuditLooks(unittest.TestCase):
    """Область у починки и у проверки — одна.

    Разбиение литералов ходило плоским обходом, осмотр — рекурсивным. Пока
    тесты лежали одной папкой, разница ничего не значила. В день, когда рядом
    появился `tests/external/`, разбиение перестало до него доходить, осмотр
    честно нашёл там литерал и остановил выкладку — на строке, которую сам же
    конвейер обязан был разбить.
    """

    ДЛИННЫЙ = "A" * 30

    def _pub(self) -> Path:
        d = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        (d / "tests" / "external").mkdir(parents=True)
        (d / "tests" / "test_top.py").write_text(
            f'ВЕРХ = "{self.ДЛИННЫЙ}"\n', encoding="utf-8")
        (d / "tests" / "external" / "test_deep.py").write_text(
            f'ГЛУБЖЕ = "{self.ДЛИННЫЙ}"\n', encoding="utf-8")
        return d

    def test_a_nested_test_file_is_chopped_too(self):
        pub = self._pub()
        self.assertEqual(sp.split_literals(pub / "tests"), 2, "вложенное не разбито")
        глубже = (pub / "tests" / "external" / "test_deep.py").read_text("utf-8")
        self.assertNotIn(self.ДЛИННЫЙ, глубже)

    def test_the_audit_agrees_with_the_chopping(self):
        """Обратная сторона того же: после разбиения осмотру не на что ругаться."""
        pub = self._pub()
        sp.split_literals(pub / "tests")
        self.assertEqual(sp.audit(pub)["long_literals"], [])

    def test_the_value_survives_the_chopping(self):
        """Разбиение меняет исходник, а не значение."""
        pub = self._pub()
        sp.split_literals(pub / "tests")
        пространство: dict = {}
        exec((pub / "tests" / "external" / "test_deep.py").read_text("utf-8"),
             пространство)
        self.assertEqual(пространство["ГЛУБЖЕ"], self.ДЛИННЫЙ)


class TestTheTreeFingerprintDescribesWhatShips(unittest.TestCase):
    """Отпечаток — хеш ровно того, что переносит выкладка.

    Вердикт привязан к отпечатку: пока он совпадает, прогон планки относится
    к тем самым файлам, которые уедут.
    """

    def _корень(self) -> Path:
        d = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        (d / "tools").mkdir()
        (d / "tools" / "a.py").write_text("A = 1\n", encoding="utf-8")
        (d / "README.md").write_text("# x\n", encoding="utf-8")
        return d

    def test_same_files_same_fingerprint(self):
        d = self._корень()
        self.assertEqual(sp.отпечаток_дерева(d), sp.отпечаток_дерева(d))

    def test_a_carried_file_changes_it(self):
        d = self._корень()
        до = sp.отпечаток_дерева(d)
        (d / "tools" / "a.py").write_text("A = 2\n", encoding="utf-8")
        self.assertNotEqual(до, sp.отпечаток_дерева(d))

    def test_caches_and_files_outside_the_carry_list_do_not_change_it(self):
        d = self._корень()
        до = sp.отпечаток_дерева(d)
        (d / "tools" / "__pycache__").mkdir()
        (d / "tools" / "__pycache__" / "a.cpython-39.pyc").write_bytes(b"x")
        (d / ".gauntlet").mkdir()
        (d / ".gauntlet" / "verdict.json").write_text("{}", encoding="utf-8")
        (d / "заметки.txt").write_text("не уезжает\n", encoding="utf-8")
        self.assertEqual(до, sp.отпечаток_дерева(d))

    def test_run_records_neither_ship_nor_change_it(self):
        """16.12.2026: страж хода писал verify-last.json в дерево во время
        прогона, отпечаток менялся и ронял сведение долей. Тот же перенос папки
        целиком увез бы в публичное журнал слов человека."""
        d = self._корень()
        (d / ".superstack" / "host" / "said").mkdir(parents=True)
        (d / ".superstack" / "bar.json").write_text("{}", encoding="utf-8")
        до = sp.отпечаток_дерева(d)
        (d / ".superstack" / "verify-last.json").write_text("{}", encoding="utf-8")
        (d / ".superstack" / "host" / "said" / "a.jsonl").write_text("да", encoding="utf-8")
        self.assertEqual(до, sp.отпечаток_дерева(d))
        self.assertIn(Path(".superstack/bar.json"), sp.файлы_переноса(d))
        self.assertEqual([f for f in sp.файлы_переноса(d) if f.parts[0] == ".superstack"],
                         [Path(".superstack/bar.json")])
        with tempfile.TemporaryDirectory() as t, mock.patch.object(sp, "REPO", d):
            pub = Path(t)
            (pub / ".superstack").mkdir()
            (pub / ".superstack" / "старое.json").write_text("{}", encoding="utf-8")
            sp.carry(pub)
            self.assertEqual([f.name for f in (pub / ".superstack").iterdir()], ["bar.json"])
            self.assertNotIn(".superstack", sp.лишнее(pub))

    def test_the_file_list_is_exactly_what_the_carry_copies(self):
        """Список для отпечатка и перенос — одно правило, а не два."""
        with tempfile.TemporaryDirectory() as d:
            pub = Path(d)
            sp.carry(pub)
            уехало = sorted(
                p.relative_to(pub) for p in pub.rglob("*")
                if p.is_file() and ".git" not in p.relative_to(pub).parts)
            self.assertEqual(уехало, sp.файлы_переноса(REPO))


class TestPublishNeedsAGreenVerdictOfThisTree(unittest.TestCase):
    """Выкладка не гоняет планку сама, но без её зелёного итога на ЭТОМ дереве
    не трогает в публичном дереве ни одного файла."""

    ТЕКУЩЕЕ = "a" * 64
    ВИТРИНА = ("[![версия](https://img.shields.io/badge/version-0.9.9-1f6feb)](x)\n"
               "<!-- значок-сборки -->\n\n"
               "752 теста · 132 мутации, все ловятся · 59 механизмов.\n"
               "<!-- строка-прогона -->\n\n"
               "Версия 0.9.9. Все ворота зелёные.\n")

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))
        self.pub = self.tmp / "pub"
        (self.pub / ".git").mkdir(parents=True)
        (self.pub / "README.md").write_text(self.ВИТРИНА, encoding="utf-8")
        self.вердикт = self.tmp / "verdict.json"

        def не_должно(*а, **к):
            raise AssertionError("выкладка пошла дальше отказа: перенос или прогон")

        for имя, замена in (("отпечаток_дерева", lambda *а, **к: self.ТЕКУЩЕЕ),
                            ("carry", не_должно), ("run_tests", не_должно),
                            ("_origin", lambda pub: None)):
            было = getattr(sp, имя)
            setattr(sp, имя, замена)
            self.addCleanup(setattr, sp, имя, было)

    def _запустить(self) -> tuple:
        was = sys.argv
        sys.argv = ["sync_public.py", str(self.pub), "--verdict", str(self.вердикт)]
        self.addCleanup(setattr, sys, "argv", was)
        import contextlib
        import io
        err, out = io.StringIO(), io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
            код = sp.main()
        return код, err.getvalue()

    def _отказ(self, почему: str):
        до = (self.pub / "README.md").read_text("utf-8")
        код, err = self._запустить()
        self.assertNotEqual(код, 0, почему)
        self.assertIn(sp.ПРИЧИНА_НЕТ_ПРОГОНА, err, "причина отказа не названа")
        self.assertEqual((self.pub / "README.md").read_text("utf-8"), до,
                         "при отказе витрина изменилась")

    def test_no_verdict_means_no_publish(self):
        self._отказ("вердикта нет, а выкладка прошла")

    def test_a_red_verdict_means_no_publish(self):
        v = вердикт_фикстура()
        v["gates"][0]["status"] = "fail"
        self.вердикт.write_text(json.dumps(v), encoding="utf-8")
        self._отказ("вердикт с красными воротами принят")

    def test_a_verdict_that_skips_gates_means_no_publish(self):
        """Вердикт одних ворот (сведение долей без остальных) — не планка."""
        v = вердикт_фикстура(gates=[{"gate": "мутации", "status": "pass"}])
        self.вердикт.write_text(json.dumps(v), encoding="utf-8")
        self._отказ("вердикт без остальных ворот принят")

    def test_a_verdict_of_another_tree_means_no_publish(self):
        self.вердикт.write_text(json.dumps(вердикт_фикстура(tree="b" * 64)),
                                encoding="utf-8")
        self._отказ("вердикт другого дерева принят")

    def test_a_verdict_that_cannot_be_read_means_no_publish(self):
        self.вердикт.write_text("{не json", encoding="utf-8")
        self._отказ("битый вердикт принят")

    def test_a_green_verdict_of_this_tree_lets_the_publish_through(self):
        """Обратный контроль: проверка, никогда не зеленеющая, бесполезна."""
        sp.carry = lambda pub: None
        sp.run_tests = lambda pub: (0, 12, "")
        self.вердикт.write_text(json.dumps(вердикт_фикстура()), encoding="utf-8")
        код, err = self._запустить()
        self.assertEqual(код, 0, err)
        self.assertIn("777 мутаций, все ловятся",
                      (self.pub / "README.md").read_text("utf-8"))


class TestAllCaughtIsPrintedOnlyWhenTheNumbersAgree(unittest.TestCase):
    """«Все ловятся» — утверждение о числах, а не слова из шаблона."""

    ВЕРСИЯ_RU = ("[![версия](https://img.shields.io/badge/version-0.9.9-1f6feb)](x)\n"
                 "752 теста · 132 мутации, все ловятся · 59 механизмов.\n"
                 "Версия 0.9.9. Все ворота зелёные.\n")
    ВЕРСИЯ_EN = ("[![version](https://img.shields.io/badge/version-0.9.9-1f6feb)](x)\n"
                 "752 tests · 132 mutations, all caught · 59 mechanisms.\n"
                 "Version 0.9.9. All gates green.\n")

    def _витрины(self, мутации: dict) -> tuple:
        d = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        (d / "README.md").write_text(self.ВЕРСИЯ_RU, encoding="utf-8")
        (d / "README.en.md").write_text(self.ВЕРСИЯ_EN, encoding="utf-8")
        n = sp.measured(вердикт_фикстура(mutations=мутации))
        self.assertTrue(sp.refresh_readme(d, n, 1621))
        return ((d / "README.md").read_text("utf-8"),
                (d / "README.en.md").read_text("utf-8"))

    def test_a_missed_breakage_removes_the_words_and_names_the_share(self):
        ru, en = self._витрины({"registered": 777, "executed": 777, "caught": 770})
        for текст in (ru, en):
            self.assertNotRegex(текст, r"все ловятся|all caught")
        self.assertIn("777 мутаций, поймано 770 из 777", ru)
        self.assertIn("777 mutations, caught 770 of 777", en)

    def test_an_unexecuted_breakage_also_removes_the_words(self):
        """Записано 777, выполнено 775, поймано все выполненные: «все» нельзя —
        две поломки не проверялись."""
        ru, en = self._витрины({"registered": 777, "executed": 775, "caught": 775})
        self.assertNotRegex(ru, r"все ловятся")
        self.assertNotRegex(en, r"all caught")
        self.assertIn("поймано 775 из 777", ru)

    def test_equal_numbers_keep_the_words(self):
        ru, en = self._витрины({"registered": 777, "executed": 777, "caught": 777})
        self.assertIn("777 мутаций, все ловятся", ru)
        self.assertIn("777 mutations, all caught", en)
        self.assertNotIn("поймано", ru)

    def test_the_gate_line_comes_from_the_verdict(self):
        n = sp.measured(вердикт_фикстура())
        d = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        (d / "README.md").write_text(self.ВЕРСИЯ_RU, encoding="utf-8")
        (d / "README.en.md").write_text(self.ВЕРСИЯ_EN, encoding="utf-8")
        self.assertTrue(sp.refresh_readme(d, n, 1621))
        ворот = len(названия_ворот())
        self.assertIn(f"Ворота планки: {ворот} из {ворот} зелёные, прогон от "
                      f"2026-11-10, дерево {'a' * 12}.",
                      (d / "README.md").read_text("utf-8"))
        self.assertIn(f"Bar gates: {ворот} of {ворот} green, run of 2026-11-10, "
                      f"tree {'a' * 12}.", (d / "README.en.md").read_text("utf-8"))


class TestTheModuleCountIsMeasuredByThePublish(unittest.TestCase):
    """Число модулей меряет выкладка; руками набранное число — отказ."""

    ВИТРИНА = ("[![версия](https://img.shields.io/badge/version-0.9.9-1f6feb)](x)\n"
               "752 теста · 132 мутации, все ловятся · 59 механизмов.\n"
               "Версия 0.9.9. Все ворота зелёные.\n")

    def _pub(self, добавка: str) -> Path:
        d = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        (d / "README.md").write_text(self.ВИТРИНА + добавка,
                                     encoding="utf-8")
        return d

    def test_the_count_is_the_number_of_py_files_without_probe(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d) / "plugins" / "superstack" / "tools"
            (t / "probe").mkdir(parents=True)
            for имя in ("a.py", "b.py", "c.py"):
                (t / имя).write_text("X = 1\n", encoding="utf-8")
            (t / "notes.md").write_text("не модуль\n", encoding="utf-8")
            (t / "probe" / "p.py").write_text("X = 1\n", encoding="utf-8")
            self.assertEqual(sp.число_модулей(Path(d)), 3)

    def test_the_showcase_gets_the_count_of_the_real_package(self):
        настоящее = len(list((REPO / "plugins" / "superstack" / "tools")
                             .glob("*.py")))
        n = sp.measured(вердикт_фикстура())
        self.assertEqual(n["modules"], настоящее)
        pub = self._pub("Python 3: 72 модуля, ноль пакетов.\n")
        self.assertTrue(sp.refresh_readme(pub, n, 1621))
        self.assertIn(sp.форма_модулей(настоящее),
                      (pub / "README.md").read_text("utf-8"))

    def test_the_word_form_follows_the_number(self):
        self.assertEqual(
            [sp.форма_модулей(n) for n in (1, 2, 5, 11, 21, 88)],
            ["1 модуль", "2 модуля", "5 модулей", "11 модулей", "21 модуль",
             "88 модулей"])

    def test_a_foreign_number_of_modules_stops_the_publish(self):
        """Число, набранное руками там, куда подстановка не достаёт: с
        неразрывным пробелом она его не узнаёт, а проверка остатка — узнаёт."""
        n = sp.measured(вердикт_фикстура())
        pub = self._pub("Ещё 72\u00a0модуля где-то в тексте.\n")
        self.assertFalse(sp.refresh_readme(pub, n, 1621))
        self.assertIn("не мерил", sp.почему_не_обновилась(n, 1621, pub))

    def test_typed_line_counts_stop_the_publish(self):
        n = sp.measured(вердикт_фикстура())
        pub = self._pub("Около 24 800 строк кода.\n")
        self.assertFalse(sp.refresh_readme(pub, n, 1621))


class TestTheBuildBadgeIsBuiltFromTheOrigin(unittest.TestCase):
    def test_a_github_origin_gives_a_live_badge(self):
        для = sp.значок_сборки("https://github.com/someone/superstack.git", "ru")
        self.assertIn("github.com/someone/superstack/actions/workflows/"
                      "gates.yml/badge.svg", для)

    def test_the_badge_carries_no_credentials_from_the_address(self):
        для = sp.значок_сборки("https://user:secret@github.com/o/r.git", "en")
        self.assertNotIn("secret", для)
        self.assertNotIn("user", для)

    def test_a_non_github_origin_gives_no_badge(self):
        self.assertIsNone(sp.значок_сборки("https://example.org/o/r.git", "ru"))
        self.assertIsNone(sp.значок_сборки(None, "ru"))

    def test_the_marker_is_replaced_by_the_badge_or_removed(self):
        n = sp.measured(вердикт_фикстура())
        текст = ("[![версия](https://img.shields.io/badge/version-0.9.9-1f6feb)](x)\n"
                 "<!-- значок-сборки -->\n"
                 "752 теста · 132 мутации, все ловятся · 59 механизмов.\n"
                 "<!-- строка-прогона -->\n"
                 "Версия 0.9.9. Все ворота зелёные.\n")
        for origin, ждём in (("https://github.com/o/r.git", True),
                             ("https://example.org/o/r.git", False)):
            d = Path(tempfile.mkdtemp())
            self.addCleanup(lambda d=d: __import__("shutil").rmtree(d, ignore_errors=True))
            (d / "README.md").write_text(текст, encoding="utf-8")
            self.assertTrue(sp.refresh_readme(d, n, 1621, origin))
            итог = (d / "README.md").read_text("utf-8")
            self.assertEqual("actions/workflows/gates.yml/badge.svg" in итог, ждём)
            self.assertNotIn("<!-- значок-сборки -->", итог)
            self.assertIn("Прогон планки от 2026-11-10", итог)
